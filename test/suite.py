#!/usr/bin/python3
#
# Distributed under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.
#
#
"""
Usage: "python3 -m test.suite" or "python3 test/suite.py"

@author: Stijn De Weirdt (Ghent University)
"""

# set sys.path to avoid explicit PYTHONPATH setting in default use mode
import os
import sys
_reldir = os.path.dirname(os.path.dirname(__file__))
_absdir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if not (_reldir in sys.path or _absdir in sys.path):
    sys.path.insert(0, _absdir)

import argparse
import glob
import logging
import operator
import re
import shutil
import tempfile
import unittest

from unittest import TestLoader

from test.testclass import RegexpTestCase, gen_test_func


log = logging.getLogger(__name__)

TEST_CLASS_ATTRS = {}

OBJECT_PROFILE_REGEX = re.compile(r'^(?:unique|(?P<object>object)|structure)\s+template\s+(?P<prof>\S+)\s*;\s*$', re.M)

REGEXPS_SEPARATOR_REGEX = re.compile(r'^-{3}$', re.M)
REGEXPS_EXPECTED_BLOCKS = 3
REGEXPS_SUPPORTED_FLAGS = {
    'multiline': re.M,
    'M': re.M,

    'caseinsensitive': re.I,
    'I': re.I,
}

# parse each reguar expression line
# if count is not None, the regular expression has to match exactly this number
# (count can be 0 to negate a single regexp)
REGEXP_REGEXP = re.compile(r'^\s*(?P<regex>.*?)\s*(?:\s#{3}\sCOUNT\s(?P<count>\d+))?$')


# some help / documentation
# format is key : (help, is_prefix)
SUPPORTED_FLAGS = {
    'multiline': ('Treat all regexps as multiline regexps', False),
    'M': ('shorthand for "multiline"', False),
    'caseinsensitive': ('Perform case-insensitive matches', False),
    'I': ('alias for "caseinsensitive"', False),
    'metaconfigservice=': ('Look for module/contents in the expected metaconfig component path for the service', True),
    'negate': ('Negate all regexps (none of the regexps can match) (not applicable when COUNT is set for individual regexp)', False),
}


def valid_flag(flag):
    """Check if flag is a valid flag"""
    exact = [flag == k for k, v in SUPPORTED_FLAGS.items() if not v[1]]
    prefix = [flag.startswith(k) for k, v in SUPPORTED_FLAGS.items() if v[1]]

    return any(exact + prefix)


def flag_help(supported=False):
    """Return some flag help. If supported, then return the list of supported flags"""
    flags = sorted(SUPPORTED_FLAGS)
    supported_txt = "supported flags: %s" % ', '.join(flags)
    if supported:
        return supported_txt

    txt = "%s\n" % supported_txt
    for flag in flags:
        descr = SUPPORTED_FLAGS[flag][0]
        txt += "%s%s: %s\n" % (' ' * 4, flag, descr)
    return txt

def find_tt_files(path):
    """Return list of relative path to .tt files"""
    res_dir = []
    res_tt = []
    for root, dirs, files in os.walk(path):
        tts = [os.path.join(root, f) for f in files if f.endswith('.tt')]
        if tts:
            res_tt.extend(tts)
            res_dir.append(root)

    log.debug("Found %s tt files (%s)" % (len(res_tt), res_tt))
    log.debug("Found %s tt dirs (%s)" % (len(res_dir), res_dir))
    return res_tt


def check_pan(path):
    """Check the pan subdir. Return True if all is fine"""
    pandir = os.path.join(path, 'pan')
    if not (os.path.exists(pandir) and os.path.isdir(pandir)):
        log.error('No valid pan subdirectory in path %s' % path)
        return False
    schemafile = os.path.join(pandir, 'schema.pan')
    if not (os.path.exists(schemafile) and os.path.isfile(schemafile)):
        log.error('No valid schema found in path %s (expected %s)' % (path, schemafile))
        return False

    return True


