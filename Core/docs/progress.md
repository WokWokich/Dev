# Progress

Three modes. Pick by the shape of the work, not by preference.

## `progress.iter` — many small items

Known count, each item takes similar short time. Voice (50 YAML lines),
CopyProject (200 files), Docs (grep over thousands of files).

```python
with progress.iter(items, label="voice") as it:
    for item in it:
        try:
            process(item)
        except Exception as e:
            log.error(f"{item}: {e}")
            it.fail()
```

`total` auto-detected from `len(items)` if `items` supports it. Summary
printed on exit: `voice: 45 ok, 3 failed, 2 skipped (50/50)`.

Mark the current item with `it.ok()` (default if no exception), `it.fail()`,
or `it.skip()`. If the loop body raises, the item is marked failed and the
exception propagates — catch it yourself if you want to continue.

## `progress.spin` — one operation, unknown duration

Blender render, single FigCraft export.

```python
with progress.spin("rendering"):
    run_long_operation()
```

## `it.note(...)` — few items, each long

When `iter` freezes between steps because each item takes minutes. Blender's
4 views × 30s each: the bar stays at `1/4` for 30 seconds and the user does
not know if it is working.

```python
with progress.iter(views, label="blender") as it:
    for view in it:
        it.note(f"view {view}, {elapsed():.0f}s")
        render(view)   # 30 seconds
```

`note()` replaces the line with your message and leaves the bar alone.

## TTY behavior

In a TTY: live updating line, cleared on exit.
Not in a TTY (pipe, file, CI): no live updates, only the final summary on
stderr. `CopyProject.sh | less` shows nothing until done — expected.

`--quiet` suppresses everything except `log.warn` / `log.error`.
