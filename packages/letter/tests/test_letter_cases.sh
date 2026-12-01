#!/usr/bin/env bash
# Tests for letter_cases.sh.  Run with either bash or zsh:
#   bash tests/test_letter_cases.sh
#   zsh  tests/test_letter_cases.sh

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$ROOT/letter_cases.sh"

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

strip_ansi() {
    perl -pe 's/\e\[[0-9;]*m//g'
}

# Arguments.
out=$(to_upper 'hello world')
check_eq "to_upper converts an argument" "$out" 'HELLO WORLD'

out=$(to_lower 'Hello World')
check_eq "to_lower converts an argument" "$out" 'hello world'

out=$(to_upper hello world)
check_eq "several arguments are joined with spaces" "$out" 'HELLO WORLD'

out=$(to_lower "it's fine")
check_eq "quotes and punctuation survive" "$out" "it's fine"

# Stdin.
out=$(printf 'Hello World\n' | to_upper)
check_eq "to_upper converts stdin" "$out" 'HELLO WORLD'

out=$(printf 'Hello World\n' | to_lower)
check_eq "to_lower converts stdin" "$out" 'hello world'

out=$(printf 'one\ntwo\nTHREE\n' | to_upper)
check_eq "every line is converted" "$out" "$(printf 'ONE\nTWO\nTHREE')"

out=$(printf 'a\n\nb\n' | to_upper)
check_eq "blank lines are preserved" "$out" "$(printf 'A\n\nB')"

out=$(printf 'MiXeD 123 !?\n' | to_lower)
check_eq "digits and symbols are untouched" "$out" 'mixed 123 !?'

out=$(printf 'done' | to_upper)
check_eq "a missing trailing newline stays missing" "$out" 'DONE'
check_eq "the output still has no newline" \
    "$(printf 'done' | to_upper | wc -l | tr -d ' ')" '0'

out=$(printf '' | to_upper)
check_eq "empty input produces empty output" "$out" ''

# Unicode case mapping.
out=$(to_upper 'café straße')
check_eq "to_upper maps accented letters" "$out" 'CAFÉ STRASSE'

out=$(to_lower 'CAFÉ')
check_eq "to_lower maps accented letters" "$out" 'café'

out=$(printf 'ПРИВЕТ\n' | to_lower)
check_eq "to_lower maps Cyrillic letters" "$out" 'привет'

# to_words: read the clipboard and keep only Latin-script words.
_clip=$(mktemp)
cat > "$_clip" <<'EOF'
Hello, 你好 café!
don't stop
well-known 123
EOF
out=$(LETTER_PASTE="cat $_clip" to_words)
check_eq "to_words extracts Latin words from the clipboard" "$out" \
    "Hello café don't stop well-known"

printf 'one\ntwo\nthree\n' > "$_clip"
out=$(LETTER_PASTE="cat $_clip" to_words)
check_eq "newlines become single spaces" "$out" "one two three"

printf 'abc 123 def\n' > "$_clip"
out=$(LETTER_PASTE="cat $_clip" to_words)
check_eq "numbers are dropped" "$out" "abc def"

printf '你好 世界，！\n' > "$_clip"
out=$(LETTER_PASTE="cat $_clip" to_words)
check_eq "non-Latin text is dropped" "$out" ''

printf 'dogs'"'"' cats\n' > "$_clip"
out=$(LETTER_PASTE="cat $_clip" to_words)
check_eq "a trailing apostrophe is not part of the word" "$out" 'dogs cats'

printf 'Résumé naïve\n' > "$_clip"
out=$(LETTER_PASTE="cat $_clip" to_words)
check_eq "accented words keep their spelling" "$out" 'Résumé naïve'

printf '' > "$_clip"
out=$(LETTER_PASTE="cat $_clip" to_words)
rc=$?
check_eq "an empty clipboard exits 0" "$rc" "0"
check_eq "an empty clipboard prints nothing" "$out" ''

printf 'I am a café apple don'"'"'t well-known\n' > "$_clip"
out=$(LETTER_PASTE="cat $_clip" to_words -L 3)
check_eq "to_words -L drops shorter words" "$out" \
    "café apple don't well-known"
