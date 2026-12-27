#!/usr/bin/env bash
# Bash bridge to Core. Source to get helpers:
#   source Core/core.sh
#   root=$(core_root)
#   core_clipboard_text "hello"
#   core_report_ok frame=42
set -o pipefail

_CORE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_CORE_PARENT="$(dirname "$_CORE_DIR")"
_CORE_PY="${CORE_PY:-python3}"

if ! command -v "$_CORE_PY" >/dev/null 2>&1; then
    echo "Core: $_CORE_PY not found" >&2
    return 1 2>/dev/null || exit 1
fi

_core() {
    PYTHONPATH="$_CORE_PARENT${PYTHONPATH:+:$PYTHONPATH}" \
        "$_CORE_PY" -m Core.cli "$@"
}

core_root() {
    _core --raw root
}

core_output() {
    _core --raw output "$@"
}

core_clipboard_text() {
    printf '%s' "$1" | _core clipboard text >/dev/null
}

core_clipboard_image() {
    _core clipboard image "$@" >/dev/null
}

core_report_ok() {
    local f=()
    for kv in "$@"; do f+=(--field "$kv"); done
    _core report ok "${f[@]}"
}

core_report_fail() {
    local err="$1"; shift
    local f=()
    for kv in "$@"; do f+=(--field "$kv"); done
    _core report fail "$err" "${f[@]}"
}
