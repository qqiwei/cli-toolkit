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
        "${_fp_c_heading}usage:${_fp_c_reset} ${_fp_c_cmd}filepath${_fp_c_reset} [${_fp_c_flag}--dir${_fp_c_reset} ${_fp_c_meta}DIR${_fp_c_reset}] [${_fp_c_flag}--realpath${_fp_c_reset}] [${_fp_c_flag}--folder${_fp_c_reset}[=${_fp_c_meta}MODE${_fp_c_reset}]] [${_fp_c_flag}--space${_fp_c_reset} ${_fp_c_meta}MODE${_fp_c_reset}] [${_fp_c_flag}--help${_fp_c_reset}]" \
        "                [${_fp_c_flag}-d${_fp_c_reset} ${_fp_c_meta}DIR${_fp_c_reset}]    [${_fp_c_flag}-r${_fp_c_reset}]         [${_fp_c_flag}-f${_fp_c_reset} [${_fp_c_meta}MODE${_fp_c_reset}]]       [${_fp_c_flag}-s${_fp_c_reset} ${_fp_c_meta}MODE${_fp_c_reset}]      [${_fp_c_flag}-h${_fp_c_reset}]" \
        "" \
        "  ${_fp_c_flag}-d${_fp_c_reset}, ${_fp_c_flag}--dir${_fp_c_reset} ${_fp_c_meta}DIR${_fp_c_reset}     search starting directory (default: current directory)" \
        "  ${_fp_c_flag}-r${_fp_c_reset}, ${_fp_c_flag}--realpath${_fp_c_reset}    print absolute paths (default: paths relative to ${_fp_c_meta}DIR${_fp_c_reset})" \
        "  ${_fp_c_flag}-f${_fp_c_reset}, ${_fp_c_flag}--folder${_fp_c_reset}      list directories only, excluding regular files" \
        "                    optional ${_fp_c_meta}MODE${_fp_c_reset} (use --folder=${_fp_c_meta}MODE${_fp_c_reset} or -f ${_fp_c_meta}MODE${_fp_c_reset}):" \
        "                       ${_fp_c_flag}cd${_fp_c_reset}      – cd the current shell into the picked directory and print it" \
        "  ${_fp_c_flag}-s${_fp_c_reset}, ${_fp_c_flag}--space${_fp_c_reset} ${_fp_c_meta}MODE${_fp_c_reset}  how to handle spaces in output paths:" \
        "                       ${_fp_c_flag}null${_fp_c_reset}    – separate paths with NUL (\\0) instead of newline" \
        "                       ${_fp_c_flag}escape${_fp_c_reset}  – prefix each space with a backslash (\\)" \
        "                       ${_fp_c_flag}default${_fp_c_reset} – no transformation (default)" \
        "  ${_fp_c_flag}-h${_fp_c_reset}, ${_fp_c_flag}--help${_fp_c_reset}        show this help" \
        "" \
        "${_fp_c_heading}In the fzf picker:${_fp_c_reset}" \
        "  ${_fp_c_flag}Enter${_fp_c_reset}     accept the current selection (prints + copies to clipboard)" \
        "  ${_fp_c_flag}Tab${_fp_c_reset}       toggle the item and move down (multi-select)" \
        "  ${_fp_c_flag}Ctrl-A${_fp_c_reset}    accept ALL currently matched items at once (prints + copies)" \
        "  ${_fp_c_flag}Ctrl-E${_fp_c_reset}    accept ALL matched items, copy each path to the clipboard one by one" \
        "  ${_fp_c_flag}Ctrl-V${_fp_c_reset}    toggle VS Code mode; Enter/Ctrl-A/Ctrl-E then open the selection" \
        "" \
        "${_fp_c_heading}Environment:${_fp_c_reset}" \
        "  ${_fp_c_env}FP_EXCLUDE${_fp_c_reset}    space-separated directory/file patterns to skip" \
        "                (default: \".git node_modules .venv venv __pycache__ dist build .DS_Store\")" \
        "  ${_fp_c_env}FP_CODE${_fp_c_reset}       command used by Ctrl-V to open files (default: code)" \
        "  ${_fp_c_env}FP_VSCODE${_fp_c_reset}     start in VS Code mode when set to 1"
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

