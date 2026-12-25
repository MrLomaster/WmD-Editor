"""Тесты settings.ini (SPEC.md: F-10)."""

import wmd.settings as settings


def test_load_settings_missing_file_returns_empty_paths(tmp_path):
    loaded = settings.load_settings(tmp_path / "settings.ini")
    assert loaded == settings.Settings()


def test_save_and_load_settings_roundtrip(tmp_path):
    path = tmp_path / "settings.ini"
    source = r"F:\Mods\SourceMod\Data\INI"
    target = r"F:\Mods\TargetMod\1.49\Data\INI"

    settings.save_settings(source, target, path=path)

    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "[Paths]" in text
    loaded = settings.load_settings(path)
    assert loaded.source == source
    assert loaded.target == target


def test_broken_settings_file_returns_empty_paths(tmp_path):
    path = tmp_path / "settings.ini"
    path.write_text("это не ini-файл [[[", encoding="utf-8")

    loaded = settings.load_settings(path)

    assert loaded == settings.Settings()
