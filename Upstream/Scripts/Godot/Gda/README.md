Скрипт: Scripts/Godot/Gda/gda.sh
Документация:
**Usage:** `gda [OPTIONS] COMMAND [ARGS]...`

An agent-facing Godot CLI with structured output.

## Options

* `--version <bool>` — Show the installed gda version and exit; with `--json`, emit structured install provenance instead (no Godot is spawned).
* `--json <bool>` — Emit the invoked command's result as JSON — the same as passing `--json` after the command; with `--version` it emits structured install provenance (`--help` stays text).
* `--user-data-root <str>` — Directory for Godot's engine log and `user://` in headless launches (overrides `$GDA_USER_DATA_ROOT`). By default gda redirects only the engine log, to a private temporary file, so a read-only application-data directory is not fatal and concurrent runs do not share one log; pass this when `user://` itself must be writable. Godot also reads export templates from this directory, so a release or debug 'export run' finds none unless you place them there. 'project scan', and 'resource import' when it starts an engine, also put the platform's data, config and cache directories in a private temporary root; this directory replaces that root and is kept. A self-contained editor build (a `_sc_` or `._sc_` file beside the executable) does not use those directories: it keeps its editor data in an `editor_data` folder beside the build. An Engine session is unaffected: the daemon owns its log.
* `--help <bool>` — Show this message and exit.

## Commands

* `info` — Report the Godot engine version info.
* `skill` — Emit or install the bundled gda Agent Skill (no Godot is spawned).
* `schema` — Emit the whole command surface as one JSON manifest; no Godot is spawned.
* `version` — Report which gda is installed, and where it came from (no Godot is spawned).
* `help` — Show the help for a command, or for gda itself (no Godot is spawned).
* `scene` — Act on Godot scene files (`.tscn`).
* `node` — Act on nodes within a scene file (`.tscn`).
* `script` — Act on script files (`.gd`).
* `resource` — Act on resource files (`.tres`).
* `export` — Discover export presets and export-template status.
* `project` — Act on the Godot project as a whole.
* `shader` — Act on shader files (`.gdshader`).
* `theme` — Act on theme resource files (`.tres`).
* `game` — Act on the running game (live; needs `gda daemon start`).
* `diag` — Read the running game's runtime diagnostics (live; needs `gda daemon start`).
* `logger` — Read the running game's structured runtime log (live; needs `gda daemon start`).
* `perf` — Monitor the running game's runtime performance (live).
* `input` — Inject input into the running game (live).
* `screen` — Capture the running game's viewport (live, windowed session).
* `daemon` — Manage the per-project gda-daemon (live ops).
