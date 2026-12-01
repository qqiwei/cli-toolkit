# clipboard

**English** | [简体中文](README.zh-CN.md)

An fzf-powered clipboard history for the command line. It keeps entries in a
plain JSON Lines file, captures the current clipboard, and lets you fuzzy-pick
one to copy back.

```sh
clipboard            # capture the current clipboard, pick history, copy
clipboard hello      # add hello and copy it
clipboard -l         # list history, newest first
```

The command is often aliased to `cb`:

```sh
alias cb=clipboard
```

## Why

System clipboard managers are graphical. `clipboard` gives you the same
idea in a terminal: every invocation captures the current clipboard, fzf
shows the history, and Enter copies the selected entry back. Multi-line text
is preserved exactly.

## Requirements

- Python 3.11+
- `fzf` for the fuzzy picker (optional; without it you get a numbered picker)
- a clipboard tool:
  - macOS: `pbcopy` / `pbpaste` (built in)
  - Linux: `wl-copy` / `wl-paste` (Wayland), or `xclip` / `xsel` (X11)
  - Windows: `clip` / PowerShell `Get-Clipboard`
- `readline` is optional and only used for single-line editing when fzf is absent

Without a clipboard writer, the selected text is printed instead. Without a
clipboard reader, `-c` and the automatic capture in the default picker are
skipped.

## Installation

From a source checkout:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/clipboard
pipx install --editable .      # command available as `clipboard`
# or run it without installing:
./clipboard --version
```

## Usage

```sh
clipboard                      # capture clipboard, pick and copy
clipboard TEXT...              # add text and copy it
clipboard -c                   # capture clipboard into history once
clipboard -c on                # start the background watcher
clipboard -c off               # stop the background watcher
clipboard -c state             # show whether the watcher is running
clipboard -l                   # list entries, newest first
clipboard -l PATTERN           # list entries containing PATTERN
clipboard -d                   # delete repeatedly; Esc quits
clipboard -d PATTERN           # delete every entry containing PATTERN
clipboard -e                   # edit repeatedly; Esc quits
clipboard -e OLD NEW           # replace OLD with NEW in every entry
clipboard -p                   # print the history path
clipboard -p PATH              # copy history there and use PATH from now on
clipboard -L                   # print the limits (default: 200 entries)
clipboard -L 50                # keep at most 50 entries
clipboard -L 50,198            # also ignore entries with a line over 198 chars
clipboard -L c198,r50          # the same, spelled out (c=columns, r=rows)
clipboard -v                   # print the version
clipboard -h                   # help plus dependency status
```

Arguments are joined with single spaces. A newline inside one argument stays
part of that one entry; clipboard text is not split into separate entries.

Notes:

- The default picker captures the current clipboard first. If it is empty, the
  existing history is shown unchanged.
- `clipboard -c` captures once. `clipboard -c on` starts a detached background
  watcher that polls the clipboard (every 0.5s by default) and appends each new
  value as one entry; `clipboard -c off` stops it; `clipboard -c state` reports
  whether it is running and its pid. The watcher keeps running after the shell
  exits, but is not started automatically at login — run `clipboard -c on` when
  you want it. The pid is kept in `watch.pid` next to the default history file.
- History keeps at most 200 entries by default; when a new entry is added the
  oldest ones beyond the limit are dropped. `clipboard -L LIMIT` changes the
  limits, trims the current history immediately when the row limit shrinks, and
  remembers them; `clipboard -L` prints them as `ROWS` or `ROWS,COLS`.
- `LIMIT` is either bare numbers, where the first is the row limit and the
  second the column limit (`200` or `200,198`), or lettered numbers, where
  `r` is rows and `c` is columns in any order (`c198,r200`). A limit you do not
  give keeps its stored value. Both must be positive numbers.
- The column limit is the longest accepted line: a new entry with a line wider
  than that is not recorded at all (nothing is truncated). Capturing and
  picking report this on stderr; the watcher skips it silently. Existing
  history is never re-checked or shortened. Entries that are only copied — for
  example `clipboard TEXT` — are still copied.
- Entries are deduplicated; adding or capturing an existing entry moves it to
  the newest position.
- `-l` prints one escaped line per entry, so multi-line entries appear as
  `line1\nline2`. This is also what fzf sees and searches.
- `-d PATTERN` and `-e OLD NEW` use literal substring matching.
- While picking, Tab toggles the current entry and moves down one line; Enter
  copies every selected entry, joined with newlines. Ctrl-D twice deletes every
  selected entry (or just the focused one when nothing is selected); Ctrl-E
  twice edits the focused entry. The first press shows `delete?> ` / `edit?> `
  and a `delete> <text>` / `edit> <text>` header; the second press confirms.
  The picker reopens after either action, keeping the query and putting the
  cursor back where it was: the row that slid into the deleted one's place, or
  the edited entry.
- Ctrl-V toggles inverse matching for the current query: each word gets fzf's
  `!` prefix, so rows that contain it are hidden (like `grep -v`). Press Ctrl-V
  again to restore the normal query. The same key works in the `-d` / `-e`
  pickers.
- Single-line entries are edited in the fzf prompt. Multi-line entries open
  `VISUAL` / `EDITOR` on a temporary file.
- `clipboard -p PATH` follows the same timestamp rules as `mark`: a newer
  destination is refused; an older one asks `[y/N]`.
- Esc / Ctrl-C exits with status 130; an empty history exits with status 1.

## Storage

Entries are stored as one JSON string per line, UTF-8, newest last. The file is
created with mode `0600` and lives outside the repository:

| Platform | Default path |
| --- | --- |
| macOS | `~/Library/Application Support/clipboard/history.jsonl` |
| Linux / others | `$XDG_DATA_HOME/clipboard/history.jsonl` (usually `~/.local/share/clipboard/history.jsonl`) |

After `clipboard -p PATH`, the chosen path is saved in a `path` file next to
the default `history.jsonl`; the limits from `clipboard -L LIMIT` are kept in a
`limit` file there too (one line: `ROWS` or `ROWS COLS`). `CLIPBOARD_FILE`
overrides the saved path.

### Environment variables

| Variable | Meaning |
| --- | --- |
| `CLIPBOARD_FILE` | Use another history file (`~` is expanded) |
| `CLIPBOARD_FZF` | Picker command instead of `fzf` |
| `CLIPBOARD_PROMPT` | Picker prompt (default `clipboard> `) |
| `CLIPBOARD_COPY` | Command used to write the clipboard |
| `CLIPBOARD_PASTE` | Command used to read the clipboard |
| `CLIPBOARD_POLL` | Watcher poll interval in seconds (default `0.5`) |
| `VISUAL` / `EDITOR` | Editor for multi-line entries |

## Development

```sh
cd packages/clipboard
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

Tests use fake clipboard and fzf commands, so they never touch the real
clipboard or history. The fzf picker lives in `picker.py`, a copy of
`packages/common/picker.py`; run `make sync-picker` from the repository root
after editing the shared file.

## Releasing

The version lives in `pyproject.toml` (with a fallback in
`clipboard_cli/__init__.py`). Push a `clipboard-v*` tag and the workflow runs
the tests, builds the sdist/wheel, checks the metadata and publishes with PyPI
trusted publishing (no API token needed):

```sh
git tag clipboard-v0.1.0
git push origin main --tags
```

Before the first release, add a pending publisher on PyPI: project
`clipboard-stash`, owner `qqiwei`, repository `cli-toolkit`,
workflow `publish.yml`, environment `pypi`.

## License

MIT — see [LICENSE](LICENSE).
