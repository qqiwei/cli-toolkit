#!/usr/bin/env bash
# drop - remove patterns from piped output.
#
# This file defines a shell function.  Source it from bash or zsh:
#   . /path/to/drop.sh
#
# Every PATTERN is removed from every input line, wherever it occurs.
# Patterns are literal substrings by default, so spaces matter:
#   mark -l | grep todo | grep bbll | drop "todo bbll tv "

DROP_VERSION="0.1.0"

_drop_usage() {
    # $1 is the stream to inspect (1 for stdout, 2 for stderr).
    local _drop_c_reset='' _drop_c_heading='' _drop_c_cmd='' _drop_c_flag='' _drop_c_meta=''
    if [ -z "${NO_COLOR:-}" ] &&
        { [ "${CLICOLOR_FORCE:-0}" != "0" ] || [ -t "${1:-1}" ]; }; then
        _drop_c_reset=$'\033[0m'
        _drop_c_heading=$'\033[1;34m'
        _drop_c_cmd=$'\033[1;35m'
        _drop_c_flag=$'\033[1;32m'
        _drop_c_meta=$'\033[1;33m'
    fi

    printf '%s\n' \
        "${_drop_c_heading}usage:${_drop_c_reset} YOUR_COMMAND | ${_drop_c_cmd}drop${_drop_c_reset} [${_drop_c_flag}-i${_drop_c_reset}] [${_drop_c_flag}-w${_drop_c_reset}] [${_drop_c_flag}-r${_drop_c_reset}] [${_drop_c_flag}-s${_drop_c_reset}] ${_drop_c_meta}PATTERN...${_drop_c_reset}" \
        "  ${_drop_c_flag}-i${_drop_c_reset}  ignore case (default: case-sensitive)" \
        "  ${_drop_c_flag}-w${_drop_c_reset}  match whole words only (default: substring)" \
        "  ${_drop_c_flag}-r${_drop_c_reset}  treat ${_drop_c_meta}PATTERN${_drop_c_reset} as a Perl regular expression (default: literal)" \
        "  ${_drop_c_flag}-s${_drop_c_reset}  squeeze runs of spaces/tabs after removing, and trim line ends" \
        "  ${_drop_c_flag}-h${_drop_c_reset}  show this help" \
        "" \
        "Each ${_drop_c_meta}PATTERN${_drop_c_reset} is removed everywhere it occurs in every input line." \
        "Patterns are literal by default, so \`drop \"todo bbll tv \"\` removes that" \
        "exact text, including the trailing space.  \`drop -s todo bbll tv\` removes" \
        "the three words and cleans up the leftover whitespace.  See the README."
}

drop() {
    if [ -n "${ZSH_VERSION:-}" ]; then
        setopt localoptions ksharrays
    fi

    local _drop_ignore=0 _drop_regex=0 _drop_word=0 _drop_squeeze=0
    local _drop_arg _drop_flag _drop_char

    # Parse flags manually so repeated calls never leak getopts state.
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --help)
                _drop_usage
                return 0
                ;;
            --version)
                printf 'drop %s\n' "$DROP_VERSION"
                return 0
                ;;
            --)
                shift
                break
                ;;
            -?*)
                _drop_flag="${1#-}"
                shift
                while [ -n "$_drop_flag" ]; do
                    _drop_char="${_drop_flag%"${_drop_flag#?}"}"
                    _drop_flag="${_drop_flag#?}"
                    case "$_drop_char" in
                        i) _drop_ignore=1 ;;
                        w) _drop_word=1 ;;
                        r) _drop_regex=1 ;;
                        s) _drop_squeeze=1 ;;
                        h) _drop_usage; return 0 ;;
                        *)
                            printf 'drop: unknown option -- %s\n' "$_drop_char" >&2
                            _drop_usage 2 >&2
                            return 2
                            ;;
                    esac
                done
                ;;
            *)
                break
                ;;
        esac
    done

    if [ -t 0 ]; then
        _drop_usage
        return 2
    fi

    if [ "$#" -eq 0 ]; then
        _drop_usage 2 >&2
        return 2
    fi

    for _drop_arg in "$@"; do
        if [ -z "$_drop_arg" ]; then
            printf 'drop: empty patterns are not supported\n' >&2
            return 2
        fi
    done

    if ! command -v perl >/dev/null 2>&1; then
        printf 'drop: perl is required\n' >&2
        return 1
    fi

    DROP_ICASE="$_drop_ignore" \
    DROP_REGEX="$_drop_regex" \
    DROP_WORD="$_drop_word" \
    DROP_SQUEEZE="$_drop_squeeze" \
    perl -e "$(cat <<'PERL'
use strict;
use warnings;

$| = 1;

my @patterns = @ARGV;
my $ignore_case = ($ENV{DROP_ICASE} // 0) ? 1 : 0;
my $regex_mode  = ($ENV{DROP_REGEX} // 0) ? 1 : 0;
my $word        = ($ENV{DROP_WORD} // 0) ? 1 : 0;
my $squeeze     = ($ENV{DROP_SQUEEZE} // 0) ? 1 : 0;

if (!@patterns) {
    exit 2;
}

my @compiled;
for my $pattern (@patterns) {
    my $source = $regex_mode ? $pattern : quotemeta($pattern);
    if ($word) {
        # Same idea as grep -w: a match may not touch a word character.
        $source = '(?<!\w)(?:' . $source . ')(?!\w)';
    }
    my $regex = eval {
        $ignore_case ? qr/$source/i : qr/$source/;
    };
    if (!$regex) {
        print STDERR "drop: invalid pattern: $pattern\n";
        exit 2;
    }
    push @compiled, $regex;
}

while (defined(my $line = <STDIN>)) {
    my $newline = "";
    if ($line =~ /\n\z/) {
        $line =~ s/\n\z//;
        $newline = "\n";
    }

    # Remove each pattern everywhere.  Sequential removal keeps the result
    # predictable even when patterns overlap or one removal exposes another.
    for my $regex (@compiled) {
        $line =~ s/$regex//g;
    }

    if ($squeeze) {
        $line =~ s/[ \t]+/ /g;
        $line =~ s/^[ \t]+//;
        $line =~ s/[ \t]+$//;
    }

    print $line . $newline;
}
PERL
)" -- "$@"
}
