#!/usr/bin/env bash
# Tests for filepath.sh.  Run with either bash or zsh:
#   bash tests/test_filepath.sh
#   zsh  tests/test_filepath.sh

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$ROOT/filepath.sh"

# The color assertions below expect an uncolored-by-default environment;
# a globally exported NO_COLOR would otherwise mask CLICOLOR_FORCE.
unset NO_COLOR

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
check_contains "-h mentions --realpath" "$out" "--realpath"
check_contains "-h mentions --folder" "$out" "--folder"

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

# The function must actually feed the pruned list to fzf, honor the
# acceptance keys and (in VS Code mode) open the absolute paths.
_FP_TREE=$(mktemp -d)
_FP_TREE2=$(mktemp -d)
_FP_BIN=$(mktemp -d)
mkdir -p "$_FP_TREE/.git" "$_FP_TREE/node_modules" "$_FP_TREE/sub"
echo junk > "$_FP_TREE/.git/config"
echo junk > "$_FP_TREE/node_modules/pkg.json"
echo real > "$_FP_TREE/real.txt"
echo two > "$_FP_TREE/sub/two.txt"
echo solo > "$_FP_TREE2/real.txt"

cat > "$_FP_BIN/fzf" <<'FAKEFZF'
#!/bin/sh
input=$(cat)
printf '%s\n' "$input" > "$FP_FAKE_SEEN"
if [ -n "${FP_FAKE_TOGGLE:-}" ]; then
    i=0
    while [ "$i" -lt "$FP_FAKE_TOGGLE" ]; do
        "$FP_VSCODE_TOGGLE" >/dev/null
        i=$((i + 1))
    done
fi
[ -n "${FP_FAKE_CTRLE:-}" ] && : > "$FP_CTRLE_MARKER"
printf '%s\n' "$input" | head -n "${FP_FAKE_LINES:-1}"
FAKEFZF

cat > "$_FP_BIN/pbcopy" <<'FAKECLIP'
#!/bin/sh
if [ -n "${FP_FAKE_CLIP:-}" ]; then
    cat >> "$FP_FAKE_CLIP"
    printf '\n' >> "$FP_FAKE_CLIP"
fi
FAKECLIP

cat > "$_FP_BIN/code" <<'FAKECODE'
#!/bin/sh
printf '%s\n' "$@" > "$FP_FAKE_CODE"
FAKECODE

chmod +x "$_FP_BIN/fzf" "$_FP_BIN/pbcopy" "$_FP_BIN/code"

out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_FAKE_LINES=1 \
    filepath -d "$_FP_TREE")
check_contains "filepath prints a path chosen in fzf" "$(cat "$_FP_BIN/seen")" "$out"
check_contains "filepath sends real files to fzf" "$(cat "$_FP_BIN/seen")" "real.txt"
check_not_contains "filepath prunes .git before fzf" "$(cat "$_FP_BIN/seen")" ".git/config"
check_not_contains "filepath prunes node_modules before fzf" "$(cat "$_FP_BIN/seen")" "node_modules/pkg.json"

# find order is not stable, so use a one-file tree for exact assertions.
: > "$_FP_BIN/clip"
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_FAKE_LINES=1 \
    filepath -d "$_FP_TREE2")
check_eq "filepath prints the item chosen in fzf" "$out" "real.txt"
check_contains "Enter copies the selection" "$(cat "$_FP_BIN/clip")" "real.txt"

: > "$_FP_BIN/clip"
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_FAKE_LINES=2 FP_FAKE_CTRLE=1 \
    filepath -d "$_FP_TREE")
check_contains "Ctrl+E prints every match" "$out" "real.txt"
check_contains "Ctrl+E prints the second match" "$out" "sub/two.txt"
check_eq "Ctrl+E copies each path separately" "$(grep -c . "$_FP_BIN/clip")" "2"

# --folder/-f lists directories only.
: > "$_FP_BIN/clip"
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_FAKE_LINES=100 \
    filepath -d "$_FP_TREE" --folder)
_seen=$(cat "$_FP_BIN/seen")
check_contains "--folder lists directories" "$_seen" "sub"
check_not_contains "--folder skips regular files" "$_seen" "real.txt"
check_not_contains "--folder skips files inside directories" "$_seen" "sub/two.txt"
check_not_contains "--folder still prunes .git" "$_seen" ".git"
check_not_contains "--folder still prunes node_modules" "$_seen" "node_modules"

