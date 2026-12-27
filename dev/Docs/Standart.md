# Scripts standard

## Layout

dev/Scripts/[Group/]Name/
  Name.sh          entry point
  Main.py          logic, optional (Name.sh wraps it)
  Script.conf      local config, optional
  Templates/       data templates, optional
  README.md

Default output: dev/Created/[Group/]Name/

## Config formats

Global: dev/Scripts/Scripts.toml — TOML.

[Global]
OutputRoot = "dev/Created"
CopyMode = "auto"

[Script.CopyProject]
SizeLimit = 5000

[Global] holds infrastructure only: OutputRoot, CopyMode.
Script-specific keys live under [Script.Name].

Local: Script.conf — bash-style:

Exclude=(
    "dev/*/Main.py"
)
FileHeader="## {path}\n"

Arrays: Key=( "a" "b" ). Scalars: Key=value or Key="value".
Parsed, not sourced. PascalCase keys.

Standard keys: OutputRoot, CopyMode, Template.
Every other key is defined by the script.

## Precedence

1. [Script.Name] in Scripts.toml
2. [Global] in Scripts.toml
3. Script.conf
4. code

Higher layers override lower ones. Intentional: the project controls
scripts from one place. Script.conf provides author defaults, not final values.

## Merge

Present key replaces. Absent key is inherited.
Empty values ("", [], 0, false) are valid, not unset.
Lists are replaced, not concatenated.
Unknown keys: warning to stderr, not fatal.

Example:
  Scripts.toml  [Global] CopyMode = "always"
  Script.conf   CopyMode = "auto", SizeLimit = 5000
  result        CopyMode = "always", SizeLimit = 5000

## CopyMode

auto    copy when stdout is a TTY
always  always copy
never   never copy

## Names

Folders: PascalCase.
Config keys: PascalCase.
Global is reserved; cannot be a script name.
Script name cannot match its group name.
No group-level inheritance: only [Script.Name] applies to a script.

## Output

OutputRoot is relative to project root (git top-level, or CWD if not in git).
Script creates dev/Created/[Group/]Name/ on write.
Write atomically (temp file + rename).

Script decides what is result, what to write, what to copy to clipboard.

## Templates

Templates/<name>/ holds data of any kind. How the script uses it is
script-specific: copy to output, load as a base, generate from it, or a mix.

A mixed template is normal, not a special mode:

  Templates/default/
    base.blend      ← loaded as reference by the script
    hdri.exr        ← copied to output by the script
    materials/      ← copied to output by the script

The script combines resolve + copy_to as it sees fit.

Core provides resolution and copy only:
  templates.resolve(script_dir, name=None) -> Path | None
  templates.list(script_dir) -> list[str]
  templates.copy_to(src, dest, mode="skip"|"overwrite"|"fail",
                    include_hidden=False) -> list[Path]

templates.resolve:
  name=None              → Templates/default/ if it exists, else None
  name="x"               → Templates/x/ if it exists, else None
  empty template dir     → Path (empty dirs are valid)
  invalid name           → ValueError ("", ".", "..", ".hidden", "a/b", "a\b")
  hidden names (.x) are rejected even if the directory exists

templates.list:
  sorted; "default" first if present, then the rest alphabetically
  hidden entries (starting with ".") are excluded

templates.copy_to:
  mode="skip" (default)  → do not overwrite existing files
  mode="overwrite"       → replace existing files
  mode="fail"            → raise FileExistsError on the first existing destination
  include_hidden=False   → .gitkeep, .DS_Store etc. skipped
  src is not validated to be inside Templates/ — callers pass a path obtained
  from templates.resolve() or a subpath of it.

Template selection in scripts:
  add_template_args(parser)   — opt-in; call only if the script uses Templates/
  cargs.resolve_template(args, cfg, script_dir) -> Path | None
  Precedence: --template > Template in config > "default" (if exists) > none.
  Missing-template behavior:
    --template foo given, Templates/foo/ absent  → exit 1
    Template=foo in config, absent               → exit 1
    no request, Templates/default/ absent        → None (normal)

If a template needs metadata (which files are reference vs copy), the
script defines the format itself inside Templates/<name>/. No universal
metadata file.

A script without Templates/ is normal — resolve returns None, list returns [].

## Flags

Public: documented in README and USAGE.
Internal: side effects and debugging, not documented.

Standard flags:
  --config PATH
  --root PATH
  --debug
  --template NAME

Env: SCRIPTS_CONFIG, SCRIPTS_ROOT, SCRIPTS_DEBUG.

## Errors

Exit codes: 0 success, 1 runtime, 2 usage.
Config parse error: 2.
Missing template: 1.

## Encoding

UTF-8 without BOM, LF.

## README

Minimum: title, one-line description, Commands, Flags.
Optional: Config, Templates, Updating, Examples.

## Core

Shared infrastructure lives in dev/Scripts/Core/ (vendored, versioned with the project).
Scripts use it for: project root, output dir, clipboard, config loading,
atomic write, JSON report, standard flags.

Python:  from Core import clipboard, config, io, paths, report, args
Bash:    source Core/core.sh
Other:   python3 -m Core.cli <command>

Each Name.sh finds dev/Scripts by walking up until Core/ is found and exports
PYTHONPATH. main.py then imports from Core without sys.path workarounds.

Core is not a script: no Script.conf, no Templates/, no README output.
