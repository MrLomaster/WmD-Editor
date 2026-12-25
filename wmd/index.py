"""Список ID объектов мода-источника и поиск подсказок (SPEC.md: F-04)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, Mapping

MIN_QUERY_LEN = 3
MAX_SUGGESTIONS = 50

_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Object": ("Object",),
    "FX": ("FXList",),
    "OCL": ("ObjectCreationList",),
    "Armor": ("Armor",),
    "CBTN": ("CommandButton",),
    "CSET": ("CommandSet",),
    "Locomotor": ("Locomotor",),
    "Particle": ("ParticleSystem",),
    "Science": ("Science",),
    "Audio": ("AudioEvent", "DialogEvent"),
    "Special": ("SpecialPower",),
    "Upgrade": ("Upgrade",),
    "Weapon": ("Weapon",),
    "Image": ("MappedImage",),
}

_FOLDERS_WITH_CONTENT = ("FXList", "ParticleSystem", "SoundEffects")


def _iter_ini_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*.ini") if p.is_file())


def _files_for_type(ini_dir: Path, type_key: str) -> list[Path]:
    if type_key == "Object":
        return _iter_ini_files(ini_dir / "Object")
    if type_key == "Image":
        return _iter_ini_files(ini_dir / "MappedImages")
    if type_key == "FX":
        return _iter_ini_files(ini_dir / "FXList") + _single(ini_dir / "FXList.ini")
    if type_key == "Particle":
        return _iter_ini_files(ini_dir / "ParticleSystem") + _single(ini_dir / "ParticleSystem.ini")
    if type_key == "Audio":
        return (
            _iter_ini_files(ini_dir / "SoundEffects")
            + _single(ini_dir / "SoundEffects.ini")
            + _single(ini_dir / "Voice.ini")
        )
    full = {
        "OCL": "ObjectCreationList",
        "Armor": "Armor",
        "CBTN": "CommandButton",
        "CSET": "CommandSet",
        "Locomotor": "Locomotor",
        "Science": "Science",
        "Special": "SpecialPower",
        "Upgrade": "Upgrade",
        "Weapon": "Weapon",
    }.get(type_key)
    return _single(ini_dir / f"{full}.ini") if full else []


def _single(path: Path) -> list[Path]:
    return [path] if path.is_file() else []


def _extract_ids_from_file(path: Path, keywords: tuple[str, ...]) -> list[str]:
    pattern = re.compile(
        r"^\s*(?:" + "|".join(re.escape(k) for k in keywords) + r")\s+([^\s;=]+)"
    )
    found: list[str] = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for raw_line in fh:
                line = raw_line.split(";", 1)[0].strip()
                if not line or line.lower() == "end":
                    continue
                match = pattern.match(line)
                if match:
                    found.append(match.group(1))
    except OSError:
        return []
    return found


def build_id_index(ini_dir: Path) -> dict[str, list[str]]:
    """Собирает ID верхнеуровневых блоков по типам из папки INI мода."""
    ini_dir = Path(ini_dir)
    index: dict[str, list[str]] = {}
    for type_key, keywords in _TYPE_KEYWORDS.items():
        ids: list[str] = []
        seen: set[str] = set()
        for path in _files_for_type(ini_dir, type_key):
            for item in _extract_ids_from_file(path, keywords):
                if item not in seen:
                    seen.add(item)
                    ids.append(item)
        ids.sort()
        index[type_key] = ids
    return index


def find_suggestions(
    index: Mapping[str, Iterable[str]],
    type_key: str,
    query: str,
    limit: int = MAX_SUGGESTIONS,
) -> list[str]:
    """ID выбранного типа, начинающиеся с query (без учёта регистра)."""
    if len(query) < MIN_QUERY_LEN:
        return []
    prefix = query.lower()
    result: list[str] = []
    seen: set[str] = set()
    for item in index.get(type_key, ()):
        if not isinstance(item, str):
            continue
        if item.lower().startswith(prefix) and item not in seen:
            seen.add(item)
            result.append(item)
            if len(result) >= limit:
                break
    return result