# Open files in VS Code.  Uses $FP_CODE when set (useful for tests or a
# custom install), otherwise the "code" CLI, then the macOS app bundle.
_filepath_open_code() {
    local _fp_code="${FP_CODE:-code}"
    if command -v "$_fp_code" >/dev/null 2>&1; then
        "$_fp_code" "$@" && return 0
    fi
    if [ "$(uname -s)" = "Darwin" ] && [ -d "/Applications/Visual Studio Code.app" ]; then
        open -a "Visual Studio Code" "$@" && return 0
    fi
    printf 'filepath: VS Code CLI not found; install the "code" command or set FP_CODE\n' >&2
    return 1
}

filepath() {
    if [ -n "${ZSH_VERSION:-}" ]; then
        # Split FP_EXCLUDE into words like bash does; zsh does not split
        # unquoted parameters by default.
        setopt localoptions shwordsplit
    fi

    local _fp_dir="." _fp_abs=0 _fp_space="default" _fp_folder=0 _fp_folder_mode=""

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
            --realpath|-r)
                _fp_abs=1
                shift
                ;;
            --folder=*)
                _fp_folder=1
                case "${1#--folder=}" in
                    "")
                        # "--folder=" behaves like plain --folder.
                        ;;
                    cd)
                        _fp_folder_mode="cd"
                        ;;
                    *)
                        printf 'filepath: invalid folder mode: %s (expected: cd)\n' "${1#--folder=}" >&2
                        _filepath_usage 2 >&2
                        return 2
                        ;;
                esac
                shift
                ;;
            --folder|-f)
                _fp_folder=1
                shift
                # An optional mode may follow: -f cd / --folder cd.  Anything
                # starting with "-" is another option, not a mode.
                if [ "$#" -gt 0 ]; then
                    case "$1" in
                        cd)
                            _fp_folder_mode="cd"
                            shift
                            ;;
                        -*)
                            ;;
                        *)
                            printf 'filepath: invalid folder mode: %s (expected: cd)\n' "$1" >&2
                            _filepath_usage 2 >&2
                            return 2
                            ;;
                    esac
                fi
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

    # Resolve the search directory to an absolute path for find.
    local _fp_basedir
    _fp_basedir=$(CDPATH= cd -- "$_fp_dir" 2>/dev/null && pwd)
    if [ -z "$_fp_basedir" ]; then
        printf 'filepath: directory not found: %s\n' "$_fp_dir" >&2
        return 2
    fi

    if ! command -v fzf >/dev/null 2>&1; then
        printf 'filepath: fzf is required\n' >&2
        return 1
    fi

    # Build the exclude list.
    local _fp_excludes
    _fp_excludes="${FP_EXCLUDE:-$_FILEPATH_DEFAULT_EXCLUDE}"

    # Build find prune arguments from the exclude list.
    local _fp_find_expr=()
    local _fp_ex
    local _fp_first=1
    for _fp_ex in $_fp_excludes; do
        if [ "$_fp_first" -eq 1 ]; then
            _fp_first=0
        else
            _fp_find_expr+=(-o)
        fi
        _fp_find_expr+=(-name "$_fp_ex" -prune)
    done

    # What to list: regular files by default, directories with --folder.
    local _fp_type_args=(-type f)
    local _fp_kind="files"
    if [ "$_fp_folder" -eq 1 ]; then
        _fp_type_args=(-type d)
        _fp_kind="folders"
    fi

    # Generate the file list.  Use find with prune to skip excluded dirs.
    # Paths are always relative to _fp_basedir in the fzf picker; realpath
    # conversion (if requested) happens only on the final output.
    local _fp_list
    # -mindepth 1 prevents prune from matching the search root itself:
    # running fp inside a directory named "build" (or "dist", etc.) would
    # otherwise prune the entire tree and yield no files.
    _fp_list=$(find "$_fp_basedir" -mindepth 1 \
        \( "${_fp_find_expr[@]}" \) \
        -o "${_fp_type_args[@]}" -print 2>/dev/null \
        | while IFS= read -r _fp_f; do
            _fp_f="${_fp_f#$_fp_basedir/}"
            printf '%s\n' "$_fp_f"
        done)

    if [ -z "$_fp_list" ]; then
        printf 'filepath: no %s found in %s\n' "$_fp_kind" "$_fp_dir" >&2
        return 1
    fi

    # Picker state: Ctrl+E and Ctrl+V need to communicate with the shell
    # after fzf exits, so keep a small state directory for this invocation.
    local _fp_tmp
    _fp_tmp=$(mktemp -d "${TMPDIR:-/tmp}/filepath.XXXXXX") || return 1
    local _fp_state="$_fp_tmp/state"
    local _fp_marker="$_fp_tmp/ctrl-e"
    local _fp_toggle="$_fp_tmp/toggle"

    local _fp_vscode="${FP_VSCODE:-0}"
    [ "$_fp_vscode" = "1" ] || _fp_vscode=0

    # cd mode never opens VS Code or copies: Enter simply changes directory.
    if [ "$_fp_folder_mode" = "cd" ]; then
        _fp_vscode=0
    fi
    printf '%s' "$_fp_vscode" > "$_fp_state"

    local _fp_header_off='Enter: copy | Tab: toggle+down | Ctrl+A: ALL | Ctrl+E: copy each | Ctrl+V: VS Code'
    local _fp_header_on='VS Code: ON | Enter/Ctrl+A: open selection | Ctrl+V: back to copy'
    if [ "$_fp_folder_mode" = "cd" ]; then
        _fp_header_off='Enter: cd into directory | Tab: toggle+down | Ctrl+A: cd (first item)'
    fi
    local _fp_header="$_fp_header_off"
    if [ "$_fp_vscode" = "1" ]; then
        _fp_header="$_fp_header_on"
    fi

    # Ctrl+V flips the VS Code mode and rewrites the header with the new
    # state.  The helper reads and writes the state file it is given in
    # FP_VSCODE_STATE.
    cat > "$_fp_toggle" <<'TOGGLE'
