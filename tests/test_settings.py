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
key_repeat_enabled = False
key_repeat_interval_ms = 250
hold_priority = repeat
alternatives_enabled = False
show_altgr_values = True
show_shifted_values = non_letters
modifier_single_action = locked
modifier_double_action = off
modifier_long_action = panel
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
    assert keyboard.key_repeat_enabled is False
    assert keyboard.key_repeat_interval_ms == 250
    assert keyboard.hold_priority == "repeat"
    assert keyboard.alternatives_enabled is False
    assert keyboard.show_altgr_values is True
    assert keyboard.show_shifted_values == "non_letters"
    assert keyboard.modifier_single_action == "locked"
    assert keyboard.modifier_double_action == "off"
    assert keyboard.modifier_long_action == "panel"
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
    keyboard.key_repeat_enabled = True
    keyboard.key_repeat_interval_ms = 50
    keyboard.hold_priority = "repeat"
    keyboard.alternatives_enabled = False
    keyboard.modifier_single_action = "locked"
    keyboard.modifier_double_action = "off"
    keyboard.modifier_long_action = "panel"
    keyboard.language = "hu"
    keyboard.layout_preferences = {"hu": {"portrait": "hu", "landscape": "hu-full"}}
    keyboard.save_settings()

    parser = configparser.ConfigParser()
    parser.read(isolated_home / "settings.conf")

    assert parser.getboolean("DEFAULT", "layout_lock") is False
    assert parser.getboolean("DEFAULT", "key_repeat_enabled") is True
    assert parser.getint("DEFAULT", "key_repeat_interval_ms") == 50
    assert parser.get("DEFAULT", "hold_priority") == "repeat"
    assert parser.getboolean("DEFAULT", "alternatives_enabled") is False
    assert parser.getboolean("DEFAULT", "show_altgr_values") is True
    assert parser.get("DEFAULT", "show_shifted_values") == "non_letters"
    assert parser.get("DEFAULT", "modifier_single_action") == "locked"
    assert parser.get("DEFAULT", "modifier_double_action") == "off"
    assert parser.get("DEFAULT", "modifier_long_action") == "panel"
    assert parser.get("DEFAULT", "language") == "hu"
    assert parser.get("hu", "layout_portrait") == "hu"
    assert parser.get("hu", "layout_landscape") == "hu-full"


def test_key_repeat_defaults_to_enabled_with_100ms_interval(make_keyboard):
    keyboard = make_keyboard()
    assert keyboard.key_repeat_enabled is True
    assert keyboard.key_repeat_interval_ms == 100
    assert keyboard.hold_priority == "alternatives"
    assert keyboard.alternatives_enabled is True
    assert keyboard.show_altgr_values is False
    assert keyboard.show_shifted_values == "off"
    assert keyboard.modifier_single_action == "oneshot"
    assert keyboard.modifier_double_action == "panel"
    assert keyboard.modifier_long_action == "locked"


def test_invalid_shifted_values_mode_falls_back_to_off(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        "show_shifted_values = something-else\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    assert keyboard.show_shifted_values == "off"


def test_shifted_values_accepts_hyphenated_non_letters(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        "show_shifted_values = non-letters\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    assert keyboard.show_shifted_values == "non_letters"


def test_invalid_hold_priority_falls_back(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        "hold_priority = something-else\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    assert keyboard.hold_priority == "alternatives"


def test_invalid_modifier_actions_fall_back_to_defaults(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        "modifier_single_action = nope\n"
        "modifier_double_action = panel-ish\n"
        "modifier_long_action = somewhere\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    assert keyboard.modifier_single_action == "oneshot"
    assert keyboard.modifier_double_action == "panel"
    assert keyboard.modifier_long_action == "locked"


def test_key_repeat_interval_is_clamped(make_keyboard):
    low = make_keyboard(
        "[DEFAULT]\nkey_repeat_interval_ms = 5\nlanguage = en\nauto_layout = False\n"
    )
    assert low.key_repeat_interval_ms == 20

    high = make_keyboard(
        "[DEFAULT]\nkey_repeat_interval_ms = 9999\nlanguage = en\nauto_layout = False\n"
    )
    assert high.key_repeat_interval_ms == 500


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
