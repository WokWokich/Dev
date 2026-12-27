"""Human-readable output to stderr. Machine-readable goes through report.py."""
from __future__ import annotations

import os
import sys

_DEBUG = False
_QUIET = False
_COLOR: bool | None = None

_CODES = {"red": "31", "yellow": "33", "green": "32", "cyan": "36", "dim": "2"}


def supports_color(stream=None) -> bool:
    s = stream or sys.stderr
    if not hasattr(s, "isatty") or not s.isatty():
        return False
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    return True


def _colorize(text: str, color: str) -> str:
    if _COLOR is False or (_COLOR is None and not supports_color()):
        return text
    return f"\033[{_CODES[color]}m{text}\033[0m"


def configure(*, debug: bool = False, quiet: bool = False, color: bool | None = None) -> None:
    global _DEBUG, _QUIET, _COLOR
    _DEBUG = debug
    _QUIET = quiet
    if color is not None:
        _COLOR = color


def info(msg: str) -> None:
    if not _QUIET:
        print(msg, file=sys.stderr, flush=True)


def debug(msg: str) -> None:
    if _DEBUG:
        print(_colorize(msg, "dim"), file=sys.stderr, flush=True)


def warn(msg: str) -> None:
    print(_colorize(f"warning: {msg}", "yellow"), file=sys.stderr, flush=True)


def error(msg: str) -> None:
    print(_colorize(f"error: {msg}", "red"), file=sys.stderr, flush=True)


def confirm(prompt: str, default: bool = False, yes: bool = False) -> bool:
    if yes:
        return True
    if not sys.stdin.isatty():
        return default
    suffix = " [Y/n] " if default else " [y/N] "
    try:
        ans = input(prompt + suffix).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print(file=sys.stderr)
        return False
    if not ans:
        return default
    return ans in ("y", "yes")

def is_quiet() -> bool:
    return _QUIET


def is_debug() -> bool:
    return _DEBUG
