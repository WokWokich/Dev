"""Template resolution and copy primitives.

Usage in a script that uses templates:

    from Core import templates, args as cargs

    p = argparse.ArgumentParser()
    cargs.add_standard_args(p)
    cargs.add_template_args(p)      # opt-in
    a = p.parse_args()
    cfg = config.load(...)

    tpl = cargs.resolve_template(a, cfg, HERE)   # Path | None
    if tpl is None:
        return 0
    templates.copy_to(tpl / "hdri.exr", out, mode="skip")
"""
from __future__ import annotations

import shutil
from pathlib import Path


def _validate(name: str) -> None:
    if (not name
            or "/" in name
            or "\\" in name
            or name in (".", "..")
            or name.startswith(".")):
        raise ValueError(f"invalid template name: {name!r}")


def resolve(script_dir: str | Path, name: str | None = None) -> Path | None:
    """Templates/<name>/ (or Templates/default/ if name is None).

    Returns the Path if the directory exists, including when it is empty.
    Returns None if the directory does not exist.

    Raises ValueError on invalid names ("", ".", "..", ".hidden", "a/b", "a\\b").
    Only single-component names are accepted; path traversal is impossible.
    """
    sd = Path(script_dir).resolve()
    root = sd / "Templates"
    if name is None:
        p = root / "default"
        return p if p.is_dir() else None
    _validate(name)
    p = root / name
    return p if p.is_dir() else None


def list(script_dir: str | Path) -> list[str]:
    """Template names in Templates/. "default" first (if present), then sorted."""
    root = Path(script_dir).resolve() / "Templates"
    if not root.is_dir():
        return []
    names = sorted(
        p.name for p in root.iterdir()
        if p.is_dir() and not p.name.startswith(".")
    )
    if "default" in names:
        names.remove("default")
        names.insert(0, "default")
    return names


def copy_to(
    src: str | Path,
    dest: str | Path,
    mode: str = "skip",
    include_hidden: bool = False,
) -> list[Path]:
    """Copy a file or directory tree from src to dest.

    src is NOT validated to be inside Templates/. Callers are expected to
    pass a path obtained from templates.resolve() or a subpath of it.
    If you need a general-purpose copy, use shutil directly.

    mode:
      "skip"      — do not overwrite existing files (default)
      "overwrite" — replace existing files
      "fail"      — raise FileExistsError on the first existing destination
    include_hidden:
      False (default) — skip entries whose basename starts with "."
      True            — copy them too

    Returns the list of destination paths that were created or replaced.
    """
    if mode not in ("skip", "overwrite", "fail"):
        raise ValueError(f"invalid copy mode: {mode!r}")

    s, d = Path(src), Path(dest)
    if not s.exists():
        raise FileNotFoundError(f"template source not found: {s}")

    created: list[Path] = []

    def _visible(p: Path) -> bool:
        return include_hidden or not p.name.startswith(".")

    def _copy_file(fs: Path, fd: Path) -> None:
        if fd.exists():
            if mode == "skip":
                return
            if mode == "fail":
                raise FileExistsError(f"destination exists: {fd}")
        fd.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fs, fd)
        created.append(fd)

    if s.is_file():
        _copy_file(s, d)
        return created

    for entry in s.rglob("*"):
        if not _visible(entry):
            continue
        rel = entry.relative_to(s)
        target = d / rel
        if entry.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            _copy_file(entry, target)
    return created
