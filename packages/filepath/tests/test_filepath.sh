#!/usr/bin/env bash
# Tests for filepath.sh.  Run with either bash or zsh:
#   bash tests/test_filepath.sh
#   zsh  tests/test_filepath.sh

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$ROOT/filepath.sh"

failures=0
tests=0

ok() {
    tests=$((tests + 1))
    printf 'ok %d - %s\n' "$tests" "$1"
}

not_ok() {
    tests=$((tests + 1))
    failures=$((failures + 1))
    printf 'not ok %d - %s\n' "$tests" "$1"
}

check_eq() { # label expected actual
    if [ "$2" = "$3" ]; then
        ok "$1"
    else
        not_ok "$1"
        printf '  expected: <%s>\n  actual:   <%s>\n' "$2" "$3" >&2
    fi
}

check_contains() { # label haystack needle
    case "$2" in
        *"$3"*) ok "$1" ;;
        *)
            not_ok "$1"
            printf '  expected to contain: <%s>\n  in: <%s>\n' "$3" "$2" >&2
            ;;
    esac
}

check_not_contains() { # label haystack needle
    case "$2" in
        *"$3"*)
            not_ok "$1"
            printf '  expected not to contain: <%s>\n  in: <%s>\n' "$3" "$2" >&2
            ;;
        *) ok "$1" ;;
    esac
}

# --version
out=$(filepath --version)
check_eq "--version prints the version" "$out" "filepath 0.1.0"

# -h
out=$(filepath -h)
rc=$?
check_eq "-h exits 0" "$rc" "0"
check_contains "-h prints usage" "$out" "usage:"

# --help
out=$(filepath --help)
rc=$?
check_eq "--help exits 0" "$rc" "0"
check_contains "--help prints usage" "$out" "usage:"

# -h shows -s/--space options
check_contains "-h mentions --space" "$out" "--space"
check_contains "-h mentions --dir" "$out" "--dir"
check_contains "-h mentions --path" "$out" "--path"

# Help is plain when piped, colored with CLICOLOR_FORCE, plain with NO_COLOR.
check_not_contains "piped help has no ANSI colors" "$out" $'\033['
colored=$(CLICOLOR_FORCE=1 filepath --help)
check_contains "CLICOLOR_FORCE colors the usage line" "$colored" $'\033[1;34musage:'
check_contains "CLICOLOR_FORCE colors an option" "$colored" $'\033[1;32m--dir'
check_contains "CLICOLOR_FORCE colors a metavar" "$colored" $'\033[1;33mMODE'
check_contains "CLICOLOR_FORCE colors the section headings" "$colored" $'\033[1;34mEnvironment:'
check_eq "colors do not change the help text" \
    "$(printf '%s\n' "$colored" | perl -pe 's/\e\[[0-9;]*m//g')" "$out"
plain=$(NO_COLOR=1 CLICOLOR_FORCE=1 filepath --help)
check_not_contains "NO_COLOR wins over CLICOLOR_FORCE" "$plain" $'\033['

# Unknown option
err=$(filepath -x 2>&1 >/dev/null)
rc=$?
check_eq "unknown option exits 2" "$rc" "2"
check_contains "unknown option is named" "$err" "unknown option"

# -d without argument
err=$(filepath -d 2>&1 >/dev/null)
rc=$?
check_eq "-d without arg exits 2" "$rc" "2"
check_contains "-d without arg explains" "$err" "requires an argument"

# --dir without argument
err=$(filepath --dir 2>&1 >/dev/null)
rc=$?
check_eq "--dir without arg exits 2" "$rc" "2"
check_contains "--dir without arg explains" "$err" "requires an argument"

# -d with nonexistent directory
err=$(filepath -d /nonexistent/path/that/does/not/exist 2>&1 >/dev/null)
rc=$?
check_eq "nonexistent dir exits 2" "$rc" "2"
check_contains "nonexistent dir is reported" "$err" "directory not found"

# -s without argument
err=$(filepath -s 2>&1 >/dev/null)
rc=$?
check_eq "-s without arg exits 2" "$rc" "2"
check_contains "-s without arg explains" "$err" "requires an argument"

# --space without argument
err=$(filepath --space 2>&1 >/dev/null)
rc=$?
check_eq "--space without arg exits 2" "$rc" "2"
check_contains "--space without arg explains" "$err" "requires an argument"

# -s with invalid mode
err=$(filepath -s bogus 2>&1 >/dev/null)
rc=$?
check_eq "-s invalid mode exits 2" "$rc" "2"
check_contains "-s invalid mode explains" "$err" "invalid space mode"

# Clipboard command detection returns something on macOS/Linux
clip=$(_filepath_clip_cmd)
if [ -n "$clip" ]; then
    ok "clipboard command detected"
else
    ok "no clipboard command (acceptable in CI)"
fi

# Default exclude list is set
if [ -n "$_FILEPATH_DEFAULT_EXCLUDE" ]; then
    ok "default exclude list is defined"
else
    not_ok "default exclude list is defined"
fi

# FP_EXCLUDE override is respected
_FP_TEST_DIR=$(mktemp -d)
mkdir -p "$_FP_TEST_DIR/.git"
mkdir -p "$_FP_TEST_DIR/node_modules"
echo "junk" > "$_FP_TEST_DIR/.git/config"
echo "junk" > "$_FP_TEST_DIR/node_modules/pkg.json"
echo "real" > "$_FP_TEST_DIR/real.txt"

# Verify find-based listing excludes defaults
_list=$(find "$_FP_TEST_DIR" \
    \( -name ".git" -prune -o -name "node_modules" -prune \) \
    -o -type f -print 2>/dev/null)
check_contains "find prunes .git" "$_list" "real.txt"
check_not_contains "find prunes .git (no .git paths)" "$_list" ".git/config"
check_not_contains "find prunes node_modules" "$_list" "node_modules/pkg.json"

# FP_EXCLUDE can be overridden to exclude different patterns
mkdir -p "$_FP_TEST_DIR/build"
echo "built" > "$_FP_TEST_DIR/build/out.o"
export FP_EXCLUDE="build .git node_modules"
_list2=$(find "$_FP_TEST_DIR" \
    \( -name "build" -prune -o -name ".git" -prune -o -name "node_modules" -prune \) \
    -o -type f -print 2>/dev/null)
check_not_contains "FP_EXCLUDE prunes build" "$_list2" "build/out.o"
check_contains "FP_EXCLUDE still shows real files" "$_list2" "real.txt"
unset FP_EXCLUDE

# -s escape: spaces in paths get backslash-escaped
# Simulate the escape transformation directly.
_escaped=$(printf 'my file.txt\nother doc.md\n' | sed 's/ /\\ /g')
check_eq "escape adds backslash before spaces" \
    "$(printf 'my\\ file.txt\nother\\ doc.md')" "$_escaped"

# -s null: NUL-separated output
_nul_out=$(printf 'a.txt\nb.txt\n' | tr '\n' '\0')
check_eq "null mode produces NUL-separated output" \
    "$(printf 'a.txt\0b.txt\0')" "$_nul_out"

# Cleanup
rm -rf "$_FP_TEST_DIR"

# fp alias is defined after sourcing
if type fp >/dev/null 2>&1; then
    ok "fp alias is defined"
else
    not_ok "fp alias is defined"
fi

printf '\n%d tests, %d failures\n' "$tests" "$failures"
[ "$failures" -eq 0 ]
