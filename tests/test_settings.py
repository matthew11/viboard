"""Tests for reading and writing settings.json."""

import json
from types import SimpleNamespace

from viboard.constants import SHIFTED_VALUES_MODES, SHIFTED_VALUES_OFF
from viboard.settings_io import SettingsIOController
from viboard.ui.appearance import (
    APPEARANCE_DOCKED_LANDSCAPE,
    APPEARANCE_DOCKED_PORTRAIT,
    APPEARANCE_FLOATING_LANDSCAPE,
    APPEARANCE_FLOATING_PORTRAIT,
    default_appearance,
)
from viboard.ui.theme_library import DEFAULT_THEME_ID, ThemeLibrary
from viboard.ui.window import VirtualKeyboard


class SettingsHost:
    """Minimal host for exercising the settings reader without GTK widgets."""

    KEY_REPEAT_MIN_INTERVAL_MS = VirtualKeyboard.KEY_REPEAT_MIN_INTERVAL_MS
    KEY_REPEAT_MAX_INTERVAL_MS = VirtualKeyboard.KEY_REPEAT_MAX_INTERVAL_MS
    KEY_REPEAT_DEFAULT_INTERVAL_MS = (
        VirtualKeyboard.KEY_REPEAT_DEFAULT_INTERVAL_MS
    )
    LOCKSCREEN_HEIGHT_DEFAULT = VirtualKeyboard.LOCKSCREEN_HEIGHT_DEFAULT
    LOCKSCREEN_HEIGHT_MIN = VirtualKeyboard.LOCKSCREEN_HEIGHT_MIN
    LOCKSCREEN_HEIGHT_MAX = VirtualKeyboard.LOCKSCREEN_HEIGHT_MAX
    MODIFIER_LONG_PRESS_DEFAULT_MS = (
        VirtualKeyboard.MODIFIER_LONG_PRESS_DEFAULT_MS
    )
    MODIFIER_LONG_PRESS_MIN_MS = VirtualKeyboard.MODIFIER_LONG_PRESS_MIN_MS
    MODIFIER_LONG_PRESS_MAX_MS = VirtualKeyboard.MODIFIER_LONG_PRESS_MAX_MS

    def __init__(self):
        self.config = {}
        self.theme_warning = None
        self.theme_library = ThemeLibrary(user_path=None)
        self.theme = SimpleNamespace(opacity="0.90")
        self.input = SimpleNamespace(
            gesture_enabled=True,
            gesture_visual_feedback_enabled=True,
            gesture_algorithm_id="shape-match",
            clamp_modifier_long_press_delay=(
                self.clamp_modifier_long_press_delay
            ),
        )
        self.suggestions_ui = SimpleNamespace(text_prediction_enabled=True)
        self.grid_ui = SimpleNamespace(
            normalize_shifted_values_mode=self.normalize_shifted_values_mode
        )
        self.language_detector = SimpleNamespace(
            normalize_language=self.normalize_language
        )
        self.layouts = SimpleNamespace(
            keyboard_layouts={
                "en": {"language": "en"},
                "qq-compact": {"language": "qq", "variant": "compact"},
                "qq-full": {"language": "qq", "variant": "full"},
            }
        )
        self.layout_preferences = {}
        self.layout_states = {}
        self.dictionary_settings = {}
        self.width = 0
        self.height = 0
        self.pos_x = 0
        self.pos_y = 0
        self.config_pos_x = 0
        self.config_pos_y = 0
        self.key_font_family = ""

    def normalize_shifted_values_mode(self, mode):
        value = str(mode).strip().lower().replace("-", "_")
        return value if value in SHIFTED_VALUES_MODES else SHIFTED_VALUES_OFF

    def normalize_language(self, language):
        return language if language in ("en", "qq") else "en"

    def clamp_modifier_long_press_delay(self, delay_ms):
        return max(
            self.MODIFIER_LONG_PRESS_MIN_MS,
            min(
                self.MODIFIER_LONG_PRESS_MAX_MS,
                int(round(float(delay_ms))),
            ),
        )


