#!/usr/bin/env bash
# Entry point. Uses a venv with torch/qwen_tts/soundfile/yaml.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Locate Core/ (walk up) and export PYTHONPATH.
_d="$HERE"
while [ "$_d" != "/" ] && [ ! -d "$_d/Core" ]; do _d="$(dirname "$_d")"; done
if [ ! -d "$_d/Core" ]; then
    echo "Core/ not found above $HERE" >&2
    exit 127
fi
export PYTHONPATH="$_d${PYTHONPATH:+:$PYTHONPATH}"

# Find a Python that has the heavy deps.
# Priority: VOICE_PYTHON env → .venv (walk up) → python3
PY=""
if [ -n "${VOICE_PYTHON:-}" ]; then
    PY="$VOICE_PYTHON"
else
    for cand in "$HERE/.venv/bin/python" "$HERE/../../.venv/bin/python" "$_d/.venv/bin/python" "$_d/../.venv/bin/python"; do
        if [ -x "$cand" ]; then PY="$cand"; break; fi
    done
fi
if [ -z "$PY" ]; then
    PY="$(command -v python3 || true)"
fi
if [ -z "$PY" ]; then
    echo "error: no python3 found (set VOICE_PYTHON)" >&2
    exit 1
fi

if ! "$PY" -c "import yaml, torch, soundfile, qwen_tts" 2>/dev/null; then
    echo "error: $PY lacks required modules (yaml, torch, soundfile, qwen_tts)" >&2
    echo "       set VOICE_PYTHON to a venv python, or install dependencies." >&2
    exit 1
fi

exec "$PY" "$HERE/main.py" "$@"
