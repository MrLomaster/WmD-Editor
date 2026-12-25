"""Тест сборки индекса ID из папки INI (SPEC.md: F-04)."""

import wmd.index as index


def _make_ini_dir(tmp_path):
    ini_dir = tmp_path / "mod" / "Data" / "INI"
    (ini_dir / "Object").mkdir(parents=True)

    (ini_dir / "Object" / "units.ini").write_text(
        "\n".join(
            [
                "; комментарий",
                "Object TestTank",
                "  Behavior = Something",
                "  Object = NestedReference",
                "End",
                "Object AnotherTank",
                "End",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (ini_dir / "Weapon.ini").write_text(
        "\n".join(
            [
                "Weapon TestGun",
                "  FireSound = Sound",
                "End",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return ini_dir


def test_build_id_index_collects_top_level_blocks_by_type(tmp_path):
    ini_dir = _make_ini_dir(tmp_path)

    idx = index.build_id_index(ini_dir)

    assert "TestTank" in idx["Object"]
    assert "AnotherTank" in idx["Object"]
    assert "NestedReference" not in idx["Object"]
    assert idx["Weapon"] == ["TestGun"]


def test_build_id_index_handles_missing_files(tmp_path):
    ini_dir = tmp_path / "empty" / "Data" / "INI"
    ini_dir.mkdir(parents=True)

    idx = index.build_id_index(ini_dir)

    assert idx.get("Object", []) == []
    assert idx.get("Weapon", []) == []
