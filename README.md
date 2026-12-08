# Previewer for Config Files Rendered by ncm-metaconfig

This previewer compiles JSON profiles with `panc` (the Pan language compiler),
reads the configuration for the metaconfig service from the compiled profile
and renders the configuration file with the Perl Template Toolkit.

This project was originally produced by Stijn De Weirdt in the HPC team at [Ghent
University](https://www.ugent.be/hpc/en) but it has been unmaintained since 2015.
However I find this previewer very useful for the rapid development of metaconfig
services, so this fork of the original project seeks to modernise the code base for:
- Python >= 3.6
- Quattor = 26.2.0

The pathname of the service in the profile selects the JSON code that determines
the content of the configuration file. The rendered configuration file is sent
to stdout, so the user can inspect it or redirect it to a local file. The
previewer covers TT rendering from JSON data, common `CCM` TT helpers, the
component’s preamble and the final newline.

TT files can use `value.is_boolean` and `value.is_long` to check whether a JSON
value is a boolean or an integer. For example, a template can render `false` as
`FALSE`, print the integer `800` as-is and keep the string `"800"` quoted.

The previewer uses values from the compiled JSON. Use the Quattor client to
exercise live CCM element APIs such as `CCM.element`, conversions specified
by service `convert` rules, other Quattor serialisers or component actions.

The previewer provides three built-in output modes in addition to Template
Toolkit. To use one of these, select for it in your Pan code. When used, these
modes pass data directly to their respective serialiser instead of passing it
to Template Toolkit.

| Module Name | Output Rendering                                   |
| ----------- | -------------------------------------------------- |
| `general`   | Apache-style configuration using `Config::General` |
| `json`      | Compact JSON with sorted keys using `JSON::XS`     |
| `tiny`      | INI configuration using `Config::Tiny`             |

For example, set `"module" = "tiny";` to render top-level settings before any
section headers. A nested hash creates a named INI section.

# Installation

We shall consider installation on the user's local machine running either Rocky
Linux 8 (or later) or MacOS 27 (Tahoe).

## Rocky Linux 8

Python and Perl should be present on the system as standard. Python 3.6 and
Perl 5.26, which ship with EL8, are modern enough for this project, however, the
code base should also work on EL9 and EL10 without issue.

- Install the prerequisites:
```bash
dnf install java-17-openjdk-headless curl gcc git make tar
```

Choose your installation source for the Perl Template Toolkit.

- As an RPM from the EPEL repository:
```bash
dnf install perl-devel perl-Config-General perl-Config-Tiny perl-JSON-XS perl-Template-Toolkit
```

- Or as a Perl module from CPAN:
```bash
dnf install perl-App-cpanminus perl-devel
export PREVIEW_PERL="$HOME/.local/metaconfig-perl"
cpanm --no-lwp --no-wget --mirror https://www.cpan.org --mirror-only --local-lib-contained "$PREVIEW_PERL" Template Config::General Config::Tiny
export PERL5LIB="$PREVIEW_PERL/lib/perl5${PERL5LIB:+:$PERL5LIB}"
```

## MacOS 26.7

Perl is installed on the system as standard, but a Python interpreter will be
required. Perl 5.34, which ships with MacOS 26.7, is modern enough for this project.

- If the Apple Command Line Tools are missing, run:
```zsh
xcode-select --install
```

- With [Homebrew](https://brew.sh/) installed, install the prerequisites:
```zsh
brew install python@3.13 perl cpanminus openjdk@17
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
export PATH="$(brew --prefix python@3.13)/libexec/bin:$(brew --prefix perl)/bin:$JAVA_HOME/bin:$PATH"
export PREVIEW_PERL="$HOME/.local/metaconfig-perl"
# The json module is likely to be present on the system already, but if it is
# not, add "JSON::XS" to the end of the next line
command -v cpanm >/dev/null && perl "$(command -v cpanm)" --no-lwp --no-wget --mirror https://www.cpan.org --mirror-only --local-lib-contained "$PREVIEW_PERL" Template Config::General Config::Tiny
export PERL5LIB="$PREVIEW_PERL/lib/perl5${PERL5LIB:+:$PERL5LIB}"
```

If `command -v cpanm` prints nothing, check that Homebrew's `bin` directory is
on your `PATH` and that `brew install cpanminus` succeeded. If installation
starts but appears idle, add `--verbose` to see downloads, build commands and
tests.

If `whereis java` reports `/usr/bin/java` but `java -version` says it cannot
locate a runtime environment, MacOS has only found its Java launcher. Install
`openjdk@17` and run the `JAVA_HOME` and `PATH` export lines in the above code
block in the same shell where you will run `panc`. Check with `command -v java`
and `java -version`.

The previewer supports Python 3.6 and newer and requires no further Python
packages. However, you may want to install `unittest-xml-reporting` if you want
Jenkins XML output.

## Both Environments: Install the Pan Compiler and Quattor's Template Library

- Install the Pan compiler as a Java archive from the [Pan 10.8 release](https://github.com/quattor/pan/releases/tag/pan-10.8):
```bash
mkdir -p "$HOME/.local/opt/panc-10.8"
curl -fL https://github.com/quattor/pan/releases/download/pan-10.8/panc-10.8.tar.gz -o "$HOME/.local/opt/panc-10.8.tar.gz"
tar -xzf "$HOME/.local/opt/panc-10.8.tar.gz" -C "$HOME/.local/opt/panc-10.8"
export PATH="$HOME/.local/opt/panc-10.8/bin:$PATH"
```

- Test the environment to see if the Java runtime environment prints its version
number, if the Pan compiler prints its help message and if the required Perl
modules print their version numbers:
```bash
java -version
panc --help
perl -MConfig::General -e 'print "$Config::General::VERSION\n"'
perl -MConfig::Tiny -e 'print "$Config::Tiny::VERSION\n"'
perl -MJSON::XS -e 'print "$JSON::XS::VERSION\n"'
perl -MTemplate -e 'print "$Template::VERSION\n"'
```

- From this repository, clone the matching Pan library and the component source
next to it:
```bash
git clone --depth 1 --branch 26.2.0 https://github.com/quattor/template-library-core.git \
    ../template-library-core
git clone --depth 1 --branch configuration-modules-core-26.2.0 \
    https://github.com/quattor/configuration-modules-core.git ../configuration-modules-core
```

Pass `--core DIR` or set `SUITE_CORE` as an environment variable if your clone
of `template-library-core` is present in a location other than the one in this
example when invoking `python3 test/suite.py ...`

The previewer uses this checkout’s `metaconfig/` directory when present,
otherwise it looks for the sibling component checkout. Pass
`--metaconfig-dir DIR` or set `SUITE_METACONFIG_DIR` as an environment variable
to choose a different location for the `metaconfig/` directory to be used.

## Worked Example with chrony.conf

- Run the upstream chrony test profile through the local previewer:
```bash
python3 test/suite.py --service chrony --tests config --showtt
```

This compiles the JSON profile, with validation according to the schema defined,
renders the chrony.conf configuration file and checks the text produced against
the regular expressions defined in the test directory of the chrony metaconfig
service.

Add the arguments `--showjson` to inspect the compiled profile. Use `--showflags`
to print the supported regexp flags.

- To save both the compiled profile and the rendered config file, stage the pan
files for the `chrony` metaconfig service under their declared namespace, run
the compiler then the renderer directly like so:
```bash
quattor_main=../configuration-modules-core/ncm-metaconfig/src/main
service="chrony"
service_path="$quattor_main/metaconfig/$service"
profiles="$service_path/tests/profiles"
work=$(mktemp -d)

mkdir -p "$work/pan/metaconfig/$service"
cp "$service_path/pan/"*.pan "$work/pan/metaconfig/$service/"
panc --formats json --include-path "$profiles:$work/pan:../template-library-core" \
    --output-dir "$work" "$profiles/config.pan"
perl scripts/json2tt.pl --json "$work/config.json" \
    --metaconfigservice /etc/$service.conf --includepath "$quattor_main" > "$work/$service.conf"
cat "$work/$service.conf"
```

To render the configuration file from an existing profile, pass the path to that
profile using the `--json` argument when invoking `perl scripts/json2tt.pl ...`.

To test an alternative version of the pan code, change into another `metaconfig/`
directory and use this argument, `--includepath "$PWD:$quattor_main"`, when
invoking `perl scripts/json2tt.pl ...` to search for the alternative template
collection first.

## Create a New Metaconfig Service

- Pick a good and relevant name for the service (in this case we will add the
non-existing `example` service) and set the variable `service` in your shell
(it is used in further command-line examples):
```bash
service=example
```

### Example Service

Our `example` service requires a text config file in `/etc/example/exampled.conf` and has following structure:
```
name = {
    hosts = server1,server2
    port = 800
    master = FALSE
    description = "My example"
}
```

The following fields within the file are mandatory:
* `hosts`: a comma-separated list of hostnames
* `port`: an integer
* `master`: boolean, which as possible values of `TRUE` or `FALSE` 
* `description`: a quoted string 

The service has also an optional fields:
* `option`: also a quoted string

Upon changes to the contents of the file, the `exampled` daemon needs to be restarted.

This type of configuration is ideally suited to metaconfig and template toolkit.

### Create an Initial Structure for the New Service

- Change directory into the `configuration-modules-core` repository:
```bash
cd ../configuration-modules-core
```

- Create a new branch where you will work and from where you will create the
pull-request when finished:
```bash
git checkout -b ${service}_service
```

- Create the initial directory structure for the service:
```bash
cd ncm-metaconfig/src/main/metaconfig
mkdir -p $service/tests/{profiles,regexps} $service/pan
```

- Create the pan templates (config.pan and schema.pan) for the service, an
object template for the pan compiler to compile and regular expressions required
for testing:
```bash
cd $service

echo -e "declaration template metaconfig/$service/schema;\n" > pan/schema.pan
echo -e "unique template metaconfig/$service/config;\n\ninclude 'metaconfig/$service/schema';" > pan/config.pan

echo -e "object template config;\n\ninclude 'metaconfig/$service/config';\n" > tests/profiles/config.pan
mkdir tests/regexps/config
echo -e 'Base test for config\n---\nmultiline\n---\n$wontmatch^\n' > tests/regexps/config/base
```

- Commit this initial structure:
```bash
git add ./
git commit -a -m "Initial structure for service ${service}."
```

### Define the Schema for the Example Service

We created the schema in the `pan` sub-directory of the service directory,
`metaconfig/$service`. This file is named `schema.pan` and contains the
appropriate template declaration but no pan code so far.

- Add the include statement and type declaration in the example below to
`schema.pan`:
```pan
declaration template metaconfig/example/schema;

include 'pan/types';

type example_service = {
    'hosts' :  type_hostname[]
    'port' : long(0..)
    'master' : boolean
    'description' : string
    'option' ? string
};

```

* `long`, `boolean` and `string` are pan builtin types (see the panbook for more info).
* `type_hostname` is a type that is available from the main `pan/types` template as part of the core template library.
* The template namespace `metaconfig/example` does not match the location of the file, but this is intentional and is resolved by the `suite.py` test.

### Create a Config Template for the Metaconfig Service (optional)

We created a reference config file in the `pan` sub-directory of the service
directory, `metaconfig/$service`. This file is named `config.pan` and contains
the appropriate template declaration but no pan code so far.

- Add the type binding to the correct file path, the configuration of the
restart action and the configuration of the TT module to be loaded:
```pan
unique template metaconfig/example/config;

include 'metaconfig/example/schema';

bind "/software/components/metaconfig/services/{/etc/example/exampled.conf}/contents" = example_service;

prefix "/software/components/metaconfig/services/{/etc/example/exampled.conf}";
"daemon" = "exampled";
"module" = "example/main";

```

This will expect a TT module with relative filename `example/main.tt`.

### Create the TT File

- Create the `main.tt` file with this contents in the `metaconfig/$service` directory:
```
name = {
[% FILTER indent -%]
[%     FOREACH pair IN CCM.contents.pairs -%]
[%         IF CCM.is_list(pair.value) -%]
[% pair.key %] = [% pair.value.join(',') %]
[%         ELSIF pair.value.is_boolean -%]
[% pair.key %] = [% pair.value ? 'TRUE' : 'FALSE' %]
[%         ELSIF pair.value.is_long -%]
[% pair.key %] = [% pair.value %]
[%         ELSE -%]
[% pair.key %] = "[% pair.value %]"
[%         END -%]
[%     END -%]
[% END -%]
}
```

- `FILTER indent` creates the indentation in the rendered config file.
- The TT file formats lists of strings, booleans, and integers by type.
- Remaining values in this schema are strings and are quoted.
- The previewer supports the same `is_boolean` and `is_long` predicates used by
  Quattor for these types.
- This incorporates updates made to ncm-metaconfig since 2015, allowing the
  developer/maintainer to take a more programmatic approach, such that keys do
  not have to be hard-coded in the TT files. This approach can permit additional
  key/value pairs to be added to the schema at a later date, without the need to
  modify the TT file.
- Absent optional fields have no pair to render.
- TT is known for newline issues, so be careful if the config files are
  sensitive to this (is this still an issue 11 years later?).

### Test the New Metaconfig Service

#### Create an Object Template to Be Compiled into a Profile

By default, the expected pan path is under `/metaconfig`.

- Create the profile `tests/profiles/config.pan` as follows:
```pan
object template config;

include 'metaconfig/example/config';

prefix '/software/components/metaconfig/services/{/etc/example/exampled.conf}/contents';
'hosts' = list('server1', 'server2');
'port' = 800;
'master' = false;
'description' = 'My example';
#'option' = 'Quattor is awesome!';

```

The type binding and definition of the TT module are part of the `pan/config.pan`
template.

#### Create Unit Tests

Each unit test consists of 2 parts:
- An object template that will generate the profile.
- One or more files that contain regular expressions that will be tested against the
  output produced by the TT module and the profile.

This is how the test suite works:
- The object template is compiled into a profile in JSON format using the
  pan-compiler.
- Then the `json2tt.pl` script is then used to generate the configuration file
  using the JSON profile and the TT module.
- The testsuite takes care of the actual compilation, generation of the output
  and the running of the tests.
- Only templates with `.pan` extension that have a type declaration of `unique`,
  `structure` or `object` are allowed, all others will get a non-fatal error
  message. Sub-directories will not be checked for object templates.

#### Regular Expressions

We will now make several regular expression tests, each in their own file and
grouped in a directory called `config` (it is by design that this matches the
object template name). The filenames in the directory are not relevant (but no
addiditional directory structure is allowed).

We need to set the `metaconfigservice=` flag to point the test suite to the
metaconfig-controlled file that it is to test. It is implied for each flag
that starts with a `/` (seen as absolute path to the metaconfig-controlled
file).

In principle, only one of the regexp tests should set this flag, but if multiple
ones are set, they all have to be the same. You cannot test different metaconfig
file paths from the same profile.

- Create a basic regexp test file, `tests/regexps/config/basic`, in the format
of a three-block text file with `---` as a block separator:
```
Basic test for config
---
/etc/example/exampled.conf
---
name
hosts
port
master
description
```

The tag `/etc/example/exampled.conf` is the equivalent of
`metaconfigservice=/etc/example/exampled.conf`.

- Create a second, slightly more sophisticated regexp test,
`tests/regexps/config/basic-multiline`, which uses the `multiline` flag. This
causes the regular expressions to be interpreted as multiline regular
expressions:
```
Basic multiline test for config
---
/etc/example/exampled.conf
multiline
---
^name
^\s{4}hosts
^\s{4}port
^\s{4}master
^\s{4}description
= ### COUNT 5
```

This test also uses the special directive ` ### COUNT N` (note the leading
space character; N is number, which can be 0 or more), where this regular
expression is expected to occur exactly N times (in this case, we
expect 5 `=` characters).

- Create a third regexp test `tests/regexps/config/basic-multiline-negation` to
check if certain regular expressions do not match using the `negate` flag:
```
Basic multiline test with negation for config
---
/etc/example/exampled.conf
multiline
negate
---
^hosts
^port
^master
^description
```

This tests that the expected fields do not start at the beginning of the line;
whitespace must have been inserted between the beginning of the line and the
field name. The `FILTER indent` in the TT file inserts 4 spaces, as tested with
the `\s{4}` in the multiline regexp above.

If one only needs to check that a single regular expression does not occur, one
can also use ` ### COUNT 0`, without having to make a separate regexp test with
the negate flag.

Create a fourth regexp test `tests/regexps/config/basic-multiline-value` which
uses full key and value checks, which is interesting to have but harder to
maintain and review:
```
Basic multiline value test for config
---
/etc/example/exampled.conf
multiline
---
^name\s=\s\{
^\s{4}hosts\s=\sserver1,server2$
^\s{4}port\s=\s800$
^\s{4}master\s=\sFALSE$
^\s{4}description\s=\s"My example"$
^}$
```

Note that the order of occurrence of key/value pairs is not tested.

#### Verify the Rendered Configuration File

- Verify this single unit test for the `example` service using:
```bash
python3 test/suite.py --service example --tests config
```

This will run all 4 regexps files.

### Other Possible Tests

- A test for the optional `option` field:
A new test object template is required that has the `option` field configured
and it also requires one or more regexp tests to verify the `option` field is
present in the configuration file rendered. This may also include a test for
the value of quoted string.

## Resulting File Structure

- Generating all the files as discussed will generate the following file tree in
  the `metaconfig/example` directory:
```
main.tt
pan/config.pan
pan/schema.pan
tests/profiles/config.pan
tests/regexps/config/basic
tests/regexps/config/basic-multiline
tests/regexps/config/basic-multiline-negation
tests/regexps/config/basic-multiline-value
```
