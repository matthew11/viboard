"""Tests for per-mode appearance settings and their header configuration."""

import pytest

from helpers import pump

from viboard.appearance import (
    APPEARANCE_DOCKED,
    APPEARANCE_FLOATING,
    default_appearance,
    dump_appearance,
    parse_appearance,
)
from viboard.constants import COLOR_CHOICES, SHIFTED_VALUES_OFF
from viboard.header_layout import HEADER_HEIGHT_DEFAULT


def test_default_appearance_contains_visual_and_header_defaults():
    appearance = default_appearance()
    assert set(appearance) == {APPEARANCE_FLOATING, APPEARANCE_DOCKED}

    for mode in (APPEARANCE_FLOATING, APPEARANCE_DOCKED):
        data = appearance[mode]
        assert data["style_variant"] == "onboard"
        assert data["bg_color"] == "0,0,0"
        assert data["opacity"] == "0.90"
        assert data["show_altgr_values"] is False
        assert data["show_shifted_values"] == SHIFTED_VALUES_OFF
        assert data["key_font_family"] == ""
        header = data["header"]
        assert header["enabled"] is True
        assert header["show_close"] is True
        assert header["height"] == HEADER_HEIGHT_DEFAULT
        assert [item["id"] for item in header["left"]] == [
            "layout_lock",
            "key_repeat",
            "auto_visibility",
            "layout_selector",
        ]
        assert [item["id"] for item in header["center"]] == ["title"]
        assert [item["id"] for item in header["right"]] == [
            "opacity",
            "menu",
        ]


def test_parse_appearance_normalizes_visuals_and_header():
    raw = {
        "floating": {
            "style_variant": "classic",
            "bg_color": "10, 20, 30",
            "opacity": 3,
            "show_altgr_values": "yes",
            "show_shifted_values": "non-letters",
            "key_font_family": "  Noto Sans  ",
            "header": {
                "height": 9999,
                "show_close": False,
                "left": ["menu", "does_not_exist", "menu"],
                "right": [
                    {
                        "id": "opacity",
                        "options": {"width": 160, "show_icon": False},
                    }
                ],
            },
        }
    }

    appearance = parse_appearance(raw)
    floating = appearance[APPEARANCE_FLOATING]
    assert floating["style_variant"] == "onboard"
    assert floating["bg_color"] == "10,20,30"
    assert floating["opacity"] == "1.00"
    assert floating["show_altgr_values"] is True
    assert floating["show_shifted_values"] == "non_letters"
    assert floating["key_font_family"] == "Noto Sans"

    header = floating["header"]
    assert header["height"] == 400
    assert header["show_close"] is False
    assert [item["id"] for item in header["left"]] == ["menu"]
    assert header["right"][0]["id"] == "opacity"
    assert header["right"][0]["options"] == {
        "width": 160,
        "show_icon": False,
    }
    assert appearance[APPEARANCE_DOCKED] == default_appearance()[
        APPEARANCE_DOCKED
    ]


def test_parse_dump_roundtrip_preserves_appearance_and_header():
    appearance = default_appearance()
    appearance[APPEARANCE_FLOATING]["style_variant"] = "enhanced"
    appearance[APPEARANCE_FLOATING]["bg_color"] = "10,20,30"
    appearance[APPEARANCE_FLOATING]["opacity"] = "0.55"
    appearance[APPEARANCE_FLOATING]["show_altgr_values"] = True
    appearance[APPEARANCE_FLOATING]["show_shifted_values"] = "all"
    appearance[APPEARANCE_FLOATING]["key_font_family"] = "Noto Sans"
    appearance[APPEARANCE_DOCKED]["header"]["show_close"] = False
    appearance[APPEARANCE_DOCKED]["header"]["height"] = 96

    parsed = parse_appearance(dump_appearance(appearance))

    assert parsed[APPEARANCE_FLOATING] == appearance[APPEARANCE_FLOATING]
    assert parsed[APPEARANCE_DOCKED] == appearance[APPEARANCE_DOCKED]


