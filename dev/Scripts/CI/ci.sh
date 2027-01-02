#!/usr/bin/env bash
# ci.sh — build, check, publish wokwokich-dev, and push to GitHub.
#
# Repo layout (monorepo at https://github.com/WokWokich/Dev):
#   Core/       pip package wokwokich-dev
#   Upstream/   scripts to copy
#   dev/        dev tools (this script lives in dev/Scripts/CI/)
#
# Local companion to GitHub Actions: same steps (build → twine check → upload)
# but no OIDC, so twine uses a token from Dev/.pypirc (gitignored).
#
# `ci.sh github` commits with the version name (e.g. "0.1.0", no "v"),
# tags it ("0.1.0"), and pushes both to the remote.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_DIR="${CORE_DIR:-$HERE/../../../Core}"
DIST="$CORE_DIR/dist"
TWINE_CONFIG="${TWINE_CONFIG:-$HERE/../../../.pypirc}"
GIT_REMOTE="${GIT_REMOTE:-origin}"
GIT_SCOPE="${GIT_SCOPE:-repo}"     # repo | core
DRY_RUN="${DRY_RUN:-0}"
ASSUME_YES="${CI_YES:-0}"

# Resolve the git repo root (monorepo Dev/) once Core is known.
REPO_ROOT=""
resolve_repo() {
    [ -n "$REPO_ROOT" ] && return 0
    REPO_ROOT=$(git -C "$CORE_DIR" rev-parse --show-toplevel 2>/dev/null) || REPO_ROOT=""
    [ -n "$REPO_ROOT" ] || die "not inside a git repo (looked from $CORE_DIR)"
}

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
    RED=$'\033[31m'; YELLOW=$'\033[33m'; GREEN=$'\033[32m'
    DIM=$'\033[2m'; RESET=$'\033[0m'
else
    RED=""; YELLOW=""; GREEN=""; DIM=""; RESET=""
fi

die()  { printf '%serror: %s%s\n' "$RED" "$*" "$RESET" >&2; exit 1; }
warn() { printf '%swarn: %s%s\n' "$YELLOW" "$*" "$RESET" >&2; }
step() { printf '%s-> %s%s\n' "$GREEN" "$*" "$RESET"; }
info() { printf '%s%s%s\n' "$DIM" "$*" "$RESET"; }

confirm() {
    [ "$ASSUME_YES" = "1" ] && return 0
    printf '%s [y/N] ' "$1"
    if ! read -r ans; then
        die "confirmation required (use -y or CI_YES=1)"
    fi
    case "$ans" in y|Y|yes|YES) return 0 ;; *) die "aborted" ;; esac
}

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

# Path(s) to stage, relative to the repo root.
stage_paths() {
    case "$GIT_SCOPE" in
        core) printf '%s\n' "$CORE_DIR" ;;
        repo) printf '%s\n' "." ;;
        *)    die "invalid GIT_SCOPE: $GIT_SCOPE (expected 'repo' or 'core')" ;;
    esac
}

warn_dirty() {
    resolve_repo
    local changed
    changed=$(git -C "$REPO_ROOT" status --porcelain 2>/dev/null) || return 0
    [ -n "$changed" ] || return 0
    warn "uncommitted changes in $REPO_ROOT:"
    echo "$changed" | sed 's/^/  /' >&2
}

