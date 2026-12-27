"""Config loading. Precedence: [Script.Name] > [Global] > Script.conf > code."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

from . import paths

_ARRAY_RE = re.compile(r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'')


def _unescape_dq(s: str) -> str:
    return (s.replace("\\\\", "\x00")
             .replace('\\"', '"')
             .replace("\\n", "\n")
             .replace("\\t", "\t")
             .replace("\x00", "\\"))


def _parse_scalar(t: str):
    t = t.strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in ('"', "'"):
        inner = t[1:-1]
        return _unescape_dq(inner) if t[0] == '"' else inner.replace("\\'", "'")
    low = t.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    try:
        return int(t)
    except ValueError:
        return t


def _parse_array_text(text: str) -> list[str]:
    out = []
    for m in _ARRAY_RE.finditer(text):
        if m.group(1) is not None:
            out.append(_unescape_dq(m.group(1)))
        else:
            out.append(m.group(2).replace("\\'", "'"))
    return out


def parse_conf(text: str) -> dict:
    """Parse bash-style Script.conf.

    Format: `Key=value`, `Key=( "a" "b" )`, `# comments`. Parsed, not sourced.
    """
    out: dict = {}
    lines = text.splitlines()
    i, n = 0, len(lines)
    while i < n:
        s = lines[i].strip()
        i += 1
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, _, rest = s.partition("=")
        key = key.strip()
        rest = rest.strip()
        if rest.startswith("("):
            chunks: list[str] = []
            body = rest[1:]
            if ")" in body:
                chunks.append(body.split(")", 1)[0])
            else:
                chunks.append(body)
                while i < n:
                    t = lines[i].strip()
                    i += 1
                    if not t or t.startswith("#"):
                        continue
                    if ")" in t:
                        chunks.append(t.split(")", 1)[0])
                        break
                    chunks.append(t)
            out[key] = _parse_array_text(" ".join(chunks))
        else:
            out[key] = _parse_scalar(rest)
    return out


def parse_toml_file(path: Path | str) -> dict:
    return tomllib.loads(Path(path).read_text("utf-8"))


def _snake(k: str) -> str:
    if k.isupper() or "_" in k:
        return k.lower()
    return re.sub(r"(?<!^)(?=[A-Z])", "_", k).lower()


def snake_keys(d: dict) -> dict:
    """PascalCase / UPPER_CASE / snake_case → snake_case."""
    return {_snake(k): v for k, v in d.items()}


def _merge(base: dict, extra: dict) -> dict:
    """Replace-only. Present key replaces; absent is inherited."""
    out = dict(base)
    for k, v in (extra or {}).items():
        out[k] = v
    return out


def load(
    script_dir: Path | str,
    name: str,
    defaults: dict | None = None,
    group: str | None = None,
    root: Path | str | None = None,
    config_path: Path | str | None = None,
    snake: bool = True,
) -> dict:
    """Merge config from all layers.

    Low → high:
      1. `defaults`
      2. Script.conf (or `config_path` if given)
      3. [Global] in <root>/dev/Scripts/Scripts.toml
      4. [Script.Name] or [Script.Group.Name] in Scripts.toml
    """
    cfg = dict(defaults or {})
    sd = Path(script_dir).resolve()

    conf_path = Path(config_path) if config_path else sd / "Script.conf"
    if conf_path.is_file():
        cfg = _merge(cfg, parse_conf(conf_path.read_text("utf-8")))

    r = Path(root).resolve() if root else paths.find_root(sd)
    toml_path = r / "dev" / "Scripts" / "Scripts.toml"
    if toml_path.is_file():
        toml = parse_toml_file(toml_path)
        if isinstance(toml.get("Global"), dict):
            cfg = _merge(cfg, toml["Global"])
        script_section = toml.get("Script", {})
        section = None
        if isinstance(script_section, dict):
            if group:
                grp = script_section.get(group)
                if isinstance(grp, dict):
                    section = grp.get(name)
            else:
                section = script_section.get(name)
        if isinstance(section, dict):
            cfg = _merge(cfg, section)

    return snake_keys(cfg) if snake else cfg

def pick(cli_value, cfg: dict, key: str, default=None):
    """CLI wins if not None; else cfg; else default."""
    if cli_value is not None:
        return cli_value
    return cfg.get(key, default)
