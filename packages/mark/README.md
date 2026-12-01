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
mark                           # fuzzy-pick and copy; Ctrl-D/Ctrl-E twice: delete/edit; Ctrl-V: invert
mark -l                        # list marks, newest first
mark -l PATTERN                # list only marks containing PATTERN
mark -d                        # delete repeatedly; Esc quits
mark -d PATTERN                # delete every mark containing PATTERN
mark -e                        # edit repeatedly; Esc quits
mark -e OLD NEW                # replace OLD with NEW in every mark
mark -p                        # print where the mark file lives
mark -p PATH                   # copy marks there and use PATH from now on
mark -L                        # print the mark limit (default: 200)
mark -L NUM                    # keep at most NUM marks
mark -v                        # print the version
mark -h                        # help plus dependency status
mark -- -l                     # record a line that starts with a dash
```

Notes:

- Arguments are joined with single spaces: `mark buy milk` records `buy milk`.
- A newline inside one argument becomes several marks:
  `mark "$(pbpaste)"` records each pasted line separately.
- Recording an existing line moves it to the newest position instead of
  creating a duplicate.
- `mark -l PATTERN` filters the list by a literal substring, keeping the
  newest-first order. It prints nothing and exits 0 when no mark matches; an
  empty pattern is rejected.
- `mark -d` stays open after each deletion (and keeps the current fzf query and
  cursor position), so several marks can be removed in a row; press Esc to stop.
  If the list becomes empty it exits by itself.
- `mark -d PATTERN` skips the picker and deletes every mark that contains
  `PATTERN` as a literal substring. An empty pattern is rejected.
- `mark -e` picks a line the same way, then re-opens fzf with that text
  pre-filled in the prompt: edit it in place, press Enter to save, or Esc to
  cancel. After a save the picker re-opens with the current query and the
  cursor on the edited mark, so several marks can be edited in a row; press Esc
  to stop. Editing a line into text that already exists drops the older
  duplicate; an empty line is rejected and nothing changes.
- `mark -e OLD NEW` skips the picker and replaces every literal occurrence of
  `OLD` with `NEW` in every mark. If the result creates a duplicate, the newer
  copy is kept; if `NEW` is empty, lines that become empty are removed. An
  empty `OLD` is rejected.
- `mark -p PATH` copies the current mark file to `PATH` and remembers it as
  the new location. If `PATH` already exists, a newer destination is refused;
  an older destination asks `[y/N]` before overwriting. If the current file
  does not exist yet, no copy is made: a missing `PATH` is created empty, while
  an existing `PATH` is simply adopted. `MARK_FILE` still overrides the saved
  path, so unset it before using `-p PATH`.
- `mark -h` prints the normal help and then checks this machine for Python,
  `fzf`, clipboard tools and `readline`; the `fzf` line also says whether
  `readline` is available as the non-fzf fallback.
- While picking with plain `mark`, Tab toggles the current mark and moves down
  one line (fzf multi-select); Enter then copies every selected mark, joined
  with newlines. Ctrl-D twice deletes every selected mark (or just the focused
  one when nothing is selected); Ctrl-E twice edits the focused mark.
- Ctrl-V toggles inverse matching for the current query: each word gets fzf's
  `!` prefix, so rows that contain it are hidden (like `grep -v`). Press Ctrl-V
  again to restore the normal query. The same key works in the `-d` / `-e`
  pickers.
- The list keeps at most 200 marks by default. `mark -L NUM` changes the limit,
  trims the current list immediately and remembers it; `mark -L` prints the
  current value. Additions keep only the newest NUM marks. `NUM` must be a
  positive number, and `-L` cannot be combined with other flags.
- While picking with plain `mark`, press Ctrl-D twice to delete the selected
  mark or Ctrl-E twice to edit it. The first press turns the prompt into
  `delete?> ` / `edit?> ` and shows `delete> <text>` / `edit> <text>` in
  the header; the second press on the same item performs the action. The picker
  reopens afterwards, so you can keep browsing or delete several marks; Esc /
  Ctrl-C still cancels. (Ctrl-M is not used for edit because it is the same
  key as Enter in a terminal.)
- When `mark` is cancelled (Esc / Ctrl-C) it exits with status 130.
- Running `mark` with no arguments and an empty list prints a hint and exits 1.

## Storage

One mark per line, UTF-8, newest last. The file is created with mode `0600`
and lives outside the repository:

| Platform | Default path |
| --- | --- |
| macOS | `~/Library/Application Support/mark/marks.txt` |
| Linux / others | `$XDG_DATA_HOME/mark/marks.txt` (usually `~/.local/share/mark/marks.txt`) |

After `mark -p PATH`, the chosen path is saved in a `path` file next to the
default `marks.txt` (for example
`~/Library/Application Support/mark/path`); `mark -L NUM` stores the limit in a
`limit` file there too. Delete the `path` file to return to the default
location. `MARK_FILE` takes precedence over the saved path.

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
  picker.py     shared fzf picker (Tab multi-select, Ctrl-D/Ctrl-E helper, Ctrl-V invert)
mark            source launcher (adds the repo root to sys.path)
```

The tests set `MARK_FILE` to a temporary file, so they never touch your list.
`picker.py` is a copy of `packages/common/picker.py`; after editing the shared
file, run `make sync-picker` from the repository root.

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
git tag mark-v0.2.0
git push origin main --tags
```

Before the first release, add a pending publisher on PyPI: project
`mark-stash`, owner `qqiwei`, repository `cli-toolkit`,
workflow `publish.yml`, environment `pypi`.

## License

MIT — see [LICENSE](LICENSE).
