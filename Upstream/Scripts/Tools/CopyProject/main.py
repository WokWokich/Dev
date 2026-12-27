#!/usr/bin/env python3
"""Collect project sources into a single text buffer for an LLM."""
from __future__ import annotations

import argparse
import fnmatch
import os
import sys
from pathlib import Path
from wokwokich.dev import caps, log, progress

HERE = Path(__file__).resolve().parent
SELF = Path(__file__).resolve()

GENERIC_EXCLUDES = [
    ".git/", ".hg/", ".svn/",
    "__pycache__/", ".venv/", "venv/", "env/",
    ".tox/", ".mypy_cache/", ".pytest_cache/", ".ruff_cache/",
    "*.pyc", "*.pyo",
    "node_modules/", "bower_components/",
    "dist/", "build/", "target/",
    "*.o", "*.a", "*.so", "*.dylib", "*.dll", "*.exe", "*.bin",
    ".idea/", ".vscode/", ".vs/", "*.swp", "*.swo",
    ".DS_Store", "Thumbs.db",
    "*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp", "*.bmp", "*.ico", "*.svg", "*.tiff",
    "*.wav", "*.mp3", "*.flac", "*.ogg", "*.m4a",
    "*.mp4", "*.mov", "*.avi", "*.mkv", "*.webm",
    "*.zip", "*.tar", "*.tar.gz", "*.tgz", "*.rar", "*.7z", "*.gz", "*.bz2",
    "*.pdf", "*.doc", "*.docx", "*.xls", "*.xlsx", "*.ppt", "*.pptx",
    "*.ttf", "*.otf", "*.woff", "*.woff2",
    "*.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "poetry.lock", "Pipfile.lock", "Cargo.lock", "Gemfile.lock",
    "*.log",
    "dev/Created/",
]

DEFAULTS = {
    "exclude": [],
    "include": [],
    "stub": [],
    "first": [],
    "strip_imports": False,
    "trim_blank_edges": True,
    "size_limit": 1_000_000,
    "binary_check_bytes": 4096,
    "file_header": "## {path}\n",
    "no_default_excludes": False,
    "whitelist": False,
}

GROUP = "Tools"
NAME = "CopyProject"


# --- pattern matching ---------------------------------------------------------

def match_pattern(rel: str, base: str, pattern: str) -> bool:
    is_dir = pattern.endswith("/")
    stripped = pattern[:-1] if is_dir else pattern
    if "/" in stripped:
        if is_dir:
            return (fnmatch.fnmatchcase(rel, stripped)
                    or fnmatch.fnmatchcase(rel, stripped + "/*"))
        return fnmatch.fnmatchcase(rel, stripped)
    if not is_dir:
        return fnmatch.fnmatchcase(base, stripped)
    parts = rel.split("/")[:-1]
    return any(fnmatch.fnmatchcase(p, stripped) for p in parts)


def pattern_kind(pattern: str) -> str:
    is_dir = pattern.endswith("/")
    stripped = pattern[:-1] if is_dir else pattern
    has_glob = any(c in stripped for c in "*?[")
    if "/" in stripped:
        return "exact-path dir" if is_dir and not has_glob else "path glob"
    if is_dir:
        return "basename dir glob" if has_glob else "exact-basename dir"
    return "basename file glob" if has_glob else "exact-basename file"


def classify(rel: str, base: str, cfg: dict) -> tuple[str, str | None]:
    for p in cfg["stub"]:
        if match_pattern(rel, base, p):
            return "stub", p

    if cfg.get("whitelist"):
        # whitelist mode: only Include, minus Exclude; everything else is off.
        for p in cfg["exclude"]:
            if match_pattern(rel, base, p):
                return "exclude", p
        for p in cfg["include"]:
            if match_pattern(rel, base, p):
                return "include", p
        return "exclude", None

    # blacklist mode: Include overrides Exclude; everything else is on.
    for p in cfg["include"]:
        if match_pattern(rel, base, p):
            return "include", p
    for p in cfg["exclude"]:
        if match_pattern(rel, base, p):
            return "exclude", p
    return "include", None


def is_exact_path_pattern(pattern: str) -> bool:
    stripped = pattern.rstrip("/")
    if "/" not in stripped:
        return False
    return not any(c in stripped for c in "*?[")


