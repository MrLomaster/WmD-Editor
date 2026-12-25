"""Сохранение путей «Откуда»/«Куда» в settings.ini (SPEC.md: F-10)."""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path

SETTINGS_FILENAME = "settings.ini"
SECTION = "Paths"
KEY_SOURCE = "source"
KEY_TARGET = "target"

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    source: str = ""
    target: str = ""


def default_settings_path() -> Path:
    """settings.ini в папке проекта (рядом с app.py)."""
    return PROJECT_ROOT / SETTINGS_FILENAME


def load_settings(path: Path | None = None) -> Settings:
    """Читает settings.ini. Отсутствие или повреждение файла — пустые пути."""
    settings_path = Path(path) if path is not None else default_settings_path()
    if not settings_path.is_file():
        return Settings()

    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(settings_path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return Settings()

    if not parser.has_section(SECTION):
        return Settings()

    source = parser.get(SECTION, KEY_SOURCE, fallback="").strip()
    target = parser.get(SECTION, KEY_TARGET, fallback="").strip()
    return Settings(source=source, target=target)


def save_settings(source: str, target: str, *, path: Path | None = None) -> Path:
    """Атомарно записывает пути в settings.ini (UTF-8)."""
    settings_path = Path(path) if path is not None else default_settings_path()
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = settings_path.with_name(settings_path.name + ".tmp")
    content = (
        f"[{SECTION}]\n"
        f"{KEY_SOURCE} = {source.strip()}\n"
        f"{KEY_TARGET} = {target.strip()}\n"
    )
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(settings_path)
    return settings_path