def read_settings(settings=None, languages=None):
    """Apply settings data through the real settings reader."""
    data = {
        "version": 1,
        "settings": dict(settings or {}),
        "languages": dict(languages or {}),
    }
    host = SettingsHost()
    host.config.update(data)
    SettingsIOController(host)._apply_config_data(data)
    return host


def test_gnome_indicator_setting_defaults_and_roundtrips():
    assert read_settings().gnome_indicator_enabled is True
    assert (
        read_settings({"gnome_indicator_enabled": False})
        .gnome_indicator_enabled
        is False
    )


FULL_CONFIG = {
    "appearance": {
        "floating": {
            "style_variant": "enhanced",
            "bg_color": "10, 20, 30",
            "opacity": "0.75",
            "show_altgr_values": True,
            "show_shifted_values": "non_letters",
            "key_font_family": "Noto Sans",
        }
    },
    "text_prediction_enabled": False,
    "start_minimized": True,
    "tray_icon_enabled": False,
    "gesture_enabled": False,
    "gesture_visual_feedback_enabled": False,
    "language": "en",
    "auto_layout": False,
    "xkb_arrangement": "ansi104",
    "auto_show_on_focus": False,
    "auto_hide_enabled": False,
    "auto_visibility_enabled": False,
    "layout_lock": True,
    "key_repeat_enabled": False,
    "key_repeat_interval_ms": 250,
    "lockscreen_height": 500,
    "hold_priority": "repeat",
    "alternatives_enabled": False,
    "modifier_single_action": "locked",
    "modifier_double_action": "off",
    "modifier_long_action": "panel",
    "modifier_long_press_delay_ms": 650,
    "width": 500,
    "height": 400,
    "pos_x": 11,
    "pos_y": 22,
}


def test_reads_all_settings(make_keyboard):
    keyboard = make_keyboard(FULL_CONFIG)
    theme = keyboard.theme.active_theme()
    assert theme.style == "enhanced"
    assert theme.params["bg_color"] == "10,20,30"
    assert keyboard.theme_id == theme.id
    assert keyboard.theme.opacity == "0.75"
    assert keyboard.start_minimized is True
    assert keyboard.tray_icon_enabled is False
    assert keyboard.suggestions_ui.text_prediction_enabled is False
    assert keyboard.language == "en"
    assert keyboard.auto_layout is False
    assert keyboard.xkb_arrangement == "ansi104"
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
    assert keyboard.key_font_family == "Noto Sans"
    assert keyboard.modifier_single_action == "locked"
    assert keyboard.modifier_double_action == "off"
    assert keyboard.modifier_long_action == "panel"
    assert keyboard.modifier_long_press_delay_ms == 650
    assert (keyboard.pos_x, keyboard.pos_y) == (11, 22)


def test_missing_colour_options_keep_defaults_and_load_prefs():
    # bg_color/opacity are absent: the whole read must not abort.
    host = read_settings(
        {"language": "qq", "auto_layout": False},
        {
            "qq": {
                "layout_preferences": {
                    "portrait": "qq-compact",
                    "landscape": "qq-full",
                }
            }
        },
    )
    assert host.appearance == default_appearance()
    assert host.appearance[APPEARANCE_FLOATING_PORTRAIT]["theme"] == (
        DEFAULT_THEME_ID
    )
    assert host.appearance[APPEARANCE_FLOATING_PORTRAIT]["opacity"] == "0.90"
    assert host.language == "qq"
    assert host.layout_preferences == {
        "qq": {"portrait": "qq-compact", "landscape": "qq-full"}
    }


def test_malformed_boolean_does_not_crash():
    host = read_settings(
        {"gesture_enabled": "maybe", "language": "en", "auto_layout": False}
    )
    assert isinstance(host.input.gesture_enabled, bool)


