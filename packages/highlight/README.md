# highlight

**English** | [简体中文](README.zh-CN.md)

A tiny shell function that highlights several patterns in piped output with a
dark, low-contrast palette. Inspired by
[hhighlighter](https://github.com/paoloantinori/hhighlighter), but it does not
need `ack`: a short Perl program scans each line once and wraps every match in
an ANSI color pair.

```
$ tail -f app.log | highlight -i error warn info
$ echo "abcdefghij" | highlight a b c
$ grep -i fail build.log | highlight 'org.apache.camel'
```

## Why

`grep --color` highlights one pattern. `highlight` handles any number of
patterns: when there are more patterns than palette entries, the colors are
reused from the start, so the rest of the output is still untouched. It works
well with `tail -f`: every line is flushed immediately.

## Requirements

- bash or zsh
- Perl 5 (preinstalled on macOS and most Linux distributions)
- a terminal with 256-color support

## Installation

Clone the repository and source `highlight.sh` from your shell rc:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/highlight/highlight.sh' >> ~/.zshrc
exec zsh
```

For bash, append the same line to `~/.bashrc` and start a new shell.

## Usage

```
YOUR_COMMAND | highlight [-i] [-w] [-r] PATTERN...
  -i  ignore case (default: case-sensitive)
  -w  match whole words only (default: substring)
  -r  treat PATTERN as a Perl regular expression (default: literal)
  -h  show help
```

Examples:

```sh
tail -f app.log | highlight -i error warn info
grep -i fail build.log | highlight 'org.apache.camel' timeout
echo 'abcabc' | highlight a b
echo 'error warn' | highlight -r 'error|warn'
echo 'error errors' | highlight error
echo 'error errors' | highlight -w error
```

Notes:

- Matching is case-sensitive by default; `-i` ignores case.
- Patterns are literal strings by default; `-r` enables Perl regular expressions.
- Matching is substring-based by default; `-w` requires whole words, like
  `grep -w`: a match may not be preceded or followed by a word character.
  It combines with `-i` and `-r`.
- At each position the first matching pattern wins, so list the most specific
  patterns first.
- `--` ends option parsing: `highlight -- -i` highlights the literal `-i`.
- `highlight` reads from stdin, so calling it without a pipe prints the usage.
- `--help` is colorized on a terminal; `NO_COLOR` disables the colors and
  `CLICOLOR_FORCE=1` forces them even in a pipe.
- Exit codes: `0` success, `1` configuration/runtime error, `2` usage error.

## Colors

The built-in palette is a set of eight foreground/background pairs:

| # | foreground | background | look |
| --- | --- | --- | --- |
| 1 | 255 | 24 | white on navy |
| 2 | 255 | 53 | white on deep purple |
| 3 | 255 | 23 | white on forest |
| 4 | 232 | 179 | black on sand |
| 5 | 255 | 95 | white on brown |
| 6 | 232 | 109 | black on slate |
| 7 | 255 | 60 | white on indigo |
| 8 | 232 | 174 | black on rose |

Override them with `H_COLORS_FG` and `H_COLORS_BG`. Both are comma-separated
lists of ANSI sequences; entry *i* of each list is combined into one color for
pattern *i*, and the palette wraps around when there are more patterns:

```sh
export H_COLORS_FG="\
\033[0;38;5;255m,\
\033[0;38;5;255m,\
\033[0;38;5;255m,\
\033[0;38;5;232m,\
\033[0;38;5;255m,\
\033[0;38;5;232m,\
\033[0;38;5;255m,\
\033[0;38;5;232m"

export H_COLORS_BG="\
\033[48;5;24m,\
\033[48;5;53m,\
\033[48;5;23m,\
\033[48;5;179m,\
\033[48;5;95m,\
\033[48;5;109m,\
\033[48;5;60m,\
\033[48;5;174m"
```

- The literal forms `\033`, `\e` and `\x1b` are all accepted.
- Set only `H_COLORS_FG` (or only `H_COLORS_BG`) to use that list alone,
  without pairing.
- When both are set they must have the same number of entries.
- Extra patterns reuse the palette from the beginning: pattern 9 uses color 1
  again with the default palette.

## How it works

The shell function parses the flags and colors, then passes the patterns to a
small Perl program. Perl reads stdin line by line and, at every character
position, tries the patterns in order at that exact position (`\G`). The first
match is emitted as `color + text + reset`, so a color never leaks past its
match. Output is flushed per line, which keeps `tail -f` responsive.

## Development

```sh
bash tests/test_highlight.sh
zsh  tests/test_highlight.sh
```

The tests use fixed colors and cover matching modes, flag parsing, the default
palette, error handling and repeated calls. CI runs both shells on Ubuntu.

## License

MIT - see [LICENSE](LICENSE).