def get_object_profiles(path):
    """Return list of object profiles names"""
    res = []
    for rel_fn in os.listdir(path):
        fn = os.path.join(path, rel_fn)
        if not os.path.isfile(fn):
            log.debug("Not a file: %s (%s)" % (rel_fn, fn))
            continue

        if not rel_fn.endswith('.pan'):
            log.error('Found file %s in profilesdir %s without .pan extension' % (rel_fn, path))
            continue

        with open(fn, encoding='utf-8') as source:
            proftxt = source.read()
        r = OBJECT_PROFILE_REGEX.search(proftxt)
        if not r:
            log.error('No valid template line found in %s' % fn)
            continue
        object_tpl = r.groupdict()['object']
        prof = r.groupdict()['prof']

        if not rel_fn == "%s.pan" % prof:
            log.error("Profile name %s doesn't match filename %s" % (prof, rel_fn))
            continue

        if object_tpl is None:
            log.debug("Template %s is not an object template (fn %s)" % (prof, rel_fn))
            continue

        res.append(prof)

    return res


def parse_regexp(fn):
    """Parse a single regexp"""
    # look for 2 separators, everything after the 2nd are regexpes
    with open(fn, encoding='utf-8') as source:
        blocks = REGEXPS_SEPARATOR_REGEX.split(source.read())
    if not len(blocks) == REGEXPS_EXPECTED_BLOCKS:
        log.error('Found %s blocks, more/less then number of expected blocks %s' % (len(blocks), REGEXPS_EXPECTED_BLOCKS))
        return

    description = blocks[0].strip().replace("\n", " "*2)  # make single line
    flags = [x.strip() for x in blocks[1].strip().split("\n") if x.strip()]
    regexps_strs = [x.strip() for x in blocks[2].strip().split("\n") if x.strip()]

    extra_flags = {}

    # operator tuple: the operator, and message incase of failure of the test
    # test is assertTrue(op(regexp.search(output)))
    # message is put before the regexp pattern
    op = [operator.truth, '']
    re_flags = 0
    for flag in flags:
        # if flag starts with a /, interpret it as the absolute path of a metaconfigservice
        # intentionally not using os.path.sep
        if flag.startswith('/'):
            log.info('Flag %s interpreted as absolute path for metaconfigservice' % flag)
            flag = 'metaconfigservice=%s' % flag

        # extra check
        if not valid_flag(flag):
            log.error('Unknown flag %s in %s (%s)', flag, fn, flag_help(supported=True))
            return None

        if flag.startswith('metaconfigservice='):
            extra_flags['mode'] = ('--' + flag).split('=', 1)
        elif flag == 'negate':
            op = [operator.not_, 'negated ']
        elif flag in REGEXPS_SUPPORTED_FLAGS:
            re_flags |= REGEXPS_SUPPORTED_FLAGS[flag]

    regexps_compiled = []
    for line in regexps_strs:
        r_line = REGEXP_REGEXP.search(line)
        if not r_line:
            # how did we get here?
            log.error("Invalid regular expression line %s in %s", line, fn)
            return None

        regexps_str = r_line.groupdict()['regex']
        try:
            r = re.compile(regexps_str, re_flags)
            count = r_line.groupdict().get('count', None)
            if count is None:
                count = -1
            regexps_compiled.append([op, r, int(count)])
        except re.error as e:
            log.error("Invalid regular expression in %s: %s", fn, e)
            return None

    return description, regexps_compiled, extra_flags


def parse_regexps(fns):
    """Parse each regex, returns a list of tuples with description and list of compiled regexpes"""
    res = []
    for fn in fns:
        result = parse_regexp(fn)
        if result is None:
            log.error("Failed to parse regexp file %s", fn)
            return []
        else:
            res.append(result)

    # sanity check on the extra_flags
    # all extra_flags update the same dict later on
    #  - only allow one mode
    modes = [x[2]['mode'] for x in res if 'mode' in x[2]]
    # check if all equal to first element
    if modes and not all(map(lambda x: x == modes[0], modes)):
        log.error("Not all modes are equal (or None): found %s" % modes)
        return []

    return res


def get_regexps(path, profs):
    """Get the regular expressions for each profile as a dict."""
    res = {}
    for regexp_name in os.listdir(path):
        if regexp_name not in profs:
            log.debug('Regexp file/dir %s found that has no profile. ignoring' % regexp_name)
            continue

        # regexp_name is now name of profile

        regexp_files = []
        abs_regexp = os.path.join(path, regexp_name)
        if os.path.isfile(abs_regexp):
            regexp_files.append(abs_regexp)
        elif os.path.isdir(abs_regexp):
            regexp_files.extend([os.path.join(abs_regexp, fn) for fn in os.listdir(abs_regexp)])
        else:
            log.error('unsupported regexp %s (should be file or directory)' % abs_regexp)
            continue

        res[regexp_name] = parse_regexps(regexp_files)

    return res


