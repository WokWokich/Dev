# Config

## Precedence

Low → high:

1. `DEFAULTS` passed to `caps.load_config` (in your `main.py`)
2. `Script.conf` in the script directory
3. `[Global]` in `<root>/dev/Scripts/Scripts.toml`
4. `[Script.<Name>]` or `[Script.<Group>.<Name>]` in `Scripts.toml`

A key present in a higher layer replaces the value from a lower layer.
An absent key is inherited. Empty values (`""`, `[]`, `0`, `false`) are valid
and do not mean "unset".

Lists are replaced, not concatenated.

## Example

`Scripts.toml`:

```toml
[Global]
CopyMode = "always"

[Script.MyScript]
SizeLimit = 5000
```

`MyScript.conf`:

```
SizeLimit=1000000
FileHeader="## {path}\n"
```

Result of `caps.load_config(...)`:

```python
{
    "copy_mode": "always",        # from [Global], overrides default
    "size_limit": 5000,           # from [Script.MyScript], overrides Script.conf
    "file_header": "## {path}\n", # from Script.conf, not overridden
    # ... plus everything from DEFAULTS not mentioned above
}
```

## Key names

Config keys are PascalCase in `.toml` and `.conf`. `caps.load_config` returns
a `dict` with snake_case keys (`SizeLimit` → `size_limit`). Read with
`cfg.get("key", default)` — new keys may appear in future Core versions.

## `.conf` format

Bash-style, parsed (never `source`d):

```
Key=value
Key="quoted value"
Key=( "a" "b" "c" )
```

Comments start with `#` on their own line.
