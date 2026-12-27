"""CLI bridge for non-Python scripts.

Invoked as `python3 -m Core.cli <command>`.
Stable contract: commands and JSON format do not change.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from ._impl import clipboard, config, paths, report


def _emit(data: dict, raw: bool) -> None:
    if raw:
        for k, v in data.items():
            if k == "ok":
                continue
            print(v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False))
            return
    print(json.dumps(data, ensure_ascii=False))


def _fields(pairs: list[str]) -> dict:
    out = {}
    for p in pairs:
        if "=" in p:
            k, _, v = p.partition("=")
            out[k] = v
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    raw = False
    if argv and argv[0] == "--raw":
        raw, argv = True, argv[1:]

    if not argv:
        print(__doc__, file=sys.stderr)
        return 2

    cmd, rest = argv[0], argv[1:]

    if cmd == "version":
        _emit({"ok": True, "version": __version__}, raw)
        return 0

    if cmd == "root":
        _emit({"ok": True, "root": str(paths.find_root())}, raw)
        return 0

    if cmd == "output":
        p = argparse.ArgumentParser(prog="cli.py output")
        p.add_argument("name")
        p.add_argument("--group", default=None)
        p.add_argument("--root", default=None)
        a = p.parse_args(rest)
        out = paths.output_dir(a.name, group=a.group,
                               root=Path(a.root) if a.root else None)
        _emit({"ok": True, "dir": str(out)}, raw)
        return 0

    if cmd == "config":
        p = argparse.ArgumentParser(prog="cli.py config")
        p.add_argument("script_dir")
        p.add_argument("name")
        p.add_argument("--group", default=None)
        p.add_argument("--root", default=None)
        p.add_argument("--config", default=None)
        a = p.parse_args(rest)
        cfg = config.load(a.script_dir, a.name, group=a.group,
                          root=a.root, config_path=a.config)
        _emit({"ok": True, "config": cfg}, raw)
        return 0

    if cmd == "clipboard":
        if not rest:
            print("clipboard needs: text|image", file=sys.stderr)
            return 2
        sub, subargs = rest[0], rest[1:]
        p = argparse.ArgumentParser(prog=f"cli.py clipboard {sub}")
        p.add_argument("--primary", action="store_true")
        if sub == "image":
            p.add_argument("path")
        a = p.parse_args(subargs)
        if sub == "text":
            ok = clipboard.copy_text(sys.stdin.read(), primary=a.primary)
        elif sub == "image":
            ok = clipboard.copy_image(a.path, primary=a.primary)
        else:
            print(f"unknown clipboard sub: {sub}", file=sys.stderr)
            return 2
        _emit({"ok": ok, "copied": bool(ok)}, raw)
        return 0 if ok else 1

    if cmd == "report":
        if not rest:
            print("report needs: ok|fail", file=sys.stderr)
            return 2
        kind, sargs = rest[0], rest[1:]
        p = argparse.ArgumentParser(prog=f"cli.py report {kind}")
        p.add_argument("--field", action="append", default=[], metavar="K=V")
        if kind == "fail":
            p.add_argument("error")
        a = p.parse_args(sargs)
        fields = _fields(a.field)
        if kind == "ok":
            report.ok(**fields)
            return 0
        if kind == "fail":
            report.fail(a.error, **fields)
            return 1
        print(f"unknown report kind: {kind}", file=sys.stderr)
        return 2

    print(f"unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