def make_regexps_unittests(service, profpath, templatepath, regexps_map, version):
    """Create the unittest class and test functions, run the test and return the result"""

    if version is not None:
        versioninfo = 'v%s' % version
    else:
        versioninfo = ''

    class_name = "%sRegexpTest%s" % (service, versioninfo)

    attrs = {
        'SERVICE': service,
        'PROFILEPATH': profpath,
        'TEMPLATEPATH': templatepath,
        'METACONFIGPATH': os.path.dirname(templatepath),
        'VERSION' : version,
    }
    attrs.update(TEST_CLASS_ATTRS)

    # create test cases
    #     one testcase class per service
    #     one testfunction per profile
    #     one test per regexps
    for profile, regexps_tuples in sorted(regexps_map.items()):
        # a bit messy: make_result_extra_falgs are shared
        # so only need to set them in one regexp file
        # since they all cover the same profile
        make_result_extra_flags = {}
        for extra_flags in [x[2] for x in regexps_tuples]:
            make_result_extra_flags.update(extra_flags)
        if make_result_extra_flags:
            log.info('make_result_extra_flags for profile %s: %s' % (profile, make_result_extra_flags))
        attrs["test_%s" % profile] = gen_test_func(profile, [x[:2] for x in regexps_tuples], **make_result_extra_flags)

    # type is class factory
    testclass = type(class_name, (RegexpTestCase,), attrs)
    return TestLoader().loadTestsFromTestCase(testclass)


def make_tests(srvcpath, version, tests):
    """Make the tests for each profile"""
    if version is None:
        path = srvcpath
    else:
        path = os.path.join(srvcpath, version)

    testsdir = os.path.join(path, 'tests')
    if not (os.path.exists(testsdir) and os.path.isdir(testsdir)):
        log.error('No valid tests subdirectory in path %s' % path)
        return False

    profilesdir = os.path.join(testsdir, 'profiles')
    if not (os.path.exists(profilesdir) and os.path.isdir(profilesdir)):
        log.error('No valid profiles subdirectory in tests path %s' % testsdir)
        return False

    regexpsdir = os.path.join(testsdir, 'regexps')
    if not (os.path.exists(regexpsdir) and os.path.isdir(regexpsdir)):
        log.error('No valid regexps subdirectory in tests path %s' % testsdir)
        return False

    # get the object templates from the profiles dir
    profiles = get_object_profiles(profilesdir)

    if tests:
        # filter out the non-matching profiles from regexps map
        newprofiles = []
        for prof in profiles:
            if prof in tests:
                newprofiles.append(prof)
            else:
                log.debug('Skipping profile %s, not in tests %s' % (prof, tests))
        profiles = newprofiles

    # dict with profile as key and list of tuples with descritoin and list of compiled regexps
    regexps_map = get_regexps(regexpsdir, profiles)
    for profile in profiles:
        regexps_map.setdefault(profile, [])


    return make_regexps_unittests(os.path.basename(srvcpath), profilesdir, srvcpath, regexps_map, version)


def validate(service=None, tests=None, path=None):
    """Validate the directory structure and return the test modules suite() results.
    @param service: only process the specified service, when None, process all services
    @param tests: only process the specified tests, when None, process all tests
    """
    res = []
    for srvc in os.listdir(path):
        if service and not srvc == service:
            log.debug('Skipping srvc %s (service %s set)' % (srvc, service))
            continue

        abs_srvc = os.path.join(path, srvc)
        if not os.path.isdir(abs_srvc):
            log.error('Found non-directory %s in path %s. Ignoring.' % (srvc, path))
            continue

        # any tt files?
        ttfiles = find_tt_files(abs_srvc)
        if not ttfiles:
            log.error('Found no tt files for service %s in path %s. Ignoring.' % (srvc, path))
            continue

        # is there a pan subdir with a schema.pan
        if not check_pan(abs_srvc):
            log.error('check_pan failed for %s. Skipping' % srvc)
            continue

        versions = sorted(os.path.basename(p) for p in glob.glob(abs_srvc + '/[0-9]*') if os.path.isdir(p))
        if versions:
            log.debug('Using versions %s for abs_srvc %s' % (versions, abs_srvc))
        else:
            versions = [None]
            log.debug('Using non-versioned abs_srvc %s' % abs_srvc)

        for version in versions:
            restests = make_tests(abs_srvc, version, tests)
            if not restests:
                log.error('make_tests returned no usable tests for servicepath %s version %s and tests %s' % (abs_srvc, version, tests))
                continue

            res.append(restests)

    return res


