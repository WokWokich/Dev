#!/usr/bin/env python3
"""Modular voice line generator. Runs inside a venv with torch/qwen_tts."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

# --- Core ---
HERE = Path(__file__).resolve().parent

def _find_scripts_dir(start: Path) -> Path:
    p = start.resolve()
    while p != p.parent:
        if (p / "Core").is_dir():
            return p
        p = p.parent
    return start

SCRIPTS_DIR = _find_scripts_dir(HERE)
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from Core import args as cargs
from Core import io, paths, report

# --- heavy deps (fail fast) ---
try:
    import yaml
    import torch
    import soundfile as sf
    from qwen_tts import Qwen3TTSModel
except ModuleNotFoundError as e:
    print(f"error: missing dependency {e.name!r}. Run voice.sh, or install into a venv.", file=sys.stderr)
    sys.exit(1)

NAME = "Voice"

VOICES_DIR = HERE / "Voices"
CHARACTER_CONFIG = "character.yaml"
LINES_DIRNAME = "VoiceLines"
CACHE_FILE = ".cache.json"


# --- model cache ---
_loaded_models: dict[str, Qwen3TTSModel] = {}

def get_model(model_name: str, device: str) -> Qwen3TTSModel:
    if model_name not in _loaded_models:
        print(f"[model] loading {model_name} on {device}...", file=sys.stderr)
        _loaded_models[model_name] = Qwen3TTSModel.from_pretrained(
            model_name,
            device_map=device,
            dtype=torch.bfloat16,
        )
    return _loaded_models[model_name]


# --- character config ---
@dataclass(frozen=True)
class CharacterConfig:
    model: str
    device: str = "cuda:0"
    language: str = "Russian"
    locale: str = "ru"
    base_instruct: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "CharacterConfig":
        if not isinstance(data, dict):
            raise ValueError("expected dict")
        model = data.get("model")
        if not isinstance(model, str) or not model:
            raise ValueError("missing required field 'model'")
        return cls(
            model=model,
            device=data.get("device") or "cuda:0",
            language=data.get("language") or "Russian",
            locale=data.get("locale") or "ru",
            base_instruct=(data.get("base_instruct") or "").strip(),
        )


# --- hash + cache ---
def compute_hash(text: str, instruct: str, model_name: str) -> str:
    payload = f"{model_name}|{instruct}|{text}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def load_cache(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"[cache] cannot read {path}: {e}. Starting empty.", file=sys.stderr)
        return {}


def save_cache(path: Path, cache: dict[str, str]) -> None:
    io.write_atomic(path, json.dumps(cache, indent=2, ensure_ascii=False))


# --- discovery ---
def find_character_dirs(name: str | None) -> list[Path]:
    if not VOICES_DIR.exists():
        return []
    dirs = sorted(p for p in VOICES_DIR.iterdir() if p.is_dir())
    if name is None:
        return dirs
    for d in dirs:
        if d.name == name:
            return [d]
    for d in dirs:
        if d.name.lower() == name.lower():
            return [d]
    return []


def iter_yaml_files(char_dir: Path, target_file: str | None) -> list[Path]:
    lines_dir = char_dir / LINES_DIRNAME
    if not lines_dir.exists():
        return []
    files = sorted(lines_dir.glob("*.yaml"))
    if target_file:
        files = [f for f in files if f.stem.lower() == target_file.lower()]
    return files


def iter_lines(yaml_file: Path) -> Iterator[tuple[str, dict]]:
    try:
        data = yaml.safe_load(yaml_file.read_text("utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        print(f"[yaml] {yaml_file.name}: {e}", file=sys.stderr)
        return
    if not isinstance(data, dict):
        print(f"[yaml] {yaml_file.name}: expected top-level dict", file=sys.stderr)
        return
    for line_id, item in data.items():
        if not isinstance(item, dict):
            print(f"[yaml] {yaml_file.name}::{line_id}: not a dict", file=sys.stderr)
            continue
        text = (item.get("text") or "").strip()
        if not text:
            print(f"[yaml] {yaml_file.name}::{line_id}: missing 'text'", file=sys.stderr)
            continue
        yield line_id, item


# --- synthesis ---
def synthesize(model_name: str, device: str, text: str, instruct: str, language: str, out_path: Path) -> None:
    model = get_model(model_name, device)
    wavs, sr = model.generate_voice_design(text=text, language=language, instruct=instruct)
    if not wavs:
        raise RuntimeError(f"model returned no audio for {text[:40]!r}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_path, wavs[0], sr, subtype="PCM_16")


class CharacterProcessor:
    def __init__(self, char_dir: Path, cfg: CharacterConfig, out_root: Path) -> None:
        self.char_dir = char_dir
        self.cfg = cfg
        self.out_dir = out_root / char_dir.name
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.cache_path = self.out_dir / CACHE_FILE
        self.cache = load_cache(self.cache_path)
        self.generated = 0
        self.errors = 0

    def process_file(self, yaml_file: Path, force: bool) -> None:
        for line_id, item in iter_lines(yaml_file):
            self._process_line(yaml_file.stem, line_id, item, force)

    def _process_line(self, file_stem: str, line_id: str, item: dict, force: bool) -> None:
        text = (item.get("text") or "").strip()
        extra = (item.get("instruct") or "").strip()
        full_instruct = f"{self.cfg.base_instruct} {extra}".strip()

        wav_name = f"{file_stem}_{line_id}.wav"
        wav_path = self.out_dir / wav_name
        current_hash = compute_hash(text, full_instruct, self.cfg.model)

        if not force and wav_path.exists() and self.cache.get(wav_name) == current_hash:
            return

        print(f"[{self.char_dir.name}] {wav_name}", file=sys.stderr)
        try:
            synthesize(
                model_name=self.cfg.model,
                device=self.cfg.device,
                text=text,
                instruct=full_instruct,
                language=self.cfg.language,
                out_path=wav_path,
            )
        except Exception as e:
            print(f"[error] {wav_name}: {e}", file=sys.stderr)
            self.errors += 1
            return

        self.cache[wav_name] = current_hash
        save_cache(self.cache_path, self.cache)
        self.generated += 1


def process_character(char_dir: Path, target_file: str | None, force: bool, out_root: Path) -> tuple[int, int]:
    cfg_path = char_dir / CHARACTER_CONFIG
    lines_dir = char_dir / LINES_DIRNAME

    if not cfg_path.exists() or not lines_dir.exists():
        print(f"[skip] {char_dir.name}: missing {CHARACTER_CONFIG} or {LINES_DIRNAME}/", file=sys.stderr)
        return 0, 0

    try:
        raw = yaml.safe_load(cfg_path.read_text("utf-8")) or {}
        cfg = CharacterConfig.from_dict(raw)
    except (OSError, yaml.YAMLError, ValueError) as e:
        print(f"[error] {char_dir.name}/{CHARACTER_CONFIG}: {e}", file=sys.stderr)
        return 0, 1

    processor = CharacterProcessor(char_dir, cfg, out_root)
    for yaml_file in iter_yaml_files(char_dir, target_file):
        processor.process_file(yaml_file, force)
    return processor.generated, processor.errors


# --- CLI ---
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="voice.sh", description="Modular voice line generator")
    p.add_argument("character", nargs="?", help="character folder name (e.g. PDA)")
    p.add_argument("file", nargs="?", help="yaml file stem (e.g. System)")
    p.add_argument("--force", action="store_true", help="regenerate all")
    cargs.add_standard_args(p)  # --root, --debug
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    root = cargs.resolve_root(args, HERE)
    if args.debug:
        print(f"[cfg] root={root}", file=sys.stderr)

    if not VOICES_DIR.exists():
        report.fail(f"voices dir not found: {VOICES_DIR}")
        return 1

    char_dirs = find_character_dirs(args.character)
    if not char_dirs:
        where = f"character {args.character!r}" if args.character else "any character"
        report.fail(f"not found: {where} in {VOICES_DIR}")
        return 1

    out_root = paths.output_dir(NAME, root=root, create=True)
    print(f"[out] {out_root}", file=sys.stderr)

    total_gen = 0
    total_err = 0
    for char_dir in char_dirs:
        gen, err = process_character(char_dir, args.file, args.force, out_root)
        total_gen += gen
        total_err += err

    report.ok(
        output=str(out_root),
        characters=len(char_dirs),
        generated=total_gen,
        errors=total_err,
    )
    return 0 if total_err == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
