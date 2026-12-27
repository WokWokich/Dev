"""Environment preconditions: required binaries, required Python modules."""
from __future__ import annotations

import importlib
import shutil


class MissingDependency(RuntimeError):
    """Raised when a required external tool or module is missing."""


def require_bins(names: list[str], *, hint: str = "") -> None:
    """Raise MissingDependency if any named binary is not in PATH.

    Each name is a single binary name (e.g. "blender"), checked with
    shutil.which(). For complex commands like "flatpak run foo", check
    shutil.which(cmd[0]) yourself before calling.
    """
    missing = [n for n in names if not shutil.which(n)]
    if missing:
        msg = f"missing required binaries: {', '.join(missing)}"
        if hint:
            msg += f" (hint: {hint})"
        raise MissingDependency(msg)

def require_modules(names: list[str], *, hint: str = "") -> None:
    missing = []
    for n in names:
        try:
            importlib.import_module(n)
        except ImportError:
            missing.append(n)
    if missing:
        msg = f"missing required Python modules: {', '.join(missing)}"
        if hint:
            msg += f" (hint: {hint})"
        raise MissingDependency(msg)
