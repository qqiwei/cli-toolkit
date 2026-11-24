# drop

**English** | [简体中文](README.zh-CN.md)

A tiny shell function that removes patterns from piped, multi-line output. It is
the mirror image of [`highlight`](../highlight/README.md): instead of coloring
matches, it deletes them.

```
$ mark -l | grep todo | grep bbll
todo bbll tv buy milk
todo bbll tv call mom
todo bbll tv water the plants

$ mark -l | grep todo | grep bbll | drop 'todo bbll tv '
buy milk
call mom
water the plants
```

## Why

`grep` is good at selecting lines, but it cannot strip a repeated tag prefix
from the lines it keeps. `sed` can, yet quoting the pattern correctly every
time is tedious. `drop` takes the pattern as an ordinary shell argument, reads
stdin line by line, and removes it from every line.

## Requirements

- bash or zsh
- Perl 5 (preinstalled on macOS and most Linux distributions)

## Installation

Clone the repository and source `drop.sh` from your shell rc:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/drop/drop.sh' >> ~/.zshrc
exec zsh
```

For bash, append the same line to `~/.bashrc` and start a new shell. The
[`highlight`](../highlight/README.md) function can be sourced alongside it.

## Usage

```
YOUR_COMMAND | drop [-i] [-w] [-r] [-s] PATTERN...
  -i  ignore case (default: case-sensitive)
  -w  match whole words only (default: substring)
  -r  treat PATTERN as a Perl regular expression (default: literal)
  -s  squeeze runs of spaces/tabs after removing, and trim line ends
  -h  show help
```

Every `PATTERN` is removed wherever it occurs, on every line. Patterns are
literal substrings by default, so spaces are significant:

```sh
# Remove one exact prefix, including its trailing space.
mark -l | grep todo | grep bbll | drop 'todo bbll tv '

# Several patterns can be passed separately.
echo 'red green blue' | drop red blue

# Tokens removed separately leave extra spaces; -s cleans them up.
echo 'todo bbll tv buy milk' | drop -s todo bbll tv
# => buy milk

# Remove a whole word without touching longer words.
echo 'todo todolist' | drop -w todo
# =>  todolist

# Regular expressions work too.
echo 'error: timeout' | drop -r '^error: '

# Case-insensitive, whole-word removal.
echo 'TODO todolist' | drop -wi todo
```

## Notes

- Matching is case-sensitive and literal by default; `-i` and `-r` change that.
- Matching is substring-based by default; `-w` requires whole words, like
  `grep -w`: a match may not be preceded or followed by a word character.
  It combines with `-i` and `-r`.
- Quoting matters. `drop 'todo bbll tv '` removes that exact text; `drop todo
  bbll tv` removes three separate substrings and leaves their surrounding
  spaces. Use `-s` if you want the leftover whitespace cleaned up.
- Patterns are applied in order. A later pattern can match text that an
  earlier removal exposed.
- Each input line is processed independently. A line can become empty; the
  line count and the presence or absence of a final newline are preserved.
- `--` ends option parsing: `drop -- -l` removes the literal `-l`.
- `drop` reads from stdin, so calling it without a pipe prints the usage.
- `--help` is colorized on a terminal; `NO_COLOR` disables the colors and
  `CLICOLOR_FORCE=1` forces them even in a pipe.
- Exit codes: `0` success, `1` runtime error, `2` usage error (including an
  invalid regular expression).

## How it works

The shell function parses the flags, then passes the patterns and mode to a
small Perl program. Perl compiles each pattern once and removes every match
from each line, then optionally squeezes spaces and trims the line ends. Output
is flushed per line, so it also works with `tail -f`.

## Development

```sh
bash tests/test_drop.sh
zsh  tests/test_drop.sh
```

The tests cover literal removal, the motivating `mark` example, multiple
patterns, `-i`, `-w`, `-r`, `-s`, option parsing, line preservation, UTF-8 and
error handling. CI runs both shells on Ubuntu.

## License

MIT - see [LICENSE](LICENSE).
