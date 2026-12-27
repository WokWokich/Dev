#!/usr/bin/env bash
# Entry point. Logic lives in main.py (python3, no deps).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

command -v python3 >/dev/null || { echo "python3 required" >&2; exit 1; }

# Находим dev/Scripts (где лежит Core) и пробрасываем PYTHONPATH
_d="$HERE"
while [ "$_d" != "/" ] && [ ! -d "$_d/Core" ]; do _d="$(dirname "$_d")"; done
export PYTHONPATH="$_d${PYTHONPATH:+:$PYTHONPATH}"

# Поиск figcraft-cli (с поддержкой Flatpak)
if [ -n "${FIGCRAFT_CLI:-}" ]; then
    CLI="$FIGCRAFT_CLI"
elif command -v figcraft-cli >/dev/null 2>&1; then
    CLI="figcraft-cli"
elif command -v flatpak >/dev/null 2>&1 && flatpak info ai.storyteller.figcraft >/dev/null 2>&1; then
    CLI="flatpak run --command=figcraft-cli ai.storyteller.figcraft"
else
    echo "figcraft-cli not found (install it, or set FIGCRAFT_CLI)" >&2
    exit 1
fi

exec python3 "$HERE/main.py" --cli "$CLI" "$@"
