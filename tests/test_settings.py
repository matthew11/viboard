"""Tests for reading and writing settings.json."""

import json

FULL_CONFIG = """\
[DEFAULT]
bg_color = 10, 20, 30
opacity = 0.75
style_variant = enhanced
text_prediction_enabled = False
start_minimized = True
tray_icon_enabled = False
gesture_enabled = False
gesture_visual_feedback_enabled = False
language = en
auto_layout = False
auto_show_on_focus = False
auto_hide_enabled = False
auto_visibility_enabled = False
layout_lock = True
key_repeat_enabled = False
key_repeat_interval_ms = 250
lockscreen_height = 500
hold_priority = repeat
alternatives_enabled = False
show_altgr_values = True
show_shifted_values = non_letters
modifier_single_action = locked
modifier_double_action = off
modifier_long_action = panel
modifier_long_press_delay_ms = 650
width = 500
height = 400
pos_x = 11
pos_y = 22
"""


def test_reads_all_settings(make_keyboard):
    keyboard = make_keyboard(FULL_CONFIG)
    assert keyboard.bg_color == "10,20,30"
    assert keyboard.theme.opacity == "0.75"
    assert keyboard.style_variant == "enhanced"
    assert keyboard.start_minimized is True
    assert keyboard.tray_icon_enabled is False
    assert keyboard.suggestions_ui.text_prediction_enabled is False
    assert keyboard.language == "en"
    assert keyboard.auto_layout is False
    assert keyboard.auto_show_on_focus is False
    assert keyboard.auto_hide_enabled is False
    assert keyboard.auto_visibility_enabled is False
    assert keyboard.layout_lock is True
    assert keyboard.key_repeat_enabled is False
    assert keyboard.key_repeat_interval_ms == 250
    assert keyboard.lockscreen_height == 500
    assert keyboard.hold_priority == "repeat"
    assert keyboard.alternatives_enabled is False
    assert keyboard.show_altgr_values is True
    assert keyboard.show_shifted_values == "non_letters"
    assert keyboard.modifier_single_action == "locked"
    assert keyboard.modifier_double_action == "off"
    assert keyboard.modifier_long_action == "panel"
    assert keyboard.modifier_long_press_delay_ms == 650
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
    assert keyboard.theme.opacity == "0.90"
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
    assert isinstance(keyboard.input.gesture_enabled, bool)


def test_malformed_auto_hide_enabled_falls_back_to_enabled(make_keyboard):
    keyboard = make_keyboard("[DEFAULT]\nauto_hide_enabled = sometimes\n")
    assert keyboard.auto_hide_enabled is True


def test_save_settings_round_trip(make_keyboard, isolated_home):
    keyboard = make_keyboard(FULL_CONFIG)
    keyboard.layout_lock = False
    keyboard.tray_icon_enabled = True
    keyboard.key_repeat_enabled = True
    keyboard.key_repeat_interval_ms = 50
    keyboard.lockscreen_height = 420
    keyboard.hold_priority = "repeat"
    keyboard.alternatives_enabled = False
    keyboard.modifier_single_action = "locked"
    keyboard.modifier_double_action = "off"
    keyboard.modifier_long_action = "panel"
    keyboard.modifier_long_press_delay_ms = 650
    keyboard.language = "hu"
    keyboard.auto_show_on_focus = True
    keyboard.auto_hide_enabled = False
    keyboard.auto_visibility_enabled = False
    keyboard.layout_preferences = {"hu": {"portrait": "hu", "landscape": "hu-full"}}
    keyboard.settings_io.save_settings()

    with open(isolated_home / "settings.json", encoding="utf-8") as config_file:
        data = json.load(config_file)
    assert data["version"] == 1
    settings = data["settings"]

    assert "text_color" not in settings
    assert settings["layout_lock"] is False
    assert settings["tray_icon_enabled"] is True
    assert settings["key_repeat_enabled"] is True
    assert settings["key_repeat_interval_ms"] == 50
    assert settings["lockscreen_height"] == 420
    assert settings["hold_priority"] == "repeat"
    assert settings["alternatives_enabled"] is False
    assert settings["show_altgr_values"] is True
    assert settings["show_shifted_values"] == "non_letters"
    assert settings["modifier_single_action"] == "locked"
    assert settings["modifier_double_action"] == "off"
    assert settings["modifier_long_action"] == "panel"
    assert settings["modifier_long_press_delay_ms"] == 650
    assert settings["language"] == "hu"
    assert settings["auto_show_on_focus"] is True
    assert settings["auto_hide_enabled"] is False
    assert settings["auto_visibility_enabled"] is False
    assert data["languages"]["hu"]["layout_preferences"] == {
        "portrait": "hu",
        "landscape": "hu-full",
    }


def test_key_repeat_defaults_to_enabled_with_100ms_interval(make_keyboard):
    keyboard = make_keyboard()
    assert keyboard.tray_icon_enabled is True
    assert keyboard.key_repeat_enabled is True
    assert keyboard.key_repeat_interval_ms == 100
    assert keyboard.hold_priority == "alternatives"
    assert keyboard.alternatives_enabled is True
    assert keyboard.show_altgr_values is False
    assert keyboard.show_shifted_values == "off"
    assert keyboard.modifier_single_action == "oneshot"
    assert keyboard.modifier_double_action == "panel"
    assert keyboard.modifier_long_action == "locked"
    assert keyboard.modifier_long_press_delay_ms == 400
    assert keyboard.auto_show_on_focus is True
    assert keyboard.auto_hide_enabled is True
    assert keyboard.auto_visibility_enabled is True


