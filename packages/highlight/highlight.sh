#!/usr/bin/env bash
# highlight - colorize several patterns in piped output.
#
# This file defines a shell function.  Source it from bash or zsh:
#   . /path/to/highlight.sh
#
# It is a small, dependency-free alternative to hhighlighter: a short Perl
# program scans each input line once and wraps matches in an ANSI color pair.
# H_COLORS_FG and H_COLORS_BG are paired by index, so entry i of each list
# forms one foreground/background combination for pattern i.

HIGHLIGHT_VERSION="0.1.0"

_highlight_usage() {
    # $1 is the stream to inspect (1 for stdout, 2 for stderr).
    local _hl_c_reset='' _hl_c_heading='' _hl_c_cmd='' _hl_c_flag='' _hl_c_meta='' _hl_c_env=''
    if [ -z "${NO_COLOR:-}" ] &&
        { [ "${CLICOLOR_FORCE:-0}" != "0" ] || [ -t "${1:-1}" ]; }; then
        _hl_c_reset=$'\033[0m'
        _hl_c_heading=$'\033[1;34m'
        _hl_c_cmd=$'\033[1;35m'
        _hl_c_flag=$'\033[1;32m'
        _hl_c_meta=$'\033[1;33m'
        _hl_c_env=$'\033[1;36m'
    fi

    printf '%s\n' \
        "${_hl_c_heading}usage:${_hl_c_reset} YOUR_COMMAND | ${_hl_c_cmd}highlight${_hl_c_reset} [${_hl_c_flag}-i${_hl_c_reset}] [${_hl_c_flag}-w${_hl_c_reset}] [${_hl_c_flag}-r${_hl_c_reset}] ${_hl_c_meta}PATTERN...${_hl_c_reset}" \
        "  ${_hl_c_flag}-i${_hl_c_reset}  ignore case (default: case-sensitive)" \
        "  ${_hl_c_flag}-w${_hl_c_reset}  match whole words only (default: substring)" \
        "  ${_hl_c_flag}-r${_hl_c_reset}  treat ${_hl_c_meta}PATTERN${_hl_c_reset} as a Perl regular expression (default: literal)" \
        "  ${_hl_c_flag}-h${_hl_c_reset}  show this help" \
        "" \
        "Colors come from ${_hl_c_env}H_COLORS_FG${_hl_c_reset} and ${_hl_c_env}H_COLORS_BG${_hl_c_reset} (comma separated ANSI" \
        "sequences).  When both are set they are paired by index; otherwise the" \
        "built-in dark palette is used.  See the README for examples."
}

_highlight_csv_lines() {
    # Print comma separated entries one per line.
    local _csv="$1" _item
    while [ -n "$_csv" ]; do
        case "$_csv" in
            *,*) _item="${_csv%%,*}"; _csv="${_csv#*,}" ;;
            *) _item="$_csv"; _csv="" ;;
        esac
        [ -n "$_item" ] && printf '%s\n' "$_item"
    done
}

