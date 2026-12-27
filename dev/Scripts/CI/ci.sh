#!/usr/bin/env bash
# ci.sh — build, check, and publish wokwokich-dev.
#
# Local companion to GitHub Actions: same steps (build → twine check → upload)
# but no OIDC, so twine uses a token from Dev/.pypirc (gitignored).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_DIR="${CORE_DIR:-$HERE/../../../core}"
DIST="$CORE_DIR/dist"
TWINE_CONFIG="${TWINE_CONFIG:-$HERE/../../../.pypirc}"

# Prefer Dev/.venv, then CI/.venv, then system python3.
if [ -z "${PY:-}" ]; then
    for cand in "$HERE/../../../.venv/bin/python" "$HERE/.venv/bin/python"; do
        if [ -x "$cand" ]; then PY="$cand"; break; fi
    done
    [ -z "${PY:-}" ] && PY="python3"
fi

# --config-file is a subcommand option (upload/check), not a global flag
# and not an env var. Pass it via array after the subcommand.
TWINE_CFG=()
[ -f "$TWINE_CONFIG" ] && TWINE_CFG=(--config-file "$TWINE_CONFIG")

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    RED=$'\033[31m'; GREEN=$'\033[32m'; DIM=$'\033[2m'; RESET=$'\033[0m'
else
    RED=""; GREEN=""; DIM=""; RESET=""
fi

die()  { printf '%serror: %s%s\n' "$RED" "$*" "$RESET" >&2; exit 1; }
step() { printf '%s-> %s%s\n' "$GREEN" "$*" "$RESET"; }
info() { printf '%s%s%s\n' "$DIM" "$*" "$RESET"; }

resolve_core() {
    [ -f "$CORE_DIR/pyproject.toml" ] || die "no pyproject.toml at $CORE_DIR (set CORE_DIR)"
}

need_module() {
    "$PY" -c "import $1" 2>/dev/null || die "missing module $1 — run 'ci.sh bootstrap' (interpreter: $PY)"
}

# Read a [project] field from pyproject.toml.
py_field() {
    "$PY" - "$CORE_DIR/pyproject.toml" "$1" <<'EOF'
import sys, tomllib
with open(sys.argv[1], "rb") as f:
    data = tomllib.load(f)
print(data.get("project", {}).get(sys.argv[2], "?"))
EOF
}

cmd_bootstrap() {
    resolve_core
    local venv_dir="$HERE/../../../.venv"
    local vpy="$venv_dir/bin/python"
    if [ ! -x "$vpy" ]; then
        step "creating $venv_dir"
        python3 -m venv "$venv_dir"
    fi
    step "installing build, hatchling, twine into Dev/.venv"
    "$vpy" -m pip install --upgrade --quiet build hatchling twine
    info "done: $vpy"
}

cmd_build() {
    resolve_core
    need_module build
    step "building in $CORE_DIR"
    ( cd "$CORE_DIR" && rm -rf dist/ && "$PY" -m build )
}

cmd_check() {
    resolve_core
    need_module twine
    ls "$DIST"/* >/dev/null 2>&1 || die "no files in $DIST — run 'ci.sh build' first"
    step "twine check --strict"
    "$PY" -m twine check "${TWINE_CFG[@]}" --strict "$DIST"/*
}

cmd_all() {
    cmd_build
    cmd_check
}

cmd_test() {
    resolve_core
    need_module twine
    ls "$DIST"/* >/dev/null 2>&1 || die "no files in $DIST — run 'ci.sh build' first"
    step "uploading to test.pypi.org"
    "$PY" -m twine upload "${TWINE_CFG[@]}" --repository testpypi "$DIST"/*
    info "verify: pip install -i https://test.pypi.org/simple/ $(py_field name)"
}

cmd_release() {
    resolve_core
    need_module twine
    ls "$DIST"/* >/dev/null 2>&1 || die "no files in $DIST — run 'ci.sh build' first"
    local name version
    name=$(py_field name)
    version=$(py_field version)
    if "$PY" -c "import urllib.request; urllib.request.urlopen('https://pypi.org/pypi/${name}/${version}/json')" 2>/dev/null; then
        die "${name} ${version} already exists on PyPI"
    fi
    step "uploading ${name} ${version} to pypi.org"
    "$PY" -m twine upload "${TWINE_CFG[@]}" "$DIST"/*
}

cmd_status() {
    resolve_core
    local name version
    name=$(py_field name)
    version=$(py_field version)
    echo "package: $name"
    echo "version: $version"
    echo "core:    $CORE_DIR"
    echo "python:  $PY"
    echo "twine:   ${TWINE_CONFIG}"
    echo
    echo "dist:"
    if ls "$DIST"/* >/dev/null 2>&1; then
        ls -lh "$DIST"/ | sed 's/^/  /'
    else
        echo "  (empty — run 'ci.sh build')"
    fi
    echo
    if git -C "$CORE_DIR" rev-parse --git-dir >/dev/null 2>&1; then
        echo "git tags:"
        git -C "$CORE_DIR" tag -l | tail -5 | sed 's/^/  /'
    else
        echo "git:    not a git repo"
    fi
}

cmd_clean() {
    resolve_core
    step "cleaning build artifacts in $CORE_DIR"
    rm -rf "$DIST" "$CORE_DIR"/build "$CORE_DIR"/*.egg-info "$CORE_DIR"/wokwokich*.egg-info
    info "cleaned"
}

usage() {
    cat <<EOF
ci.sh — build, check, and publish wokwokich-dev

Commands:
  bootstrap    create Dev/.venv, install build + hatchling + twine
  build        build sdist + wheel into $DIST
  check        twine check --strict on dist/*
  all          build + check
  test         upload to test.pypi.org
  release      upload to pypi.org (refuses if version exists)
  status       show version, interpreter, dist files, git tags
  clean        remove dist/ and build artifacts

Environment:
  CORE_DIR     core project root (default: $HERE/../../../core)
  PY           python interpreter (default: Dev/.venv/bin/python, else python3)
  TWINE_CONFIG twine config (default: $HERE/../../../.pypirc)

Examples:
  ci.sh bootstrap
  ci.sh all
  ci.sh test
  ci.sh release
EOF
}

case "${1:-}" in
    "")              usage; exit 2 ;;
    -h|--help|help)  usage; exit 0 ;;
    bootstrap|build|check|all|test|release|status|clean)
        "cmd_$1"
        ;;
    *)               usage >&2; die "unknown command: $1" ;;
esac
