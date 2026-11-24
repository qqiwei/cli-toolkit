#!/usr/bin/env bash
# filepath - fuzzy-find file paths with fzf.
#
# This file defines a shell function.  Source it from bash or zsh:
#   . /path/to/filepath.sh
#
# It wraps fzf to let you interactively narrow down a list of file paths.
# Press Enter (or Tab for multi-select) to pick items; the selected paths
# are printed to stdout and also copied to the clipboard via pbcopy (macOS)
# or xclip/xsel (Linux).
#
# The special key Ctrl+A selects ALL items currently matched by fzf and
# prints them to stdout while also copying them to the clipboard.
#
# Ctrl+E does the same as Enter (accept current selection), but copies each
# selected path to the clipboard one by one (the last one wins).

FILEPATH_VERSION="0.1.0"

# Default directories excluded from the file listing.  Override with the
# FP_EXCLUDE environment variable (space-separated glob patterns).
_FILEPATH_DEFAULT_EXCLUDE=".git node_modules .venv venv __pycache__ dist build .DS_Store"

_filepath_usage() {
    # $1 is the stream to inspect (1 for stdout, 2 for stderr).
    local _fp_c_reset='' _fp_c_heading='' _fp_c_cmd='' _fp_c_flag='' _fp_c_meta='' _fp_c_env=''
    if [ -z "${NO_COLOR:-}" ] &&
        { [ "${CLICOLOR_FORCE:-0}" != "0" ] || [ -t "${1:-1}" ]; }; then
        _fp_c_reset=$'\033[0m'
        _fp_c_heading=$'\033[1;34m'
        _fp_c_cmd=$'\033[1;35m'
        _fp_c_flag=$'\033[1;32m'
        _fp_c_meta=$'\033[1;33m'
        _fp_c_env=$'\033[1;36m'
    fi

    printf '%s\n' \
        "${_fp_c_heading}usage:${_fp_c_reset} ${_fp_c_cmd}filepath${_fp_c_reset} [${_fp_c_flag}--dir${_fp_c_reset} ${_fp_c_meta}DIR${_fp_c_reset}] [${_fp_c_flag}--path${_fp_c_reset}] [${_fp_c_flag}--space${_fp_c_reset} ${_fp_c_meta}MODE${_fp_c_reset}] [${_fp_c_flag}--help${_fp_c_reset}]" \
        "                [${_fp_c_flag}-d${_fp_c_reset} ${_fp_c_meta}DIR${_fp_c_reset}]    [${_fp_c_flag}-p${_fp_c_reset}]       [${_fp_c_flag}-s${_fp_c_reset} ${_fp_c_meta}MODE${_fp_c_reset}]     [${_fp_c_flag}-h${_fp_c_reset}]" \
        "" \
        "  ${_fp_c_flag}-d${_fp_c_reset}, ${_fp_c_flag}--dir${_fp_c_reset} ${_fp_c_meta}DIR${_fp_c_reset}     search starting directory (default: current directory)" \
        "  ${_fp_c_flag}-p${_fp_c_reset}, ${_fp_c_flag}--path${_fp_c_reset}        print absolute paths (default: paths relative to ${_fp_c_meta}DIR${_fp_c_reset})" \
        "  ${_fp_c_flag}-s${_fp_c_reset}, ${_fp_c_flag}--space${_fp_c_reset} ${_fp_c_meta}MODE${_fp_c_reset}  how to handle spaces in output paths:" \
        "                       ${_fp_c_flag}null${_fp_c_reset}    – separate paths with NUL (\\0) instead of newline" \
        "                       ${_fp_c_flag}escape${_fp_c_reset}  – prefix each space with a backslash (\\)" \
        "                       ${_fp_c_flag}default${_fp_c_reset} – no transformation (default)" \
        "  ${_fp_c_flag}-h${_fp_c_reset}, ${_fp_c_flag}--help${_fp_c_reset}        show this help" \
        "" \
        "${_fp_c_heading}In the fzf picker:${_fp_c_reset}" \
        "  ${_fp_c_flag}Enter${_fp_c_reset}     accept the current selection (prints + copies to clipboard)" \
        "  ${_fp_c_flag}Tab${_fp_c_reset}       toggle multi-select" \
        "  ${_fp_c_flag}Ctrl-A${_fp_c_reset}    accept ALL currently matched items at once (prints + copies)" \
        "  ${_fp_c_flag}Ctrl-E${_fp_c_reset}    accept selection, copy each path to clipboard one by one" \
        "" \
        "${_fp_c_heading}Environment:${_fp_c_reset}" \
        "  ${_fp_c_env}FP_EXCLUDE${_fp_c_reset}    space-separated directory/file patterns to skip" \
        "                (default: \".git node_modules .venv venv __pycache__ dist build .DS_Store\")"
}

