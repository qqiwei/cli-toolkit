#!/usr/bin/env bash
# Tests for highlight.sh.  Run with either bash or zsh:
#   bash tests/test_highlight.sh
#   zsh  tests/test_highlight.sh

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
. "$ROOT/highlight.sh"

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
        printf '  expected: %s\n  actual:   %s\n' "$2" "$3" >&2
    fi
}

check_contains() { # label haystack needle
    case "$2" in
        *"$3"*) ok "$1" ;;
        *)
            not_ok "$1"
            printf '  expected to contain: %s\n  in: %s\n' "$3" "$2" >&2
            ;;
    esac
}

check_not_contains() { # label haystack needle
    case "$2" in
        *"$3"*)
            not_ok "$1"
            printf '  expected not to contain: %s\n  in: %s\n' "$3" "$2" >&2
            ;;
        *) ok "$1" ;;
    esac
}

strip_ansi() {
    perl -pe 's/\e\[[0-9;]*m//g'
}

# Deterministic colors: three foreground/background pairs.
export H_COLORS_FG='\033[31m,\033[32m,\033[34m'
export H_COLORS_BG='\033[41m,\033[42m,\033[44m'
C1=$'\033[31m\033[41m'
C2=$'\033[32m\033[42m'
C3=$'\033[34m\033[44m'
R=$'\033[0m'

out=$(printf 'hello world\n' | highlight world)
check_contains "single pattern is highlighted" "$out" "${C1}world${R}"
check_eq "text outside the match is untouched" \
    "$(printf '%s\n' "$out" | strip_ansi)" "hello world"

out=$(printf 'foo bar\n' | highlight foo bar)
check_contains "first pattern gets the first color" "$out" "${C1}foo${R}"
check_contains "second pattern gets the second color" "$out" "${C2}bar${R}"

out=$(printf 'ERROR error\n' | highlight error)
check_contains "matching is case-sensitive by default" "$out" "${C1}error${R}"
check_not_contains "default matching rejects the other case" "$out" "${C1}ERROR${R}"

out=$(printf 'ERROR error\n' | highlight -i error)
check_contains "-i ignores case" "$out" "${C1}ERROR${R}"
check_contains "-i ignores case (2)" "$out" "${C1}error${R}"

out=$(printf 'a.b axb\n' | highlight 'a.b')
check_contains "patterns are literal by default" "$out" "${C1}a.b${R}"
check_not_contains "literal default does not treat dot as a wildcard" "$out" "${C1}axb${R}"

out=$(printf 'axb\n' | highlight -r 'a.b')
check_contains "-r enables regular expressions" "$out" "${C1}axb${R}"

out=$(printf 'error errors preerror\n' | highlight error)
check_contains "substring matching is the default" "$out" "${C1}error${R}"
check_contains "substring matching reaches inside a longer word" "$out" "${C1}error${R}s"
check_contains "substring matching reaches the end of a word" "$out" "pre${C1}error${R}"

out=$(printf 'error errors preerror\n' | highlight -w error)
check_contains "-w matches a standalone word" "$out" "${C1}error${R}"
check_not_contains "-w rejects a word prefix" "$out" "${C1}errors${R}"
check_not_contains "-w rejects a word suffix" "$out" "${C1}preerror${R}"

out=$(printf 'a.b xa.b a.bx\n' | highlight 'a.b')
check_contains "substring matching handles punctuation" "$out" "${C1}a.b${R}"
check_contains "substring matching handles a hidden prefix" "$out" "x${C1}a.b${R}"
check_contains "substring matching handles a hidden suffix" "$out" "${C1}a.b${R}x"

out=$(printf 'a.b xa.b a.bx\n' | highlight -w 'a.b')
check_contains "-w handles punctuation as a whole word" "$out" "${C1}a.b${R}"
check_not_contains "-w rejects a hidden prefix" "$out" "x${C1}a.b${R}"
check_not_contains "-w rejects a hidden suffix" "$out" "${C1}a.b${R}x"

out=$(printf 'ERROR error errors\n' | highlight -w error)
check_contains "-w is case-sensitive by default" "$out" "${C1}error${R}"
check_not_contains "-w rejects the other case" "$out" "${C1}ERROR${R}"
check_not_contains "-w rejects longer words" "$out" "${C1}errors${R}"

out=$(printf 'ERROR error errors\n' | highlight -wi error)
check_contains "-wi ignores case" "$out" "${C1}ERROR${R}"
check_contains "-wi ignores case (2)" "$out" "${C1}error${R}"
check_not_contains "-wi still requires whole words" "$out" "${C1}errors${R}"

out=$(printf 'cat cats dog dogma\n' | highlight -wr 'cat|dog')
check_contains "-wr combines regex and whole words" "$out" "${C1}cat${R}"
check_contains "-wr combines regex and whole words (2)" "$out" "${C1}dog${R}"
check_not_contains "-wr rejects longer words" "$out" "${C1}cats${R}"