def test_inactive_mode_changes_do_not_touch_the_live_window(keyboard):
    appearance_ui = keyboard.appearance_ui
    target_label, target_color = COLOR_CHOICES[1]

    assert appearance_ui.set_theme(APPEARANCE_DOCKED, target_label)
    assert keyboard.style_variant == "onboard"
    assert keyboard.bg_color == "0,0,0"
    assert keyboard.appearance[APPEARANCE_DOCKED]["style_variant"] == (
        "enhanced"
    )
    assert keyboard.appearance[APPEARANCE_DOCKED]["bg_color"] == (
        target_color[1]
    )
    assert keyboard.appearance[APPEARANCE_FLOATING]["style_variant"] == (
        "onboard"
    )

    assert appearance_ui.set_opacity(APPEARANCE_DOCKED, 0.40)
    assert keyboard.theme.opacity == "0.90"
    assert keyboard.appearance[APPEARANCE_DOCKED]["opacity"] == "0.40"

    assert appearance_ui.set_show_altgr_values(APPEARANCE_DOCKED, True)
    assert keyboard.show_altgr_values is False
    assert keyboard.appearance[APPEARANCE_DOCKED]["show_altgr_values"] is (
        True
    )

    assert appearance_ui.set_show_shifted_values(
        APPEARANCE_DOCKED, "all"
    )
    assert keyboard.show_shifted_values == "off"
    assert keyboard.appearance[APPEARANCE_DOCKED]["show_shifted_values"] == (
        "all"
    )
    assert appearance_ui.set_key_font_family(APPEARANCE_DOCKED, "Noto Sans")
    assert keyboard.key_font_family == ""
    assert keyboard.appearance[APPEARANCE_DOCKED]["key_font_family"] == (
        "Noto Sans"
    )
    assert (
        keyboard.config["settings"]["appearance"][APPEARANCE_DOCKED][
            "show_shifted_values"
        ]
        == "all"
    )


def test_active_mode_changes_update_live_window_and_controls(keyboard):
    appearance_ui = keyboard.appearance_ui
    target_label, target_color = COLOR_CHOICES[2]

    assert appearance_ui.set_theme(APPEARANCE_FLOATING, target_label)
    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == target_color[1]
    assert keyboard.header_ui.theme_selector.get_label() == target_label

    assert appearance_ui.set_opacity(APPEARANCE_FLOATING, 0.55)
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.header_ui.opacity_scale.get_value() == pytest.approx(0.55)

    assert appearance_ui.set_show_altgr_values(APPEARANCE_FLOATING, True)
    assert keyboard.show_altgr_values is True

    assert appearance_ui.set_show_shifted_values(
        APPEARANCE_FLOATING, "all"
    )
    assert keyboard.show_shifted_values == "all"

    assert appearance_ui.set_key_font_family(
        APPEARANCE_FLOATING, "Noto Sans"
    )
    assert keyboard.key_font_family == "Noto Sans"


def test_sync_live_from_store_applies_the_new_active_mode(keyboard):
    appearance_ui = keyboard.appearance_ui
    target_label, target_color = COLOR_CHOICES[3]

    appearance_ui.set_theme(APPEARANCE_DOCKED, target_label)
    appearance_ui.set_opacity(APPEARANCE_DOCKED, 0.45)
    appearance_ui.set_show_altgr_values(APPEARANCE_DOCKED, True)
    appearance_ui.set_show_shifted_values(APPEARANCE_DOCKED, "non_letters")
    appearance_ui.set_key_font_family(APPEARANCE_DOCKED, "Noto Sans")

    keyboard.window_mode = "dock_bottom"
    appearance_ui.sync_live_from_store()

    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == target_color[1]
    assert keyboard.theme.opacity == "0.45"
    assert keyboard.show_altgr_values is True
    assert keyboard.show_shifted_values == "non_letters"
    assert keyboard.key_font_family == "Noto Sans"


def test_lockscreen_uses_active_appearance_but_forces_opacity(make_keyboard):
    normal = make_keyboard()
    normal.appearance_ui.set_theme(
        APPEARANCE_DOCKED, COLOR_CHOICES[1][0]
    )
    normal.appearance_ui.set_opacity(APPEARANCE_DOCKED, 0.40)
    normal.appearance_ui.set_show_altgr_values(APPEARANCE_DOCKED, True)
    normal.appearance_ui.set_show_shifted_values(
        APPEARANCE_DOCKED, "all"
    )
    normal.appearance_ui.set_key_font_family(
        APPEARANCE_DOCKED, "Noto Sans"
    )
    normal.window_mode = "dock_bottom"

    lockscreen = make_keyboard(
        role="lockscreen",
        keyboard_settings=normal.keyboard_settings,
    )

    assert lockscreen.theme.opacity == "1.00"
    assert lockscreen.style_variant == "enhanced"
    assert lockscreen.show_altgr_values is True
    assert lockscreen.show_shifted_values == "all"
    assert lockscreen.key_font_family == "Noto Sans"
    assert normal.theme.opacity == "0.90"


def test_header_configuration_is_stored_inside_appearance(keyboard):
    header_ui = keyboard.header_ui
    header_ui.set_header_height(APPEARANCE_FLOATING, 72)
    header_ui.set_header_show_close(APPEARANCE_FLOATING, False)

    saved = keyboard.config["settings"]["appearance"][APPEARANCE_FLOATING][
        "header"
    ]
    assert saved["height"] == 72
    assert saved["show_close"] is False
    assert "header_layout" not in keyboard.config["settings"]
