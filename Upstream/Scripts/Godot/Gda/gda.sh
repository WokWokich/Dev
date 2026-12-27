#!/usr/bin/env bash
# gda.sh — wrapper around gda that copies stdout to the clipboard (when sensible).
#
# Usage:
#   gda.sh [--copy|--no-copy] [--] <gda args...>
#
# Clipboard policy:
#   --copy      force copy even when piped
#   --no-copy   never copy
#   default     copy only when stdout is a TTY
#
# Uses Core (Core/core.sh) for cross-platform clipboard.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Locate Core/core.sh by walking upwards (same convention as other scripts).
_d="$HERE"
while [ "$_d" != "/" ] && [ ! -f "$_d/Core/core.sh" ]; do
    _d="$(dirname "$_d")"
done
if [ ! -f "$_d/Core/core.sh" ]; then
    echo "[gda-wrapper] Core/core.sh not found above $HERE" >&2
    exit 127
fi
# shellcheck source=Core/core.sh
source "$_d/Core/core.sh"

GDA_BIN="${GDA_BIN:-gda}"

# --- arguments ---------------------------------------------------------------
COPY="auto"
ARGS=()
PT=0
for arg in "$@"; do
    if [ "$PT" -eq 1 ]; then ARGS+=("$arg"); continue; fi
    case "$arg" in
        --copy)    COPY="copy" ;;
        --no-copy) COPY="no-copy" ;;
        --)        PT=1 ;;
        *)         ARGS+=("$arg") ;;
    esac
done

if [ ${#ARGS[@]} -eq 0 ]; then
    echo "Usage: $(basename "$0") [--copy|--no-copy] [--] <gda args...>" >&2
    exit 2
fi

if ! command -v "$GDA_BIN" >/dev/null 2>&1; then
    echo "[gda-wrapper] gda not found ($GDA_BIN)" >&2
    exit 127
fi

# --- decide copy -------------------------------------------------------------
case "$COPY" in
    no-copy) want_copy=0 ;;
    copy)    want_copy=1 ;;
    auto)
        if [ -t 1 ]; then want_copy=1; else want_copy=0; fi
        ;;
esac

# --- run ---------------------------------------------------------------------
# No capture: exec directly. Preserves streaming, colors, TTY detection,
# and exit code exactly as gda would emit them.
if [ "$want_copy" -eq 0 ]; then
    exec "$GDA_BIN" "${ARGS[@]}"
fi

# Capture stdout via tee (real-time streaming to terminal), stderr untouched.
TMP="$(mktemp)" || { echo "[gda-wrapper] mktemp failed" >&2; exit 1; }
trap 'rm -f "${TMP:-}"' EXIT

"$GDA_BIN" "${ARGS[@]}" | tee "$TMP"
rc=${PIPESTATUS[0]}

# Copy via Core (detects wl-copy/xclip/xsel/pbcopy automatically).
if [ -s "$TMP" ]; then
    if ! core_clipboard_text "$(cat "$TMP")"; then
        echo "[gda-wrapper] clipboard backend unavailable" >&2
    fi
else
    echo "[gda-wrapper] no output to copy" >&2
fi

exit "$rc"
