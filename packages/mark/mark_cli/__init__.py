"""mark - a tiny one-line note list with an fzf picker and clipboard copy."""

import tomllib
from importlib.metadata import PackageNotFoundError, version as _dist_version
from pathlib import Path

try:
    _pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    __version__ = tomllib.loads(_pyproject.read_text(encoding="utf-8"))["project"][
        "version"
    ]
except (FileNotFoundError, KeyError, tomllib.TOMLDecodeError):
    try:
        __version__ = _dist_version("mark-stash")
    except PackageNotFoundError:  # source checkout without an installation
        __version__ = "0.2.0"
