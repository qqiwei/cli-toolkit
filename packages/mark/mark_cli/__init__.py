"""mark - a tiny one-line note list with an fzf picker and clipboard copy."""

from importlib.metadata import PackageNotFoundError, version as _dist_version

try:
    __version__ = _dist_version("mark-stash")
except PackageNotFoundError:  # source checkout without an installation
    __version__ = "0.1.1"