def can_prune_basename(name: str, includes: list[str], stubs: list[str]) -> bool:
    if any(c in name for c in "*?["):
        return False
    for p in includes + stubs:
        if any(c in p for c in "*?["):
            return False
        if "/" not in p:
            return False
        if f"/{name}/" in f"/{p.rstrip('/')}/":
            return False
    return True


def can_prune_path(path: str, includes: list[str], stubs: list[str]) -> bool:
    for p in includes + stubs:
        if any(c in p for c in "*?["):
            return False
        stripped = p.rstrip("/")
        if stripped == path or stripped.startswith(path + "/"):
            return False
    return True


# --- discovery ----------------------------------------------------------------

def discover(root: Path, cfg: dict, self_files: set[Path]) -> dict[str, str]:
    debug = cfg.get("_debug", False)
    result: dict[str, str] = {}

    prune_names: set[str] = set()
    prune_paths: set[str] = set()
    for p in cfg["exclude"]:
        if not p.endswith("/"):
            continue
        s = p.rstrip("/")
        if "/" in s:
            if is_exact_path_pattern(s) and can_prune_path(s, cfg["include"], cfg["stub"]):
                prune_paths.add(s)
        elif can_prune_basename(s, cfg["include"], cfg["stub"]):
            prune_names.add(s)

    for dirpath, dirnames, filenames in os.walk(root):
        d = Path(dirpath)
        rel_dir = "" if d == root else str(d.relative_to(root))

        kept = []
        for name in dirnames:
            if name in prune_names:
                if debug:
                    prefix = rel_dir + "/" if rel_dir else ""
                    log.debug(f"[-] {prefix}{name}/  (prune: basename)")
                continue
            full_rel = f"{rel_dir}/{name}" if rel_dir else name
            if full_rel in prune_paths:
                if debug:
                    log.debug(f"[-] {full_rel}/  (prune: path)")
                continue
            kept.append(name)
        dirnames[:] = kept

        for fname in filenames:
            full = d / fname
            try:
                if full in self_files:
                    continue
                size = full.stat().st_size
            except OSError:
                continue
            rel = str(full.relative_to(root))
            action, matched = classify(rel, fname, cfg)
            if debug:
                if action == "exclude":
                    log.debug(f"[-] {rel}  (exclude: {matched})")
                elif action == "stub":
                    log.debug(f"[~] {rel}  (stub: {matched})")
                elif matched:
                    log.debug(f"[+] {rel}  (include: {matched})")
                else:
                    log.debug(f"[+] {rel}")
            if action == "exclude":
                continue
            if action == "include" and size == 0:
                continue
            result[rel] = action
    return result