def test_dictionary_settings_are_read_and_normalized_per_language():
    host = read_settings(
        languages={
            "hu": {
                "dictionary": {
                    "source": "custom",
                    "dic_path": "/tmp/hu.dic",
                    "aff_path": "/tmp/hu.aff",
                    "generation": "pre_generate",
                }
            },
            "en": {
                "dictionary": {
                    "source": "invalid",
                    "generation": "invalid",
                }
            },
            "de": {"layout_preferences": {"portrait": "de"}},
        }
    )

    assert host.dictionary_settings["hu"] == {
        "source": "custom",
        "dic_path": "/tmp/hu.dic",
        "aff_path": "/tmp/hu.aff",
        "generation": "pre_generate",
        "pre_generate_limit": 500000,
        "forms": {
            "prefixes": True,
            "suffixes": True,
            "suffix_chains": True,
            "cross_product": True,
        },
        "generation_limits": {
            "max_depth": 6,
            "max_forms_per_stem": 2048,
            "max_word_length": 64,
        },
        "gesture_limits": {
            "max_words": 4000,
            "max_stems": 32,
            "max_prefix_stems": 16,
            "max_forms_per_stem": 64,
        },
        "suggestion_limits": {
            "max_stems": 4,
            "max_prefix_stems": 6,
            "max_forms_per_stem": 2048,
            "max_steps": 1500,
            "min_prefix_length": 2,
            "max_results": 64,
        },
    }
    assert host.dictionary_settings["en"] == {
        "source": "auto",
        "dic_path": "",
        "aff_path": "",
        "generation": "on_demand",
        "pre_generate_limit": 500000,
        "forms": {
            "prefixes": True,
            "suffixes": True,
            "suffix_chains": True,
            "cross_product": True,
        },
        "generation_limits": {
            "max_depth": 6,
            "max_forms_per_stem": 2048,
            "max_word_length": 64,
        },
        "gesture_limits": {
            "max_words": 4000,
            "max_stems": 32,
            "max_prefix_stems": 16,
            "max_forms_per_stem": 64,
        },
        "suggestion_limits": {
            "max_stems": 4,
            "max_prefix_stems": 6,
            "max_forms_per_stem": 2048,
            "max_steps": 1500,
            "min_prefix_length": 2,
            "max_results": 64,
        },
    }
    assert "de" not in host.dictionary_settings


def test_dictionary_settings_round_trip(make_keyboard, isolated_home):
    keyboard = make_keyboard()
    keyboard.dictionary_settings["hu"] = {
        "source": "custom",
        "dic_path": "/tmp/hu.dic",
        "aff_path": "",
        "generation": "never",
    }
    keyboard.settings_io.save_settings()

    with open(keyboard.CONFIG_FILE, encoding="utf-8") as config_file:
        saved = json.load(config_file)
    assert saved["languages"]["hu"]["dictionary"] == {
        "source": "custom",
        "dic_path": "/tmp/hu.dic",
        "aff_path": "",
        "generation": "never",
        "pre_generate_limit": 500000,
        "forms": {
            "prefixes": True,
            "suffixes": True,
            "suffix_chains": True,
            "cross_product": True,
        },
        "generation_limits": {
            "max_depth": 6,
            "max_forms_per_stem": 2048,
            "max_word_length": 64,
        },
        "gesture_limits": {
            "max_words": 4000,
            "max_stems": 32,
            "max_prefix_stems": 16,
            "max_forms_per_stem": 64,
        },
        "suggestion_limits": {
            "max_stems": 4,
            "max_prefix_stems": 6,
            "max_forms_per_stem": 2048,
            "max_steps": 1500,
            "min_prefix_length": 2,
            "max_results": 64,
        },
    }


def test_gesture_algorithm_setting_defaults_and_normalizes():
    assert read_settings().input.gesture_algorithm_id == "shape-match"
    assert (
        read_settings({"gesture_algorithm": "unknown"}).input.gesture_algorithm_id
        == "shape-match"
    )
    assert (
        read_settings({"gesture_algorithm": " Shape_Match "})
        .input.gesture_algorithm_id
        == "shape-match"
    )


