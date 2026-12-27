"""Cross-platform clipboard. Linux fully; macOS/Windows text-only best-effort."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def _detect_backend() -> str | None:
    plat = sys.platform
    if plat == "darwin" and shutil.which("pbcopy"):
        return "pbcopy"
    if plat == "win32" and shutil.which("clip"):
        return "clip"

    is_wayland = bool(os.environ.get("WAYLAND_DISPLAY")) or \
                 os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    if is_wayland and shutil.which("wl-copy"):
        return "wl-copy"
    if shutil.which("xclip"):
        return "xclip"
    if shutil.which("xsel"):
        return "xsel"
    if shutil.which("wl-copy"):
        return "wl-copy"
    return None


_BACKEND: str | None | bool = False  # False = not yet detected


def _backend() -> str | None:
    global _BACKEND
    if _BACKEND is False:
        _BACKEND = _detect_backend()
    return _BACKEND  # type: ignore[return-value]


def has() -> bool:
    """Whether any clipboard backend is available."""
    return _backend() is not None


def _run(cmd: list[str], data: bytes | None = None) -> bool:
    try:
        subprocess.run(cmd, input=data, check=True, timeout=5)
        return True
    except (subprocess.SubprocessError, OSError):
        return False


def copy_text(text: str, primary: bool = False) -> bool:
    """Copy text. primary=True → X11 primary (Linux only; ignored elsewhere)."""
    if not text:
        return False
    data = text.encode("utf-8")
    b = _backend()
    if b == "wl-copy":
        return _run(["wl-copy", "-p"] if primary else ["wl-copy"], data)
    if b == "xclip":
        sel = "primary" if primary else "clipboard"
        return _run(["xclip", "-selection", sel], data)
    if b == "xsel":
        return _run(["xsel", "-p" if primary else "-b", "-i"], data)
    if b == "pbcopy":
        return _run(["pbcopy"], data)
    if b == "clip":
        return _run(["clip"], data)
    return False


def copy_mime(data: bytes, mime: str, primary: bool = False) -> bool:
    """Copy bytes with explicit MIME. Non-text MIME: Linux only."""
    b = _backend()
    if b == "wl-copy":
        cmd = ["wl-copy", "--type", mime] + (["-p"] if primary else [])
        return _run(cmd, data)
    if b == "xclip":
        sel = "primary" if primary else "clipboard"
        return _run(["xclip", "-selection", sel, "-t", mime], data)
    if mime.startswith("text/"):
        return copy_text(data.decode("utf-8", "replace"), primary)
    return False


def copy_image(path: str | Path, primary: bool = False) -> bool:
    """Copy an image file. PNG/JPEG on Linux; PNG on macOS; ignored on Windows."""
    p = Path(path)
    if not p.is_file():
        return False
    suffix = p.suffix.lower()
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}.get(
        suffix.lstrip("."), "application/octet-stream"
    )
    if sys.platform == "darwin" and suffix == ".png":
        script = f'set the clipboard to (read (POSIX file "{p}") as «class PNGf»)'
        return _run(["osascript", "-e", script])
    return copy_mime(p.read_bytes(), mime, primary)
