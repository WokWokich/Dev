# CI

Local workflow for building, checking, publishing `wokwokich-dev`, and
pushing the release to GitHub.

Same steps as GitHub Actions, but runs on your machine. No OIDC — twine
uses a token from env, `Dev/.pypirc`, or `~/.pypirc`.

Repo is a monorepo (`Dev/`):

    Core/       pip package wokwokich-dev
    Upstream/   scripts to copy
    dev/        dev tools — this script lives in dev/Scripts/CI/

## Commands

    ci.sh bootstrap          create Dev/.venv, install build + hatchling + twine
    ci.sh build              build sdist + wheel into Core/dist/
    ci.sh check              twine check --strict on dist/*
    ci.sh all                build + check
    ci.sh test               upload to test.pypi.org
    ci.sh release            upload to pypi.org
    ci.sh github [msg]       commit as <version> (or msg), tag <version>, push
    ci.sh push               push HEAD + <version> tag (no commit)
    ci.sh publish            all + release + github (full end-to-end)
    ci.sh version            print the current version
    ci.sh log [N]            show last N commits and tags (default 10)
    ci.sh status             show version, dist, git state
    ci.sh clean              remove dist/ and build artifacts

Flags (before or after the command):

    -n, --dry-run            preview without doing anything
    -y, --yes                assume yes on all prompts
    -h, --help               show help

## First run

    ci.sh bootstrap

Creates `Dev/.venv` and installs `build`, `hatchling`, `twine` into it.
All subsequent commands pick that interpreter automatically.

## Release flow

    # 1. bump version in Core/pyproject.toml
    # 2. build + check
    ci.sh all
    # 3. dry-run against TestPyPI
    ci.sh test
    # verify install:
    pip install -i https://test.pypi.org/simple/ wokwokich-dev
    # 4. upload to PyPI + commit/tag/push to GitHub
    ci.sh publish

Or step by step, if you want to review between:

    ci.sh all
    ci.sh release                  # uploads to pypi.org (asks to confirm)
    ci.sh github -n                # preview: what will be committed/tagged/pushed
    ci.sh github                   # commit as "0.1.0", tag 0.1.0, push to origin

`ci.sh release` refuses if the version already exists on PyPI.
Tags and commit messages are the bare version (`0.1.0`, not `v0.1.0`).

## GitHub push details

`ci.sh github`:

1. `git add -A` in the monorepo root (whole `Dev/` repo by default),
   then `git commit -m "<version>"` (or the message you pass).
2. Creates an annotated tag `<version>` (skips if it already exists).
3. Pushes `HEAD` and the tag to the remote.

Everything runs in the repo's real root (`git rev-parse --show-toplevel`),
so the tag lands on the monorepo `HEAD`, not on `Core/`.

Useful variants:

    ci.sh github                    # commit "0.1.0", tag 0.1.0, push
    ci.sh github "ship 0.1.0"       # custom commit message
    ci.sh github -n                 # dry-run preview
    ci.sh github -y                 # no confirmation prompt
    GIT_SCOPE=core ci.sh github     # stage only Core/ instead of whole repo
    GIT_REMOTE=upstream ci.sh github

On success it prints a link to the tag:
`https://github.com/WokWokich/Dev/releases/tag/0.1.0`.

If push is rejected, the script tells you to run
`git -C <repo> pull --rebase` and retry.

## Credentials

Put a token in env (preferred on one-off machines):

    export TWINE_USERNAME=__token__
    export TWINE_PASSWORD=pypi-...

Or in `Dev/.pypirc` (gitignored; used via `--config-file`):

    [distutils]
    index-servers =
        pypi
        testpypi

    [pypi]
    username = __token__
    password = pypi-...

    [testpypi]
    repository = https://test.pypi.org/legacy/
    username = __token__
    password = pypi-...

If `Dev/.pypirc` is absent, twine falls back to its own defaults
(`~/.pypirc`, env vars).

## Environment

    CORE_DIR       core project root       (default: ../../../Core from this script)
    PY             python interpreter      (default: Dev/.venv/bin/python, else python3)
    TWINE_CONFIG   twine config file       (default: ../../../.pypirc)
    GIT_REMOTE     git remote to push to   (default: origin)
    GIT_SCOPE      staging scope           (default: repo; or core = Core/ only)
    CI_YES         set to 1 to auto-confirm prompts
    DRY_RUN        set to 1 for dry-run mode

## Not a replacement for CI

Trusted Publishing (no token on disk) still requires GitHub Actions.
This script is the "run locally before push" companion — same commands,
same checks, plus the release commit/tag/push — just no OIDC.
