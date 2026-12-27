# Dev

Developer tooling: a shared core library and a collection of scripts that
are copied into a project.

## Layout

    Core/       pip package wokwokich-dev (shared library)
    Upstream/   scripts to copy
    dev/        dev tools

`Core/` is installed once. `Upstream/` is the scripts repository. `dev/` is the
working copy inside a specific project — edit it freely.

## Install

    pip install wokwokich-dev

Then, in a project:

    scripts init

`scripts init` clones `Upstream/` into `~/.local/share/dev-scripts/` (if not
already there) and copies `Scripts/*` into `./dev/Scripts/`. It does not
touch `Scripts.toml` or `Created/`.

## Update

    scripts update

`git pull` in the cache + copy on top. `Scripts.toml` and `Created/` are
left as they were.

## Scripts

Each script lives in `dev/Scripts/<Group>/<Name>/` and has an entry point
`Name.sh`. Full list — in `Upstream/Scripts/` or via `scripts list`.

The entry point finds `Dev/.venv/bin/python` (if present) and runs
`main.py` through it. Otherwise — system `python3`.

## Core

`wokwokich-dev` provides config layering, paths, clipboard, atomic writes,
JSON reports, and progress UI. Import:

    from wokwokich.dev import caps, log, progress

See [Core/README.md](Core/README.md) for details.

## Development

    .venv/bin/pip install --editable ./Core
    cd dev/Scripts/CI && ./ci.sh all      # build + twine check
    cd dev/Scripts/CI && ./ci.sh test     # upload to TestPyPI

Building and publishing the core is done via `ci.sh`
(see `dev/Scripts/CI/README.md`).
