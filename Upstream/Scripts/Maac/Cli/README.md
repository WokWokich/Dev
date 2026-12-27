# cli

Agent-mode wrapper over `maac`. Two modes:

1. **Passthrough** — any maac subcommand: `--json` injected, stdout copied to
   primary selection (СКМ).
2. **Pipeline** — pass a `.maac` file (or directory with `main.maac`) as the
   first argument. Runs `check → build → analyze`, writes artifacts next to
   source, console is one line per step.

Human-readable maac is one level up: call `maac` directly.

## Usage

```
# Passthrough — maac subcommand
maac.sh [--no-copy] [--copy-image PATH]... [--] <maac args...>

# Pipeline — first arg is a .maac path
maac.sh [--no-copy] [--copy-image PATH]... <file.maac>
        [--format float32|pcm16] [--out DIR] [--no-build] [--no-analyze]
```

## Pipeline

`maac.sh song.maac` (or `maac.sh path/to/dir` with `main.maac`):

```
-> check song.maac
   ok: notes=684, frames=2325678
-> build song.wav (float32)
   ok: 12.4 MB
-> analyze
   ok: 3 findings
-> analyze JSON copied to primary (middle-click)
```

Artifacts written next to source (or `--out DIR`):

| File | Contents |
| --- | --- |
| `<stem>.check.json` | `maac --json check` output |
| `<stem>.wav` | WAV build (default float32; `--format pcm16` for PCM16) |
| `<stem>.build.json` | `maac --json build` output |
| `<stem>.analyze.json` | `maac --json analyze` output |

Console output is one line per step (stderr). Full JSON lives in files.
Analyze JSON is copied to primary (СКМ) unless `--no-copy`.

Build always passes `--force` (automation overwrite).

## Flags

Wrapper:
```
--no-copy            do not copy stdout (passthrough) or analyze JSON (pipeline)
--copy-image PATH    after maac exits, copy image PATH to clipboard (Ctrl+V)
--                   end of wrapper flags, everything after goes to maac
-h, --help           show this help
```

Pipeline:
```
--format float32|pcm16   WAV format (default: float32)
--out DIR                output directory (default: alongside source)
--no-build               skip build (check only)
--no-analyze             skip analyze
```

## Clipboard

- Passthrough: stdout → primary (СКМ) by default
- Pipeline: analyze JSON → primary (СКМ); images via `--copy-image PATH` → clipboard (Ctrl+V)

Requires `wl-copy` / `xclip` / `xsel` (Linux) — handled by Core.

## Environment

`MAAC_BIN` — path to the `maac` binary. Default: `maac` on `PATH`.
