"""Архивные бэкапы целевого мода перед применением (SPEC.md: F-07)."""

from __future__ import annotations

import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterable

# Максимум архивов в папке backups/. Меняйте значение, чтобы изменить лимит.
MAX_BACKUPS = 15

APP_ROOT = Path(__file__).resolve().parent.parent


def default_backups_dir() -> Path:
    """Папка backups/ рядом с программой (app.py)."""
    return APP_ROOT / "backups"


def _unique_archive_path(backups_dir: Path, now: datetime) -> Path:
    stem = now.strftime("%Y-%m-%d_%H-%M-%S")
    candidate = backups_dir / f"{stem}.zip"
    counter = 1
    while candidate.exists():
        candidate = backups_dir / f"{stem}_{counter}.zip"
        counter += 1
    return candidate


def prune_backups(backups_dir: Path, max_backups: int | None = None) -> list[Path]:
    """Удаляет самые старые архивы, оставляя не больше max_backups."""
    if max_backups is None:
        max_backups = MAX_BACKUPS
    if max_backups < 0:
        max_backups = 0

    archives = sorted(
        (p for p in Path(backups_dir).glob("*.zip") if p.is_file()),
        key=lambda p: p.name,
    )
    removed: list[Path] = []
    while len(archives) > max_backups:
        oldest = archives.pop(0)
        try:
            oldest.unlink()
            removed.append(oldest)
        except OSError:
            break
    return removed


def create_backup(
    *,
    backups_dir: Path,
    files: Iterable[Path],
    mod_root: Path,
    source_ini: Path,
    target_ini: Path,
    now: datetime | None = None,
) -> Path:
    """Создаёт zip-архив с readme.txt и существующими файлами из files.

    Файлы складываются в архив как files/<путь относительно корня целевого мода>.
    Несуществующие файлы (которые только будут созданы) пропускаются.
    После создания старые архивы сверх MAX_BACKUPS удаляются.
    """
    backups_dir = Path(backups_dir)
    mod_root = Path(mod_root)
    backups_dir.mkdir(parents=True, exist_ok=True)
    if now is None:
        now = datetime.now()

    archive_path = _unique_archive_path(backups_dir, now)
    tmp_path = archive_path.with_suffix(".zip.tmp")

    entries: list[tuple[Path, str]] = []
    for raw_file in files:
        file_path = Path(raw_file)
        if not file_path.is_file():
            continue
        rel = file_path.resolve().relative_to(mod_root.resolve())
        entries.append((file_path, "files/" + rel.as_posix()))

    # Повторы путей убираем, порядок сохраняем.
    seen: set[str] = set()
    unique_entries: list[tuple[Path, str]] = []
    for file_path, arcname in entries:
        if arcname in seen:
            continue
        seen.add(arcname)
        unique_entries.append((file_path, arcname))

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("readme.txt", f"{source_ini}\n{target_ini}\n")
            for file_path, arcname in unique_entries:
                zf.write(file_path, arcname)
        tmp_path.replace(archive_path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    prune_backups(backups_dir)
    return archive_path
