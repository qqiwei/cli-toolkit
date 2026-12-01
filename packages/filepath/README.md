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

$ fp -d ~/src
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
git clone git@github.com:qqiwei/cli-toolkit.git ~/src/cli-toolkit
echo '. ~/src/cli-toolkit/packages/filepath/filepath.sh' >> ~/.zshrc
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
filepath [--dir DIR] [--realpath] [--folder[=MODE]] [--space MODE] [--help]
         [-d DIR]    [-r]        [-f [MODE]]         [-s MODE]     [-h]

  -d, --dir DIR     search starting directory (default: current directory)
  -r, --realpath    print absolute paths (default: paths relative to DIR)
  -f, --folder      list directories only, excluding regular files
                    optional MODE (use --folder=MODE or -f MODE):
                       cd      – cd the current shell into the picked directory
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
| Tab     | toggle the current item and move down (multi-select) |
| Ctrl+A  | select ALL matched items and accept at once      |
| Ctrl+E  | accept ALL matched items, copy each path one by one |
| Ctrl+V  | toggle VS Code mode (the header shows ON/OFF)     |

With VS Code mode on, Enter / Ctrl+A / Ctrl+E open the selection in VS Code
(absolute paths) instead of copying it. `FP_VSCODE=1` starts with the mode
already on.

In `--folder=cd` mode the picker works differently: Enter changes the current
shell's working directory to the picked directory and prints its absolute
path; nothing is copied to the clipboard or opened in VS Code, and Ctrl+V is
disabled. If several items are selected (Tab / Ctrl+A), the first one wins,
since a shell can only be in one directory. `cd` only sticks when `filepath`
is called directly — running it inside `$(...)` or a pipeline keeps the
parent shell where it was.

Examples:

```sh
# Search current directory, pick files interactively.
filepath

# Use the alias.
fp

# Pick files, press Ctrl+V then Enter, and open them in VS Code.
fp

# Start with VS Code mode on, then pick with Tab / Ctrl+A.
FP_VSCODE=1 fp

# Search in a different directory.
fp -d ~/src/cli-toolkit

# Output absolute paths.
fp -r

# List directories only (no regular files).
fp -f

# Pick an absolute directory path, e.g. to paste into another command.
fp -f -r

# Pick a directory and cd into it (call it directly, not in $(...)).
fp -f cd
fp --folder=cd

# NUL-separated output for piping to xargs -0 (handles spaces in filenames).
fp -s null | xargs -0 echo

# Escape spaces in output paths (each space becomes "\ ").
fp -s escape
```

## Environment

| Variable         | Default                                                         | Description                          |
| ---------------- | --------------------------------------------------------------- | ------------------------------------ |
| `FP_EXCLUDE`     | `.git node_modules .venv venv __pycache__ dist build .DS_Store` | Space-separated patterns to skip     |
| `FP_CODE`        | `code`                                                          | Command Ctrl+V uses to open files    |
| `FP_VSCODE`      | `0`                                                             | Start in VS Code mode when set to 1  |
| `NO_COLOR`       | unset                                                           | Set it to make `--help` plain        |
| `CLICOLOR_FORCE` | `0`                                                             | Set to `1` to force colored `--help` |

## How it works

The shell function builds a file listing with `find`, pruning common junk
directories.  The list is piped to `fzf` in multi-select mode with three
bindings: Ctrl+A selects all matches and accepts, Ctrl+E selects all matches
and leaves a marker so each path is copied separately, and Ctrl+V flips a
VS Code state file while rewriting the header.  Whatever fzf returns is
printed to stdout; then the selection is either copied to the clipboard via
`pbcopy` (or `xclip`/`xsel`) or opened with `code`.  With `--folder=cd`, the
picked directory instead becomes the current shell's working directory (in
the first shell that runs the function directly).

## Development

```sh
bash tests/test_filepath.sh
zsh  tests/test_filepath.sh
```

The tests verify option parsing, help/version output, exclude handling, the
`find`-to-picker path (through a fake `fzf`), Ctrl+E copy-each, and VS Code
mode.  The real fzf UI itself is not driven in tests.

## License

MIT - see [LICENSE](LICENSE).
