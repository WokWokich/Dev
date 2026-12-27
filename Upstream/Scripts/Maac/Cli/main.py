#!/usr/bin/env python3
"""Agent-mode wrapper over `maac`.

Two modes:

1. Passthrough — any maac subcommand: `--json` injected, stdout copied to
   primary (СКМ). maac does its own thing.

2. Pipeline — first arg is a `.maac` file (or dir with `main.maac`):
   check → build → analyze. Artifacts next to source, console one line
   per step, analyze JSON to primary (СКМ).

Human-readable maac is one level up: call `maac` directly.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# --- Core ---
HERE = Path(__file__).resolve().parent


def _find_scripts_dir(start: Path) -> Path:
    p = start.resolve()
    while p != p.parent:
        if (p / "Core").is_dir():
            return p
        p = p.parent
    return start


SCRIPTS_DIR = _find_scripts_dir(HERE)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from Core import clipboard

# --- USAGE --------------------------------------------------------------------

USAGE = """\
maac.sh [--no-copy] [--copy-image PATH]... [--] <maac args...>
maac.sh [--no-copy] [--copy-image PATH]... <file.maac>
        [--format float32|pcm16] [--out DIR] [--no-build] [--no-analyze]

Agent-mode wrapper over `maac`. Two modes:

1. PASSTHROUGH — any maac subcommand. `--json` is injected and stdout is
   copied to primary selection (СКМ). Escape via --no-copy / --.

2. PIPELINE — pass a .maac file (or a directory containing main.maac) as
   the first argument. Runs check → build → analyze. Artifacts written next
   to source:
     <stem>.check.json
     <stem>.wav          (float32 by default; --format pcm16 for PCM16)
     <stem>.build.json
     <stem>.analyze.json
   Console is one line per step (stderr). Analyze JSON goes to primary (СКМ)
   unless --no-copy.

Wrapper flags:
  --no-copy            do not copy stdout (passthrough) or analyze JSON (pipeline)
  --copy-image PATH    after maac exits, copy image PATH to clipboard (Ctrl+V)
  --                   end of wrapper flags, everything after goes to maac
  -h, --help           show this help

Pipeline flags (when first arg is a .maac path):
  --format float32|pcm16   WAV format for build (default: float32)
  --out DIR                output directory (default: alongside source)
  --no-build               check only
  --no-analyze             skip analyze