highlight() {
    if [ -n "${ZSH_VERSION:-}" ]; then
        setopt localoptions ksharrays
    fi

    local _hl_ignore=0 _hl_regex=0 _hl_word=0
    local _hl_arg _hl_flag _hl_char

    # Parse flags manually so repeated calls never leak getopts state.
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --help)
                _highlight_usage
                return 0
                ;;
            --version)
                printf 'highlight %s\n' "$HIGHLIGHT_VERSION"
                return 0
                ;;
            --)
                shift
                break
                ;;
            -?*)
                _hl_flag="${1#-}"
                shift
                while [ -n "$_hl_flag" ]; do
                    _hl_char="${_hl_flag%"${_hl_flag#?}"}"
                    _hl_flag="${_hl_flag#?}"
                    case "$_hl_char" in
                        i) _hl_ignore=1 ;;
                        w) _hl_word=1 ;;
                        r) _hl_regex=1 ;;
                        h) _highlight_usage; return 0 ;;
                        *)
                            printf 'highlight: unknown option -- %s\n' "$_hl_char" >&2
                            _highlight_usage 2 >&2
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
        _highlight_usage
        return 2
    fi

    if [ "$#" -eq 0 ]; then
        _highlight_usage 2 >&2
        return 2
    fi

    for _hl_arg in "$@"; do
        if [ -z "$_hl_arg" ]; then
            printf 'highlight: empty patterns are not supported\n' >&2
            return 2
        fi
    done

    if ! command -v perl >/dev/null 2>&1; then
        printf 'highlight: perl is required\n' >&2
        return 1
    fi

    local -a _hl_fg=() _hl_bg=() _hl_colors=()
    local _hl_fg_set=0 _hl_bg_set=0
    local _hl_line _hl_i

    if [ -n "${H_COLORS_FG:-}" ]; then
        while IFS= read -r _hl_line; do
            [ -n "$_hl_line" ] && _hl_fg+=("$_hl_line")
        done <<< "$(_highlight_csv_lines "$H_COLORS_FG")"
        _hl_fg_set=1
    fi
    if [ -n "${H_COLORS_BG:-}" ]; then
        while IFS= read -r _hl_line; do
            [ -n "$_hl_line" ] && _hl_bg+=("$_hl_line")
        done <<< "$(_highlight_csv_lines "$H_COLORS_BG")"
        _hl_bg_set=1
    fi

    if [ "$_hl_fg_set" -eq 1 ] && [ "$_hl_bg_set" -eq 1 ]; then
        if [ "${#_hl_fg[@]}" -ne "${#_hl_bg[@]}" ]; then
            printf 'highlight: H_COLORS_FG has %d entries but H_COLORS_BG has %d\n' \
                "${#_hl_fg[@]}" "${#_hl_bg[@]}" >&2
            return 1
        fi
        for ((_hl_i = 0; _hl_i < ${#_hl_fg[@]}; _hl_i++)); do
            _hl_colors+=("${_hl_fg[$_hl_i]}${_hl_bg[$_hl_i]}")
        done
    elif [ "$_hl_fg_set" -eq 1 ]; then
        _hl_colors=("${_hl_fg[@]}")
    elif [ "$_hl_bg_set" -eq 1 ]; then
        _hl_colors=("${_hl_bg[@]}")
    else
        local -a _hl_default_fg=(
            '\033[0;38;5;255m'
            '\033[0;38;5;255m'
            '\033[0;38;5;255m'
            '\033[0;38;5;232m'
            '\033[0;38;5;255m'
            '\033[0;38;5;232m'
            '\033[0;38;5;255m'
            '\033[0;38;5;232m'
        )
        local -a _hl_default_bg=(
            '\033[48;5;24m'
            '\033[48;5;53m'
            '\033[48;5;23m'
            '\033[48;5;179m'
            '\033[48;5;95m'
            '\033[48;5;109m'
            '\033[48;5;60m'
            '\033[48;5;174m'
        )
        for ((_hl_i = 0; _hl_i < ${#_hl_default_fg[@]}; _hl_i++)); do
            _hl_colors+=("${_hl_default_fg[$_hl_i]}${_hl_default_bg[$_hl_i]}")
        done
    fi

    if [ "${#_hl_colors[@]}" -eq 0 ]; then
        printf 'highlight: no colors configured\n' >&2
        return 1
    fi

    if [ "$#" -gt "${#_hl_colors[@]}" ]; then
        printf 'highlight: %d patterns but only %d colors; pass fewer patterns or set H_COLORS_FG/H_COLORS_BG\n' \
            "$#" "${#_hl_colors[@]}" >&2
        return 1
    fi

    local _hl_colors_text
    _hl_colors_text=$(printf '%s\n' "${_hl_colors[@]}")

    HIGHLIGHT_COLORS="$_hl_colors_text" \
    HIGHLIGHT_ICASE="$_hl_ignore" \
    HIGHLIGHT_REGEX="$_hl_regex" \
    HIGHLIGHT_WORD="$_hl_word" \
    perl -e "$(cat <<'PERL'
use strict;
use warnings;

$| = 1;

my @patterns = @ARGV;
my @colors = grep { length } split /\n/, ($ENV{HIGHLIGHT_COLORS} // "");
my $ignore_case = ($ENV{HIGHLIGHT_ICASE} // 0) ? 1 : 0;
my $regex_mode = ($ENV{HIGHLIGHT_REGEX} // 0) ? 1 : 0;
my $word = ($ENV{HIGHLIGHT_WORD} // 0) ? 1 : 0;

if (!@patterns || !@colors || @patterns > @colors) {
    exit 2;
}

# Accept the literal forms \033, \e and \x1b as well as a real ESC byte.
for my $color (@colors) {
    $color =~ s/\\033/\e/g;
    $color =~ s/\\e/\e/g;
    $color =~ s/\\x1b/\e/gi;
    $color =~ s/^\s+|\s+$//g;
}

my @compiled;
for my $pattern (@patterns) {
    my $source = $regex_mode ? $pattern : quotemeta($pattern);
    if ($word) {
        # Same idea as grep -w: the match may not touch a word character.
        $source = '(?<!\w)(?:' . $source . ')(?!\w)';
    }
    my $regex = eval {
        $ignore_case ? qr/\G(?:$source)/i : qr/\G(?:$source)/;
    };
    if (!$regex) {
        print STDERR "highlight: invalid pattern: $pattern\n";
        exit 2;
    }
    push @compiled, $regex;
}

my $reset = "\e[0m";

while (defined(my $line = <STDIN>)) {
    my $out = "";
    my $pos = 0;
    my $length = length $line;

    while ($pos < $length) {
        my $picked = -1;
        my $text = "";

        for my $index (0 .. $#compiled) {
            pos($line) = $pos;
            if ($line =~ /$compiled[$index]/gc) {
                $text = $&;
                next if length($text) == 0;
                $picked = $index;
                last;
            }
        }

        if ($picked >= 0) {
            $out .= $colors[$picked] . $text . $reset;
            $pos += length $text;
        } else {
            $out .= substr($line, $pos, 1);
            $pos++;
        }
    }

    print $out;
}
PERL
)" -- "$@"
}