out=$(LETTER_PASTE="cat $_clip" to_words --limit 5)
check_eq "to_words --limit NUM drops shorter words" "$out" "apple don't well-known"
out=$(LETTER_PASTE="cat $_clip" to_words --limit=5)
check_eq "to_words --limit=NUM works too" "$out" "apple don't well-known"
out=$(LETTER_PASTE="cat $_clip" to_words -L5)
check_eq "to_words -LNUM works too" "$out" "apple don't well-known"
out=$(LETTER_PASTE="cat $_clip" to_words -L 0)
check_eq "to_words -L 0 keeps every word" "$out" \
    "I am a café apple don't well-known"

err=$(to_words -L 2>&1 >/dev/null)
rc=$?
check_eq "to_words -L without a number exits 2" "$rc" "2"
check_contains "-L without a number explains" "$err" "requires a number"
err=$(to_words -L x 2>&1 >/dev/null)
rc=$?
check_eq "to_words -L rejects a non-number" "$rc" "2"
check_contains "a non-number is reported" "$err" "non-negative number"

printf 'Hello\n' > "$_clip"
LETTER_PASTE='exit 3' to_words >/dev/null 2>&1
rc=$?
check_eq "a failing clipboard reader exits 1" "$rc" "1"
rm -f "$_clip"

err=$(to_words extra 2>&1 >/dev/null)
rc=$?
check_eq "to_words rejects arguments" "$rc" "2"
check_contains "to_words names the unexpected argument" "$err" "to_words: unexpected argument"

out=$(to_words --version)
check_eq "to_words --version prints the version" "$out" "letter 0.1.0"

out=$(to_words --help)
rc=$?
check_eq "to_words --help exits 0" "$rc" "0"
check_contains "to_words --help prints usage" "$out" "to_words"
check_contains "to_words --help mentions -L" "$out" "-L"

# Option parsing.
out=$(to_upper -- -l)
check_eq "-- allows text that starts with a dash" "$out" '-L'

out=$(to_upper --version)
check_eq "--version prints the version" "$out" "letter 0.1.0"

out=$(to_upper -h)
rc=$?
check_eq "-h exits 0" "$rc" "0"
check_contains "-h prints usage" "$out" "usage:"
check_contains "-h mentions to_lower" "$out" "to_lower"
check_contains "-h mentions to_words" "$out" "to_words"

out=$(to_lower --help)
rc=$?
check_eq "--help exits 0" "$rc" "0"
check_contains "--help prints usage" "$out" "usage:"

# Help is plain when piped, colored with CLICOLOR_FORCE, plain with NO_COLOR.
check_not_contains "piped help has no ANSI colors" "$out" $'\033['
colored=$(CLICOLOR_FORCE=1 to_upper --help)
check_contains "CLICOLOR_FORCE colors the usage line" "$colored" $'\033[1;34musage:'
check_contains "CLICOLOR_FORCE colors a command" "$colored" $'\033[1;35mto_upper'
check_contains "CLICOLOR_FORCE colors a flag" "$colored" $'\033[1;32m--help'
check_contains "CLICOLOR_FORCE colors a metavar" "$colored" $'\033[1;33mTEXT...'
check_eq "colors do not change the help text" \
    "$(printf '%s\n' "$colored" | strip_ansi)" "$out"
plain=$(NO_COLOR=1 CLICOLOR_FORCE=1 to_upper --help)
check_not_contains "NO_COLOR wins over CLICOLOR_FORCE" "$plain" $'\033['

err=$(to_upper -z 2>&1 >/dev/null)
rc=$?
check_eq "unknown option exits 2" "$rc" "2"
check_contains "unknown option is named" "$err" "to_upper: unknown option"
check_contains "unknown option prints usage" "$err" "usage:"

err=$(to_lower -z 2>&1 >/dev/null)
check_contains "the failing function name is reported" "$err" "to_lower: unknown option"

# No text and no pipe: an empty stdin is fine (no hang).
out=$(to_upper </dev/null)
rc=$?
check_eq "empty stdin exits 0" "$rc" "0"
check_eq "empty stdin prints nothing" "$out" ''

# The same shell functions must work again after the first call.
out1=$(printf 'alpha\n' | to_upper)
out2=$(printf 'BETA\n' | to_lower)
check_eq "repeated calls keep working (first)" "$out1" 'ALPHA'
check_eq "repeated calls keep working (second)" "$out2" 'beta'

printf '\n%d tests, %d failures\n' "$tests" "$failures"
[ "$failures" -eq 0 ]
