# caff

**English** | [简体中文](README.zh-CN.md)

An fzf-powered version of the classic `caff` helper: pick one or more processes
from a fuzzy search, then keep the Mac awake until every selected process exits
(`caffeinate -i -w PID`).

```
$ caff opencode
# fzf opens with "opencode" pre-filled; Tab selects several, Enter waits
caff: keeping the system awake until PID 4210 4388 exits...
caff: all selected processes have exited, restoring normal sleep
```

## Why

`caffeinate -i -w PID` only watches a single PID, and looking one up with
`pgrep` is inconvenient when several similar processes are running. `caff`
lists `PID PPID COMMAND`, lets you fuzzy-search and multi-select, and then waits
for the picked processes.

## Requirements

- macOS (`caffeinate`)
- bash or zsh
- `fzf`

## Installation

Clone the repository and source `caff.sh` from your shell rc:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/caff/caff.sh' >> ~/.zshrc
exec zsh
```

For bash, append the same line to `~/.bashrc` and start a new shell. The
[`filepath`](../filepath/README.md) picker uses the same fzf keys.

## Usage

```
caff [--help] [PATTERN...]
```

- With no `PATTERN`, fzf shows every process.
- With arguments, they are joined with spaces and pre-filled as the fzf query.
  Space-separated terms are ANDed by fzf, so `caff python node` starts with
  `python node` and shows processes matching both terms. The picker still
  opens, so you can adjust the query before choosing.

In the picker:

| Key | Action |
| --- | --- |
| Enter | keep the system awake until the selected processes exit |
| Tab | select the current process and move down (multi-select) |
| Ctrl+A | select every matched process and accept |
| Esc | cancel (exit status 130) |

```sh
caff                    # pick from every process
caff opencode           # pre-fill "opencode"
caff python node        # processes matching both terms
caff "Visual Studio Code"
```

## Notes

- The wait is per selected PID: `caffeinate -i -w PID` runs for each row.
  If a process restarts with a new PID, it is not followed; pick the new one.
- Already-exited processes are skipped, so the command can return immediately.
- The process list comes from `ps -Ao pid=,ppid=,command=`.
- `--help` is colorized on a terminal; `NO_COLOR` disables the colors and
  `CLICOLOR_FORCE=1` forces them even in a pipe.
- Exit codes: `0` success, `1` runtime error (missing `fzf` / `caffeinate`),
  `2` usage error, `130` cancelled.

## Development

```sh
bash tests/test_caff.sh
zsh  tests/test_caff.sh
```

The tests stub `ps`, `fzf` and `caffeinate`, so they run on Linux CI too and
cover query pre-filling, multi-select, the wait messages and error paths.

## License

MIT - see [LICENSE](LICENSE).