def exportpan(path, exportpan):
    """Create pan namespace for all services and copy all templates"""
    log.info("Going to export the pan templates to directory %s" % exportpan)
    for srvc in os.listdir(path):
        pandir = os.path.join(exportpan, 'metaconfig', srvc)
        shutil.copytree(os.path.join(path, srvc, 'pan'), pandir)


def env_flag(name):
    return os.getenv('SUITE_{}'.format(name), '').lower() in {'1', 'true', 'yes', 'on'}


def main():
    basedir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    local_templates = os.path.join(basedir, 'metaconfig')
    release_templates = os.path.join(
        os.path.dirname(basedir), 'configuration-modules-core',
        'ncm-metaconfig', 'src', 'main', 'metaconfig')
    default_templates = local_templates if os.path.isdir(local_templates) else release_templates
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metaconfig-dir', default=os.getenv('SUITE_METACONFIG_DIR', default_templates),
                        help='Directory containing metaconfig service fixtures')
    parser.add_argument('-s', '--service', default=os.getenv('SUITE_SERVICE'))
    parser.add_argument('-t', '--tests', default=os.getenv('SUITE_TESTS'),
                        help='Comma-separated profile names')
    parser.add_argument('-j', '--json2tt', default=os.getenv(
        'SUITE_JSON2TT', os.path.join(basedir, 'scripts', 'json2tt.pl')))
    parser.add_argument('-C', '--core', default=os.getenv(
        'SUITE_CORE', os.path.join(os.path.dirname(basedir), 'template-library-core')))
    parser.add_argument('-E', '--exportpan', nargs='?', const='', default=os.getenv('SUITE_EXPORTPAN'),
                        help='Export Pan templates after running the full suite')
    for name, short in (('showjson', '-J'), ('showtt', '-T'), ('showflags', None),
                        ('jenkins', None), ('debug', '-d')):
        flags = ['--' + name]
        if short:
            flags.insert(0, short)
        parser.add_argument(*flags, dest=name, action='store_true', default=env_flag(name.upper()))
        parser.add_argument('--no-' + name, dest=name, action='store_false', default=argparse.SUPPRESS)
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.WARNING)
    if args.showflags:
        print(flag_help())
        return 0
    if args.tests and not args.service:
        parser.error('--tests requires --service')
    if not shutil.which('panc'):
        parser.error('panc was not found on PATH')
    if not os.path.isdir(args.core):
        parser.error('template-library-core directory missing: {} (see --core)'.format(args.core))
    path = os.path.normpath(os.path.abspath(args.metaconfig_dir))
    if not os.path.isdir(path):
        parser.error('metaconfig directory missing: {} (see --metaconfig-dir)'.format(path))
    if args.exportpan is not None:
        args.service = args.tests = None

    TEST_CLASS_ATTRS.update(JSON2TT=args.json2tt, TEMPLATE_LIBRARY_CORE=os.path.abspath(args.core),
                            SHOWJSON=args.showjson, SHOWTT=args.showtt)
    profiles = [name.strip() for name in args.tests.split(',')] if args.tests else None
    suite = unittest.TestSuite(validate(path=path, service=args.service, tests=profiles))
    if not suite.countTestCases():
        log.error('No matching tests were found')
        return 3

    try:
        import xmlrunner
    except ImportError:
        if args.jenkins:
            log.warning('Install unittest-xml-reporting to generate Jenkins XML reports')
        runner = unittest.TextTestRunner()
    else:
        runner = xmlrunner.XMLTestRunner(output='test-reports', verbosity=1)
    if not runner.run(suite).wasSuccessful():
        return 2
    if args.exportpan is not None:
        destination = args.exportpan or tempfile.mkdtemp(prefix='exportpan_')
        exportpan(path, destination)
        print('Pan files exported to {}'.format(destination))
    return 0


if __name__ == '__main__':
    sys.exit(main())
