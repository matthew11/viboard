"""Tests for orientation-driven layout selection and the layout lock."""

import pytest

from helpers import write_test_language_package
from viboard.language_detection import LanguageDetectionController
from viboard.layout_controller import LayoutController


class FakeEvent:
    def __init__(self, button=1, x=5, y=5):
        self.button = button
        self.x = x
        self.y = y


class LayoutHost:
    def __init__(self, config_dir):
        self.CONFIG_DIR = str(config_dir)
        self.layout_preferences = {}
        self.layouts = None
        self.language_detector = None


@pytest.fixture
def pure_layouts(tmp_path):
    host = LayoutHost(tmp_path / "config")
    write_test_language_package(host.CONFIG_DIR)
    host.layouts = LayoutController(host)
    host.language_detector = LanguageDetectionController(host)
    return host


def test_resolve_detected_language(pure_layouts):
    detector = pure_layouts.language_detector
    assert detector.resolve_detected_language("qq_QQ.UTF-8") == "qq"
    assert detector.resolve_detected_language("Example") == "qq"
    assert detector.resolve_detected_language("us") is None
    assert detector.resolve_detected_language("xx") is None
    assert detector.resolve_detected_language(None) is None


def test_layout_choices_are_filtered_by_language(pure_layouts):
    keys = [
        key
        for key, _label in pure_layouts.layouts.get_layout_choices_for_language(
            "qq"
        )
    ]
    assert "qq-compact" in keys
    assert "qq-full" in keys
    assert not any(key.startswith("de") for key in keys)


def test_preference_beats_metadata_default(pure_layouts):
    pure_layouts.layout_preferences = {"qq": {"landscape": "qq-full"}}
    assert (
        pure_layouts.layouts.resolve_layout_for_orientation("qq", "landscape")
        == "qq-full"
    )


def test_metadata_default_is_used_without_preference(pure_layouts):
    pure_layouts.layout_preferences = {}
    pure_layouts.layouts.language_metadata["qq"]["default_landscape"] = "full"
    assert (
        pure_layouts.layouts.resolve_layout_for_orientation("qq", "landscape")
        == "qq-full"
    )


def test_falls_back_to_other_orientation_preference(pure_layouts):
    pure_layouts.layout_preferences = {"qq": {"portrait": "qq-full"}}
    pure_layouts.layouts.language_metadata["qq"]["default_portrait"] = None
    pure_layouts.layouts.language_metadata["qq"]["default_landscape"] = None
    assert (
        pure_layouts.layouts.resolve_layout_for_orientation("qq", "landscape")
        == "qq-full"
    )


def test_falls_back_to_first_layout(pure_layouts):
    pure_layouts.layout_preferences = {}
    pure_layouts.layouts.language_metadata["qq"]["default_portrait"] = None
    pure_layouts.layouts.language_metadata["qq"]["default_landscape"] = None
    result = pure_layouts.layouts.resolve_layout_for_orientation(
        "qq", "landscape"
    )
    assert result in {
        key
        for key, _label in pure_layouts.layouts.get_layout_choices_for_language(
            "qq"
        )
    }


def test_orientation_change_applies_matching_layout(keyboard, monkeypatch):
    keyboard.language = "qq"
    keyboard.layout_preferences = {"qq": {"portrait": "qq-compact", "landscape": "qq-full"}}
    keyboard.layouts.current_orientation = "portrait"
    keyboard.layouts.keyboard_layout = "qq-compact"
    monkeypatch.setattr(keyboard.layouts, "get_screen_orientation", lambda: "landscape")

    keyboard.layouts.refresh_orientation()

    assert keyboard.layouts.current_orientation == "landscape"
    assert keyboard.layouts.keyboard_layout == "qq-full"


def test_locked_layout_ignores_orientation_change(keyboard, monkeypatch):
    keyboard.language = "qq"
    keyboard.layout_preferences = {"qq": {"portrait": "qq-compact", "landscape": "qq-full"}}
    keyboard.header_ui.set_layout_lock(True)
    keyboard.layouts.current_orientation = "portrait"
    keyboard.layouts.keyboard_layout = "qq-compact"
    monkeypatch.setattr(keyboard.layouts, "get_screen_orientation", lambda: "landscape")

    keyboard.layouts.refresh_orientation()

    assert keyboard.layouts.current_orientation == "landscape"
    assert keyboard.layouts.keyboard_layout == "qq-compact"


def test_unlocking_returns_to_orientation_layout(keyboard, monkeypatch):
    keyboard.language = "qq"
    keyboard.layout_preferences = {"qq": {"portrait": "qq-compact", "landscape": "qq-full"}}
    keyboard.header_ui.set_layout_lock(True)
    keyboard.layouts.current_orientation = "landscape"
    keyboard.layouts.keyboard_layout = "qq-compact"

    keyboard.header_ui.set_layout_lock(False)

    assert keyboard.layout_lock is False
    assert keyboard.layouts.keyboard_layout == "qq-full"


def test_apply_language_resolves_layout_for_current_orientation(keyboard):
    keyboard.layout_preferences = {"qq": {"portrait": "qq-compact", "landscape": "qq-full"}}
    keyboard.layouts.current_orientation = "landscape"

    keyboard.layouts.apply_language("qq")

    assert keyboard.language == "qq"
    assert keyboard.layouts.keyboard_layout == "qq-full"


def test_lock_button_behaviour(keyboard):
    header_ui = keyboard.header_ui
    button = header_ui.lock_button
    style = button.get_style_context()

    def click(event):
        header_ui.on_lock_button_press_event(button, event)
        header_ui.on_lock_button_release_event(button, event)

    assert keyboard.layout_lock is False
    assert not style.has_class("checked")
    assert button.get_can_focus() is False

    click(FakeEvent())
    assert keyboard.layout_lock is True
    assert style.has_class("checked")

    # A release without a preceding press must not toggle again.
    header_ui.on_lock_button_release_event(button, FakeEvent())
    assert keyboard.layout_lock is True

    click(FakeEvent())
    assert keyboard.layout_lock is False
    assert not style.has_class("checked")

    click(FakeEvent(button=3))
    assert keyboard.layout_lock is False


def test_lock_button_hover_matches_resting_style(make_keyboard):
    from viboard.gtk import Gtk

    config = (
        "[DEFAULT]\n"
        "bg_color = 0,0,0\n"
        "opacity = 0.9\n"
        "style_variant = enhanced\n"
        "gesture_enabled = False\n"
        "text_prediction_enabled = False\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    keyboard = make_keyboard(config)
    style = keyboard.header_ui.lock_button.get_style_context()
    for prop in ("background-color", "border-top-color"):
        normal = style.get_property(prop, Gtk.StateFlags.NORMAL)
        hover = style.get_property(prop, Gtk.StateFlags.PRELIGHT)
        assert normal.to_string() == hover.to_string(), (prop, normal, hover)


