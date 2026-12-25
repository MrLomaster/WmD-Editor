"""Тесты подсказок ID (SPEC.md: F-04)."""

import wmd.index as index


def _sample_index() -> dict[str, list[str]]:
    return {
        "Object": ["RussiaBM21", "rusTank", "BelarusTruck", "USA_Ranger", "Raptor"],
        "Weapon": ["RussiaGun", "RusCannon", "LaserRifle"],
        "CBTN": ["Command_RussiaBM21"],
    }


def test_no_suggestions_for_query_shorter_than_three_chars():
    idx = _sample_index()
    assert index.find_suggestions(idx, "Object", "") == []
    assert index.find_suggestions(idx, "Object", "R") == []
    assert index.find_suggestions(idx, "Object", "Ru") == []


def test_suggestions_match_prefix_case_insensitively():
    idx = _sample_index()
    found = index.find_suggestions(idx, "Object", "RUS")
    assert set(found) == {"RussiaBM21", "rusTank"}
    assert "BelarusTruck" not in found  # совпадение не в начале строки


def test_suggestions_are_filtered_by_type():
    idx = _sample_index()
    assert set(index.find_suggestions(idx, "Weapon", "rus")) == {
        "RussiaGun",
        "RusCannon",
    }
    assert index.find_suggestions(idx, "Science", "rus") == []
    assert index.find_suggestions(idx, "UnknownType", "rus") == []


def test_suggestions_require_at_least_three_chars_of_query_for_prefix():
    idx = {"Object": ["abcXYZ", "abXYZ", "aXYZ"]}
    assert index.find_suggestions(idx, "Object", "abc") == ["abcXYZ"]
    assert index.find_suggestions(idx, "Object", "abw") == []


def test_suggestions_are_limited_to_50():
    candidates = [f"Unit{i:03d}" for i in range(80)]
    idx = {"Object": candidates}

    found = index.find_suggestions(idx, "Object", "Unit")

    assert len(found) == 50
    assert len(set(found)) == 50
    assert all(item in candidates for item in found)


def test_find_suggestions_handles_missing_type_key():
    assert index.find_suggestions({}, "Object", "rus") == []