Exit code: maac's own exit code (0 for pipeline success).
"""

HELP_ARGS = {"-h", "--help"}

# --- arg parsing (wrapper flags only; everything else → maac) -----------------

def parse_argv(argv: list[str]):
    no_copy = False
    copy_images: list[str] = []
    maac_args: list[str] = []
    i = 0
    pt = False
    while i < len(argv):
        a = argv[i]
        if pt:
            maac_args.append(a)
            i += 1
            continue
        if a == "--":
            pt = True
            i += 1
            continue
        if a == "--no-copy":
            no_copy = True
            i += 1
            continue
        if a == "--copy-image":
            if i + 1 >= len(argv):
                print("error: --copy-image needs a PATH", file=sys.stderr)
                sys.exit(2)
            copy_images.append(argv[i + 1])
            i += 2
            continue
        if a in HELP_ARGS and not maac_args:
            print(USAGE, end="")
            sys.exit(0)
        maac_args.append(a)
        i += 1
    return no_copy, copy_images, maac_args


# --- maac lookup --------------------------------------------------------------

def find_maac() -> str | None:
    env = os.environ.get("MAAC_BIN")
    if env:
        return env
    return shutil.which("maac")


# --- clipboard ----------------------------------------------------------------

def copy_to_primary(text: str, label: str = "stdout") -> None:
    if not text:
        return
    if clipboard.copy_text(text, primary=True):
        print(f"-> {label} copied to primary (middle-click)", file=sys.stderr)
    else:
        print("warning: clipboard unavailable, not copied", file=sys.stderr)


def copy_images(paths: list[str]) -> None:
    for p in paths:
        if not os.path.isfile(p):
            print(f"warning: --copy-image: not found: {p}", file=sys.stderr)
            continue
        if clipboard.copy_image(p):
            print(f"-> image copied (Ctrl+V): {p}", file=sys.stderr)
        else:
            print(f"warning: clipboard unavailable for image: {p}", file=sys.stderr)


# --- pipeline detection -------------------------------------------------------

def looks_like_maac_path(arg: str) -> bool:
    """True if arg looks like a .maac file or a directory with main.maac."""
    if arg.startswith("-"):
        return False
    p = Path(arg)
    if p.suffix == ".maac":
        return True
    if p.is_dir() and (p / "main.maac").is_file():
        return True
    return False


# --- pipeline -----------------------------------------------------------------

def run_pipeline(rest: list[str], no_copy: bool, copy_images_arg: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="maac.sh <file.maac>",
        description="check → build → analyze. Artifacts next to source.",
    )
    p.add_argument("source", help=".maac file or directory containing main.maac")
    p.add_argument("--format", choices=["float32", "pcm16"], default="float32",
                   help="WAV format for build (default: float32)")
    p.add_argument("--out", metavar="DIR",
                   help="output directory (default: alongside source)")
    p.add_argument("--no-analyze", action="store_true", help="skip analyze")
    p.add_argument("--no-build", action="store_true", help="check only")
    args = p.parse_args(rest)

    source = Path(args.source).resolve()
    if not source.exists():
        print(f"error: not found: {source}", file=sys.stderr)
        return 2
    if source.is_dir():
        maac_file = source / "main.maac"
        if not maac_file.is_file():
            print(f"error: no main.maac in {source}", file=sys.stderr)
            return 2
    else:
        maac_file = source
    if maac_file.suffix != ".maac":
        print(f"error: expected .maac file: {maac_file}", file=sys.stderr)
        return 2

    out_dir = Path(args.out).resolve() if args.out else maac_file.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = maac_file.stem

    maac = find_maac()
    if not maac:
        print("error: maac not found; set MAAC_BIN or install maac", file=sys.stderr)
        return 127

    def run_step(subcmd: str, extra: list[str]) -> subprocess.CompletedProcess:
        cmd = [maac, "--json", subcmd] + extra
        return subprocess.run(cmd, stdout=subprocess.PIPE)

    # ---- check ----
    print(f"-> check {maac_file.name}", file=sys.stderr)
    proc = run_step("check", [str(maac_file)])
    check_out = proc.stdout or b""
    (out_dir / f"{stem}.check.json").write_bytes(check_out)
    if proc.returncode != 0:
        print(f"error: check failed (exit {proc.returncode})", file=sys.stderr)
        if check_out:
            sys.stderr.buffer.write(check_out + b"\n")
        return proc.returncode
    try:
        d = json.loads(check_out)
        notes = d.get("notes", "?")
        frames = d.get("frames", "?")
        print(f"   ok: notes={notes}, frames={frames}", file=sys.stderr)
    except Exception:
        print(f"   ok (see {stem}.check.json)", file=sys.stderr)

    # ---- build ----
    wav_path = out_dir / f"{stem}.wav"
    if not args.no_build:
        print(f"-> build {wav_path.name} ({args.format})", file=sys.stderr)
        build_args = [str(maac_file), "-o", str(wav_path),
                      "--format", args.format, "--force"]
        proc = run_step("build", build_args)
        build_out = proc.stdout or b""
        (out_dir / f"{stem}.build.json").write_bytes(build_out)
        if proc.returncode != 0:
            print(f"error: build failed (exit {proc.returncode})", file=sys.stderr)
            if build_out:
                sys.stderr.buffer.write(build_out + b"\n")
            if args.format == "pcm16":
                print("   hint: PCM16 rejects samples outside [-1,1]; try --format float32",
                      file=sys.stderr)
            return proc.returncode
        if wav_path.exists():
            mb = wav_path.stat().st_size / (1024 * 1024)
            print(f"   ok: {mb:.1f} MB", file=sys.stderr)
        else:
            print(f"   warning: build reported ok but {wav_path} missing", file=sys.stderr)
    else:
        print("-> build: skipped (--no-build)", file=sys.stderr)

    # ---- analyze ----
    analyze_out = None
    if not args.no_analyze:
        print("-> analyze", file=sys.stderr)
        proc = run_step("analyze", [str(maac_file)])
        analyze_out = proc.stdout or b""
        (out_dir / f"{stem}.analyze.json").write_bytes(analyze_out)
        if proc.returncode != 0:
            print(f"error: analyze failed (exit {proc.returncode})", file=sys.stderr)
            if analyze_out:
                sys.stderr.buffer.write(analyze_out + b"\n")
            return proc.returncode
        try:
            d = json.loads(analyze_out)
            findings = d.get("findings")
            if isinstance(findings, list):
                print(f"   ok: {len(findings)} findings", file=sys.stderr)
            elif findings is not None:
                print(f"   ok: findings={findings}", file=sys.stderr)
            else:
                print(f"   ok (see {stem}.analyze.json)", file=sys.stderr)
        except Exception:
            print(f"   ok (see {stem}.analyze.json)", file=sys.stderr)
    else:
        print("-> analyze: skipped (--no-analyze)", file=sys.stderr)

    # ---- clipboard ----
    if not no_copy and analyze_out:
        copy_to_primary(analyze_out.decode("utf-8", errors="replace"), "analyze JSON")

    # ---- images ----
    if copy_images_arg:
        copy_images(copy_images_arg)

    return 0


# --- passthrough helpers ------------------------------------------------------

def is_help_call(maac_args: list[str]) -> bool:
    if not maac_args:
        return False
    if maac_args[0] == "help":
        return True
    return any(a in HELP_ARGS for a in maac_args)


# --- main ---------------------------------------------------------------------

def main(argv: list[str]) -> int:
    no_copy, copy_images_arg, maac_args = parse_argv(argv)

    if not maac_args:
        print(USAGE, end="", file=sys.stderr)
        return 2

    # Pipeline mode: first arg is a .maac path or dir with main.maac.
    if looks_like_maac_path(maac_args[0]):
        return run_pipeline(maac_args, no_copy, copy_images_arg)

    # Passthrough mode.
    maac = find_maac()
    if not maac:
        print("error: maac not found", file=sys.stderr)
        print("  install maac or set MAAC_BIN=/path/to/maac", file=sys.stderr)
        return 127

    help_mode = is_help_call(maac_args)
    inject_json = not help_mode and "--json" not in maac_args
    cmd = [maac, "--json", *maac_args] if inject_json else [maac, *maac_args]

    want_primary = not no_copy

    # Fast path: nothing to copy → pure exec (no capture, full streaming).
    if not want_primary and not copy_images_arg:
        os.execvp(maac, cmd)

    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except OSError as e:
        print(f"error: failed to launch maac: {e}", file=sys.stderr)
        return 127

    out = proc.stdout or b""

    if out:
        try:
            sys.stdout.buffer.write(out)
            sys.stdout.buffer.flush()
        except BrokenPipeError:
            pass

    if want_primary and out:
        copy_to_primary(out.decode("utf-8", errors="replace"), "stdout")

    if copy_images_arg:
        copy_images(copy_images_arg)

    return proc.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