def test_malformed_auto_hide_enabled_falls_back_to_enabled():
    host = read_settings({"auto_hide_enabled": "sometimes"})
    assert host.auto_hide_enabled is True


def test_window_does_not_enable_touch_typing_without_prediction(
    make_keyboard,
):
    keyboard = make_keyboard(
        {
            "version": 1,
            "settings": {
                "text_prediction_enabled": False,
                "gesture_enabled": True,
            },
            "languages": {},
        }
    )
    assert keyboard.suggestions_ui.text_prediction_enabled is False
    assert keyboard.input.gesture_enabled is False
    assert keyboard.input.gesture_controller is None


def test_save_settings_round_trip(make_keyboard, isolated_home):
    keyboard = make_keyboard(FULL_CONFIG)
    keyboard.layout_lock = False
    keyboard.sandbox_kwin_rule_notice_seen = True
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
    keyboard.language = "qq"
    keyboard.auto_show_on_focus = True
    keyboard.auto_hide_enabled = False
    keyboard.auto_visibility_enabled = False
    keyboard.layout_preferences = {"qq": {"portrait": "qq-compact", "landscape": "qq-full"}}
    keyboard.settings_io.save_settings()

    with open(isolated_home / "settings.json", encoding="utf-8") as config_file:
        data = json.load(config_file)
    assert data["version"] == 1
    settings = data["settings"]
    for legacy in (
        "bg_color",
        "opacity",
        "style_variant",
        "show_altgr_values",
        "show_shifted_values",
        "header_layout",
    ):
        assert legacy not in settings

    assert settings["layout_lock"] is False
    assert settings["sandbox_kwin_rule_notice_seen"] is True
    assert settings["tray_icon_enabled"] is True
    assert settings["key_repeat_enabled"] is True
    assert settings["key_repeat_interval_ms"] == 50
    assert settings["lockscreen_height"] == 420
    assert settings["hold_priority"] == "repeat"
    assert settings["alternatives_enabled"] is False
    assert set(settings["appearance"]) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    floating_profile = settings["appearance"]["floating_portrait"]
    assert "style_variant" not in floating_profile
    assert "bg_color" not in floating_profile
    theme_id = floating_profile["theme"]
    assert keyboard.theme_library.get(theme_id).style == "enhanced"
    assert (
        keyboard.theme_library.get(theme_id).params["bg_color"]
        == "10,20,30"
    )
    assert floating_profile["opacity"] == "0.75"
    assert settings["appearance"]["floating_portrait"]["show_altgr_values"] is True
    assert (
        settings["appearance"]["floating_portrait"]["show_shifted_values"]
        == "non_letters"
    )
    assert (
        settings["appearance"]["floating_portrait"]["key_font_family"]
        == "Noto Sans"
    )
    assert settings["modifier_single_action"] == "locked"
    assert settings["modifier_double_action"] == "off"
    assert settings["modifier_long_action"] == "panel"
    assert settings["modifier_long_press_delay_ms"] == 650
    assert settings["language"] == "qq"
    assert settings["xkb_arrangement"] == "ansi104"
    assert settings["auto_show_on_focus"] is True
    assert settings["auto_hide_enabled"] is False
    assert settings["auto_visibility_enabled"] is False
    assert data["languages"]["qq"]["layout_preferences"] == {
        "portrait": "qq-compact",
        "landscape": "qq-full",
    }


def test_defaults_are_loaded_without_a_config_file():
    host = read_settings()

    assert host.tray_icon_enabled is True
    assert host.key_repeat_enabled is True
    assert host.key_repeat_interval_ms == 100
    assert host.lockscreen_height == 370
    assert host.hold_priority == "alternatives"
    assert host.alternatives_enabled is True
    for mode in (
        APPEARANCE_FLOATING_PORTRAIT,
        APPEARANCE_FLOATING_LANDSCAPE,
        APPEARANCE_DOCKED_PORTRAIT,
        APPEARANCE_DOCKED_LANDSCAPE,
    ):
        assert host.appearance[mode]["show_altgr_values"] is False
        assert host.appearance[mode]["show_shifted_values"] == "off"
        assert host.appearance[mode]["key_font_family"] == ""
    assert host.key_font_family == ""
    assert host.xkb_arrangement == "iso105"
    assert host.modifier_single_action == "oneshot"
    assert host.modifier_double_action == "panel"
    assert host.modifier_long_action == "locked"
    assert host.modifier_long_press_delay_ms == 400
    assert host.auto_show_on_focus is True
    assert host.auto_hide_enabled is True
    assert host.auto_visibility_enabled is True
    assert host.sandbox_kwin_rule_notice_seen is False


