# pomo

**English** | [简体中文](README.zh-CN.md)

A command-line **pomodoro timer**: fixed-length sessions, background timing,
Done/Discard desktop popups, sqlite bookkeeping, and statistics by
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
pomo                     # running pomo/flow + recent records (settings status_days)
pomo -l                  # lookup_days window (default: last week), grouped by tag
pomo -c                  # fzf-pick a recent pomo and print/insert its command (see below)
pomo -l 2w,p             # fzf-pick from the last two weeks, searching tag/mark
pomo -l 2,s,f            # two weeks, grouped by state, including not-counted records
```

Upgrade / uninstall (**your data is kept**):

```sh
pipx upgrade pomo-timer
pipx uninstall pomo-timer
```

## Configuration (users)

There is no config file: behavior comes from three environment variables and
from the `settings` table inside the sqlite database (every tunable, no CLI flags).
Put the variables in your shell rc, e.g. `~/.zshrc` / `~/.bashrc`:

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

### Tunables in the `settings` table

Every knob is a row of the sqlite `settings` table. The defaults are inserted the
first time the database is opened (and restored if you delete a row), so the
settings are always visible and editable with plain sqlite3 — pomo does not
expose them as command line flags:

```sh
sqlite3 -header -column "$(pomo --db-path)" "SELECT key, value FROM settings ORDER BY key"
sqlite3 "$(pomo --db-path)" "UPDATE settings SET value = 3 WHERE key = 'status_days'"
```

| Key | Default / type / range | Meaning |
| --- | --- | --- |
| `status_days` | `1` / int / 1–366 | Calendar days of records listed by bare `pomo`, today included. `1` = today only; `3` = today plus the two previous days; days are printed newest first with no blank line between them. It reads `pomos` directly, so a record appears as soon as it ends, and a day with no records still gets a header. |
| `initial_state` | `vacation` / choice: `workday` `weekend` `holiday` `vacation` | State assumed before the first recorded `-s` switch. It is used by `pomo -s` (without a value) and by the `-l ...,s` grouping for sessions that started before any switch; invalid values fall back to `vacation`. |
| `lookup_days` | `7` / float days / 0.1–3650 | Default window of `pomo -l` when no range token is given, in days (7 = one week). An explicit `-l 2w` / `-l 1m` / `-l 2` still wins. |
| `command_days` | `7` / int days / 1–366 | Calendar days of sessions offered by `pomo -c`, today included. It only controls the picker window; the generated command does not depend on it. |
| `histogram_min_days` | `14` / float days / 0–3650 | Minimum `pomo -l` window for also printing the hourly `days` histogram (14 = two weeks). Lower it to get the histogram for shorter windows; it is fed by the lazy `days` rollup, which `pomo -l` refreshes before printing. |
| `lang` | `auto` / choice: `auto` `en` `zh` | UI language fallback. Precedence is `--lang` > `POMO_LANG` > this row > `en`; `auto` means no preference is stored. It is read read-only before argparse, so `--help` is already localized. |
| `max_duration_minutes` | `1440` / float minutes / 1–10080 | Longest accepted fixed-length session, in minutes (1440 = 24h; up to 10080 = one week). Longer input is rejected with an error naming the current limit. `-f` flows have no target and are not limited by it. |
| `poll_seconds` | `5` / float seconds / 0.1–3600 | Background runner poll granularity. A running flow checks the database this often to notice `-k`; a fixed pomo sleeps in chunks of at most this long so suspend/clock jumps are picked up, which also bounds how late the popup can fire. Smaller is more responsive but wakes more often. |
| `kill_grace_seconds` | `3` / float seconds / 0–60 | After `pomo -k` sends SIGTERM to the runner's process group, wait this long before SIGKILL. Larger gives the popup/notification more time to wind down; smaller returns faster. The recorded minutes are unaffected. |
| `label_width` | `10` / int terminal columns / 0–40 | Width of the label column in the running/started panels (`target`, `elapsed`, `remaining`, `tag`, ...); CJK counts as two columns. Too small makes values touch long labels (labels are never truncated). |
| `progress_bar_width` | `24` / int cells / 4–120 | Number of cells in the running pomo progress bar. Fixed-length pomos only (flows have no progress); the percentage next to it is unchanged. |
| `share_bar_width` | `18` / int cells / 4–120 | Number of cells in each row's share bar in the `pomo -l` summary; purely visual, percentages and totals are unchanged. |

The `Default / type / range` column mirrors the validation in `pomo/config.py`:
a missing, empty or non-numeric value falls back to the default, and numbers
outside the range are clamped.
`--lang` and `POMO_LANG` still win over the stored `lang`. Runtime state lives
separately in the `meta` table (`running_id` / `running_pid`); only one session
may run, and those rows disappear when it ends.

Example — show the last three days under bare `pomo`:

```sh
sqlite3 "$(pomo --db-path)" "UPDATE settings SET value = 3 WHERE key = 'status_days'"
pomo
```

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
| `pomo` | running pomo or flow (target / elapsed / tag / mark) + the last `status_days` days of records (default: today) |
| `pomo 25` | start a 25-minute pomo; minutes by default |
| `pomo 90m` / `pomo 1.5h` / `pomo 1h30m` | durations accept `h` / `m` right after the number |
| `pomo 25 -t study -m "read chapter 3"` | attach a tag and a mark |
| `pomo -t study` | update the running session's tag (no duration given) |
| `pomo -m "read chapter 3"` | update the running session's mark |
| `pomo -f` / `pomo --flow` | start an open-ended flow; stop it with `pomo -k` |
| `pomo -k` | show the running session, then ask `y=done` / `n=discard` / Enter=cancel. The row gets the actual elapsed minutes (rounded to the nearest whole minute); `y` counts it (`done = 1`), `n` keeps the record but excludes it (`done = 0`) |
| `pomo -c` | fzf-pick one session from the last `command_days` days and print the command that repeats it (`pomo -c` with the zsh wrapper below puts it on the line) |
| `pomo -l` | last `lookup_days` (default: one week), grouped by tag |
| `pomo -l 2w` / `pomo -l 1m` | last 2 weeks / last month (`m` = month, `w` = week) |
| `pomo -l 2,s` | ranges >= 2 weeks also print the `days` hourly histogram, grouped by state |
| `pomo -l 2,s,f` | also list not-counted (`done = 0`) records; hidden by default |
| `pomo -l 2w,p` | fzf-pick one record from the last two weeks; the query matches tag and mark only, and `s` has no effect. Enter prints the same `pomo ...` command as `-c` |
| `pomo -s workday` | switch state: `workday` / `weekend` / `holiday` / `vacation` |
| `pomo -s` | show the current state and recent switches |
| `pomo --db-path` | print the sqlite path (for `sqlite3 "$(pomo --db-path)"`) |
| `pomo --lang zh` | switch the UI to Chinese (default is `en`; `POMO_LANG=zh` also works) |

### Pick a past session (`pomo -c`, `pomo -l ...,p`)

`pomo -c` and `pomo -l ...,p` require `fzf` on `PATH`. `pomo -c` lists the sessions of the last
`command_days` calendar days (default 7). Enter turns the selected row into the command that repeats it:

```console
$ pomo -c
pomo 25 -t dev -m 'ai-search cli'
```

Esc / Ctrl-C cancels. A running flow (no minutes recorded yet) becomes
`pomo -f ...`; rows with `done = 0` (running, discarded or never stopped) keep
their recorded minutes. Quotes and spaces are shell-safe.

`pomo -l <range>,p` is the range-scoped variant: it uses the `-l` window
(default `lookup_days`) instead of `command_days`, and its fzf query matches
**tag and mark only**. `s` (group by state) and `f` have no effect in this
mode; Enter prints the same kind of command.

A program cannot write into its parent shell's input buffer, so on its own
`pomo -c` (and `pomo -l ...,p`) only prints the command. To make it **put the command on the line**
for editing, add this wrapper to `~/.zshrc` (after the completion block) and
start a new shell:

```zsh
_pomo_picks() {
  local arg prev=""
  for arg in "$@"; do
    case "$arg" in
      -c|--command) return 0 ;;
      -l|--lookup) prev="$arg"; continue ;;
      --lookup=*) [[ ",${arg#--lookup=}," == *,p,* ]] && return 0 ;;
      -l?*) [[ ",${arg#-l}," == *,p,* ]] && return 0 ;;
    esac
    if [[ "$prev" == "-l" || "$prev" == "--lookup" ]]; then
      [[ ",$arg," == *,p,* ]] && return 0
      prev=""
    fi
  done
  return 1
}

