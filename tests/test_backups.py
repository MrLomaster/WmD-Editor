"""Тесты модуля бэкапов (SPEC.md: F-06, F-07)."""

from datetime import datetime, timedelta
from pathlib import Path
import zipfile

import pytest

import wmd.backups as backups


def _make_mod(tmp_path: Path) -> tuple[Path, Path]:
    """Создаёт мини-мод с несколькими файлами и возвращает (корень мода, INI)."""
    mod_root = tmp_path / "TargetMod" / "1.0"
    ini_dir = mod_root / "Data" / "INI"
    (ini_dir / "Object").mkdir(parents=True)
    (mod_root / "Art" / "W3D").mkdir(parents=True)

    (ini_dir / "Weapon.ini").write_text("Weapon Original\nEnd\n", encoding="utf-8")
    (ini_dir / "Object" / "editor_Object.ini").write_text(
        "Object Old\nEnd\n", encoding="utf-8"
    )
    (mod_root / "Art" / "W3D" / "tank.w3d").write_bytes(b"W3D-DATA")

    return mod_root, ini_dir


def _source_ini(tmp_path: Path) -> Path:
    path = tmp_path / "SourceMod" / "2.0" / "Data" / "INI"
    path.mkdir(parents=True)
    return path


def test_backup_creates_zip_with_readme_and_relative_files(tmp_path: Path):
    mod_root, target_ini = _make_mod(tmp_path)
    source_ini = _source_ini(tmp_path)
    backups_dir = tmp_path / "backups"

    affected = [
        target_ini / "Weapon.ini",
        target_ini / "Object" / "editor_Object.ini",
        mod_root / "Art" / "W3D" / "tank.w3d",
    ]
    result = backups.create_backup(
        backups_dir=backups_dir,
        files=affected,
        mod_root=mod_root,
        source_ini=source_ini,
        target_ini=target_ini,
        now=datetime(2026, 12, 23, 14, 30, 5),
    )

    assert result == backups_dir / "2026-12-23_14-30-05.zip"
    assert result.is_file()

    with zipfile.ZipFile(result) as zf:
        names = set(zf.namelist())
        assert "readme.txt" in names
        assert "files/Data/INI/Weapon.ini" in names
        assert "files/Data/INI/Object/editor_Object.ini" in names
        assert "files/Art/W3D/tank.w3d" in names

        assert zf.read("files/Data/INI/Weapon.ini") == (target_ini / "Weapon.ini").read_bytes()
        assert zf.read("files/Art/W3D/tank.w3d") == b"W3D-DATA"

        readme = zf.read("readme.txt").decode("utf-8")
        assert readme.splitlines() == [str(source_ini), str(target_ini)]


def test_backup_readme_has_exactly_two_lines(tmp_path: Path):
    mod_root, target_ini = _make_mod(tmp_path)
    source_ini = _source_ini(tmp_path)

    archive = backups.create_backup(
        backups_dir=tmp_path / "backups",
        files=[],
        mod_root=mod_root,
        source_ini=source_ini,
        target_ini=target_ini,
        now=datetime(2026, 1, 1, 0, 0, 0),
    )

    with zipfile.ZipFile(archive) as zf:
        lines = zf.read("readme.txt").decode("utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0] == str(source_ini)
    assert lines[1] == str(target_ini)


def test_backup_skips_missing_affected_files(tmp_path: Path):
    """Файлы, которые только будут созданы, в архив попасть не должны."""
    mod_root, target_ini = _make_mod(tmp_path)
    source_ini = _source_ini(tmp_path)
    missing = target_ini / "Weapon.ini"  # существует
    not_yet = target_ini / "NewFile.ini"  # ещё не создан

    archive = backups.create_backup(
        backups_dir=tmp_path / "backups",
        files=[missing, not_yet],
        mod_root=mod_root,
        source_ini=source_ini,
        target_ini=target_ini,
        now=datetime(2026, 1, 1, 0, 0, 0),
    )

    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist())
    assert "files/Data/INI/Weapon.ini" in names
    assert "files/Data/INI/NewFile.ini" not in names


def test_backup_respects_max_backups_constant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    assert backups.MAX_BACKUPS == 15

    monkeypatch.setattr(backups, "MAX_BACKUPS", 3)

    mod_root, target_ini = _make_mod(tmp_path)
    source_ini = _source_ini(tmp_path)
    backups_dir = tmp_path / "backups"
    start = datetime(2026, 1, 1, 12, 0, 0)

    created = []
    for i in range(5):
        archive = backups.create_backup(
            backups_dir=backups_dir,
            files=[target_ini / "Weapon.ini"],
            mod_root=mod_root,
            source_ini=source_ini,
            target_ini=target_ini,
            now=start + timedelta(seconds=i),
        )
        created.append(archive)

    remaining = sorted(backups_dir.glob("*.zip"))
    assert remaining == created[-3:]
    assert not created[0].exists()
    assert not created[1].exists()


def test_backup_rotation_works_with_default_limit(tmp_path: Path):
    mod_root, target_ini = _make_mod(tmp_path)
    source_ini = _source_ini(tmp_path)
    backups_dir = tmp_path / "backups"
    start = datetime(2026, 1, 1, 0, 0, 0)

    for i in range(backups.MAX_BACKUPS + 2):
        backups.create_backup(
            backups_dir=backups_dir,
            files=[],
            mod_root=mod_root,
            source_ini=source_ini,
            target_ini=target_ini,
            now=start + timedelta(seconds=i),
        )

    assert len(list(backups_dir.glob("*.zip"))) == backups.MAX_BACKUPS
