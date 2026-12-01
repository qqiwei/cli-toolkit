#!/usr/bin/env bash
# caff - keep the system awake until the selected processes exit.
#
# This file defines a shell function.  Source it from bash or zsh:
#   . /path/to/caff.sh
#
# macOS only: the wait uses caffeinate -i -w PID.
#
#   caff                  # fuzzy-pick processes with fzf
#   caff opencode         # start with "opencode" in the fzf query
#   caff opencode node    # both terms must match (fzf AND search)
#
# In the picker, Tab selects the current row and moves down; Enter starts
# watching every selected process.

CAFF_VERSION="0.1.0"

_caff_usage() {
    # $1 is the stream to inspect (1 for stdout, 2 for stderr).
    local _caff_c_reset='' _caff_c_heading='' _caff_c_cmd='' _caff_c_flag='' _caff_c_meta=''
    if [ -z "${NO_COLOR:-}" ] &&
        { [ "${CLICOLOR_FORCE:-0}" != "0" ] || [ -t "${1:-1}" ]; }; then
        _caff_c_reset=$'\033[0m'
        _caff_c_heading=$'\033[1;34m'
        _caff_c_cmd=$'\033[1;35m'
        _caff_c_flag=$'\033[1;32m'
        _caff_c_meta=$'\033[1;33m'
    fi

    printf '%s\n' \
        "${_caff_c_heading}usage:${_caff_c_reset} ${_caff_c_cmd}caff${_caff_c_reset} [${_caff_c_flag}--help${_caff_c_reset}] [${_caff_c_meta}PATTERN...${_caff_c_reset}]" \
        "" \
        "Keep the system awake until the selected processes exit." \
        "With no ${_caff_c_meta}PATTERN${_caff_c_reset}, fzf shows every process.  Otherwise the" \
        "arguments are joined and pre-filled as the fzf query, so" \
        "${_caff_c_cmd}caff opencode node${_caff_c_reset} starts with \"opencode node\" (space-separated" \
        "terms are ANDed by fzf)." \
        "" \
        "In the picker:" \
        "  ${_caff_c_flag}Enter${_caff_c_reset}     keep the system awake until the selected processes exit" \
        "  ${_caff_c_flag}Tab${_caff_c_reset}       select the current process and move down (multi-select)" \
        "  ${_caff_c_flag}Ctrl-A${_caff_c_reset}    select every matched process and accept" \
        "  ${_caff_c_flag}Esc${_caff_c_reset}       cancel" \
        "" \
        "Requires fzf and, when waiting starts, macOS caffeinate." \
        "" \
        "  caff                 # pick any process" \
        "  caff opencode        # pick from processes matching opencode" \
        "  caff python node     # pick from processes matching both terms"
}

_caff_processes() {
    # pid, parent pid and full command line, one process per line.
    ps -Ao pid=,ppid=,command= 2>/dev/null | sed 's/^[[:space:]]*//'
}

caff() {
    local _caff_query=""

    while [ "$#" -gt 0 ]; do
        case "$1" in
            --help|-h)
                _caff_usage
                return 0
                ;;
            --version)
                printf 'caff %s\n' "$CAFF_VERSION"
                return 0
                ;;
            --)
                shift
                break
                ;;
            -?*)
                printf 'caff: unknown option -- %s\n' "$1" >&2
                _caff_usage 2 >&2
                return 2
                ;;
            *)
                break
                ;;
        esac
    done

    if [ "$#" -gt 0 ]; then
        _caff_query="$*"
    fi

    if ! command -v fzf >/dev/null 2>&1; then
        printf 'caff: fzf is required\n' >&2
        return 1
    fi

    local _caff_list
    _caff_list=$(_caff_processes)
    if [ -z "$_caff_list" ]; then
        printf 'caff: no processes found\n' >&2
        return 1
    fi

    # Tab toggles the current process and moves down (fzf --multi default);
    # Enter accepts the marked rows (or the focused row when none is marked).
    local _caff_result _caff_rc
    _caff_result=$(printf '%s\n' "$_caff_list" | \
        FZF_DEFAULT_OPTS="--height=60% --reverse ${FZF_DEFAULT_OPTS}" \
        fzf \
            --multi \
            --header 'Enter: keep awake | Tab: toggle+down | Ctrl+A: ALL | Esc: cancel' \
            --bind 'ctrl-a:select-all+accept' \
            --query "$_caff_query" 2>/dev/null)
    _caff_rc=$?

    if [ "$_caff_rc" -ne 0 ]; then
        return "$_caff_rc"
    fi
    if [ -z "$_caff_result" ]; then
        return 0
    fi

    if ! command -v caffeinate >/dev/null 2>&1; then
        printf 'caff: caffeinate is required (macOS)\n' >&2
        return 1
    fi

    local _caff_pids _caff_pid_list
    _caff_pids=$(printf '%s\n' "$_caff_result" | awk '{print $1}')
    _caff_pid_list=$(printf '%s\n' "$_caff_pids" | tr '\n' ' ' | sed 's/ *$//')
    printf 'caff: keeping the system awake until PID %s exits...\n' "$_caff_pid_list"

    # caffeinate -w accepts one PID, so wait for them one after another; a
    # process that already exited returns immediately.
    printf '%s\n' "$_caff_pids" | while IFS= read -r _caff_pid; do
        case "$_caff_pid" in
            ''|*[!0-9]*) continue ;;
        esac
        ps -p "$_caff_pid" >/dev/null 2>&1 || continue
        caffeinate -i -w "$_caff_pid"
    done

    printf 'caff: all selected processes have exited, restoring normal sleep\n'
}
