"""Pure tests for shared value coercion helpers."""

from viboard.coercion import normalize_bool


def test_normalize_bool_preserves_booleans():
    assert normalize_bool(True) is True
    assert normalize_bool(False, default=True) is False


def test_normalize_bool_parses_string_values():
    for value in ("1", "true", "YES", " on "):
        assert normalize_bool(value) is True
    for value in ("0", "false", "NO", " off "):
        assert normalize_bool(value, default=True) is False


def test_normalize_bool_falls_back_to_default():
    assert normalize_bool(None) is False
    assert normalize_bool("maybe", default=True) is True
    assert normalize_bool(1, default=True) is True
