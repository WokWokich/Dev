#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_d="$HERE"
while [ "$_d" != "/" ] && [ ! -x "$_d/.venv/bin/python" ]; do _d="$(dirname "$_d")"; done
if [ -x "$_d/.venv/bin/python" ]; then
    exec "$_d/.venv/bin/python" "$HERE/main.py" "$@"
fi
exec python3 "$HERE/main.py" "$@"
