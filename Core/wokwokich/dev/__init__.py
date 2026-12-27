"""Core — shared infrastructure for dev/Scripts/*.

Public Python API:
    from Core import caps                  # facade (most use)
    from Core import log, progress, env    # utilities

Public CLI:
    python3 -m Core.cli <command>
    source Core/core.sh

Everything in Core._impl is private. Import from caps instead.
"""
import importlib

__version__ = "1.1.0"

_PUBLIC = {"caps", "log", "progress", "env", "cli"}
_IMPL = {"args", "clipboard", "config", "constants",
         "io", "paths", "report", "templates"}

__all__ = sorted(_PUBLIC) + ["__version__"]


def __getattr__(name: str):
    if name in _PUBLIC:
        m = importlib.import_module(f".{name}", __name__)
        globals()[name] = m
        return m
    if name in _IMPL:
        # Backward compat: existing scripts use `from Core import paths`.
        m = importlib.import_module(f"._impl.{name}", __name__)
        globals()[name] = m
        return m
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
