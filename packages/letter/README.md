# letter

**English** | [简体中文](README.zh-CN.md)

Two tiny shell functions that convert text to all uppercase or all lowercase,
whether the text arrives as arguments or through a pipe. Case mapping is
Unicode-aware, so `café` becomes `CAFÉ` instead of `CAFé`.

```
$ echo 'Hello World' | to_upper
HELLO WORLD

$ to_lower 'Hello World'
hello world
```

## Why

`tr` is fine for ASCII, but it is byte- and locale-oriented: on many systems it
leaves accented characters alone or mangles multibyte text. `letter` uses
Perl's Unicode-aware case mapping, so it behaves the same on macOS and Linux,
in both bash and zsh.

## Requirements

- bash or zsh
- Perl 5 (preinstalled on macOS and most Linux distributions)

## Installation

Clone the repository and source `letter_cases.sh` from your shell rc:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/letter/letter_cases.sh' >> ~/.zshrc
exec zsh
```

For bash, append the same line to `~/.bashrc` and start a new shell. The
[`highlight`](../highlight/README.md) and [`drop`](../drop/README.md) functions
can be sourced alongside it.

## Usage

```
usage: to_upper [--help] [--] [TEXT...]
       to_lower [--help] [--] [TEXT...]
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

## Notes

- Case mapping is Unicode-aware: `to_upper 'café straße'` prints
  `CAFÉ STRASSE`.
- Every line is converted independently. Blank lines, the line count and the
  presence or absence of a final newline are preserved.
- Arguments take precedence over stdin. With neither, the usage is printed and
  the exit status is 2; piping empty input is fine and produces empty output.
- `--` ends option parsing: `to_upper -- -l` converts the literal `-l`.
- `--help` is colorized on a terminal; `NO_COLOR` disables the colors and
  `CLICOLOR_FORCE=1` forces them even in a pipe.
- Exit codes: `0` success, `1` runtime error (for example Perl is missing),
  `2` usage error.

## How it works

A shared `_letter_main` parses the flags, then hands the text to a one-line
Perl program (`perl -CSD -pe '$_ = uc'` or `lc`) that decodes stdin as UTF-8
and writes UTF-8 back. Arguments are printed into the same pipeline, so both
paths share the same case mapping.

## Development

```sh
bash tests/test_letter_cases.sh
zsh  tests/test_letter_cases.sh
```

The tests cover argument and stdin input, multi-line and missing-newline
preservation, Unicode case mapping, option parsing, colored help and error
handling. CI runs both shells on Ubuntu.

## License

MIT - see [LICENSE](LICENSE).
