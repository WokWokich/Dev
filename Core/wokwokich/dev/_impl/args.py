"""Standard CLI flag helpers."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import paths


def add_standard_args(parser: argparse.ArgumentParser) -> None:
    """--config, --root, --debug, --quiet, --yes."""
    parser.add_argument("--config", metavar="PATH", help="override config file")
    parser.add_argument("--root", metavar="PATH", help="override project root")
    parser.add_argument("--debug", action="store_true", help="verbose diagnostics")
    parser.add_argument("--quiet", action="store_true", help="suppress info messages")
    parser.add_argument("--yes", "-y", action="store_true", help="assume yes for confirmations")


def add_copy_args(parser: argparse.ArgumentParser) -> None:
    """--copy / --no-copy (mutually exclusive)."""
    g = parser.add_mutually_exclusive_group()
    g.add_argument("--copy", action="store_true", help="force copy")
    g.add_argument("--no-copy", action="store_true", help="never copy")


def add_template_args(parser: argparse.ArgumentParser) -> None:
    """--template NAME. Opt-in."""
    parser.add_argument("--template", metavar="NAME",
                        help="template name (default: 'default' if it exists)")


def resolve_root(args, script_dir: Path | str | None = None) -> Path:
    r = getattr(args, "root", None)
    if r:
        return Path(r).resolve()
    return paths.find_root(Path(script_dir) if script_dir else None)


def should_copy(args, has_content: bool = True, is_tty: bool | None = None) -> bool:
    """--no-copy → False; --copy → has_content; default → has_content and TTY."""
    if getattr(args, "no_copy", False):
        return False
    if getattr(args, "copy", False):
        return has_content
    if is_tty is None:
        is_tty = hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    return has_content and is_tty


def resolve_template(args, cfg: dict, script_dir) -> Path | None:
    """Effective template path.

    Precedence: --template > cfg["template"] > "default" (if exists) > None.

    Raises LookupError if the template is explicitly requested (via flag or
    config) and does not exist. Returns None only if no request was made and
    Templates/default/ is absent.
    """
    from . import templates
    explicit = getattr(args, "template", None) or cfg.get("template")
    if explicit:
        p = templates.resolve(script_dir, explicit)
        if p is None:
            raise LookupError(f"template not found: {explicit!r}")
        return p
    return templates.resolve(script_dir, None)
