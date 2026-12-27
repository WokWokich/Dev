"""Project root, output directory, and path resolution."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ENV_ROOT = ("SCRIPTS_ROOT", "COPYPROJECT_ROOT")


def find_root(start: Path | str | None = None) -> Path:
    """Find the project root.

    Priority:
      1. $SCRIPTS_ROOT or $COPYPROJECT_ROOT
      2. git rev-parse --show-toplevel from start
      3. walk up from start until dev/Scripts/ or .git/ is found
      4. CWD
    """
    for var in ENV_ROOT:
        v = os.environ.get(var)
        if v:
            return Path(v).resolve()

    s = Path(start or Path.cwd()).resolve()

    try:
        r = subprocess.run(
            ["git", "-C", str(s), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=3,
        )
        if r.returncode == 0 and r.stdout.strip():
            return Path(r.stdout.strip()).resolve()
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    p = s
    while True:
        if (p / "dev" / "Scripts").is_dir() or (p / ".git").is_dir():
            return p
        if p.parent == p:
            break
        p = p.parent

    return Path.cwd().resolve()


def script_dir(script_file: str | Path) -> Path:
    """Resolved directory of the given script file."""
    return Path(script_file).resolve().parent


def output_dir(
    name: str,
    group: str | None = None,
    root: Path | str | None = None,
    base: str | Path | None = None,
    create: bool = False,
) -> Path:
    """<root>/<base>/[group/]name/. `base` по умолчанию "dev/Created".

    `base` может быть абсолютным или относительным `root`.
    """
    r = Path(root).resolve() if root else find_root()

    b = Path(base) if base else Path("dev") / "Created"
    if not b.is_absolute():
        b = (r / b).resolve()

    parts = [b]
    if group:
        parts.extend(group.split("/"))
    parts.append(name)

    out = Path(*parts)
    if create:
        out.mkdir(parents=True, exist_ok=True)
    return out


def resolve(p: str | Path, base: Path | str | None = None) -> Path:
    """Resolve `p` to absolute Path (relative to base or CWD)."""
    path = Path(p)
    if not path.is_absolute():
        path = (Path(base) if base else Path.cwd()) / path
    return path.resolve()

def safe_join(base: Path | str, rel: str) -> Path | None:
    """Join `rel` to `base` safely. Returns None if result escapes `base`."""
    base_p = Path(base).resolve()
    f = (base_p / rel).resolve()
    try:
        f.relative_to(base_p)
    except ValueError:
        return None
    return f
