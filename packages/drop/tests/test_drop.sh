#!/usr/bin/env bash
# Tests for drop.sh.  Run with either bash or zsh:
#   bash tests/test_drop.sh
#   zsh  tests/test_drop.sh

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$ROOT/drop.sh"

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

# The motivating example: strip a quoted tag prefix, including its trailing
# space, from every line.
out=$(printf 'todo bbll tv buy milk\ntodo bbll tv call mom\n' | drop 'todo bbll tv ')
check_eq "quoted prefix is removed from every line" "$out" \
    "$(printf 'buy milk\ncall mom')"

out=$(printf 'todo bbll tv buy milk\n' | drop 'todo bbll tv ')
check_eq "the trailing space is part of the literal pattern" "$out" "buy milk"

# Multiple patterns, default literal substring removal.
out=$(printf 'red green blue\n' | drop red blue)
check_eq "several patterns are all removed" "$out" ' green '

out=$(printf 'foo foo bar\n' | drop foo)
check_eq "every occurrence is removed" "$out" '  bar'

out=$(printf 'unchanged line\n' | drop missing)
check_eq "a line without a match is unchanged" "$out" "unchanged line"

out=$(printf '  keep  \n' | drop missing)
check_eq "spaces are preserved by default" "$out" '  keep  '

# Literal mode is the default; -r enables Perl regular expressions.
out=$(printf 'axb\n' | drop 'a.b')
check_eq "patterns are literal by default" "$out" 'axb'

out=$(printf 'axb\n' | drop -r 'a.b')
check_eq "-r enables regular expressions" "$out" ''

out=$(printf 'Cat cat CAT\n' | drop -i cat)
check_eq "-i ignores case" '  ' "$out"

# -w requires whole words, like grep -w.
out=$(printf 'todo todolist todo\n' | drop -w todo)
check_eq "-w removes only whole words" "$out" ' todolist '

out=$(printf 'TODO todolist TODO\n' | drop -wi todo)
check_eq "-wi combines case folding and whole words" "$out" ' todolist '

out=$(printf 'x.y xay x.y\n' | drop -w 'x.y')
check_eq "-w treats punctuation as part of a whole word" "$out" ' xay '

# -s squeezes whitespace and trims the line after removal.
out=$(printf 'todo bbll tv buy milk\n' | drop -s todo bbll tv)
check_eq "-s cleans up leftover whitespace" "$out" 'buy milk'

out=$(printf 'todo todolist todo\n' | drop -ws todo)
check_eq "-ws combines whole words with whitespace squeezing" "$out" 'todolist'

out=$(printf '  keep  \n' | drop -s missing)
check_eq "-s trims line ends even without a match" "$out" 'keep'

out=$(printf 'todo  bbll   tv\n' | drop -s 'todo ' bbll tv)
check_eq "-s collapses repeated spaces" "$out" ''

# -- ends option parsing, so patterns may start with a dash.
out=$(printf -- '-l x\n' | drop -- -l)
check_eq "-- allows patterns that start with a dash" "$out" ' x'

# Empty-pattern and malformed-pattern handling.
out=$(printf 'x\n' | drop --version)
check_eq "--version prints the version" "$out" "drop 0.1.0"

out=$(drop -h)
rc=$?
check_eq "-h exits 0" "$rc" "0"
check_contains "-h prints usage" "$out" "usage:"

# Help is plain when piped, colored with CLICOLOR_FORCE, plain with NO_COLOR.
check_not_contains "piped help has no ANSI colors" "$out" $'\033['
out=$(CLICOLOR_FORCE=1 drop -h)
check_contains "CLICOLOR_FORCE colors the usage line" "$out" $'\033[1;34musage:'
check_contains "CLICOLOR_FORCE colors the flags" "$out" $'\033[1;32m-s'
check_contains "CLICOLOR_FORCE colors the metavar" "$out" $'\033[1;33mPATTERN...'
check_contains "help keeps the literal backtick examples" "$out" '`drop "todo bbll tv "`'
out=$(NO_COLOR=1 CLICOLOR_FORCE=1 drop -h)
check_not_contains "NO_COLOR wins over CLICOLOR_FORCE" "$out" $'\033['

err=$(printf 'x\n' | drop 2>&1 >/dev/null)
rc=$?
check_eq "no patterns exits 2" "$rc" "2"
check_contains "no patterns prints usage" "$err" "usage:"

err=$(printf 'x\n' | drop '' 2>&1 >/dev/null)
rc=$?
check_eq "empty pattern exits 2" "$rc" "2"
check_contains "empty pattern explains the problem" "$err" "empty patterns"

err=$(printf 'x\n' | drop -r '[' 2>&1 >/dev/null)
rc=$?
check_eq "invalid regex exits 2" "$rc" "2"
check_contains "invalid regex names the pattern" "$err" "invalid pattern"

err=$(printf 'x\n' | drop -z 2>&1 >/dev/null)
rc=$?
check_eq "unknown option exits 2" "$rc" "2"
check_contains "unknown option is named" "$err" "unknown option"

# The same shell function must work again after the first call.
out1=$(printf 'alpha beta\n' | drop alpha)
out2=$(printf 'alpha beta\n' | drop beta)
check_eq "repeated calls keep working (first)" "$out1" ' beta'
check_eq "repeated calls keep working (second)" "$out2" 'alpha '

# UTF-8 text must pass through untouched apart from the removal.
out=$(printf 'todo 买牛奶\n' | drop 'todo ')
check_eq "UTF-8 text survives removal" "$out" '买牛奶'

# Line structure is preserved: removal may leave empty lines.
out=$(printf 'a\n\nb\n' | drop a)
check_eq "removal keeps the line count" "$(printf '\n\nb')" "$out"

# A missing trailing newline must stay missing.
out=$(printf 'a\nb' | drop a)
check_eq "no trailing newline is preserved" "$(printf '\nb')" "$out"
check_eq "the output still has one newline" \
    "$(printf 'a\nb' | drop a | wc -l | tr -d ' ')" '1'

# A zero-width regex must not loop or corrupt the line.
out=$(printf 'ab\n' | drop -r 'x*')
check_eq "zero-width regexes leave the line intact" "$out" 'ab'

printf '\n%d tests, %d failures\n' "$tests" "$failures"
[ "$failures" -eq 0 ]
