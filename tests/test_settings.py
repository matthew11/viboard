"""Tests for reading and writing settings.conf."""

import configparser

FULL_CONFIG = """\
[DEFAULT]
bg_color = 10, 20, 30
opacity = 0.75
text_color = black
style_variant = classic
text_prediction_enabled = False
start_minimized = True
gesture_enabled = False
gesture_visual_feedback_enabled = False
language = en
auto_layout = False
layout_lock = True
width = 500
height = 400
pos_x = 11
pos_y = 22
"""


def test_reads_all_settings(make_keyboard):
    keyboard = make_keyboard(FULL_CONFIG)
    assert keyboard.bg_color == "10,20,30"
    assert keyboard.opacity == "0.75"
    assert keyboard.text_color == "black"
    assert keyboard.style_variant == "classic"
    assert keyboard.start_minimized is True
    assert keyboard.text_prediction_enabled is False
    assert keyboard.language == "en"
    assert keyboard.auto_layout is False
    assert keyboard.layout_lock is True
    assert (keyboard.pos_x, keyboard.pos_y) == (11, 22)


def test_missing_colour_options_keep_defaults_and_load_prefs(make_keyboard):
    # bg_color/opacity are absent: the whole read must not abort.
    config = (
        "[DEFAULT]\n"
        "language = hu\n"
        "auto_layout = False\n"
        "[hu]\n"
        "layout_portrait = hu\n"
        "layout_landscape = hu-full\n"
    )
    keyboard = make_keyboard(config)
    assert keyboard.bg_color == "0,0,0"
    assert keyboard.opacity == "0.90"
    assert keyboard.language == "hu"
    assert keyboard.layout_preferences == {
        "hu": {"portrait": "hu", "landscape": "hu-full"}
    }


def test_malformed_boolean_does_not_crash(make_keyboard):
    config = (
        "[DEFAULT]\n"
        "gesture_enabled = maybe\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    keyboard = make_keyboard(config)  # must not raise
    assert isinstance(keyboard.gesture_enabled, bool)


def test_save_settings_round_trip(make_keyboard, isolated_home):
    keyboard = make_keyboard(FULL_CONFIG)
    keyboard.layout_lock = False
    keyboard.language = "hu"
    keyboard.layout_preferences = {"hu": {"portrait": "hu", "landscape": "hu-full"}}
    keyboard.save_settings()

    parser = configparser.ConfigParser()
    parser.read(isolated_home / "settings.conf")

    assert parser.getboolean("DEFAULT", "layout_lock") is False
    assert parser.get("DEFAULT", "language") == "hu"
    assert parser.get("hu", "layout_portrait") == "hu"
    assert parser.get("hu", "layout_landscape") == "hu-full"


def test_invalid_layout_names_are_sanitised(make_keyboard):
    config = (
        "[DEFAULT]\n"
        "language = en\n"
        "auto_layout = False\n"
        "[zz]\n"
        "layout_portrait = does-not-exist\n"
    )
    keyboard = make_keyboard(config)
    # Unknown keys are dropped, and no stray section is kept.
    assert "zz" not in keyboard.layout_preferences
