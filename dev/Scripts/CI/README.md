# CI

Local workflow for building, checking, and publishing `wokwokich-dev`
(core project at `Dev/core/`).

Same steps as GitHub Actions, but runs on your machine. No OIDC —
twine uses a token from env or `~/.pypirc`.

## Commands

    ci.sh bootstrap    install build + twine into --user
    ci.sh build        build sdist + wheel into core/dist/
    ci.sh check        twine check --strict on dist/*
    ci.sh all          build + check
    ci.sh test         upload to test.pypi.org
    ci.sh release      upload to pypi.org
    ci.sh status       show version, dist files, git tags
    ci.sh clean        remove dist/ and build artifacts

## First run

    ci.sh bootstrap

Installs `build` into `~/.local`. `twine` is used as-is if already
available (e.g. apt package); otherwise installed into `--user`.

## Release flow

    # 1. bump version in core/pyproject.toml
    # 2. build + check
    ci.sh all
    # 3. dry-run
    ci.sh test
    # verify install from TestPyPI:
    pip install -i https://test.pypi.org/simple/ wokwokich-dev
    # 4. real upload
    ci.sh release

`ci.sh release` refuses if the version already exists on PyPI.

## Credentials

Put a token in env (preferred over ~/.pypirc on one-off machines):

    export TWINE_USERNAME=__token__
    export TWINE_PASSWORD=pypi-...

Or `~/.pypirc`:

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

## Environment

    CORE_DIR    core project root (default: ../../../core from this script)
    PY          python interpreter (default: python3)

## Not a replacement for CI

Trusted Publishing (no token on disk) still requires GitHub Actions.
This script is the "run locally before push" companion — same commands,
same checks, just no OIDC.
