"""Tests for orientation-driven layout selection and the layout lock."""


def test_resolve_detected_language(keyboard):
    assert keyboard.resolve_detected_language("hu_HU.UTF-8") == "hu"
    assert keyboard.resolve_detected_language("de_DE") == "de"
    assert keyboard.resolve_detected_language("us") is None
    assert keyboard.resolve_detected_language("xx") is None
    assert keyboard.resolve_detected_language(None) is None


def test_layout_choices_are_filtered_by_language(keyboard):
    keys = [key for key, _label in keyboard.get_layout_choices_for_language("hu")]
    assert "hu" in keys
    assert "hu-full" in keys
    assert not any(key.startswith("de") for key in keys)


def test_preference_beats_metadata_default(keyboard):
    keyboard.language = "hu"
    keyboard.layout_preferences = {"hu": {"landscape": "hu-full"}}
    assert keyboard.resolve_layout_for_orientation("hu", "landscape") == "hu-full"


def test_metadata_default_is_used_without_preference(keyboard):
    keyboard.layout_preferences = {}
    keyboard.language_metadata["hu"]["default_landscape"] = "full"
    assert keyboard.resolve_layout_for_orientation("hu", "landscape") == "hu-full"


def test_falls_back_to_other_orientation_preference(keyboard):
    keyboard.layout_preferences = {"hu": {"portrait": "hu-full"}}
    keyboard.language_metadata["hu"]["default_portrait"] = None
    keyboard.language_metadata["hu"]["default_landscape"] = None
    assert keyboard.resolve_layout_for_orientation("hu", "landscape") == "hu-full"


def test_falls_back_to_first_layout(keyboard):
    keyboard.layout_preferences = {}
    keyboard.language_metadata["hu"]["default_portrait"] = None
    keyboard.language_metadata["hu"]["default_landscape"] = None
    result = keyboard.resolve_layout_for_orientation("hu", "landscape")
    assert result in {key for key, _label in keyboard.get_layout_choices_for_language("hu")}


def test_orientation_change_applies_matching_layout(keyboard, monkeypatch):
    keyboard.language = "hu"
    keyboard.layout_preferences = {"hu": {"portrait": "hu", "landscape": "hu-full"}}
    keyboard.current_orientation = "portrait"
    keyboard.keyboard_layout = "hu"
    monkeypatch.setattr(keyboard, "get_screen_orientation", lambda: "landscape")

    keyboard.refresh_orientation()

    assert keyboard.current_orientation == "landscape"
    assert keyboard.keyboard_layout == "hu-full"


def test_locked_layout_ignores_orientation_change(keyboard, monkeypatch):
    keyboard.language = "hu"
    keyboard.layout_preferences = {"hu": {"portrait": "hu", "landscape": "hu-full"}}
    keyboard.set_layout_lock(True)
    keyboard.current_orientation = "portrait"
    keyboard.keyboard_layout = "hu"
    monkeypatch.setattr(keyboard, "get_screen_orientation", lambda: "landscape")

    keyboard.refresh_orientation()

    assert keyboard.current_orientation == "landscape"
    assert keyboard.keyboard_layout == "hu"


def test_unlocking_returns_to_orientation_layout(keyboard, monkeypatch):
    keyboard.language = "hu"
    keyboard.layout_preferences = {"hu": {"portrait": "hu", "landscape": "hu-full"}}
    keyboard.set_layout_lock(True)
    keyboard.current_orientation = "landscape"
    keyboard.keyboard_layout = "hu"

    keyboard.set_layout_lock(False)

    assert keyboard.layout_lock is False
    assert keyboard.keyboard_layout == "hu-full"


def test_apply_language_resolves_layout_for_current_orientation(keyboard):
    keyboard.layout_preferences = {"hu": {"portrait": "hu", "landscape": "hu-full"}}
    keyboard.current_orientation = "landscape"

    keyboard.apply_language("hu")

    assert keyboard.language == "hu"
    assert keyboard.keyboard_layout == "hu-full"