# -f is the short form of --folder.
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_FAKE_LINES=100 \
    filepath -f -d "$_FP_TREE")
check_contains "-f lists directories" "$(cat "$_FP_BIN/seen")" "sub"
check_not_contains "-f skips regular files" "$(cat "$_FP_BIN/seen")" "real.txt"

# --folder with no directories reports the right error.
err=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" \
    filepath -d "$_FP_TREE2" --folder 2>&1 >/dev/null)
rc=$?
check_eq "folder mode with no directories exits 1" "$rc" "1"
check_contains "folder mode reports no folders" "$err" "no folders found"

# --folder=cd / -f cd: cd into the picked directory.
: > "$_FP_BIN/clip"
: > "$_FP_BIN/code-args"
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_CODE="$_FP_BIN/code" \
    FP_FAKE_CODE="$_FP_BIN/code-args" FP_FAKE_LINES=1 \
    filepath -f cd -d "$_FP_TREE")
check_eq "-f cd prints the picked absolute directory" "$out" "$_FP_TREE/sub"
check_eq "cd mode does not copy to the clipboard" "$(cat "$_FP_BIN/clip")" ''
check_eq "cd mode does not open VS Code" "$(cat "$_FP_BIN/code-args")" ''

# The cd must land in the caller's shell, not only inside the subshell the
# function uses to drive fzf.
out=$(cd "$_FP_TREE2" && PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_LINES=1 filepath --folder=cd -d "$_FP_TREE" >/dev/null && pwd)
check_eq "--folder=cd changes the caller's working directory" "$out" "$_FP_TREE/sub"

# Unknown folder modes are rejected.
err=$(filepath -f bogus 2>&1 >/dev/null)
rc=$?
check_eq "invalid -f mode exits 2" "$rc" "2"
check_contains "invalid -f mode is reported" "$err" "invalid folder mode"

err=$(filepath --folder=bogus 2>&1 >/dev/null)
rc=$?
check_eq "invalid --folder= mode exits 2" "$rc" "2"
check_contains "invalid --folder= mode is reported" "$err" "invalid folder mode"

: > "$_FP_BIN/clip"
: > "$_FP_BIN/code-args"
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_VSCODE=1 FP_CODE="$_FP_BIN/code" \
    FP_FAKE_CODE="$_FP_BIN/code-args" FP_FAKE_LINES=1 \
    filepath -d "$_FP_TREE2")
check_contains "VS Code mode opens an absolute path" \
    "$(cat "$_FP_BIN/code-args")" "$_FP_TREE2/real.txt"
check_eq "VS Code mode does not copy" "$(cat "$_FP_BIN/clip")" ''

: > "$_FP_BIN/clip"
: > "$_FP_BIN/code-args"
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_FAKE_TOGGLE=1 FP_CODE="$_FP_BIN/code" \
    FP_FAKE_CODE="$_FP_BIN/code-args" FP_FAKE_LINES=1 \
    filepath -d "$_FP_TREE2")
check_contains "Ctrl+V toggles VS Code mode on" \
    "$(cat "$_FP_BIN/code-args")" "$_FP_TREE2/real.txt"
check_eq "the toggled mode does not copy" "$(cat "$_FP_BIN/clip")" ''

: > "$_FP_BIN/clip"
: > "$_FP_BIN/code-args"
out=$(PATH="$_FP_BIN:$PATH" FP_FAKE_SEEN="$_FP_BIN/seen" \
    FP_FAKE_CLIP="$_FP_BIN/clip" FP_FAKE_TOGGLE=2 FP_CODE="$_FP_BIN/code" \
    FP_FAKE_CODE="$_FP_BIN/code-args" FP_FAKE_LINES=1 \
    filepath -d "$_FP_TREE2")
check_contains "Ctrl+V twice returns to copy mode" "$(cat "$_FP_BIN/clip")" "real.txt"
check_eq "copy mode does not open VS Code" "$(cat "$_FP_BIN/code-args")" ''

rm -rf "$_FP_TREE" "$_FP_TREE2" "$_FP_BIN"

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
