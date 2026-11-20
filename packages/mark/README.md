# mark

**English** | [简体中文](README.zh-CN.md)

A tiny command-line "note here" list: record one-line snippets with
`mark <text>`, then run `mark` with no arguments to fuzzy-pick one and copy it
to the clipboard. No database, no dependencies — just a plain text file and
[`fzf`](https://github.com/junegunn/fzf).

```
$ mark https://example.com/read-later
$ mark ask Alice about the invoice
$ mark
  > ask Alice about the invoice          # fzf opens, type a few letters
ask Alice about the invoice              # Enter: copied to the clipboard
```

## Why

Sometimes you just need to park a URL, an address, an ID or a sentence for a
minute. `mark` keeps that list one keystroke away and copies the chosen line,
so it can be pasted anywhere.

## Requirements

- Python 3.11+
- `fzf` for the fuzzy picker (optional — without it you get a numbered list)
- a clipboard tool: `pbcopy` on macOS, `wl-copy` / `xclip` / `xsel` on Linux,
  `clip` on Windows. If none is found the chosen mark is simply printed.

## Installation

The PyPI distribution is `mark-stash`; the command is still `mark`:

```sh
pipx install mark-stash          # recommended: isolated environment
uv tool install mark-stash
pip install --user mark-stash
```

Upgrade / uninstall (your list is kept):

```sh
pipx upgrade mark-stash
pipx uninstall mark-stash
```

From a source checkout:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/mark
pipx install --editable .      # live edits, command available as `mark`
# or run it without installing:
./mark --version
```

## Usage

```sh
mark buy milk, eggs            # record a line
mark "https://example.com"     # quote spaces and shell characters
mark                           # fuzzy-pick and copy (Enter), cancel with Esc
mark -l                        # list marks, newest first
mark -d                        # delete repeatedly; Esc quits
mark -m                        # pick a mark and edit it; Enter saves, Esc cancels
mark --path                    # print where the mark file lives
mark -- -l                     # record a line that starts with a dash
```

Notes:

- Arguments are joined with single spaces: `mark buy milk` records `buy milk`.
- A newline inside one argument becomes several marks:
  `mark "$(pbpaste)"` records each pasted line separately.
- Recording an existing line moves it to the newest position instead of
  creating a duplicate.
- `mark -d` stays open after each deletion (and keeps the current fzf query),
  so several marks can be removed in a row; press Esc to stop. If the list
  becomes empty it exits by itself.
- `mark -m` picks a line the same way, then re-opens fzf with that text
  pre-filled in the prompt: edit it in place, press Enter to save, or Esc to
  cancel. Editing a line into text that already exists drops the older
  duplicate; an empty line is rejected and nothing changes.
- When `mark` is cancelled (Esc / Ctrl-C) it exits with status 130.
- Running `mark` with no arguments and an empty list prints a hint and exits 1.

## Storage

One mark per line, UTF-8, newest last. The file is created with mode `0600`
and lives outside the repository:

| Platform | Default path |
| --- | --- |
| macOS | `~/Library/Application Support/mark/marks.txt` |
| Linux / others | `$XDG_DATA_HOME/mark/marks.txt` (usually `~/.local/share/mark/marks.txt`) |

Because it is a plain text file you can edit it by hand, `grep` it, or sync it
with your notes. The repository ignores `*.txt`, so it can never be committed
by accident.

### Environment variables

| Variable | Meaning |
| --- | --- |
| `MARK_FILE` | Use another mark file (`~` is expanded) |
| `MARK_FZF` | Path or name of the picker to run instead of `fzf` |
| `MARK_PROMPT` | Picker prompt (default `mark> `) |

## Development

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/mark
pipx install --editable .
python3 -m unittest discover -s tests -v
```

Layout:

```
mark_cli/
  __init__.py   version lookup
  __main__.py   python -m mark_cli
  cli.py        storage, picker, clipboard and the argparse entry point
mark            source launcher (adds the repo root to sys.path)
```

The tests set `MARK_FILE` to a temporary file, so they never touch your list.

## Uninstall

```sh
pipx uninstall mark-stash
```

Optionally delete the list too:

```sh
rm -r ~/Library/Application\ Support/mark    # macOS
rm -r ~/.local/share/mark                    # Linux
```

## Releasing

The version lives in `pyproject.toml` (with a fallback in
`mark_cli/__init__.py`). Push a `v*` tag and the workflow runs the tests,
builds the sdist/wheel, checks the metadata and publishes with PyPI trusted
publishing (no API token needed):

```sh
git tag mark-v0.1.0
git push origin main --tags
```

Before the first release, add a pending publisher on PyPI: project
`mark-stash`, owner `qqiwei`, repository `cli-toolkit`,
workflow `publish-mark.yml`, environment `pypi`.

## License

MIT — see [LICENSE](LICENSE).