# git@github.com:user/repo.git -> https://github.com/user/repo
github_base_url() {
    resolve_repo
    local url
    url=$(git -C "$REPO_ROOT" remote get-url "$GIT_REMOTE" 2>/dev/null) || return 1
    url="${url#git@github.com:}"
    url="${url#https://github.com/}"
    url="${url#http://github.com/}"
    url="${url%.git}"
    printf 'https://github.com/%s\n' "$url"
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
    "$PY" -m twine check --strict "$DIST"/*
}

cmd_all() {
    cmd_build
    cmd_check
}

cmd_test() {
    resolve_core
    need_module twine
    ls "$DIST"/* >/dev/null 2>&1 || die "no files in $DIST — run 'ci.sh build' first"
    if [ "$DRY_RUN" = "1" ]; then
        info "[dry-run] would: twine upload --repository testpypi"
        return 0
    fi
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
    if git -C "$CORE_DIR" rev-parse --git-dir >/dev/null 2>&1; then
        warn_dirty
    fi
    if [ "$DRY_RUN" = "1" ]; then
        info "[dry-run] would: twine upload ${name} ${version} → pypi.org"
        return 0
    fi
    confirm "upload ${name} ${version} to pypi.org?"
    step "uploading ${name} ${version} to pypi.org"
    "$PY" -m twine upload "${TWINE_CFG[@]}" "$DIST"/*
    info "released: https://pypi.org/project/${name}/${version}/"
}

cmd_github() {
    resolve_core
    resolve_repo
    local name version tag msg scope_desc
    name=$(py_field name)
    version=$(py_field version)
    tag="$version"
    msg="${1:-$tag}"

    local changed
    changed=$(git -C "$REPO_ROOT" status --porcelain)

    scope_desc="whole repo"
    [ "$GIT_SCOPE" = "core" ] && scope_desc="Core/ only"

    if [ "$DRY_RUN" = "1" ]; then
        info "[dry-run] repo:   $REPO_ROOT"
        info "[dry-run] scope:  $scope_desc"
        info "[dry-run] msg:    $msg"
        info "[dry-run] tag:    $tag"
        info "[dry-run] remote: $GIT_REMOTE"
        if [ -n "$changed" ]; then
            info "[dry-run] would commit:"
            echo "$changed" | sed 's/^/  /'
        else
            info "[dry-run] nothing to commit"
        fi
        info "[dry-run] would push HEAD + ${tag} → ${GIT_REMOTE}"
        return 0
    fi

    local summary=""
    [ -n "$changed" ] && summary+="commit (${scope_desc}) as '${msg}', "
    if ! git -C "$REPO_ROOT" rev-parse -q --verify "refs/tags/${tag}" >/dev/null 2>&1; then
        summary+="tag '${tag}', "
    fi
    summary+="push → ${GIT_REMOTE}"

    if [ -n "$changed" ]; then
        step "uncommitted changes:"
        echo "$changed" | sed 's/^/  /'
    fi
    confirm "${summary}?"

    # 1. Commit (at repo root; scope is repo-wide or Core-only)
    if [ -n "$changed" ]; then
        while IFS= read -r p; do
            git -C "$REPO_ROOT" add -A -- "$p"
        done < <(stage_paths)
        if git -C "$REPO_ROOT" diff --cached --quiet; then
            info "nothing staged in scope (${GIT_SCOPE}) — skipping commit"
        else
            git -C "$REPO_ROOT" commit -m "$msg"
            info "committed: ${msg} (${scope_desc})"
        fi
    else
        info "working tree clean — nothing to commit"
    fi

    # 2. Tag on repo HEAD
    if git -C "$REPO_ROOT" rev-parse -q --verify "refs/tags/${tag}" >/dev/null 2>&1; then
        info "tag ${tag} already exists locally — skipping"
    else
        git -C "$REPO_ROOT" tag -a "$tag" -m "Release ${name} ${version}"
        info "tagged: ${tag}"
    fi

    # 3. Push HEAD + tag
    step "pushing to ${GIT_REMOTE}"
    if ! git -C "$REPO_ROOT" push "$GIT_REMOTE" HEAD; then
        die "push failed — try: git -C $REPO_ROOT pull --rebase"
    fi
    if git -C "$REPO_ROOT" rev-parse -q --verify "refs/tags/${tag}" >/dev/null 2>&1; then
        if ! git -C "$REPO_ROOT" push "$GIT_REMOTE" "$tag"; then
            die "tag push failed — try: git -C $REPO_ROOT pull --rebase"
        fi
    fi
    info "pushed: HEAD + ${tag} → ${GIT_REMOTE}"

    local base
    if base=$(github_base_url); then
        info "tag: ${base}/releases/tag/${tag}"
    fi
}

cmd_push() {
    resolve_core
    resolve_repo
    local version tag
    version=$(py_field version)
    tag="$version"
    step "pushing HEAD to ${GIT_REMOTE}"
    if [ "$DRY_RUN" = "1" ]; then
        info "[dry-run] would: git push ${GIT_REMOTE} HEAD"
        if git -C "$REPO_ROOT" rev-parse -q --verify "refs/tags/${tag}" >/dev/null 2>&1; then
            info "[dry-run] would: git push ${GIT_REMOTE} ${tag}"
        fi
        return 0
    fi
    if ! git -C "$REPO_ROOT" push "$GIT_REMOTE" HEAD; then
        die "push failed — try: git -C $REPO_ROOT pull --rebase"
    fi
    if git -C "$REPO_ROOT" rev-parse -q --verify "refs/tags/${tag}" >/dev/null 2>&1; then
        git -C "$REPO_ROOT" push "$GIT_REMOTE" "$tag"
        info "pushed: HEAD + ${tag} → ${GIT_REMOTE}"
    else
        info "pushed: HEAD → ${GIT_REMOTE}"
    fi
}

cmd_publish() {
    resolve_core
    resolve_repo
    local name version
    name=$(py_field name)
    version=$(py_field version)
    if [ "$DRY_RUN" = "0" ] && [ "$ASSUME_YES" = "0" ]; then
        confirm "publish ${name} ${version}: build → check → PyPI → commit+tag+push → ${GIT_REMOTE}?"
    fi
    local prev_yes="$ASSUME_YES"
    ASSUME_YES=1
    cmd_all
    cmd_release
    if ! cmd_github; then
        ASSUME_YES="$prev_yes"
        die "PyPI succeeded, but github step failed — run 'ci.sh github' manually"
    fi
    ASSUME_YES="$prev_yes"
}

cmd_version() {
    resolve_core
    py_field version
}

cmd_log() {
    resolve_core
    resolve_repo
    local n="${1:-10}"
    step "last $n commits in $REPO_ROOT:"
    git -C "$REPO_ROOT" log --oneline -n "$n" | sed 's/^/  /'
    echo
    step "recent tags:"
    git -C "$REPO_ROOT" tag -l --sort=-creatordate | head -n "$n" | sed 's/^/  /'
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
    echo "twine:   $TWINE_CONFIG"
    echo "remote:  $GIT_REMOTE"
    echo "scope:   $GIT_SCOPE"
    echo
    echo "dist:"
    if ls "$DIST"/* >/dev/null 2>&1; then
        ls -lh "$DIST"/ | sed 's/^/  /'
    else
        echo "  (empty — run 'ci.sh build')"
    fi
    echo
    if REPO_ROOT=$(git -C "$CORE_DIR" rev-parse --show-toplevel 2>/dev/null) && [ -n "$REPO_ROOT" ]; then
        echo "git root: $REPO_ROOT"
        echo "git branch:"
        git -C "$REPO_ROOT" rev-parse --abbrev-ref HEAD | sed 's/^/  /'
        echo "git status:"
        local dirty
        dirty=$(git -C "$REPO_ROOT" status --porcelain | wc -l | tr -d ' ')
        if [ "$dirty" = "0" ]; then
            echo "  (clean)"
        else
            echo "  ${dirty} uncommitted change(s)"
        fi
        echo "git tags:"
        git -C "$REPO_ROOT" tag -l --sort=-creatordate | head -5 | sed 's/^/  /'
        if git -C "$REPO_ROOT" rev-parse -q --verify "refs/tags/${version}" >/dev/null 2>&1; then
            echo "  current version ${version} is tagged ✓"
        else
            echo "  current version ${version} not tagged yet"
        fi
    else
        echo "git:    not a git repo (Core is not inside a repo)"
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
ci.sh — build, check, publish wokwokich-dev, and push to GitHub
         (monorepo at https://github.com/WokWokich/Dev)

Commands:
  bootstrap          create Dev/.venv, install build + hatchling + twine
  build              build sdist + wheel into $DIST
  check              twine check --strict on dist/*
  all                build + check
  test               upload to test.pypi.org
  release            upload to pypi.org (refuses if version exists)
  github [msg]       commit as <version> (or msg), tag <version>, push both
  push               push HEAD + <version> tag (no commit)
  publish            all + release + github (full end-to-end)
  version            print the current version
  log [N]            show last N commits and tags (default 10)
  status             show version, interpreter, dist, git state
  clean              remove dist/ and build artifacts

Flags (before or after the command):
  -n, --dry-run      preview actions without doing them
  -y, --yes          assume yes on all prompts (or CI_YES=1)
  -h, --help         show this help

Environment:
  CORE_DIR     core project root (default: Dev/Core)
  PY           python interpreter (default: Dev/.venv/bin/python, else python3)
  TWINE_CONFIG twine config (default: Dev/.pypirc)
  GIT_REMOTE   git remote to push to (default: origin)
  GIT_SCOPE    staging scope: repo (default, whole monorepo) | core (Core/ only)
  CI_YES       set to 1 to auto-confirm prompts
  DRY_RUN      set to 1 for dry-run mode

Examples:
  ci.sh bootstrap
  ci.sh all
  ci.sh test
  ci.sh release
  ci.sh github                       # commit + tag 0.1.0 + push (whole repo)
  ci.sh github "ship 0.1.0"          # custom commit message
  GIT_SCOPE=core ci.sh github        # commit only Core/ changes
  ci.sh github -n                    # preview
  ci.sh push                         # push only
  ci.sh publish -y                   # full release, no prompts
EOF
}

# ---- argument parsing ----
POSITIONAL=()
skip_flags=0
for arg in "$@"; do
    if [ "$skip_flags" = "1" ]; then
        POSITIONAL+=("$arg"); continue
    fi
    case "$arg" in
        -n|--dry-run) DRY_RUN=1 ;;
        -y|--yes)     ASSUME_YES=1 ;;
        -h|--help)    usage; exit 0 ;;
        --)           skip_flags=1 ;;
        -*)           die "unknown option: $arg (use -- to pass as positional)" ;;
        *)            POSITIONAL+=("$arg") ;;
    esac
done

CMD=""
if [ "${#POSITIONAL[@]}" -gt 0 ]; then
    CMD="${POSITIONAL[0]}"
    if [ "${#POSITIONAL[@]}" -gt 1 ]; then
        POSITIONAL=("${POSITIONAL[@]:1}")
    else
        POSITIONAL=()
    fi
fi

case "$CMD" in
    "")              usage; exit 2 ;;
    help)            usage; exit 0 ;;
    bootstrap|build|check|all|test|release|github|push|publish|status|version|log|clean)
        "cmd_$CMD" ${POSITIONAL[@]+"${POSITIONAL[@]}"}
        ;;
    *)               usage >&2; die "unknown command: $CMD" ;;
esac
