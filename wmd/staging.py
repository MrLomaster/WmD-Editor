"""Очистка накопителя `.Editor` (SPEC.md: F-06)."""

from __future__ import annotations

import shutil
from pathlib import Path


def clear_staging(editor_dir: Path) -> None:
    """Удаляет всё содержимое `.Editor`, оставляя саму папку.

    Если папки нет — ничего не делает.
    """
    editor_dir = Path(editor_dir)
    if not editor_dir.is_dir():
        return
    for child in list(editor_dir.iterdir()):
        try:
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
        except FileNotFoundError:
            continue
