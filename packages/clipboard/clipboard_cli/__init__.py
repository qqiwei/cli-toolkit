"""clipboard - an fzf-powered clipboard history."""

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
        __version__ = _dist_version("clipboard-stash")
    except PackageNotFoundError:
        __version__ = "0.1.0"
