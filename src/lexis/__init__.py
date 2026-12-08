"""Lexis: the dictionaries enabled in macOS Dictionary.app, in the terminal.

The command is `lexis`.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("lexis-tui")  # the distribution name (PyPI); the one source is pyproject.toml (uv version --bump)
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0+unknown"
NAME = "Lexis"
AUTHOR = "Guilherme D. Garcia"
WEBSITE = "gdgarcia.ca"
