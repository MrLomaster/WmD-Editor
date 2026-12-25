"""Тесты очистки накопителя `.Editor` (SPEC.md: F-06)."""

from pathlib import Path

import wmd.staging as staging


def test_clear_staging_removes_files_and_nested_dirs_but_keeps_folder(tmp_path: Path):
    editor_dir = tmp_path / ".Editor"
    (editor_dir / "Nested").mkdir(parents=True)
    (editor_dir / "Object.ini").write_text("Object X\nEnd\n", encoding="utf-8")
    (editor_dir / "this_Object.ini").write_text("Object Y\nEnd\n", encoding="utf-8")
    (editor_dir / "tank.w3d").write_bytes(b"W3D")
    (editor_dir / "Nested" / "deep.txt").write_text("data", encoding="utf-8")

    staging.clear_staging(editor_dir)

    assert editor_dir.is_dir()
    assert list(editor_dir.iterdir()) == []


def test_clear_staging_missing_folder_does_not_fail(tmp_path: Path):
    missing = tmp_path / "NoSuchEditor"

    staging.clear_staging(missing)

    assert not missing.exists()
