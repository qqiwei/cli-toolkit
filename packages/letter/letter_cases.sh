#!/usr/bin/env bash
# letter - convert text to uppercase or lowercase.
#
# This file defines shell functions.  Source it from bash or zsh:
#   . /path/to/letter_cases.sh
#
#   to_upper 'Hello World'               # HELLO WORLD
#   printf 'Hello\nWorld\n' | to_lower   # hello
#                                        # world
#
# Case mapping is Unicode-aware (café -> CAFÉ), and the line structure of
# the input is preserved, including a missing trailing newline.

LETTER_VERSION="0.1.0"

_letter_usage() {
    # $1 is the stream to inspect (1 for stdout, 2 for stderr).
    local _letter_c_reset='' _letter_c_heading='' _letter_c_cmd='' _letter_c_flag='' _letter_c_meta=''
    if [ -z "${NO_COLOR:-}" ] &&
        { [ "${CLICOLOR_FORCE:-0}" != "0" ] || [ -t "${1:-1}" ]; }; then
        _letter_c_reset=$'\033[0m'
        _letter_c_heading=$'\033[1;34m'
        _letter_c_cmd=$'\033[1;35m'
        _letter_c_flag=$'\033[1;32m'
        _letter_c_meta=$'\033[1;33m'
    fi

    printf '%s\n' \
        "${_letter_c_heading}usage:${_letter_c_reset} ${_letter_c_cmd}to_upper${_letter_c_reset} [${_letter_c_flag}--help${_letter_c_reset}] [${_letter_c_flag}--${_letter_c_reset}] [${_letter_c_meta}TEXT...${_letter_c_reset}]" \
        "       ${_letter_c_cmd}to_lower${_letter_c_reset} [${_letter_c_flag}--help${_letter_c_reset}] [${_letter_c_flag}--${_letter_c_reset}] [${_letter_c_meta}TEXT...${_letter_c_reset}]" \
        "" \
        "Convert ${_letter_c_meta}TEXT${_letter_c_reset} to all uppercase (${_letter_c_cmd}to_upper${_letter_c_reset}) or all" \
        "lowercase (${_letter_c_cmd}to_lower${_letter_c_reset}).  With no ${_letter_c_meta}TEXT${_letter_c_reset}, read the text from stdin, one" \
        "line at a time:" \
        "" \
        "  echo 'Hello World' | to_upper    # HELLO WORLD" \
        "  to_lower 'Hello World'           # hello world" \
        "" \
        "Case mapping is Unicode-aware, so accented letters are converted too" \
        "(café -> CAFÉ).  Line structure is preserved, including a missing" \
        "trailing newline.  ${_letter_c_flag}--${_letter_c_reset} ends option parsing, for ${_letter_c_meta}TEXT${_letter_c_reset} that starts" \
        "with a dash."
}

_letter_convert() { # MODE [TEXT...]
    local _letter_mode="$1"
    shift
    local _letter_expr

    case "$_letter_mode" in
        upper) _letter_expr='$_ = uc' ;;
        lower) _letter_expr='$_ = lc' ;;
    esac

    if ! command -v perl >/dev/null 2>&1; then
        printf 'to_%s: perl is required\n' "$_letter_mode" >&2
        return 1
    fi

    if [ "$#" -gt 0 ]; then
        printf '%s\n' "$*"
    else
        cat
    fi | perl -CSD -pe "$_letter_expr"
}

_letter_main() { # MODE [ARGS...]
    local _letter_mode="$1"
    shift
    local _letter_name

    case "$_letter_mode" in
        lower) _letter_name=to_lower ;;
        *) _letter_name=to_upper ;;
    esac

    while [ "$#" -gt 0 ]; do
        case "$1" in
            --help|-h)
                _letter_usage
                return 0
                ;;
            --version)
                printf 'letter %s\n' "$LETTER_VERSION"
                return 0
                ;;
            --)
                shift
                break
                ;;
            -?*)
                printf '%s: unknown option -- %s\n' "$_letter_name" "$1" >&2
                _letter_usage 2 >&2
                return 2
                ;;
            *)
                break
                ;;
        esac
    done

    if [ "$#" -eq 0 ] && [ -t 0 ]; then
        _letter_usage
        return 2
    fi

    _letter_convert "$_letter_mode" "$@"
}

to_upper() {
    _letter_main upper "$@"
}

to_lower() {
    _letter_main lower "$@"
}
