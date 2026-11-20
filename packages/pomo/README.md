# pomo

**English** | [简体中文](README.zh-CN.md)

A command-line **pomodoro timer**: fixed-length sessions, background timing,
click-to-dismiss desktop popups, sqlite bookkeeping, and statistics by
tag / state / hour of day. It also has an open-ended `-f/--flow` mode for
Flowtime-style sessions. The UI is English by default; `--lang zh` switches it
to Chinese.

- Python 3.11+; the only dependency is `argcomplete` (completion only — if it
  cannot be imported, completion silently turns off and everything else works)
- Data stays in a local sqlite file; it is never committed or uploaded

```
$ pomo 25 -t study -m "read chapter 3"
✓ pomo started
  target    25m
  ends at   2026-11-15 13:30:00
  tag       study
  mark      read chapter 3
  pid       22504 (background timer; a popup asks for a click when it finishes)
```

## Installation (users)

The **distribution name** on PyPI is `pomo-timer` (the name `pomo` is taken);
the **command** is still `pomo`:

```sh
pipx install --include-deps pomo-timer   # --include-deps also exposes argcomplete's completion helper
uv tool install --with-executables-from argcomplete pomo-timer
pip install --user pomo-timer    # or pip; console scripts go to ~/.local/bin
```

Once installed, `pomo` is on your `PATH` (pipx / pip put it in their bin
directory, usually `~/.local/bin`).

