"""Tests for system/user theme storage, validation and selector rules."""

import json

import pytest

from viboard.styles import get_style
from viboard.theme_library import (
    DEFAULT_THEME_ID,
    ThemeLibrary,
    ThemeLibraryError,
)


def _write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def test_system_themes_and_default_selector_are_shipped():
    library = ThemeLibrary(user_path=None)
    assert library.user_status == "missing"
    assert library.warnings == []
    themes = library.all_themes()
    assert themes[0].id == DEFAULT_THEME_ID
    assert themes[0].name == "Onboard Droid Theme"
    assert themes[0].style == "onboard"
    names = [theme.name for theme in themes]
    assert len(names) == len(set(names))
    for theme in themes[1:]:
        assert theme.style == "enhanced"
        assert get_style(theme.style) is not None
        assert theme.params["bg_color"].count(",") == 2
    assert library.selector_ids() == [theme.id for theme in themes]
    assert library.get("onboard").name == "Onboard Droid Theme"
    assert library.get("pink").params["bg_color"] == "255,105,183"
    assert library.selector_ids()[:3] == ["onboard", "black", "red"]
    assert library.get("onboard").source == "system"


def test_create_update_delete_user_theme_persists_and_updates_selector(tmp_path):
    user_file = tmp_path / "themes.json"
    library = ThemeLibrary(user_file)

    theme = library.create_theme(
        "My Theme", "enhanced", {"bg_color": " 10, 20, 30 "}
    )
    assert theme.id.startswith("user-")
    assert theme.params["bg_color"] == "10,20,30"
    assert theme.id in library.selector_ids()
    document = json.loads(user_file.read_text(encoding="utf-8"))
    assert document["schema"] == 1
    assert document["themes"][theme.id] == {
        "name": "My Theme",
        "style": "enhanced",
        "params": {
            "bg_color": "10,20,30",
            "backdrop_blur": False,
            "background_opacity": 1.0,
            "key_opacity": 1.0,
            "header_opacity": 1.0,
        },
    }
    assert document["selector"][-1] == theme.id

    updated = library.update_theme(
        theme.id, name="Renamed", params={"bg_color": "1,2,3"}
    )
    assert updated.name == "Renamed"
    assert updated.params["bg_color"] == "1,2,3"

    reloaded = ThemeLibrary(user_file)
    assert reloaded.get(theme.id).name == "Renamed"
    assert reloaded.get(theme.id).params["bg_color"] == "1,2,3"

    library.delete_theme(theme.id)
    assert library.get(theme.id) is None
    assert theme.id not in library.selector_ids()
    reloaded = ThemeLibrary(user_file)
    assert reloaded.get(theme.id) is None
    assert reloaded.selector_ids() == library.selector_ids()


def test_duplicate_names_and_bad_style_are_rejected(tmp_path):
    library = ThemeLibrary(tmp_path / "themes.json")
    with pytest.raises(ThemeLibraryError):
        library.create_theme("  ", "enhanced", {})
    with pytest.raises(ThemeLibraryError):
        library.create_theme("bad", "missing", {})
    theme = library.create_theme("Unique", "enhanced", {})
    with pytest.raises(ThemeLibraryError):
        library.create_theme("unique", "onboard", {})
    with pytest.raises(ThemeLibraryError):
        library.update_theme("onboard", name="Cannot edit preset")


def test_copying_preset_and_editing_it_keeps_system_preset_intact(tmp_path):
    library = ThemeLibrary(tmp_path / "themes.json")
    copied = library.copy_theme("pink")
    assert copied.id != "pink"
    assert copied.name == "Pink copy"
    assert copied.style == "enhanced"
    assert copied.params == {
        "bg_color": "255,105,183",
        "backdrop_blur": False,
        "background_opacity": 1.0,
        "key_opacity": 1.0,
        "header_opacity": 1.0,
    }
    assert copied.source == "user"
    assert copied.id in library.selector_ids()

    original = library.get("pink")
    assert original.source == "system"
    assert original.params["bg_color"] == "255,105,183"

    library.update_theme(copied.id, params={"bg_color": "9,9,9"})
    assert library.get("pink").params["bg_color"] == "255,105,183"
    assert library.get(copied.id).params["bg_color"] == "9,9,9"
    # A preset reference remains usable after its copy is edited.
    assert library.get("onboard") is not None


def test_user_entry_with_system_id_overrides_and_can_be_reset(tmp_path):
    user_file = tmp_path / "themes.json"
    theme_id = "black"
    _write_json(
        user_file,
        {
            "schema": 1,
            "themes": {
                theme_id: {
                    "name": "Custom Black",
                    "style": "enhanced",
                    "params": {"bg_color": "11,22,33"},
                }
            },
        },
    )
    library = ThemeLibrary(user_file)
    theme = library.get(theme_id)
    assert theme.name == "Custom Black"
    assert theme.params["bg_color"] == "11,22,33"
    assert theme.source == "override"
    assert library.can_edit(theme_id) is True
    assert library.can_reset(theme_id) is True
    assert library.selector_ids()[1] == theme_id

    library.reset_override(theme_id)
    reset = library.get(theme_id)
    assert reset.name == "Black"
    assert reset.params["bg_color"] == "0,0,0"
    assert reset.source == "system"
    assert library.can_reset(theme_id) is False
    reloaded = ThemeLibrary(user_file)
    assert reloaded.get(theme_id).source == "system"


