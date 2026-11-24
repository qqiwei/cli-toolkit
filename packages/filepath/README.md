# filepath

**English** | [简体中文](README.zh-CN.md)

A shell function that wraps [`fzf`](https://github.com/junegunn/fzf) for fuzzy
file-path selection.  Pick paths interactively, press **Enter** to print them
and copy them to the clipboard; press **Ctrl+A** to grab **all** matched items
at once.

```
$ filepath
src/main.py
src/utils.py
# selected paths are printed AND copied to clipboard

$ fp -d ~/codes
# alias: fp, searching a different directory
```

## Why

`fzf` is great, but the common workflow of "find a file, copy its path" takes
extra steps.  `filepath` wraps fzf with sensible defaults: excluded junk
directories, multi-select out of the box, and **Ctrl+A** to accept every
matched path in one keystroke — printed to stdout **and** piped to `pbcopy`
(macOS) or `xclip`/`xsel` (Linux).

## Requirements

- bash or zsh
- [fzf](https://github.com/junegunn/fzf)
- `pbcopy` (macOS, preinstalled) or `xclip`/`xsel` (Linux)

## Installation

Clone the repository and source `filepath.sh` from your shell rc:

```sh
git clone git@github.com:qqiwei/cli-toolkit.git ~/codes/github/cli-toolkit
echo '. ~/codes/github/cli-toolkit/packages/filepath/filepath.sh' >> ~/.zshrc
exec zsh
```

For bash, append the same line to `~/.bashrc` and start a new shell.

The script also defines an `fp` alias automatically.  If you prefer to set it
yourself:

```sh
echo 'alias fp=filepath' >> ~/.zshrc
```

## Usage

```
filepath [--dir DIR] [--path] [--space MODE] [--help]
         [-d DIR]    [-p]       [-s MODE]     [-h]

  -d, --dir DIR     search starting directory (default: current directory)
  -p, --path        print absolute paths (default: paths relative to DIR)
  -s, --space MODE  how to handle spaces in output paths:
                       null    – separate paths with NUL (\0) instead of newline
                       escape  – prefix each space with a backslash (\)
                       default – no transformation (default)
  -h, --help        show this help
```

In the fzf picker:

| Key     | Action                                           |
| ------- | ------------------------------------------------ |
| Enter   | accept the current selection (prints + copies)   |
| Tab     | toggle an item in multi-select                   |
| Ctrl+A  | select ALL matched items and accept at once      |
| Ctrl+E  | accept selection, copy each path to clipboard one by one |

Examples:

```sh
# Search current directory, pick files interactively.
filepath

# Use the alias.
fp

# Search in a different directory.
fp -d ~/codes/github/cli-toolkit

# Output absolute paths.
fp -p

# NUL-separated output for piping to xargs -0 (handles spaces in filenames).
fp -s null | xargs -0 echo

# Escape spaces in output paths (each space becomes "\ ").
fp -s escape
```

## Environment

| Variable         | Default                                                         | Description                          |
| ---------------- | --------------------------------------------------------------- | ------------------------------------ |
| `FP_EXCLUDE`     | `.git node_modules .venv venv __pycache__ dist build .DS_Store` | Space-separated patterns to skip     |
| `NO_COLOR`       | unset                                                           | Set it to make `--help` plain        |
| `CLICOLOR_FORCE` | `0`                                                             | Set to `1` to force colored `--help` |

## How it works

The shell function builds a file listing with `find`, pruning common junk
directories.  The list is piped to `fzf` in multi-select mode with a custom
Ctrl+A binding (`select-all+accept`).  Whatever fzf returns is printed to
stdout and copied to the clipboard via `pbcopy` (or `xclip`/`xsel`).

## Development

```sh
bash tests/test_filepath.sh
zsh  tests/test_filepath.sh
```

The tests verify option parsing, help/version output, exclude handling and
clipboard command detection.  fzf itself is not invoked in tests (it is
interactive); the tests cover the non-interactive logic.

## License

MIT - see [LICENSE](LICENSE).
