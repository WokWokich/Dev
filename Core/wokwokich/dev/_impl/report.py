"""Structured JSON report to stderr (orchestrator-friendly)."""
from __future__ import annotations

import json
import sys


def format_ok(**fields) -> str:
    return json.dumps({"ok": True, **fields}, ensure_ascii=False)


def format_fail(error, *, hint=None, **fields) -> str:
    payload = {"ok": False, "error": str(error), **fields}
    if hint:
        payload["hint"] = str(hint)
    return json.dumps(payload, ensure_ascii=False)


def ok(**fields) -> None:
    print(format_ok(**fields), file=sys.stderr, flush=True)


def fail(error, *, hint=None, **fields) -> None:
    print(format_fail(error, hint=hint, **fields), file=sys.stderr, flush=True)
