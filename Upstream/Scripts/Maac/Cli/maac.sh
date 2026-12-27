#!/usr/bin/env bash
# Entry point. Logic lives in main.py.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

command -v python3 >/dev/null || { echo "python3 required" >&2; exit 1; }

# Locate Core/ (walk up) and expose it via PYTHONPATH.
_d="$HERE"
while [ "$_d" != "/" ] && [ ! -d "$_d/Core" ]; do _d="$(dirname "$_d")"; done
if [ ! -d "$_d/Core" ]; then
    echo "Core/ not found above $HERE" >&2
    exit 127
fi
export PYTHONPATH="$_d${PYTHONPATH:+:$PYTHONPATH}"

exec python3 "$HERE/main.py" "$@"
