"""Public API for scripts.

Scripts import:
    from Core import caps
    from Core import log, progress, env   # optional utilities

Everything else in Core is implementation and may change freely.
"""
from __future__ import annotations

from pathlib import Path

from . import env, log
from ._impl import args, clipboard, config, io, paths, report, templates
from ._impl.constants import EXIT_ERROR, EXIT_OK, EXIT_USAGE

MissingDependency = env.MissingDependency

__all__ = [
    "EXIT_OK", "EXIT_ERROR", "EXIT_USAGE",
    "MissingDependency",
    # paths
    "find_root", "script_dir", "output_dir", "resolve", "safe_join",
    # clipboard
    "has_clipboard", "copy_text", "copy_image",
    # config
    "load_config", "pick",
    # io
    "write_atomic", "read_text", "backup", "tempdir",
    # report
    "report_ok", "report_fail",
    # args
    "add_standard_args", "add_copy_args", "add_template_args",
    "resolve_root", "should_copy", "resolve_template",
    # templates
    "template_list", "template_copy",
    # env
    "require_bins", "require_modules",
    # run
    "run",
]


# --- paths ---
def find_root(start=None) -> Path:
    """Find project root. See Core.paths.find_root."""
    return paths.find_root(start)


def script_dir(f) -> Path:
    """Resolved directory of a script file."""
    return paths.script_dir(f)


def output_dir(name, group=None, root=None, base=None, create=False) -> Path:
    """<root>/<base>/[group/]name/. Default base is dev/Created."""
    return paths.output_dir(name, group=group, root=root, base=base, create=create)


def resolve(p, base=None) -> Path:
    """Resolve p to absolute Path."""
    return paths.resolve(p, base=base)


def safe_join(base, rel) -> Path | None:
    """Join rel to base, returning None if the result escapes base."""
    return paths.safe_join(base, rel)


# --- clipboard ---
def has_clipboard() -> bool:
    return clipboard.has()


def copy_text(s, primary=False) -> bool:
    return clipboard.copy_text(s, primary=primary)


def copy_image(path, primary=False) -> bool:
    return clipboard.copy_image(path, primary=primary)


# --- config ---
def load_config(script_dir, name, defaults=None, group=None,
                root=None, config_path=None) -> dict:
    """Load config with precedence [Script.Name] > [Global] > Script.conf > defaults."""
    return config.load(script_dir, name, defaults=defaults, group=group,
                       root=root, config_path=config_path)


def pick(cli, cfg, key, default=None):
    """CLI wins if not None; else cfg[key]; else default."""
    return config.pick(cli, cfg, key, default)


# --- io ---
def write_atomic(path, data) -> None:
    return io.write_atomic(path, data)


def read_text(path) -> str:
    return io.read_text(path)


def backup(path, *, timestamped=False) -> Path | None:
    """Copy path to <name>.bak (or <name>.<ts>.bak). Returns backup path or None."""
    return io.backup(path, timestamped=timestamped)


def tempdir(*, prefix="", dir: str | Path | None = None):
    """Context manager yielding a Path to a temporary directory, auto-cleaned."""
    return io.tempdir(prefix=prefix, dir=dir)


# --- report ---
def report_ok(**fields) -> None:
    report.ok(**fields)


def report_fail(error, *, hint=None, **fields) -> None:
    report.fail(error, hint=hint, **fields)


# --- args ---
def add_standard_args(p) -> None:
    args.add_standard_args(p)


def add_copy_args(p) -> None:
    args.add_copy_args(p)


def add_template_args(p) -> None:
    args.add_template_args(p)


def resolve_root(a, script_dir=None) -> Path:
    return args.resolve_root(a, script_dir=script_dir)


def should_copy(a, has_content=True, is_tty=None) -> bool:
    return args.should_copy(a, has_content=has_content, is_tty=is_tty)


def resolve_template(a, cfg, script_dir) -> Path | None:
    """Return effective template path. Raises LookupError on explicit miss."""
    return args.resolve_template(a, cfg, script_dir)


# --- templates ---
def template_list(script_dir) -> list[str]:
    return templates.list(script_dir)


def template_copy(src, dest, mode="skip", include_hidden=False) -> list[Path]:
    return templates.copy_to(src, dest, mode=mode, include_hidden=include_hidden)


# --- env ---
def require_bins(names, *, hint="") -> None:
    env.require_bins(names, hint=hint)


def require_modules(names, *, hint="") -> None:
    env.require_modules(names, hint=hint)


def run(main_fn):
    """Run main_fn, converting common errors to log.error + exit code."""
    try:
        rc = main_fn()
        return rc if isinstance(rc, int) else EXIT_OK
    except KeyboardInterrupt:
        log.warn("interrupted")
        return 130
    except env.MissingDependency as e:
        log.error(str(e))
        return EXIT_ERROR
    except (KeyError, IndexError):
        raise
    except (LookupError, ValueError, FileNotFoundError, PermissionError) as e:
        log.error(str(e))
        return EXIT_ERROR