def order(files: dict[str, str], first: list[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for f in first:
        if f in files and f not in seen:
            out.append((f, files[f]))
            seen.add(f)
    rest = sorted((r for r in files if r not in seen),
                  key=lambda p: (p.count("/"), p))
    out.extend((r, files[r]) for r in rest)
    return out


# --- emission -----------------------------------------------------------------

def emit(items: list[tuple[str, str]], root: Path, cfg: dict, out_path: Path) -> int:
    header_fmt = cfg["file_header"]
    strip_imports = cfg["strip_imports"]
    trim_edges = cfg["trim_blank_edges"]
    chars = 0
    chunks: list[str] = []

    with progress.iter(items, label="reading", total=len(items)) as it:
        for rel, action in it:
            hdr = header_fmt.format(path=rel)
            if action == "stub":
                chunks.append(hdr + "\n")
                chars += len(hdr) + 1
                continue
            try:
                text = (root / rel).read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                log.warn(f"cannot read {rel}: {e}")
                it.fail()
                continue
            lines = text.splitlines()
            if strip_imports:
                lines = [ln for ln in lines if not ln.lstrip().startswith("import ")]
            if trim_edges:
                i, j = 0, len(lines)
                while i < j and not lines[i].strip():
                    i += 1
                while j > i and not lines[j - 1].strip():
                    j -= 1
                lines = lines[i:j]
            body = "\n".join(lines)
            chunks.append(hdr + body + "\n\n")
            chars += len(hdr) + len(body) + 2

    caps.write_atomic(out_path, "".join(chunks))
    return chars


def do_check(paths_in: list[str], cfg: dict) -> int:
    for p in paths_in:
        base = p.rsplit("/", 1)[-1]
        action, matched = classify(p, base, cfg)
        label = {"exclude": "EXCLUDED",
                 "stub": "STUB (header only)",
                 "include": "INCLUDED"}[action]
        print(p)
        print(f"  verdict: {label}")
        if matched:
            print(f"  reason:  {matched}  ({pattern_kind(matched)})")
        else:
            print("  reason:  no pattern matched")
        print()
    print("note: --check tests patterns only.")
    print("      not applied here: is_self, is_text_file.")
    print("      use --list or a real run to see the final set.")
    return caps.EXIT_OK


def do_list(items, root: Path) -> int:
    print(f"project root: {root}")
    print()
    total = 0
    stub_count = 0
    for rel, action in items:
        try:
            size = (root / rel).stat().st_size
        except OSError:
            size = 0
        if action == "stub":
            stub_count += 1
            print(f"{rel:<64} {size:>8} bytes  (stub, not emitted)")
        else:
            total += size
            print(f"{rel:<64} {size:>8} bytes")
    tail = f"TOTAL ({len(items)} files, {stub_count} stubs)"
    print(f"{tail:<64} {total:>8} bytes emitted")
    return caps.EXIT_OK


def do_emit(items, root: Path, cfg: dict, args) -> int:
    explicit_file = Path(args.file).resolve() if args.file else None

    if explicit_file:
        target = explicit_file
        want_copy = False
    else:
        out_base = cfg.get("output_root") or "dev/Created"
        target = caps.output_dir(NAME, group=GROUP, root=root,
                                 base=out_base, create=True) / "buffer.txt"
        want_copy = caps.should_copy(args)

    chars = emit(items, root, cfg, target)

    if chars == 0:
        log.error("buffer is empty")
        return caps.EXIT_ERROR
    if chars > cfg["size_limit"]:
        log.error(f"{chars} chars exceeds {cfg['size_limit']} limit. Aborting.")
        return caps.EXIT_ERROR

    head = target.read_bytes()[:cfg["binary_check_bytes"]]
    if (n := head.count(b"\x00")):
        log.warn(f"buffer head contains {n} NUL bytes")

    if want_copy:
        text = target.read_text(encoding="utf-8", errors="replace")
        if caps.copy_text(text):
            log.info(f"copied {len(items)} files, {chars} chars -> {target} + clipboard")
        else:
            log.info(f"wrote {len(items)} files, {chars} chars -> {target} "
                     f"(clipboard unavailable)")
    else:
        log.info(f"wrote {len(items)} files, {chars} chars -> {target}")
    return caps.EXIT_OK


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="CopyProject.sh",
        description="Collect project sources into a single text buffer for an LLM.",
    )
    caps.add_standard_args(p)   # --config --root --debug --quiet --yes
    caps.add_copy_args(p)       # --copy --no-copy
    p.add_argument("--file", metavar="PATH", help="write to explicit file (disables clipboard)")
    p.add_argument("--list", action="store_true", help="print what would be included")
    p.add_argument("--check", nargs="+", metavar="PATH", help="test patterns only")
    return p.parse_args(argv)


def main(argv=None):
    a = parse_args(argv)
    log.configure(debug=a.debug, quiet=a.quiet)

    root = caps.resolve_root(a, HERE)
    if not root.is_dir():
        log.error(f"project root does not exist: {root}")
        return caps.EXIT_USAGE

    cfg = caps.load_config(
        HERE, NAME,
        defaults=DEFAULTS,
        group=GROUP,
        root=root,
        config_path=a.config,
    )
    cfg["_debug"] = bool(a.debug)

    if not cfg.get("exclude") and not cfg.get("no_default_excludes", False):
        cfg["exclude"] = list(GENERIC_EXCLUDES)

    if a.debug:
        log.debug(f"project root: {root}")
        log.debug(f"script dir:   {HERE}")
        if a.config:
            log.debug(f"config:       {a.config}")
        else:
            toml = root / "dev" / "Scripts" / "Scripts.toml"
            if toml.is_file():
                log.debug(f"toml:         {toml}")
            log.debug(f"conf:         {HERE / 'Script.conf'}")

    if a.check:
        return do_check(a.check, cfg)

    self_files = {SELF}
    files = discover(root, cfg, self_files)
    if not files:
        log.error(f"nothing to collect under {root}")
        return caps.EXIT_ERROR

    items = order(files, cfg.get("first", []))

    if a.list:
        return do_list(items, root)

    return do_emit(items, root, cfg, a)


if __name__ == "__main__":
    sys.exit(caps.run(main))