def test_xkb_arrangement_normalization():
    assert read_settings().xkb_arrangement == "iso105"
    assert (
        read_settings({"xkb_arrangement": "ANSI 104"}).xkb_arrangement
        == "ansi104"
    )
    assert (
        read_settings({"xkb_arrangement": "iso-105"}).xkb_arrangement
        == "iso105"
    )
    assert (
        read_settings({"xkb_arrangement": "unknown"}).xkb_arrangement
        == "iso105"
    )
    assert (
        read_settings({"xkb_arrangement": 3}).xkb_arrangement == "iso105"
    )


def test_lockscreen_height_defaults_and_clamps():
    assert read_settings().lockscreen_height == 370
    assert read_settings({"lockscreen_height": -20}).lockscreen_height == 120
    assert (
        read_settings({"lockscreen_height": 99999}).lockscreen_height == 2000
    )


def test_malformed_lockscreen_height_falls_back():
    assert read_settings({"lockscreen_height": "tall"}).lockscreen_height == 370


def test_invalid_shifted_values_mode_falls_back_to_off():
    host = read_settings(
        {"appearance": {"floating": {"show_shifted_values": "something-else"}}}
    )
    assert (
        host.appearance[APPEARANCE_FLOATING_PORTRAIT]["show_shifted_values"] == "off"
    )


def test_shifted_values_accepts_hyphenated_non_letters():
    host = read_settings(
        {"appearance": {"floating": {"show_shifted_values": "non-letters"}}}
    )
    assert (
        host.appearance[APPEARANCE_FLOATING_PORTRAIT]["show_shifted_values"]
        == "non_letters"
    )


def test_invalid_hold_priority_falls_back():
    host = read_settings({"hold_priority": "something-else"})
    assert host.hold_priority == "alternatives"


def test_invalid_modifier_actions_fall_back_to_defaults():
    host = read_settings(
        {
            "modifier_single_action": "nope",
            "modifier_double_action": "panel-ish",
            "modifier_long_action": "somewhere",
        }
    )
    assert host.modifier_single_action == "oneshot"
    assert host.modifier_double_action == "panel"
    assert host.modifier_long_action == "locked"


def test_key_repeat_interval_is_clamped():
    assert read_settings({"key_repeat_interval_ms": 5}).key_repeat_interval_ms == 20
    assert (
        read_settings({"key_repeat_interval_ms": 9999}).key_repeat_interval_ms
        == 500
    )


def test_modifier_long_press_delay_is_clamped():
    assert (
        read_settings({"modifier_long_press_delay_ms": 5})
        .modifier_long_press_delay_ms
        == 100
    )
    assert (
        read_settings({"modifier_long_press_delay_ms": 99999})
        .modifier_long_press_delay_ms
        == 2000
    )


def test_malformed_modifier_long_press_delay_falls_back():
    host = read_settings({"modifier_long_press_delay_ms": "slow"})
    assert host.modifier_long_press_delay_ms == 400


def test_invalid_layout_names_are_sanitised():
    host = read_settings(
        {"language": "en", "auto_layout": False},
        {"zz": {"layout_preferences": {"portrait": "does-not-exist"}}},
    )
    # Unknown keys are dropped, and no stray section is kept.
    assert "zz" not in host.layout_preferences


