"""Atomic file I/O and backup helpers."""
from __future__ import annotations

import contextlib
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path


def write_atomic(path: str | Path, data: bytes | str, encoding: str = "utf-8") -> None:
    """Write data via temp file + rename. Creates parent directories."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode(encoding)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_text(path: str | Path, encoding: str = "utf-8", errors: str = "replace") -> str:
    return Path(path).read_text(encoding=encoding, errors=errors)


def is_binary(data: bytes, check_bytes: int = 4096) -> bool:
    head = data[:check_bytes]
    if b"\x00" in head:
        return True
    if not head:
        return False
    try:
        head.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def backup(path: str | Path, *, timestamped: bool = False) -> Path | None:
    """Copy path to a backup next to it.

    timestamped=False → <name>.bak (overwrites previous)
    timestamped=True  → <name>.<YYYYMMDDTHHMMSS>.bak (keeps history)
    Returns the backup path, or None if path does not exist.
    """
    p = Path(path)
    if not p.exists():
        return None
    if timestamped:
        ts = datetime.now().strftime("%Y%m%dT%H%M%S")
        bak = p.with_name(f"{p.name}.{ts}.bak")
    else:
        bak = p.with_name(p.name + ".bak")
    shutil.copy2(p, bak)
    return bak


@contextlib.contextmanager
def tempdir(*, prefix: str = "", dir: str | Path | None = None):
    """Context manager yielding a Path to a temporary directory, auto-cleaned."""
    with tempfile.TemporaryDirectory(prefix=prefix, dir=dir) as td:
        yield Path(td)
