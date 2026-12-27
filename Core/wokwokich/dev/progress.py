"""Progress and summary for long operations.

Determinate: progress.iter(items, label=..., total=...) — known count.
Indeterminate: progress.spin(label=...) — unknown duration.

progress.iter auto-prints a summary on exit. Use `it.ok()`, `it.fail()`,
`it.skip()` to mark the current item; by default an item is `ok` if the
loop body completes without exception or explicit marking.

For long items (one item takes minutes), call `it.note("...")` to update
the label — otherwise the bar stays frozen between steps.

On exit, summary is printed via log.info (suppressed by --quiet).
"""
from __future__ import annotations

import builtins
import sys
import threading
from typing import Iterable, Iterator, TypeVar

from . import log

T = TypeVar("T")


def _is_tty() -> bool:
    return hasattr(sys.stderr, "isatty") and sys.stderr.isatty()


def _bar(current: int, total: int, width: int = 20) -> str:
    if total <= 0:
        return ""
    filled = int(width * current / total)
    return "[" + "#" * filled + "-" * (width - filled) + "]"


class _Counts:
    def __init__(self) -> None:
        self.ok = 0
        self.fail = 0
        self.skip = 0

    @property
    def done(self) -> int:
        return self.ok + self.fail + self.skip

    def as_dict(self) -> dict:
        return {"ok": self.ok, "failed": self.fail, "skipped": self.skip}

    def summary(self, total: int | None, label: str) -> str:
        parts = []
        if self.ok:
            parts.append(f"{self.ok} ok")
        if self.fail:
            parts.append(f"{self.fail} failed")
        if self.skip:
            parts.append(f"{self.skip} skipped")
        body = ", ".join(parts) if parts else "nothing to do"
        if total:
            body += f" ({self.done}/{total})"
        return f"{label}: {body}" if label else body


class _ProgressIterator:
    def __init__(self, items: Iterable[T], label: str, total: int | None) -> None:
        self._items = builtins.iter(items)   # ← было: iter(items)
        self._label = label
        self._total = total
        self._counts = _Counts()
        self._current: str | None = None
        self._in_flight = False
        self._rendered = False

    def __iter__(self) -> Iterator[T]:
        return self

    def __next__(self) -> T:
        if self._in_flight:
            self._finalize(self._current or "ok")
        item = next(self._items)
        self._in_flight = True
        self._current = None
        self._render()
        return item

    def _finalize(self, state: str) -> None:
        if state == "ok":
            self._counts.ok += 1
        elif state == "fail":
            self._counts.fail += 1
        elif state == "skip":
            self._counts.skip += 1
        self._in_flight = False
        self._current = None

    def _render(self) -> None:
        if log.is_quiet() or not _is_tty():
            return
        done = self._counts.done + (1 if self._in_flight else 0)
        if self._total:
            line = f"\r{self._label} {_bar(done, self._total)} {done}/{self._total}"
        else:
            line = f"\r{self._label} {done}"
        sys.stderr.write(line)
        sys.stderr.flush()
        self._rendered = True

    def note(self, msg: str) -> None:
        """Update the line for the current item (e.g. within a long operation)."""
        if log.is_quiet() or not _is_tty():
            return
        sys.stderr.write(f"\r\033[K{self._label} {msg}")
        sys.stderr.flush()
        self._rendered = True

    def ok(self) -> None:
        self._current = "ok"

    def fail(self) -> None:
        self._current = "fail"

    def skip(self) -> None:
        self._current = "skip"

    def __enter__(self) -> "_ProgressIterator":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if self._in_flight:
            self._finalize("fail" if exc_type is not None else (self._current or "ok"))
        if self._rendered and _is_tty() and not log.is_quiet():
            sys.stderr.write("\r\033[K")
            sys.stderr.flush()
        log.info(self._counts.summary(self._total, self._label))
        return False


def iter(items: Iterable[T], *, label: str = "", total: int | None = None) -> _ProgressIterator:
    """Iterate items with a progress bar; print summary on exit.

    `total` is auto-detected from `len(items)` if not given. For long items,
    call `it.note("...")` to update the line.
    """
    if total is None and hasattr(items, "__len__"):
        total = len(items)  # type: ignore[arg-type]
    return _ProgressIterator(items, label, total)


class _Spinner:
    _FRAMES = "|/-\\"

    def __init__(self, label: str) -> None:
        self._label = label
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._rendered = False

    def _run(self) -> None:
        i = 0
        while not self._stop.wait(0.1):
            if log.is_quiet() or not _is_tty():
                continue
            frame = self._FRAMES[i % len(self._FRAMES)]
            sys.stderr.write(f"\r{self._label} {frame}")
            sys.stderr.flush()
            self._rendered = True
            i += 1

    def __enter__(self) -> "_Spinner":
        if _is_tty() and not log.is_quiet():
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc) -> bool:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=0.5)
        if self._rendered and _is_tty() and not log.is_quiet():
            sys.stderr.write("\r\033[K")
            sys.stderr.flush()
        return False


def spin(label: str = "") -> _Spinner:
    """Spinner for operations of unknown duration."""
    return _Spinner(label)
