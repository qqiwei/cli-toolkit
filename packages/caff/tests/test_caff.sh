#!/usr/bin/env bash
# Tests for caff.sh.  Run with either bash or zsh:
#   bash tests/test_caff.sh
#   zsh  tests/test_caff.sh

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$ROOT/caff.sh"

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

BIN=$(mktemp -d)
WORK=$(mktemp -d)

cat > "$BIN/ps" <<'FAKEPS'
#!/bin/sh
printf '  100     1 /usr/bin/alpha --one\n'
printf '  200     1 /usr/bin/beta --two\n'
printf '  300     1 /usr/bin/gamma\n'
FAKEPS

cat > "$BIN/fzf" <<'FAKEFZF'
#!/bin/sh
printf '%s\n' "$*" > "$CAFF_FAKE_ARGS"
cat > "$CAFF_FAKE_INPUT"
if [ -n "${CAFF_FAKE_RESULT:-}" ] && [ -f "$CAFF_FAKE_RESULT" ]; then
    cat "$CAFF_FAKE_RESULT"
fi
exit "${CAFF_FAKE_RC:-0}"
FAKEFZF

cat > "$BIN/caffeinate" <<'FAKECAFFEINATE'
#!/bin/sh
printf '%s\n' "$*" >> "$CAFF_FAKE_CAFFEINATE"
FAKECAFFEINATE

chmod +x "$BIN/ps" "$BIN/fzf" "$BIN/caffeinate"

BASE_PATH="$BIN:/usr/bin:/bin"
ARGS="$WORK/args"
INPUT="$WORK/input"
CAFFEINATE_LOG="$WORK/caffeinate"
RESULT="$WORK/result"

run_caff() {
    PATH="$BASE_PATH" \
    CAFF_FAKE_ARGS="$ARGS" \
    CAFF_FAKE_INPUT="$INPUT" \
    CAFF_FAKE_RESULT="$RESULT" \
    CAFF_FAKE_CAFFEINATE="$CAFFEINATE_LOG" \
    CAFF_FAKE_RC="${CAFF_FAKE_RC:-0}" \
        caff "$@"
}

reset() {
    : > "$ARGS"
    : > "$INPUT"
    : > "$CAFFEINATE_LOG"
    : > "$RESULT"
    unset CAFF_FAKE_RC
}

# --help / --version
out=$(caff --help)
rc=$?
check_eq "--help exits 0" "$rc" "0"
check_contains "--help prints usage" "$out" "usage:"
check_contains "--help mentions Tab multi-select" "$out" "Tab"
check_contains "--help mentions Ctrl+A" "$out" "Ctrl-A"
check_contains "--help mentions caffeinate" "$out" "caffeinate"

out=$(caff --version)
check_eq "--version prints the version" "$out" "caff 0.1.0"

# No arguments: fzf sees every process and multi-select is enabled.
reset
printf '%s 1 /usr/bin/alpha --one\n%s 1 /usr/bin/beta --two\n' "$$" "$PPID" > "$RESULT"
out=$(run_caff 2>&1)
rc=$?
check_eq "the selected processes return 0" "$rc" "0"
check_contains "fzf is started in multi-select mode" "$(cat "$ARGS")" "--multi"
check_contains "the header explains Tab" "$(cat "$ARGS")" "Tab: toggle+down"
check_contains "the header mentions Ctrl+A" "$(cat "$ARGS")" "Ctrl+A: ALL"
check_contains "Ctrl+A selects all matches and accepts" "$(cat "$ARGS")" \
    "ctrl-a:select-all+accept"
check_contains "the process list is piped to fzf" "$(cat "$INPUT")" "/usr/bin/alpha"
check_contains "the first PID is watched" "$(cat "$CAFFEINATE_LOG")" "-i -w $$"
check_contains "the second PID is watched" "$(cat "$CAFFEINATE_LOG")" "-i -w $PPID"
check_contains "the wait message names the PIDs" "$out" "PID $$ $PPID"
check_contains "the final message is printed" "$out" \
    "all selected processes have exited"

# Arguments are joined into the fzf query (space-separated terms are ANDed).
reset
printf '100 1 /usr/bin/alpha --one\n' > "$RESULT"
out=$(run_caff alpha beta 2>&1)
rc=$?
check_eq "arguments still enter the picker" "$rc" "0"
check_contains "the arguments pre-fill the fzf query" "$(cat "$ARGS")" \
    "--query alpha beta"

reset
printf '100 1 /usr/bin/alpha --one\n' > "$RESULT"
out=$(run_caff "Visual Studio Code" 2>&1)
check_contains "a quoted argument stays one query" "$(cat "$ARGS")" \
    "--query Visual Studio Code"

# Cancel: fzf 130, nothing is watched.
reset
CAFF_FAKE_RC=130
out=$(run_caff 2>&1)
rc=$?
unset CAFF_FAKE_RC
check_eq "cancelling exits 130" "$rc" "130"
check_eq "cancelling watches no PID" "$(cat "$CAFFEINATE_LOG")" ''

# Empty selection with exit 0 is a no-op.
reset
out=$(run_caff 2>&1)
rc=$?
check_eq "an empty selection exits 0" "$rc" "0"
check_eq "an empty selection watches no PID" "$(cat "$CAFFEINATE_LOG")" ''

# No fzf on PATH.
NOFZF=$(mktemp -d)
cp "$BIN/ps" "$BIN/caffeinate" "$NOFZF/"
err=$(PATH="$NOFZF:/usr/bin:/bin" caff 2>&1 >/dev/null)
rc=$?
check_eq "missing fzf exits 1" "$rc" "1"
check_contains "missing fzf is reported" "$err" "fzf is required"
rm -rf "$NOFZF"

# No processes at all.
EMPTY=$(mktemp -d)
cat > "$EMPTY/ps" <<'EOF'
#!/bin/sh
:
EOF
cp "$BIN/fzf" "$BIN/caffeinate" "$EMPTY/"
chmod +x "$EMPTY/ps"
err=$(PATH="$EMPTY:/usr/bin:/bin" caff 2>&1 >/dev/null)
rc=$?
check_eq "an empty process list exits 1" "$rc" "1"
check_contains "an empty process list is reported" "$err" "no processes found"
rm -rf "$EMPTY"

# Unknown option.
err=$(caff -z 2>&1 >/dev/null)
rc=$?
check_eq "unknown option exits 2" "$rc" "2"
check_contains "unknown option is named" "$err" "unknown option"

rm -rf "$BIN" "$WORK"

printf '\n%d tests, %d failures\n' "$tests" "$failures"
[ "$failures" -eq 0 ]
