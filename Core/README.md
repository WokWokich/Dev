# wokwokich-dev

Shared infrastructure for the `Dev` script collection — config layering,
paths, clipboard, atomic IO, structured reports, and progress UI.

## Install

    pip install wokwokich-dev

Requires Python 3.14+ (uses `tomllib`). No third-party dependencies.

## Quick start

    from wokwokich.dev import caps, log, progress

    log.configure(debug=False, quiet=False)
    root = caps.resolve_root(args, HERE)
    cfg = caps.load_config(HERE, "MyScript", defaults=DEFAULTS,
                           group="MyGroup", root=root)
    out = caps.output_dir("MyScript", group="MyGroup", root=root, create=True)

## Public API

    from wokwokich.dev import caps                # facade
    from wokwokich.dev import log, progress, env  # utilities

Everything else lives under `wokwokich.dev._impl` and is private. Import
from `caps`.

CLI: `python3 -m wokwokich.dev.cli <command>`.
Full reference: `python3 -m pydoc wokwokich.dev.caps`.

## Script skeleton

Copy this into `dev/Scripts/<Group>/<Name>/main.py`, change `NAME`, `GROUP`,
`DEFAULTS`, and fill in logic.

    #!/usr/bin/env python3
    """<one-line description>."""
    from __future__ import annotations

    import argparse
    import sys
    from pathlib import Path

    from wokwokich.dev import caps, log, progress, env

    HERE = Path(__file__).resolve().parent
    NAME = "MyScript"
    GROUP = "MyGroup"
    DEFAULTS = {}


    def parse_args(argv):
        p = argparse.ArgumentParser(prog=f"{NAME}.sh")
        caps.add_standard_args(p)
        caps.add_copy_args(p)
        return p.parse_args(argv)


    def main():
        a = parse_args(sys.argv[1:])
        log.configure(debug=a.debug, quiet=a.quiet)

        root = caps.resolve_root(a, HERE)
        cfg = caps.load_config(HERE, NAME, defaults=DEFAULTS, group=GROUP, root=root)
        out_dir = caps.output_dir(NAME, group=GROUP, root=root, create=True)

        items = [...]  # your work items
        with progress.iter(items, label=NAME.lower()) as it:
            for item in it:
                try:
                    ...
                    log.debug(f"done: {item}")
                except Exception as e:
                    log.error(f"{item}: {e}")
                    it.fail()

        caps.report_ok(output=str(out_dir))
        return caps.EXIT_OK


    if __name__ == "__main__":
        sys.exit(caps.run(main))

The matching `Name.sh`:

    #!/usr/bin/env bash
    set -euo pipefail
    HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

    _d="$HERE"
    while [ "$_d" != "/" ] && [ ! -x "$_d/.venv/bin/python" ]; do _d="$(dirname "$_d")"; done
    if [ -x "$_d/.venv/bin/python" ]; then
        exec "$_d/.venv/bin/python" "$HERE/main.py" "$@"
    fi
    exec python3 "$HERE/main.py" "$@"

## Concepts

- **Config layers** — `[Script.Name]` > `[Global]` > `Script.conf` > `DEFAULTS`.
  Present key replaces; absent key is inherited; lists are replaced, not
  concatenated. [config.md](https://github.com/WokWokich/Dev/blob/main/core/wokwokich/dev/docs/config.md)
- **Progress** — `iter` for known count, `spin` for unknown, `note` for long
  items. [progress.md](https://github.com/WokWokich/Dev/blob/main/core/wokwokich/dev/docs/progress.md)
- **Output** — `dev/Created/[Group/]Name/`, relative to project root.
- **Clipboard** — `auto` (TTY only), `always`, `never`.
- **Errors** — exit codes: `0` success, `1` runtime, `2` usage.

## What `caps.run` does

Wraps `main()`. Converts `MissingDependency`, `LookupError`, `ValueError`,
`FileNotFoundError`, `PermissionError` to `log.error` + exit 1.
Handles `KeyboardInterrupt` (exit 130). Passes through `KeyError`/`IndexError`
and other unexpected exceptions with a full traceback.