pomo() {
  if [[ -o interactive && -t 1 ]] && _pomo_picks "$@"; then
    local picked
    picked=$(command pomo "$@") || return
    [[ -n "$picked" ]] && print -z -- "$picked"
    return 0
  fi
  command pomo "$@"
}
```

`print -z` pushes the text onto zsh's editor buffer (cursor at the end); press
Enter to run it or edit it first. The same wrapper also handles
`pomo -l <range>,p`. In scripts and pipelines call the binary directly
(`command pomo -c`) to read its stdout.

### Timer behavior

* The database row is written **before** the timer starts; then a detached
  background process is forked, so you can close the terminal. A pomodoro
  starts with its target duration; an open-ended `-f` session starts with
  `mins = 0`. Once a session ends, `mins` is always the **actual** time spent.
* When a pomodoro reaches its target it shows a **modal** notification with
  `Done` / `Discard`: macOS uses `osascript display dialog`, Linux uses
  `notify-send --wait --action=...` (the send-notify protocol), and zenity is
  the fallback. Both choices record the **wall-clock time from the start
  through the dismissal** (so waiting before clicking counts), rounded to the
  nearest whole minute; `Done` sets `done = 1`, `Discard` keeps the record but
  sets `done = 0`.
* `pomo -f` starts an **open-ended flow**: there is no target, no countdown and
  no popup. `pomo -k` stops it with the same `y`/`n` choice, recording the
  actual minutes. An open-ended session is identified by `mins = 0` while it
  runs; after it ends it is an ordinary done/discarded record.
* Only one pomodoro or flow may run system-wide. Starting another prints the
  running one's mode, elapsed time, tag and mark (the same renderer is used by
  bare `pomo` and by `-k`).
* While a session is running, `pomo -t TAG` / `pomo -m MARK` (without a
  duration) update that row; the popup re-reads it, so the new tag/mark appear.
  Use `-t ""` / `-m ""` to clear a field. They cannot be combined with
  `-k` / `-l` / `-s`.
* `pomo -k` shows the details, then asks in the terminal:
  `y` records the session as done with its actual minutes, `n` discards it
  (actual minutes are kept in the record but `done = 0`), and Enter / any
  other input / EOF cancels and keeps it running.
* The background log sits next to the database (`pomo.log`); useful when
  debugging popups.

## Language

English by default. `--lang zh` switches one run; `POMO_LANG=zh` makes Chinese
the default (`--lang` still wins); the `lang` row of `settings` is the fallback:

```sh
pomo --lang zh -l        # Chinese for this run
export POMO_LANG=zh      # Chinese from now on (put it in ~/.zshrc etc.)
export POMO_LANG=en      # back to English
sqlite3 "$(pomo --db-path)" "UPDATE settings SET value='zh' WHERE key='lang'"   # permanent, per database
```

`POMO_LANG` is a plain environment variable; there is no config file.
`detect_lang()` in `pomo/i18n.py` reads the flag, then the variable, then the
`lang` row (opened read-only, without creating or modifying the database), and
the parent process passes the result to the detached timer. Priority:
`--lang` > `POMO_LANG` > `settings.lang` > `en`.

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
  mins      REAL NOT NULL,      -- whole actual minutes once the session ends (target while it runs)
  tag       TEXT,
  mark      TEXT,
  done      INTEGER NOT NULL DEFAULT 0,   -- 1 when the session counts (done), 0 when discarded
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

-- user tunables (defaults are seeded on open; see the settings table above)
CREATE TABLE settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

-- runtime state only: running id / pid
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
```

