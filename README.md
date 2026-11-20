# cli-toolkit

**English** | [简体中文](README.zh-CN.md)

A small collection of independent command-line tools that share one repository.
Each tool keeps its own package, tests and release metadata under `packages/`.

| Tool | Command | PyPI distribution | What it does |
| --- | --- | --- | --- |
| [`pomo`](packages/pomo/README.md) | `pomo` | `pomo-timer` | Pomodoro / Flowtime timer with background timing, popups, sqlite statistics |
| [`mark`](packages/mark/README.md) | `mark` | `mark-stash` | One-line note list with an `fzf` picker and clipboard copy |
| [`highlight`](packages/highlight/README.md) | `highlight` | — | Colorize several patterns in piped output |

## Install

The Python tools are published separately, so existing installations keep
working:

```sh
pipx install --include-deps pomo-timer
pipx install mark-stash
```

`highlight` is a shell function; clone this repository and source it:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/highlight/highlight.sh' >> ~/.zshrc
```

See each package's README (English and 简体中文) for usage, configuration and
shell completion.

## Repository layout

```
cli-toolkit/
  packages/pomo/        Python package + tests (pomo-timer)
  packages/mark/        Python package + tests (mark-stash)
  packages/highlight/   highlight.sh + shell tests
  .github/workflows/    CI and per-package PyPI publishing
```

Each package is self-contained: its own `pyproject.toml` (or shell script),
`README.md`, `README.zh-CN.md`, `LICENSE` and tests. You can install or work on
one package without touching the others.

## Development

From this repository root:

```sh
make test
```

or run a single package:

```sh
cd packages/pomo && pipx install --include-deps --editable . && python3 -m unittest discover -s tests -v
cd packages/mark && pipx install --editable . && python3 -m unittest discover -s tests -v
cd packages/highlight && bash tests/test_highlight.sh   # also: zsh tests/test_highlight.sh
```

## Releasing

Publishing is per package and uses PyPI trusted publishing. See
[RELEASING.md](RELEASING.md) for the one-time PyPI publisher settings:

* `pomo`: push a `pomo-v*` tag (`publish.yml`).
* `mark`: push a `mark-v*` tag (`publish.yml`).
* `highlight`: no package; tests run on every push.

## License

MIT — see [LICENSE](LICENSE).