out=$(printf 'abcd\n' | highlight -r 'b|d')
check_contains "regex matches inside words by default" "$out" "${C1}b${R}"
check_contains "regex matches every occurrence inside words" "$out" "${C1}d${R}"

out=$(printf 'cat cats\n' | highlight -rw 'cat|dog')
check_contains "grouped flags work (-rw)" "$out" "${C1}cat${R}"
check_not_contains "grouped flags work (-rw, whole word)" "$out" "${C1}cats${R}"

out=$(printf -- '-l\n' | highlight -- -l)
check_contains "-- passes patterns that start with a dash" "$out" "${C1}-l${R}"

out=$(printf 'cat dog\n' | highlight -r 'cat|dog')
check_contains "alternation inside one regex works" "$out" "${C1}cat${R}"
check_contains "alternation matches every word" "$out" "${C1}dog${R}"

out=$(printf 'one two three\n' | highlight one three)
plain=$(printf '%s\n' "$out" | strip_ansi)
check_eq "multiple highlights preserve the rest of the line" "$plain" "one two three"

# The same shell function must work again after the first call.
out1=$(printf 'alpha\n' | highlight alpha)
out2=$(printf 'beta\n' | highlight beta)
check_contains "repeated calls keep working (first)" "$out1" "${C1}alpha${R}"
check_contains "repeated calls keep working (second)" "$out2" "${C1}beta${R}"

out=$(printf 'a b c d\n' | highlight a b c d)
rc=$?
check_eq "more patterns than colors still succeed" "$rc" "0"
check_contains "the palette restarts for the fourth pattern" "$out" "${C1}d${R}"
out=$(printf 'a b c d e\n' | highlight a b c d e)
check_contains "the palette keeps cycling" "$out" "${C2}e${R}"

err=$(printf 'x\n' | highlight 2>&1 >/dev/null)
rc=$?
check_eq "no patterns exits 2" "$rc" "2"
check_contains "no patterns prints usage" "$err" "usage:"

err=$(printf 'x\n' | highlight -r '[' 2>&1 >/dev/null)
rc=$?
check_eq "invalid regex exits 2" "$rc" "2"
check_contains "invalid regex names the pattern" "$err" "invalid pattern"

saved_fg=$H_COLORS_FG
saved_bg=$H_COLORS_BG

H_COLORS_FG='\033[31m,\033[32m'
H_COLORS_BG='\033[41m'
err=$(printf 'x\n' | highlight x 2>&1 >/dev/null)
rc=$?
check_eq "unequal FG/BG lists exit 1" "$rc" "1"
check_contains "unequal FG/BG lists explain the mismatch" "$err" "H_COLORS_BG has 1"

H_COLORS_FG='\033[35m'
unset H_COLORS_BG
out=$(printf 'x\n' | highlight x)
check_contains "foreground-only configuration works" "$out" $'\033[35mx'"$R"

unset H_COLORS_FG
unset H_COLORS_BG
out=$(printf 'x\n' | highlight x)
D1=$'\033[0;38;5;255m\033[48;5;24m'
check_contains "default palette uses the first dark pair" "$out" "${D1}x${R}"

out=$(printf 'a b c d\n' | highlight a b c d)
D4=$'\033[0;38;5;232m\033[48;5;179m'
check_contains "default palette keeps FG/BG pairs aligned" "$out" "${D4}d${R}"

H_COLORS_FG=$saved_fg
H_COLORS_BG=$saved_bg

out=$(highlight -h)
rc=$?
check_eq "-h exits 0" "$rc" "0"
check_contains "-h prints usage" "$out" "usage:"

# Help is plain when piped, colored with CLICOLOR_FORCE, plain with NO_COLOR.
check_not_contains "piped help has no ANSI colors" "$out" $'\033['
out=$(CLICOLOR_FORCE=1 highlight -h)
check_contains "CLICOLOR_FORCE colors the usage line" "$out" $'\033[1;34musage:'
check_contains "CLICOLOR_FORCE colors the flags" "$out" $'\033[1;32m-i'
check_contains "CLICOLOR_FORCE colors the metavar" "$out" $'\033[1;33mPATTERN...'
check_eq "colors do not change the help text" \
    "$(printf '%s\n' "$out" | strip_ansi)" \
    "$(highlight -h)"
out=$(NO_COLOR=1 CLICOLOR_FORCE=1 highlight -h)
check_not_contains "NO_COLOR wins over CLICOLOR_FORCE" "$out" $'\033['

out=$(highlight --version)
check_contains "--version prints the version" "$out" "highlight 0.1.0"

printf '\n%d tests, %d failures\n' "$tests" "$failures"
[ "$failures" -eq 0 ]
