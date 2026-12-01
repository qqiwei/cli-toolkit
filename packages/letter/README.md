# letter

**English** | [简体中文](README.zh-CN.md)

Three tiny shell functions: `to_upper` and `to_lower` convert text to all
uppercase or all lowercase (arguments or pipe), and `to_words` pulls the
Latin-script words out of the current clipboard. Case mapping is Unicode-aware,
so `café` becomes `CAFÉ` instead of `CAFé`.

```
$ echo 'Hello World' | to_upper
HELLO WORLD

$ to_lower 'Hello World'
hello world

$ to_words
Hello world this is one line
```

## Why

`tr` is fine for ASCII, but it is byte- and locale-oriented: on many systems it
leaves accented characters alone or mangles multibyte text. `letter` uses
Perl's Unicode-aware case mapping, so it behaves the same on macOS and Linux,
in both bash and zsh.

`to_words` covers the adjacent job: after copying a mixed Chinese/English
snippet, you often want just the Western words on one line, without the CJK
text, numbers or punctuation.

## Requirements

- bash or zsh
- Perl 5 (preinstalled on macOS and most Linux distributions)
- for `to_words`: a clipboard reader (`pbpaste` on macOS; `wl-paste`, `xclip`
  or `xsel` on Linux), or set `LETTER_PASTE` to any command that prints the
  clipboard

## Installation

Clone the repository and source `letter_cases.sh` from your shell rc:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/letter/letter_cases.sh' >> ~/.zshrc
exec zsh
```

For bash, append the same line to `~/.bashrc` and start a new shell. The
[`highlight`](../highlight/README.md) and [`drop`](../drop/README.md) functions
can be sourced alongside it.

## Usage

```
usage: to_upper [--help] [--] [TEXT...]
       to_lower [--help] [--] [TEXT...]
       to_words [--help] [-L NUM]
```

With `TEXT`, the arguments are joined with spaces and converted. Without it,
stdin is converted line by line:

```sh
to_upper 'Hello World'           # HELLO WORLD
to_lower 'Hello World'           # hello world

echo 'Hello World' | to_upper    # HELLO WORLD
printf 'One\nTwo\n' | to_lower   # one / two

# Text that starts with a dash goes after --.
to_upper -- -l                   # -L
```

`to_words` takes no arguments. It reads the current clipboard, replaces
newlines with spaces, drops everything that is not a Latin-script word, and
prints the words separated by single spaces:

```sh
# Clipboard: "Hello, 你好 world!\ndon't stop 123"
to_words                         # Hello world don't stop

# Keep only words with at least 5 letters.
to_words -L 5                    # Hello world don't
```

Accents are kept (`café`), and so are apostrophes and hyphens inside a word
(`don't`, `well-known`). Numbers, CJK text and punctuation are dropped.
`-L NUM` (or `--limit NUM`, `--limit=NUM`) drops words shorter than `NUM`
letters; `-L 0` keeps everything.

## Notes

- Case mapping is Unicode-aware: `to_upper 'café straße'` prints
  `CAFÉ STRASSE`.
- Every line is converted independently. Blank lines, the line count and the
  presence or absence of a final newline are preserved.
- Arguments take precedence over stdin. With neither, the usage is printed and
  the exit status is 2; piping empty input is fine and produces empty output.
- `to_words` always reads the clipboard; it does not take text arguments. An
  empty clipboard prints nothing and exits 0. `-L`/`--limit` filters by word
  length and must be followed by a non-negative number. Set `LETTER_PASTE` to
  a command that prints the clipboard to override the reader (useful in
  tests).
- `--` ends option parsing: `to_upper -- -l` converts the literal `-l`.
- `--help` is colorized on a terminal; `NO_COLOR` disables the colors and
  `CLICOLOR_FORCE=1` forces them even in a pipe.
- Exit codes: `0` success, `1` runtime error (for example Perl or a clipboard
  reader is missing), `2` usage error.

## How it works

A shared `_letter_main` parses the flags, then hands the text to a one-line
Perl program (`perl -CSD -pe '$_ = uc'` or `lc`) that decodes stdin as UTF-8
and writes UTF-8 back. Arguments are printed into the same pipeline, so both
paths share the same case mapping.

`to_words` reads the clipboard with `pbpaste` (macOS) or `wl-paste` / `xclip` /
`xsel` (Linux), replaces `\r?\n` with a space and matches `\p{Latin}` word runs
with a small Perl program, printing them joined by single spaces. The clipboard
reaches it exactly as copied, so multi-line entries keep their real newlines.

## Development

```sh
bash tests/test_letter_cases.sh
zsh  tests/test_letter_cases.sh
```

The tests cover argument and stdin input, multi-line and missing-newline
preservation, Unicode case mapping, clipboard word extraction, option parsing,
colored help and error handling. CI runs both shells on Ubuntu.

## License

MIT - see [LICENSE](LICENSE).