def test_lockscreen_height_defaults_and_clamps(make_keyboard):
    keyboard = make_keyboard()
    assert keyboard.lockscreen_height == 370

    too_small = make_keyboard(
        "[DEFAULT]\nlockscreen_height = -20\nlanguage = en\nauto_layout = False\n"
    )
    assert too_small.lockscreen_height == 120

    too_large = make_keyboard(
        "[DEFAULT]\nlockscreen_height = 99999\nlanguage = en\nauto_layout = False\n"
    )
    assert too_large.lockscreen_height == 2000


def test_malformed_lockscreen_height_falls_back(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\nlockscreen_height = tall\n"
        "language = en\nauto_layout = False\n"
    )
    assert keyboard.lockscreen_height == 370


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


def test_modifier_long_press_delay_is_clamped(make_keyboard):
    low = make_keyboard(
        "[DEFAULT]\n"
        "modifier_long_press_delay_ms = 5\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    assert low.modifier_long_press_delay_ms == 100

    high = make_keyboard(
        "[DEFAULT]\n"
        "modifier_long_press_delay_ms = 99999\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    assert high.modifier_long_press_delay_ms == 2000


def test_malformed_modifier_long_press_delay_falls_back(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        "modifier_long_press_delay_ms = slow\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    assert keyboard.modifier_long_press_delay_ms == 400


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


def test_window_local_settings_survive_shared_settings_rebuild(
    make_keyboard, isolated_home
):
    # Rebuilding a window passes the live KeyboardSettings bag, which makes
    # __init__ skip read_settings(). The per-window state must still be loaded
    # from the already saved configuration.
    from viboard import window
    from viboard.panel import NoopPanelBackend

    normal = make_keyboard()
    normal.theme.opacity = "0.55"
    normal.suggestions_ui.text_prediction_enabled = False
    normal.input.gesture_enabled = False
    normal.input.gesture_visual_feedback_enabled = False
    normal.width = 500
    normal.height = 400
    normal.pos_x = 11
    normal.pos_y = 22
    normal.settings_io.save_settings()

    rebuilt = window.VirtualKeyboard(
        keyboard_settings=normal.keyboard_settings,
        panel_backend=NoopPanelBackend(),
    )
    try:
        assert rebuilt.theme.opacity == "0.55"
        assert rebuilt.suggestions_ui.text_prediction_enabled is False
        assert rebuilt.input.gesture_enabled is False
        assert rebuilt.input.gesture_visual_feedback_enabled is False
        assert rebuilt.width == 500
        assert rebuilt.height == 400
        assert (rebuilt.pos_x, rebuilt.pos_y) == (11, 22)
    finally:
        rebuilt.destroy()


def test_lockscreen_uses_the_same_live_settings_object(make_keyboard):
    normal = make_keyboard()
    normal.bg_color = "10,20,30"
    normal.style_variant = "enhanced"
    normal.show_shifted_values = "all"
    normal.key_repeat_enabled = False
    normal.key_repeat_interval_ms = 250
    normal.lockscreen_height = 420
    normal.hold_priority = "repeat"
    normal.alternatives_enabled = False
    normal.modifier_single_action = "locked"
    normal.modifier_long_press_delay_ms = 700
    normal.language = "hu"
    normal.layout_preferences = {
        "hu": {"portrait": "hu", "landscape": "hu-full"}
    }

    lockscreen = make_keyboard(
        role="lockscreen",
        keyboard_settings=normal.keyboard_settings,
    )

    assert lockscreen.keyboard_settings is normal.keyboard_settings
    assert lockscreen.bg_color == "10,20,30"
    assert lockscreen.style_variant == "enhanced"
    assert lockscreen.show_shifted_values == "all"
    assert lockscreen.key_repeat_enabled is False
    assert lockscreen.key_repeat_interval_ms == 250
    assert lockscreen.lockscreen_height == 420
    assert lockscreen.hold_priority == "repeat"
    assert lockscreen.alternatives_enabled is False
    assert lockscreen.modifier_single_action == "locked"
    assert lockscreen.modifier_long_press_delay_ms == 700
    assert lockscreen.language == "hu"


def test_lockscreen_overrides_do_not_touch_shared_settings(make_keyboard):
    normal = make_keyboard()
    normal.theme.opacity = "0.55"
    normal.suggestions_ui.text_prediction_enabled = True
    normal.input.gesture_enabled = True
    normal.input.gesture_visual_feedback_enabled = True

    lockscreen = make_keyboard(
        role="lockscreen",
        keyboard_settings=normal.keyboard_settings,
    )

    assert lockscreen.theme.opacity == "1.00"
    assert lockscreen.suggestions_ui.text_prediction_enabled is False
    assert lockscreen.input.gesture_enabled is False
    assert lockscreen.input.gesture_visual_feedback_enabled is False

    # The lock-screen overrides must stay local to that window.
    assert normal.theme.opacity == "0.55"
    assert normal.suggestions_ui.text_prediction_enabled is True
    assert normal.input.gesture_enabled is True
    assert normal.input.gesture_visual_feedback_enabled is True


def test_lockscreen_refreshes_layout_after_shared_language_change(make_keyboard):
    normal = make_keyboard()
    lockscreen = make_keyboard(
        role="lockscreen",
        keyboard_settings=normal.keyboard_settings,
    )
    assert lockscreen.language == "en"

    normal.layouts.apply_language("hu")
    lockscreen.refresh_settings_ui()

    assert lockscreen.language == "hu"
    assert lockscreen.layouts.keyboard_layout == normal.layouts.keyboard_layout