def test_selector_is_ordered_configured_subset_and_can_be_empty(tmp_path):
    user_file = tmp_path / "themes.json"
    library = ThemeLibrary(user_file)
    library.set_selector(["red", "onboard", "red", "missing"])
    assert library.selector_ids() == ["red", "onboard"]
    assert "black" in library.effective  # hidden, not deleted
    document = json.loads(user_file.read_text(encoding="utf-8"))
    assert document["selector"] == ["red", "onboard"]

    library.set_selector([])
    assert library.selector_ids() == []
    reloaded = ThemeLibrary(user_file)
    assert reloaded.selector_ids() == []


def test_invalid_user_file_is_not_overwritten(tmp_path):
    user_file = tmp_path / "themes.json"
    original = "{not valid json"
    user_file.write_text(original, encoding="utf-8")
    library = ThemeLibrary(user_file)
    assert library.user_status == "invalid"
    assert library.get("onboard") is not None
    assert any("user themes" in warning for warning in library.warnings)
    with pytest.raises(ThemeLibraryError):
        library.create_theme("Blocked", "enhanced", {})
    assert user_file.read_text(encoding="utf-8") == original


def test_future_user_schema_is_left_untouched(tmp_path):
    user_file = tmp_path / "themes.json"
    _write_json(user_file, {"schema": 99, "themes": {}})
    original = user_file.read_text(encoding="utf-8")
    library = ThemeLibrary(user_file)
    assert library.user_status == "future"
    assert any("newer schema" in warning for warning in library.warnings)
    with pytest.raises(ThemeLibraryError):
        library.create_theme("Blocked", "enhanced", {})
    assert user_file.read_text(encoding="utf-8") == original


def test_invalid_entries_are_kept_when_writing_other_changes(tmp_path):
    user_file = tmp_path / "themes.json"
    _write_json(
        user_file,
        {
            "schema": 1,
            "unknown_top_level": {"keep": True},
            "themes": {
                "broken": {
                    "name": "Broken",
                    "style": "nonexistent",
                    "params": {},
                }
            },
        },
    )
    library = ThemeLibrary(user_file)
    assert library.get("broken") is None
    assert any("unknown style" in warning for warning in library.warnings)
    good = library.create_theme("Good", "enhanced", {"bg_color": "1,2,3"})
    document = json.loads(user_file.read_text(encoding="utf-8"))
    assert document["unknown_top_level"] == {"keep": True}
    assert document["themes"]["broken"]["style"] == "nonexistent"
    assert document["themes"][good.id]["name"] == "Good"


def test_missing_or_broken_system_file_uses_fallback_theme(tmp_path):
    library = ThemeLibrary(
        user_path=tmp_path / "themes.json",
        system_path=tmp_path / "missing.json",
    )
    assert library.get(DEFAULT_THEME_ID) is not None
    assert library.get(DEFAULT_THEME_ID).style == "onboard"
    assert any("system themes" in warning for warning in library.warnings)


def test_style_schema_normalizes_params_and_keeps_unknown_keys():
    enhanced = get_style("enhanced")
    params = enhanced.normalize_params(
        {"bg_color": " 12, 34, 56 ", "future": "kept"}
    )
    assert params == {
        "bg_color": "12,34,56",
        "backdrop_blur": False,
        "background_opacity": 1.0,
        "key_opacity": 1.0,
        "header_opacity": 1.0,
        "future": "kept",
    }
    assert enhanced.normalize_params({"bg_color": "999,0,0"}) == {
        "bg_color": "0,0,0",
        "backdrop_blur": False,
        "background_opacity": 1.0,
        "key_opacity": 1.0,
        "header_opacity": 1.0,
    }
    tokens = enhanced.resolve_tokens(params, 0.5)
    assert "42, 64, 86" in tokens["key_rgb_css"]
    assert "rgba(12, 34, 56" not in tokens["window_rgb_css"]
    onboard = get_style("onboard")
    assert onboard.normalize_params({"x": 1}) == {"x": 1}
    assert onboard.resolve_tokens({}, 1.0)["c_18_24_33"].startswith("rgba(18, 24, 33")


def test_component_opacity_params_normalize_and_clamp():
    enhanced = get_style("enhanced")
    params = enhanced.normalize_params(
        {
            "background_opacity": "0.5",
            "key_opacity": 2,
            "header_opacity": -1,
        }
    )
    assert params["background_opacity"] == 0.5
    assert params["key_opacity"] == 1.0
    assert params["header_opacity"] == 0.0
    bad = enhanced.normalize_params(
        {
            "background_opacity": "nonsense",
            "key_opacity": True,
            "header_opacity": float("nan"),
        }
    )
    assert bad["background_opacity"] == 1.0
    assert bad["key_opacity"] == 1.0
    assert bad["header_opacity"] == 1.0