> Completion is **optional**: everything works without it. For TAB completion,
> register it once in your shell config — see
> [Shell completion](#shell-completion-optional-one-time-setup).
> **The installer cannot do this for you.**

```sh
pomo 25                  # start a 25-minute pomo (row first, then a background timer)
pomo                     # running pomo/flow + today's records
pomo -l                  # last week, grouped by tag
pomo -l 2,s,f            # two weeks, grouped by state, including unfinished tasks
```

Upgrade / uninstall (**your data is kept**):

```sh
pipx upgrade pomo-timer
pipx uninstall pomo-timer
```

## Configuration (users)

There is no config file, only three environment variables (put them in your
shell rc, e.g. `~/.zshrc` / `~/.bashrc`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `POMO_LANG` | `en` | UI language: `en` / `zh`; `--lang` wins |
| `POMO_DB` | see below | full path of the sqlite file (highest priority) |
| `POMO_DATA_DIR` | see below | data directory for `pomo.db` and `pomo.log` |

Default database locations:

- macOS: `~/Library/Application Support/pomo/pomo.db`
- Linux: `$XDG_DATA_HOME/pomo/pomo.db` (usually `~/.local/share/pomo/pomo.db`)

```sh
export POMO_LANG=zh                                  # Chinese UI
export POMO_DB="$HOME/pomo/work.db"                  # separate databases, e.g. work/personal
pomo --db-path                                       # which file is in use?
```

Popup dependencies: macOS uses the built-in `osascript` (nothing to install);
Linux needs a notification service (`notify-send` from libnotify) or `zenity`
as a fallback. If neither is available the pomo still runs and is recorded;
only the reminder degrades to a log line.

## Shell completion (optional, one-time setup)

`argcomplete` is installed with the package, but **a Python installer cannot
change your shell configuration**: `pipx install` only puts `pomo` in `bin`,
while TAB completion must be registered when each interactive shell starts.
So, in addition to installing, every user does these three steps (once):

**1. Expose argcomplete's registration command at install time**

```sh
pipx install --include-deps pomo-timer                 # pipx
uv tool install --with-executables-from argcomplete pomo-timer
pip install --user pomo-timer                          # pip --user exposes it by default
```

(`register-python-argcomplete` is not pomo code; it ships with argcomplete. It
does not complete anything itself — it prints a shell function and registers
`pomo` with the completion system. pipx / uv expose only the main package's
executables by default, hence the flags above.)

**2. Make sure it is on `PATH`**

```sh
command -v register-python-argcomplete
```

If that prints nothing, symlink it into a directory on `PATH` (the script's
shebang points at the venv that has `pomo`, so completion uses the same Python
and the same argcomplete):

```sh
ln -sf "$HOME/Library/Application Support/pipx/venvs/pomo-timer/bin/register-python-argcomplete" \
       ~/.local/bin/register-python-argcomplete
```

**3. Register it in your shell startup file**

zsh (`~/.zshrc`; with oh-my-zsh put this after `source $ZSH/oh-my-zsh.sh` so
`compinit` has already run):

```zsh
if command -v register-python-argcomplete >/dev/null 2>&1; then
  eval "$(register-python-argcomplete --shell zsh pomo)"
fi
```

bash (`~/.bashrc`):

```sh
if command -v register-python-argcomplete >/dev/null 2>&1; then
  eval "$(register-python-argcomplete pomo)"
fi
```

fish (no rc edit needed; fish loads this directory automatically):

```sh
mkdir -p ~/.config/fish/completions
register-python-argcomplete --shell fish pomo > ~/.config/fish/completions/pomo.fish
```

Reopen your terminal (or `exec zsh` / `exec bash`) and verify:

```sh
pomo -s <TAB>        # workday / weekend / holiday / vacation
pomo --lang <TAB>    # en / zh
```

Note: completion requires `pomo` to be an installed executable; running
`./bin/pomo` straight from the source tree is not seen by the shell as the
`pomo` command, so it has no completion.

What can be completed:

| Input | Suggestions |
| --- | --- |
| `pomo <TAB>` | common durations `25 / 50 / 90m / 1.5h / 1h30m ...` |
| `pomo -s <TAB>` | `workday / weekend / holiday / vacation` |
| `pomo -l <TAB>` | `2w / 1m / s / f / 2,s / 2,s,f ...`; after a comma only unused `s`/`f` |
| `pomo -t <TAB>` | tags already in the database |
| `pomo -m <TAB>` | recently used marks (up to 20) |

## Usage

| Command | Description |
| --- | --- |
| `pomo` | running pomo or flow (target / elapsed / tag / mark) + today's records |
| `pomo 25` | start a 25-minute pomo; minutes by default |
| `pomo 90m` / `pomo 1.5h` / `pomo 1h30m` | durations accept `h` / `m` right after the number |
| `pomo 25 -t study -m "read chapter 3"` | attach a tag and a mark |
| `pomo -f` / `pomo --flow` | start an open-ended flow; stop it with `pomo -k` |
| `pomo -k` | show the running session, then ask. A pomodoro uses `[y/N]`; a flow offers `y=complete`, `s=skip`, `N=cancel`. Completed flows store their actual minutes (`done = 1`); skipped flows and aborted pomodoros stay `done = 0` and are excluded from statistics and `days` |
| `pomo -l` | last week, grouped by tag |
| `pomo -l 2w` / `pomo -l 1m` | last 2 weeks / last month (`m` = month, `w` = week) |
| `pomo -l 2,s` | ranges >= 2 weeks also print the `days` hourly histogram, grouped by state |
| `pomo -l 2,s,f` | also list unfinished (`done = 0`) tasks; hidden by default |
| `pomo -s workday` | switch state: `workday` / `weekend` / `holiday` / `vacation` |
| `pomo -s` | show the current state and recent switches |
| `pomo --db-path` | print the sqlite path (for `sqlite3 "$(pomo --db-path)"`) |
| `pomo --lang zh` | switch the UI to Chinese (default is `en`; `POMO_LANG=zh` also works) |

### Timer behavior

* The database row is written **before** the timer starts; then a detached
  background process is forked, so you can close the terminal. A pomodoro
  stores its target duration; a flow starts with `mins = 0` and `flow = 1`.
* When a pomodoro reaches its target it shows a **modal** notification: macOS
  uses `osascript display dialog`, Linux uses
  `notify-send --wait --action=...` (the send-notify protocol); both require a
  click on OK. That click sets `done = 1`.
* `pomo -f` starts an **open-ended flow**: there is no target, no countdown and
  no popup. `pomo -k` then offers three choices: `y` completes the flow
  (actual minutes + `done = 1`), `s` skips it (actual minutes are kept for the
  record, but `done = 0` so it is not counted), and `N` cancels and keeps it
  running.
* Only one pomodoro or flow may run system-wide. Starting another prints the
  running one's mode, elapsed time, tag and mark (the same renderer is used by
  bare `pomo` and by `-k`).
* `pomo -k` shows the details, then asks in the terminal. For a pomodoro,
  `[y/N]` either aborts it (`done = 0`) or keeps it running. For a flow,
  `y` completes it, `s` skips it (`done = 0`), and `N` cancels. Enter, other
  input, or EOF (non-interactive / piped stdin) count as cancel.
* The background log sits next to the database (`pomo.log`); useful when
  debugging popups.

## Language

English by default. `--lang zh` switches one run; `POMO_LANG=zh` makes Chinese
the default (`--lang` still wins):

```sh
pomo --lang zh -l        # Chinese for this run
export POMO_LANG=zh      # Chinese from now on (put it in ~/.zshrc etc.)
export POMO_LANG=en      # back to English
```

`POMO_LANG` is a plain environment variable; there is no config file.
`detect_lang()` in `pomo/i18n.py` reads it, the parent process passes it to the
detached timer, and `--lang` overrides it. Priority:
`--lang` > `POMO_LANG` > `en`.

All strings live in the `MESSAGES` dictionary in `pomo/i18n.py` (`en` / `zh`
with identical keys); there are no hard-coded Chinese strings elsewhere in the
code. The detached timer inherits the language, so popup and log use the same
one. Adding a language means adding one table and listing it in `LANGUAGES`.

## Data

The database is **not part of the repository** (`.gitignore` ignores `*.db`).

* macOS: `~/Library/Application Support/pomo/pomo.db`
* Linux: `$XDG_DATA_HOME/pomo/pomo.db` (usually `~/.local/share/pomo/pomo.db`)
* Override: `POMO_DB=/some/where/pomo.db pomo 25`

Schema:

```sql
-- one row per session (written before timing starts)
CREATE TABLE pomos (
  id        TEXT PRIMARY KEY,   -- uuid, easy to look up / delete
  at        TEXT NOT NULL,      -- start time
  mins      REAL NOT NULL,      -- target for a pomo, actual minutes for a closed flow (done or skipped)
  tag       TEXT,
  mark      TEXT,
  done      INTEGER NOT NULL DEFAULT 0,   -- 1 after the popup click or completing a flow
  flow      INTEGER NOT NULL DEFAULT 0,   -- 1 for an open-ended flow
  days_done INTEGER NOT NULL DEFAULT 0    -- 1 once folded into the days table
);

-- per-day activity: minutes inside each natural hour, 0-24
CREATE TABLE days (
  day     TEXT NOT NULL,   -- YYYY-MM-DD (local time)
  hour    INTEGER NOT NULL,
  minutes REAL NOT NULL DEFAULT 0,
  PRIMARY KEY (day, hour)
);

-- state switches
CREATE TABLE states (
  at    TEXT PRIMARY KEY,
  state TEXT NOT NULL      -- workday / weekend / holiday / vacation
);

-- metadata (running id / pid, ...)
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
```

### How the `days` table is built

Every `pomo -l` folds each completed record with `days_done = 0` into `days`:
the minutes are **split linearly across natural hours** (crossing an hour
boundary or midnight splits into adjacent buckets), then the row is marked
`days_done = 1`. The per-row flag guarantees each record is counted once.

This flag matters for flows: a flow can start before other records and finish
much later, so completion order is not the same as start order. Old databases
are migrated automatically; the previous cursor is converted into the flag.

A skipped flow keeps its real minutes in `mins` so today/unfinished views can
show them, but `done = 0` keeps it out of the summary and out of `days`
(`days_done` stays 0).

### Inspecting / editing the database directly

```sh
# database path (macOS default ~/Library/Application Support/pomo/pomo.db)
pomo --db-path

# interactive shell
sqlite3 "$(pomo --db-path)"

# one-shot query
sqlite3 -header -column "$(pomo --db-path)" "SELECT * FROM pomos ORDER BY at DESC LIMIT 10;"
```

Useful: `.tables`, `.schema pomos`, `.headers on`, `.mode column`, `.quit`.

Deleting records (back up first: `cp "$(pomo --db-path)" ~/pomo-backup.db`):

```sql
-- delete one row (find the id in the pomos table)
DELETE FROM pomos WHERE id = '07ae5830-e0fa-47fd-a57d-917c18bc5c10';

-- delete everything unfinished (including the running one; prefer pomo -k first)
DELETE FROM pomos WHERE done = 0;
```

Note: `days` is an incremental rollup; deleting from `pomos` does not subtract
from it. Rebuild it after such edits:

```sql
DELETE FROM days;
UPDATE pomos SET days_done = 0 WHERE done = 1;
```

The next `pomo -l` re-splits every completed record into `days`. When editing
`states` by hand, keep time order (`at` is the primary key).

### What the statistics count

* Only `done = 1` records are counted. A completed flow contributes its actual
  minutes; a skipped flow and a pomodoro aborted with `-k` stay `done = 0` and
  are excluded from the summary and from `days`.
* `-l` hides unfinished sessions by default; `f` (e.g. `pomo -l 2,s,f`) lists
  the `done = 0` records after the summary, including a running flow or a flow
  that was never stopped. They are not counted in the tag/state summary or in
  `days`.
* The initial state is `vacation`; `-s` is blocked while a pomo or flow is running.
  Switching to the state that is already active is a no-op and writes nothing
  to `states`.
* `-l` groups by tag by default; `s` switches to state (the state at the
  record's start time). Stopped flows are included like any other completed
  session; they have no fixed target.
* Ranges >= 2 weeks also print the `days` histogram: hourly by default, or
  "hour x state" with `s`.

## Development from source

```sh
git clone git@github.com:qqiwei/cli-toolkit.git
cd cli-toolkit/packages/pomo

# editable install (live edits, completion works too)
pipx install --include-deps --editable .
# or a plain venv:
# python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"

python3 -m unittest discover -s tests -v
```

No install needed either: `./bin/pomo 25` adds the repo root to `PYTHONPATH`;
it just has no shell completion.

Layout:

```
pomo/
  cli.py        argument parsing and command flows
  completion.py shell completion (argcomplete)
  i18n.py       en/zh message tables (the only Chinese strings in the code)
  duration.py   duration parsing (25 / 90m / 1.5h / 1h30m)
  session.py    single-instance check, background control, flow stop, rendering
  timer.py      background runner (_run): pomodoro popup or flow wait
  notify.py     cross-platform blocking notifications
  stats.py      lookup stats, incremental days table, state machine
  db.py         sqlite schema, paths and metadata
```

The version lives in `pyproject.toml` (`version = "0.2.0"`); at runtime
`pomo/__init__.py` reads it via `importlib.metadata.version("pomo-timer")` and
falls back to the same literal when running from a source checkout.

## Releasing (maintainers)

The PyPI distribution is `pomo-timer`; the command is `pomo`. Two steps:
build and check locally, then push a `v*` tag so GitHub Actions publishes with
trusted publishing.

```sh
# 0. bump the version (pyproject.toml and the fallback in pomo/__init__.py)
# 1. build
python3 -m pip install build twine
rm -rf dist/
python3 -m build
python3 -m twine check dist/*

# 2. optional but recommended: verify on TestPyPI first
python3 -m twine upload --repository testpypi dist/*
pipx install --index-url https://test.pypi.org/simple/ pomo-timer

# 3. tag and push; the workflow runs tests -> build -> twine check -> PyPI
git tag pomo-v0.2.0
git push origin main --tags
```

What `.github/workflows/publish-pomo.yml` does:

* `main` and pull requests: run the unit tests on Python 3.11 / 3.13 / 3.14,
  build, `twine check`, and install the wheel in a clean venv as a smoke test;
* `v*` tags: additionally run `pypa/gh-action-pypi-publish` (OIDC trusted
  publishing, no token in secrets). Before the first release, bind
  `qqiwei/cli-toolkit`, workflow `publish-pomo.yml`, and environment `pypi`
  on PyPI's *Publishing* page.

Manual release (without CI): replace the last step with
`python3 -m twine upload dist/*`, authenticating via `~/.pypirc` or
`TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-...`.