### How the `days` table is built

`days` is a **derived cache** for the histogram, not the source of truth.
Only `pomo -l` updates it; bare `pomo` (the recent-days view) reads `pomos`
directly, so a record appears there as soon as it ends, while a fresh database
(or one that was never opened with `-l`) can legitimately have an empty or
stale `days` table.

Every `pomo -l` folds each completed record with `days_done = 0` into `days`:
the minutes are **split linearly across natural hours** (crossing an hour
boundary or midnight splits into adjacent buckets), then the row is marked
`days_done = 1`. The per-row flag guarantees each record is counted once.

This flag matters for sessions that finish out of start order (for example an
open-ended `-f` session started earlier and stopped later). Old databases are
migrated automatically: the previous cursor becomes the flag, and the retired
`flow` column is dropped.

A discarded pomodoro or flow keeps its real minutes in `mins` so the recent
session views can show them, but `done = 0` keeps it out of the summary and
out of `days` (`days_done` stays 0).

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

Settings are rows of `settings`: `SELECT key, value FROM settings` lists them
(see [Tunables in the `settings` table](#tunables-in-the-settings-table)).
`meta` only holds runtime state while a session is running.

Deleting records (back up first: `cp "$(pomo --db-path)" ~/pomo-backup.db`):

```sql
-- delete one row (find the id in the pomos table)
DELETE FROM pomos WHERE id = '550e8400-e29b-41d4-a716-446655440000';

-- delete everything not counted (done = 0; prefer pomo -k first)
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

* Only `done = 1` records are counted, and every ended session contributes its
  actual whole minutes (popup waiting time included). Sessions discarded with
  `pomo -k` or the popup's `Discard` stay `done = 0` and are excluded from the
  summary and from `days`.
* Bare `pomo` marks a record `✓` when it is counted, `…` while it is running,
  and `×` when it ended but is not counted (discarded or never stopped).
* `-l` hides not-counted sessions by default; `f` (e.g. `pomo -l 2,s,f`) lists
  the `done = 0` records after the summary, including a running flow or a flow
  that was never stopped. They are not counted in the tag/state summary or in
  `days`.
* The initial state is `vacation` (settings `initial_state`); `-s` is blocked while
  a pomo or flow is running. Switching to the state that is already active is
  a no-op and writes nothing to `states`.
* `-l` groups by tag by default; `s` switches to state (the state at the
  record's start time). Completed flows are included like any other session;
  they just have no fixed target.
* Ranges >= `histogram_min_days` (default 2 weeks) also print the `days`
  histogram: hourly by default, or "hour x state" with `s`.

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
  config.py     settings tunables: defaults, ranges and typed readers
  command.py    pomo -c: fzf picker over recent sessions + command composition
  db.py         sqlite schema, paths, runtime metadata and settings seeding
```

The version lives in `pyproject.toml` (`version = "0.2.1"`); at runtime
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
git tag pomo-v0.2.1
git push origin main --tags
```

What `.github/workflows/publish.yml` does:

* `main` and pull requests: run the unit tests on Python 3.11 / 3.13 / 3.14,
  build, `twine check`, and install the wheel in a clean venv as a smoke test;
* `v*` tags: additionally run `pypa/gh-action-pypi-publish` (OIDC trusted
  publishing, no token in secrets). Before the first release, bind
  `qqiwei/cli-toolkit`, workflow `publish.yml`, and environment `pypi` on
  PyPI's *Publishing* page.

Manual release (without CI): replace the last step with
`python3 -m twine upload dist/*`, authenticating via `~/.pypirc` or
`TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-...`.
