#!/usr/bin/perl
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

=pod

=head1 NAME

json2tt tool to convert json in to text using Template-Toolkit

=head1 OPTIONS

=over 4

=item --help
Shows the actual options.

=cut

use strict;
use warnings;
use B qw(svref_2object SVf_IOK);
use Cwd qw(abs_path);
use Data::Dumper;
use Encode qw(encode);
use File::Spec;
use Getopt::Long qw(GetOptions);
use IO::Uncompress::Gunzip qw(gunzip $GunzipError);
use JSON::PP qw(decode_json);
use Template 2.25;
use Template::Stash;

my %opts;
GetOptions(\%opts, 'json=s', 'template=s', 'relative=s', 'metaconfigservice=s',
           'unittest', 'includepath=s', 'strict!', 'dumpjson', 'help')
    or die "See --help for usage\n";

if ($opts{help}) {
    print <<'HELP';
Usage: json2tt.pl --json FILE [--metaconfigservice /path | --unittest]
                  [--template NAME] [--includepath ROOT[:ROOT...]]
                  [--relative KEY/PATH] [--strict] [--dumpjson]

FILE can be panc JSON or gzip-compressed JSON. Template roots contain a
metaconfig/ directory. With --template, the name is relative to a root.
HELP
    exit 0;
}

sub escape {
    my ($value) = @_;
    $value =~ s/(^[0-9]|[^a-zA-Z0-9])/sprintf("_%lx", ord($1))/eg;
    return $value;
}

sub unescape {
    my ($value) = @_;
    $value =~ s/_([0-9a-f]{2})/chr(hex($1))/eg;
    return $value;
}

my $file = $opts{json} // die "Missing --json FILE\n";
my $input;
if ($file =~ /\.gz$/) {
    gunzip $file => \$input or die "Cannot decompress $file: $GunzipError\n";
} else {
    open my $fh, '<:raw', $file or die "Cannot open $file: $!\n";
    local $/;
    $input = <$fh>;
    close $fh;
}
my $contents = decode_json($input);

die "Use either --unittest or --metaconfigservice\n"
    if $opts{unittest} && defined $opts{metaconfigservice};

my ($module, $service);
if (defined $opts{metaconfigservice}) {
    my $path = $opts{metaconfigservice};
    $service = $contents->{software}{components}{metaconfig}{services}{escape($path)};
    die "Service $path was not found in the compiled profile\n" unless ref($service) eq 'HASH';
} elsif ($opts{unittest}) {
    $service = $contents->{metaconfig};
    die "The compiled profile has no /metaconfig test data\n" unless ref($service) eq 'HASH';
}
if ($service) {
    $module = $service->{module};
    $contents = $service->{contents};
}

for my $key (split m{/}, $opts{relative} // '') {
    die "Missing key '$key' in --relative path\n"
        unless ref($contents) eq 'HASH' && exists $contents->{$key};
    $contents = $contents->{$key};
}

if ($opts{dumpjson}) {
    print Dumper($contents);
    exit 0;
}

my $output;
if (!defined($opts{template}) && defined($module) && $module eq 'json') {
    $output = JSON::PP->new->canonical->encode($contents);
} elsif (!defined($opts{template}) && defined($module) && $module eq 'general') {
    require Config::General;
    $output = Config::General->new($contents)->save_string();
} elsif (!defined($opts{template}) && defined($module) && $module eq 'tiny') {
    require Config::Tiny;
    die "The tiny renderer requires a hash of INI settings\n" unless ref($contents) eq 'HASH';

    my $config = Config::Tiny->new();
    for my $key (keys %$contents) {
        my $value = $contents->{$key};
        if (ref($value) eq 'HASH') {
            $config->{$key} = {%$value, %{$config->{$key} // {}}};
        } elsif (!ref($value) || JSON::PP::is_bool($value)) {
            $config->{_}{$key} = $value;
        } else {
            die "INI setting '$key' must be a scalar or a section hash\n";
        }
    }
    $output = $config->write_string();
} else {
    die "No module found in profile; supply --template NAME\n"
        unless defined($opts{template}) || defined($module);
    my @roots = split /:/, $opts{includepath} // '.';
    my $name = $opts{template};
    if (!defined $name) {
        die "Invalid Template Toolkit module '$module'\n"
            if $module !~ m{\A[\w+/.\-]+\z} || $module =~ m{(?:\A|/)\.\.(?:/|\z)}
               || File::Spec->file_name_is_absolute($module);
        $name = "metaconfig/$module";
        $name .= '.tt' unless $name =~ /\.tt$/;
        for my $root (@roots) {
            my $base = abs_path($root);
            my $file = abs_path("$root/$name");
            next unless defined($file) && -f $file;
            die "Template $name resolves outside $root/metaconfig\n"
                unless defined($base) && index($file, "$base/metaconfig/") == 0;
            last;
        }
    }

    my $ccm = {
        contents => ref($contents) eq 'HASH' ? {%$contents} : $contents,
        ref => sub { ref($_[0]) },
        is_scalar => sub { !ref($_[0]) || JSON::PP::is_bool($_[0]) },
        is_list => sub { ref($_[0]) eq 'ARRAY' },
        is_hash => sub { ref($_[0]) eq 'HASH' },
        escape => \&escape,
        unescape => \&unescape,
        is_in_list => sub {
            my ($list, $value) = @_;
            return 0 unless ref($list) eq 'ARRAY' && defined($value) && !ref($value);
            return scalar grep { defined($_) && !ref($_) && $_ eq $value } @$list;
        },
    };

    # Provide the Quattor scalar predicates used by TT templates without
    # wrapping JSON values. An integer flag distinguishes 800 from "800".
    Template::Stash->define_vmethod('scalar', 'is_boolean', sub { JSON::PP::is_bool($_[0]) });
    Template::Stash->define_vmethod('scalar', 'is_long', sub {
        return defined($_[0]) && !ref($_[0]) && (svref_2object(\$_[0])->FLAGS & SVf_IOK) != 0;
    });

    local $Template::Stash::PRIVATE = undef;
    my $tt = Template->new({
        INCLUDE_PATH => \@roots,
        STRICT => $opts{strict} // 0,
        RECURSION => 1,
        ENCODING => 'UTF-8',
        VARIABLES => { CCM => $ccm },
    }) or die Template->error() . "\n";
    my $variables = ref($contents) eq 'HASH' ? $contents : {};
    $tt->process($name, $variables, \$output)
        or die "Template processing failed: " . $tt->error() . "\n";
}

if (defined $opts{metaconfigservice}) {
    $output = "$service->{preamble}\n$output" if $service->{preamble};
    $output .= "\n";
}
binmode STDOUT, ':raw';
print encode('UTF-8', $output);