#!/bin/sh
state="$FP_VSCODE_STATE"
if [ "$(cat "$state" 2>/dev/null)" = "1" ]; then
    printf '0' > "$state"
    printf '%s' 'VS Code: OFF | Enter: copy | Tab: toggle+down | Ctrl+A: ALL | Ctrl+E: copy each'
else
    printf '1' > "$state"
    printf '%s' 'VS Code: ON | Enter/Ctrl+A: open selection | Ctrl+V: back to copy'
fi
TOGGLE
    chmod +x "$_fp_toggle"

    # Ctrl+A: select every match and accept (print + copy).
    # Ctrl+E: create the marker, select every match and accept; the marker
    #         tells the shell to copy each path one by one afterwards.
    # Ctrl+V: toggle VS Code mode; Enter/Ctrl+A/Ctrl+E then open the
    #         selected files in VS Code instead of copying them.
    local -a _fp_fzf_binds=(
        --bind 'ctrl-a:select-all+accept'
        --bind 'ctrl-e:execute-silent(touch "$FP_CTRLE_MARKER")+select-all+accept'
    )
    if [ "$_fp_folder_mode" != "cd" ]; then
        _fp_fzf_binds+=(--bind 'ctrl-v:transform-header("$FP_VSCODE_TOGGLE")')
    fi

    local _fp_result
    local _fp_rc
    _fp_result=$(printf '%s\n' "$_fp_list" | \
        FP_VSCODE_STATE="$_fp_state" \
        FP_VSCODE_TOGGLE="$_fp_toggle" \
        FP_CTRLE_MARKER="$_fp_marker" \
        FZF_DEFAULT_OPTS="--height=40% --reverse --multi ${FZF_DEFAULT_OPTS}" \
        fzf \
            "${_fp_fzf_binds[@]}" \
            --header "$_fp_header" 2>/dev/null)
    _fp_rc=$?

    local _fp_ctrle=0
    if [ -f "$_fp_marker" ]; then
        _fp_ctrle=1
    fi
    local _fp_vscode_on=0
    if [ "$(cat "$_fp_state" 2>/dev/null)" = "1" ]; then
        _fp_vscode_on=1
    fi
    rm -rf "$_fp_tmp"

    # fzf returns 0 on success, 1 if no match, 130 on Ctrl-C.
    if [ "$_fp_rc" -ne 0 ]; then
        return "$_fp_rc"
    fi

    local _fp_items="$_fp_result"
    if [ -z "$_fp_items" ]; then
        return 0
    fi

    # --folder=cd: change the caller's working directory to the picked
    # directory.  The function runs in the caller's shell, so the cd sticks
    # unless the whole call was itself run in a subshell (e.g. $(...)).
    # Multiple selected items are allowed by the picker, but a shell can
    # only live in one directory, so the first selected item wins.
    if [ "$_fp_folder_mode" = "cd" ]; then
        local _fp_target
        _fp_target=$(printf '%s\n' "$_fp_items" | head -n 1)
        _fp_target="${_fp_target#./}"
        if [ -z "$_fp_target" ]; then
            return 0
        fi
        local _fp_newdir="$_fp_basedir/$_fp_target"
        if ! cd -- "$_fp_newdir" 2>/dev/null; then
            printf 'filepath: cannot cd into %s\n' "$_fp_newdir" >&2
            return 1
        fi
        printf '%s\n' "$PWD"
        return 0
    fi

    # When --realpath is requested, convert the selected relative paths to
    # real (absolute, symlink-resolved) paths now — after fzf has exited.
    # The fzf picker always shows relative paths.
    if [ "$_fp_abs" -eq 1 ]; then
        local _fp_real
        _fp_real=""
        local _fp_line
        while IFS= read -r _fp_line; do
            [ -n "$_fp_line" ] || continue
            local _fp_resolved
            _fp_resolved=$(CDPATH= cd -- "$_fp_basedir" 2>/dev/null && realpath -- "$_fp_line" 2>/dev/null) || {
                # Fallback if realpath(1) is unavailable: resolve manually.
                _fp_resolved="$_fp_basedir/$_fp_line"
            }
            if [ -z "$_fp_real" ]; then
                _fp_real="$_fp_resolved"
            else
                _fp_real="${_fp_real}"$'\n'"$_fp_resolved"
            fi
        done <<< "$_fp_items"
        _fp_items="$_fp_real"
    fi

    # Apply space transformation and print to stdout.
    # The clipboard copy below reuses this same transformed output.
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
            _fp_output=$(printf '%s\n' "$_fp_items")
            printf '%s\n' "$_fp_output"
            ;;
    esac

    # VS Code mode: open the selection as absolute paths (before any space
    # transformation) instead of copying it.
    if [ "$_fp_vscode_on" -eq 1 ]; then
        local -a _fp_paths=()
        local _fp_line
        while IFS= read -r _fp_line; do
            [ -n "$_fp_line" ] || continue
            case "$_fp_line" in
                /*) _fp_paths+=("$_fp_line") ;;
                *) _fp_paths+=("$_fp_basedir/$_fp_line") ;;
            esac
        done <<< "$_fp_items"
        _filepath_open_code "${_fp_paths[@]}" || return 1
        return 0
    fi

    # Copy to clipboard — same format as stdout.
    if [ "$_fp_ctrle" -eq 1 ]; then
        # Ctrl+E: copy each path one by one (handy for clipboard history).
        local _fp_line
        while IFS= read -r _fp_line; do
            if [ -n "$_fp_line" ]; then
                case "$_fp_space" in
                    escape)
                        printf '%s' "$_fp_line" | sed 's/ /\\ /g' | _filepath_copy
                        ;;
                    *)
                        printf '%s' "$_fp_line" | _filepath_copy
                        ;;
                esac
            fi
        done <<< "$_fp_items"
    else
        # Enter or Ctrl+A: copy all paths at once (same format as stdout).
        printf '%s' "$_fp_output" | _filepath_copy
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