def test_window_local_settings_survive_shared_settings_rebuild(
    make_keyboard, isolated_home
):
    # Rebuilding a window passes the live KeyboardSettings bag, which makes
    # __init__ skip read_settings(). The per-window state must still be loaded
    # from the already saved configuration.
    from viboard.platform.panel import NoopPanelBackend
    from viboard.ui import window

    normal = make_keyboard()
    normal.appearance_ui.set_opacity(
        normal.appearance_ui.active_mode(), 0.55
    )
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
    target_id = "black"
    normal.appearance_ui.set_theme(
        "lockscreen_portrait", target_id
    )
    normal.appearance_ui.set_show_shifted_values(
        "lockscreen_portrait", "all"
    )
    normal.appearance_ui.set_key_font_family(
        "lockscreen_portrait", "DejaVu Serif"
    )
    normal.key_repeat_enabled = False
    normal.key_repeat_interval_ms = 250
    normal.lockscreen_height = 420
    normal.hold_priority = "repeat"
    normal.alternatives_enabled = False
    normal.modifier_single_action = "locked"
    normal.modifier_long_press_delay_ms = 700
    normal.language = "qq"
    normal.xkb_arrangement = "ansi104"
    normal.layout_preferences = {
        "qq": {"portrait": "qq-compact", "landscape": "qq-full"}
    }

    lockscreen = make_keyboard(
        role="lockscreen",
        keyboard_settings=normal.keyboard_settings,
    )

    assert lockscreen.keyboard_settings is normal.keyboard_settings
    assert lockscreen.theme_id == target_id
    assert lockscreen.theme.active_theme().style == "enhanced"
    assert lockscreen.show_shifted_values == "all"
    assert lockscreen.key_font_family == "DejaVu Serif"
    assert lockscreen.key_repeat_enabled is False
    assert lockscreen.key_repeat_interval_ms == 250
    assert lockscreen.lockscreen_height == 420
    assert lockscreen.hold_priority == "repeat"
    assert lockscreen.alternatives_enabled is False
    assert lockscreen.modifier_single_action == "locked"
    assert lockscreen.modifier_long_press_delay_ms == 700
    assert lockscreen.language == "qq"
    assert lockscreen.xkb_arrangement == "ansi104"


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

    normal.layouts.apply_language("qq")
    lockscreen.refresh_settings_ui()

    assert lockscreen.language == "qq"
    assert lockscreen.layouts.keyboard_layout == normal.layouts.keyboard_layout


def test_lockscreen_save_delegates_to_the_normal_window(make_keyboard):
    lockscreen = make_keyboard(role="lockscreen")
    calls = []
    normal_window = SimpleNamespace(
        lockscreen_mode=False,
        settings_io=SimpleNamespace(
            save_settings=lambda: calls.append("saved")
        ),
    )
    lockscreen.get_application = lambda: SimpleNamespace(
        window=normal_window
    )

    lockscreen.settings_io.save_settings()

    assert calls == ["saved"]


def test_legacy_custom_colour_is_persisted_as_user_theme(make_keyboard):
    keyboard = make_keyboard(FULL_CONFIG)
    active = keyboard.theme.active_theme()
    assert active.name == "Custom 10,20,30"
    assert active.style == "enhanced"

    with open(keyboard.THEMES_FILE, encoding="utf-8") as themes_file:
        themes_data = json.load(themes_file)
    assert themes_data["schema"] == 1
    assert themes_data["themes"][active.id] == {
        "name": "Custom 10,20,30",
        "style": "enhanced",
        "params": {
            "bg_color": "10,20,30",
            "backdrop_blur": False,
            "background_opacity": 1.0,
            "key_opacity": 1.0,
            "header_opacity": 1.0,
        },
    }
    assert active.id in themes_data["selector"]

    keyboard.settings_io.save_settings()
    with open(keyboard.CONFIG_FILE, encoding="utf-8") as config_file:
        saved = json.load(config_file)
    profile = saved["settings"]["appearance"]["floating_portrait"]
    assert profile["theme"] == active.id
    assert "style_variant" not in profile
    assert "bg_color" not in profile
