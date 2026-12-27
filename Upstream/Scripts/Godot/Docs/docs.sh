#!/usr/bin/env bash
# Entry point. Logic lives in main.py (python3, no deps).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
command -v python3 >/dev/null || { echo "python3 required" >&2; exit 1; }

# Находим dev/Scripts (где лежит Core) и пробрасываем PYTHONPATH
_d="$HERE"
while [ "$_d" != "/" ] && [ ! -d "$_d/Core" ]; do _d="$(dirname "$_d")"; done
export PYTHONPATH="$_d${PYTHONPATH:+:$PYTHONPATH}"

exec python3 "$HERE/main.py" "$@"