# Detect the clipboard command once.
_filepath_clip_cmd() {
    if command -v pbcopy >/dev/null 2>&1; then
        printf 'pbcopy'
    elif command -v xclip >/dev/null 2>&1; then
        printf 'xclip -selection clipboard'
    elif command -v xsel >/dev/null 2>&1; then
        printf 'xsel --clipboard --input'
    fi
}

# Copy text to clipboard.  Reads from stdin.
_filepath_copy() {
    local clip
    clip="$(_filepath_clip_cmd)"
    if [ -n "$clip" ]; then
        $clip
    fi
}

filepath() {
    local _fp_dir="." _fp_abs=0 _fp_space="default"

    while [ "$#" -gt 0 ]; do
        case "$1" in
            --help|-h)
                _filepath_usage
                return 0
                ;;
            --version)
                printf 'filepath %s\n' "$FILEPATH_VERSION"
                return 0
                ;;
            --dir|-d)
                shift
                if [ "$#" -eq 0 ]; then
                    printf 'filepath: -d/--dir requires an argument\n' >&2
                    _filepath_usage 2 >&2
                    return 2
                fi
                _fp_dir="$1"
                shift
                ;;
            --path|-p)
                _fp_abs=1
                shift
                ;;
            --space|-s)
                shift
                if [ "$#" -eq 0 ]; then
                    printf 'filepath: -s/--space requires an argument\n' >&2
                    _filepath_usage 2 >&2
                    return 2
                fi
                case "$1" in
                    null|escape|default) _fp_space="$1" ;;
                    *)
                        printf 'filepath: invalid space mode: %s (expected: null, escape, or default)\n' "$1" >&2
                        _filepath_usage 2 >&2
                        return 2
                        ;;
                esac
                shift
                ;;
            --)
                shift
                break
                ;;
            *)
                printf 'filepath: unknown option -- %s\n' "$1" >&2
                _filepath_usage 2 >&2
                return 2
                ;;
        esac
    done

    if ! command -v fzf >/dev/null 2>&1; then
        printf 'filepath: fzf is required\n' >&2
        return 1
    fi

    # Resolve the search directory to an absolute path for find.
    local _fp_basedir
    _fp_basedir=$(CDPATH= cd -- "$_fp_dir" 2>/dev/null && pwd)
    if [ -z "$_fp_basedir" ]; then
        printf 'filepath: directory not found: %s\n' "$_fp_dir" >&2
        return 2
    fi

    # Build the exclude list.
    local _fp_excludes
    _fp_excludes="${FP_EXCLUDE:-$_FILEPATH_DEFAULT_EXCLUDE}"

    # Build find prune arguments from the exclude list.
    local _fp_find_args=()
    local _fp_ex
    for _fp_ex in $_fp_excludes; do
        _fp_find_args+=(-name "$_fp_ex" -prune)
    done
    # Join prune expressions with -o, then add -print.
    local _fp_find_expr=()
    local _fp_first=1
    for _fp_ex in "${_fp_find_args[@]}"; do
        if [ "$_fp_first" -eq 1 ]; then
            _fp_find_expr+=("$_fp_ex")
            _fp_first=0
        else
            _fp_find_expr+=("-o" "$_fp_ex")
        fi
    done

    # Determine output prefix: absolute or relative.
    local _fp_prefix=""
    if [ "$_fp_abs" -eq 1 ]; then
        _fp_prefix="$_fp_basedir/"
    fi

    # Generate the file list.  Use find with prune to skip excluded dirs.
    # Paths are relative to _fp_basedir (find starts there).
    local _fp_list
    _fp_list=$(find "$_fp_basedir" \
        \( "${_fp_find_expr[@]}" \) \
        -o -type f -print 2>/dev/null \
        | while IFS= read -r _fp_f; do
            _fp_f="${_fp_f#$_fp_basedir/}"
            printf '%s\n' "${_fp_prefix}${_fp_f}"
        done)

    if [ -z "$_fp_list" ]; then
        printf 'filepath: no files found in %s\n' "$_fp_dir" >&2
        return 1
    fi

    # Ctrl+A binding: select all matched items, then accept (print + copy).
    # fzf's select-all action marks every item in the current match set;
    # accept() confirms and outputs them.  Combined into one keystroke.
    #
    # Ctrl+E is captured via --expect so we can detect it after fzf exits,
    # then copy each selected path to the clipboard one by one.
    local _fp_bind="ctrl-a:select-all+accept"

    # Run fzf in multi-select mode so Tab toggles individual items.
    # --expect ctrl-e: when Ctrl+E is pressed, the first line of output is
    # "ctrl-e" followed by the selected items; otherwise the first line is
    # empty.
    local _fp_result
    local _fp_rc
    _fp_result=$(printf '%s' "$_fp_list" | \
        FZF_DEFAULT_OPTS="--height=40% --reverse --multi \
            --bind '$_fp_bind' \
            --expect=ctrl-e \
            --header 'Enter: select | Tab: toggle | Ctrl+A: ALL | Ctrl+E: copy each' \
            ${FZF_DEFAULT_OPTS}" \
        fzf 2>/dev/null)
    _fp_rc=$?

    # fzf returns 0 on success, 1 if no match, 130 on Ctrl-C.
    if [ "$_fp_rc" -ne 0 ]; then
        return "$_fp_rc"
    fi

    # With --expect, the first line is the key name (or empty for Enter/Ctrl+A).
    local _fp_key _fp_items
    _fp_key="${_fp_result%%$'\n'*}"
    _fp_items="${_fp_result#*$'\n'}"

    if [ -z "$_fp_items" ]; then
        return 0
    fi

    # Apply space transformation and print to stdout.
    # Also prepare the clipboard-bound version (always newline-joined
    # because clipboard tools expect plain text).
    local _fp_output
    case "$_fp_space" in
        null)
            # NUL-separated output for piping to xargs -0.
            _fp_output=$(printf '%s' "$_fp_items" | tr '\n' '\0')
            printf '%s' "$_fp_output"
            ;;
        escape)
            # Prefix each space with a backslash.
            _fp_output=$(printf '%s' "$_fp_items" | sed 's/ /\\ /g')
            printf '%s\n' "$_fp_output"
            ;;
        *)
            # Default: no transformation.
            printf '%s\n' "$_fp_items"
            ;;
    esac

    # Copy to clipboard (always plain text, no transformation).
    if [ "$_fp_key" = "ctrl-e" ]; then
        # Ctrl+E: copy each path one by one (last one wins in clipboard).
        local _fp_line
        while IFS= read -r _fp_line; do
            [ -n "$_fp_line" ] && printf '%s' "$_fp_line" | _filepath_copy
        done <<< "$_fp_items"
    else
        # Enter or Ctrl+A: copy all paths at once.
        printf '%s' "$_fp_items" | _filepath_copy
    fi
}

# Convenience alias: fp
# Users can also add their own alias in their zshrc.
# In non-interactive bash, expand_aliases is off by default; enable it so
# the alias works even when sourced from a script.
if [ -n "${BASH_VERSION:-}" ]; then
    shopt -s expand_aliases 2>/dev/null
fi
if [ -z "${_FP_ALIAS_INSTALLED:-}" ]; then
    alias fp=filepath
    _FP_ALIAS_INSTALLED=1
fi
