# CopyProject

Collect project sources into one text buffer for an LLM.

## Usage

CopyProject.sh [options]

Default: writes `dev/Created/Tools/CopyProject/buffer.txt` and copies to the
clipboard when stdout is a terminal. Use `--file PATH` to write to a specific
file (clipboard disabled). Use `--no-copy` to skip the clipboard.

## Flags

--file PATH write to explicit file (no clipboard)
--list print what would be included
--check PATH... test patterns only
--config PATH override config file
--root PATH override project root
--debug print per-file decisions to stderr

## Config

`Script.conf` next to `main.py`, or `--config PATH`. Bash-style, parsed
(never sourced):

    Key=value
    Key="quoted value"
    Key=( "a" "b" "c" )

Arrays: `Exclude=( "a" "b" )`. Scalars: `Key=value` or `Key="value"`.
Boolean: `true`/`false`. PascalCase keys.

`dev/Scripts/Scripts.toml` `[Global]` and `[Script.CopyProject]` override
`Script.conf` (same keys, snake_case in Python).

### Keys

| Key | Default | Meaning |
| --- | --- | --- |
| `Exclude` | generic list | skip matching paths |
| `Include` | `[]` | force-include (overrides Exclude in blacklist mode) |
| `Stub` | `[]` | emit header only, no body |
| `First` | `[]` | emit these files first (exact paths) |
| `Whitelist` | `false` | `true`: only `Include` is on, everything else off |
| `NoDefaultExcludes` | `false` | `true`: ignore built-in generic excludes |
| `FileHeader` | `"## {path}\n"` | per-file header, `{path}` = relative path |
| `StripImports` | `false` | drop lines starting with `import` |
| `TrimBlankEdges` | `true` | trim leading/trailing blank lines per file |
| `SizeLimit` | `1000000` | abort if buffer exceeds N chars |
| `BinaryCheckBytes` | `4096` | warn if first N bytes contain NUL |

### Patterns

- `foo` — basename equals `foo`
- `foo/` — any path component equals `foo`
- `*.py` — basename glob
- `src/*.py` — path glob (contains `/`)
- `src/` — path prefix (exact, no glob)

Matching is against the path relative to project root.
`Whitelist=true` is recommended for narrow captures: list only what you
want in `Include`, put noise in `Exclude`.

### Debug

    CopyProject.sh --config Script.conf --debug --list

Prints `[+]` include, `[-]` exclude, `[~]` stub, with the matching pattern.
