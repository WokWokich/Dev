#!/usr/bin/env bash
# blender.sh — headless Blender runner.
#
# Usage:
#   blender.sh <script.py> [options]
#   BLENDER_BIN="flatpak run org.blender.Blender" blender.sh <script.py>
#
# Clipboard:
#   Ctrl+V (clipboard)     → rendered image (anim > preview)
#   Middle-click (primary) → model_info JSON (success) or full error JSON (fail)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- resolve Blender ---------------------------------------------------------
if [ -n "${BLENDER_BIN:-}" ]; then
    read -r -a BLENDER <<< "$BLENDER_BIN"
elif command -v blender >/dev/null 2>&1; then
    BLENDER=(blender)
elif command -v flatpak >/dev/null 2>&1 && flatpak info org.blender.Blender >/dev/null 2>&1; then
    BLENDER=(flatpak run org.blender.Blender)
else
    echo "blender not found (install it, or set BLENDER_BIN)" >&2
    exit 1
fi

if ! command -v "${BLENDER[0]}" >/dev/null 2>&1; then
    echo "BLENDER_BIN not found: ${BLENDER[0]}" >&2
    exit 1
fi

# --- load Core ---------------------------------------------------------------
_d="$HERE"
while [ "$_d" != "/" ] && [ ! -f "$_d/Core/core.sh" ]; do _d="$(dirname "$_d")"; done
if [ ! -f "$_d/Core/core.sh" ]; then
    echo "Core/core.sh not found above $HERE" >&2
    exit 127
fi
# shellcheck source=Core/core.sh
source "$_d/Core/core.sh"

# --- resolve script path -----------------------------------------------------
if [ $# -eq 0 ]; then
    echo "usage: blender.sh <script.py> [options]" >&2
    exit 2
fi

SCRIPT_PATH=""
case "$1" in
    /*) SCRIPT_PATH="$1" ;;
    *)
        for _p in "$1" "$HERE/../../$1" "$HERE/../../../$1"; do
            if [ -f "$_p" ]; then SCRIPT_PATH="$(realpath -m "$_p")"; break; fi
        done
        [ -z "$SCRIPT_PATH" ] && SCRIPT_PATH="$(realpath -m "$HERE/../../$1")"
        ;;
esac

if [ ! -f "$SCRIPT_PATH" ]; then
    echo "error: script not found: $SCRIPT_PATH" >&2
    exit 2
fi

# --- run Blender -------------------------------------------------------------
LOG_FILE=$(mktemp)
trap 'rm -f "$LOG_FILE"' EXIT

set +e
"${BLENDER[@]}" --background --factory-startup -noaudio --python-exit-code 1 \
    --python "$HERE/main.py" -- "$SCRIPT_PATH" "${@:2}" 2>&1 | tee "$LOG_FILE"
RC=${PIPESTATUS[0]}
set -e

# --- parse report ------------------------------------------------------------
JSON_LINE=$(grep -E '^\{"ok":' "$LOG_FILE" | tail -n 1 || true)
if [ -z "$JSON_LINE" ]; then
    exit "$RC"
fi

IS_OK=$(printf '%s' "$JSON_LINE" | python3 -c \
    "import sys,json; print('yes' if json.load(sys.stdin).get('ok') else 'no')" \
    2>/dev/null || echo "no")

if [ "$IS_OK" = "yes" ]; then
    # Extract preview paths + cleaned JSON (drop artifacts) in one shot.
    eval "$(printf '%s' "$JSON_LINE" | python3 -c "
import json, shlex, sys
d = json.load(sys.stdin)
a = d.pop('artifacts', {})
print('ANIM='  + shlex.quote(a.get('anim', '')))
print('PREV='  + shlex.quote(a.get('preview', '')))
print('CLEAN=' + shlex.quote(json.dumps(d, indent=2, ensure_ascii=False)))
")"

    IMG=""
    if [ -n "${ANIM:-}" ] && [ -f "$ANIM" ]; then IMG="$ANIM"
    elif [ -n "${PREV:-}" ] && [ -f "$PREV" ]; then IMG="$PREV"
    fi

    # setsid -f: fork a new session, don't wait. Survives blender.sh exiting.
    if [ -n "$IMG" ]; then
        setsid -f bash -c 'core_clipboard_image "$1"' _ "$IMG" >/dev/null 2>&1 || true
    fi
    if [ -n "${CLEAN:-}" ]; then
        setsid -f bash -c 'core_clipboard_text "$1"' _ "$CLEAN" >/dev/null 2>&1 || true
    fi
else
    # Error: put full JSON on primary selection, middle-click to paste.
    setsid -f bash -c 'core_clipboard_text "$1"' _ "$JSON_LINE" >/dev/null 2>&1 || true
fi

exit "$RC"
