"""Tests for per-mode appearance settings and their header configuration."""

import pytest

from helpers import pump

from viboard.appearance import (
    APPEARANCE_DOCKED_LANDSCAPE,
    APPEARANCE_DOCKED_PORTRAIT,
    APPEARANCE_FLOATING_LANDSCAPE,
    APPEARANCE_FLOATING_PORTRAIT,
    APPEARANCE_LOCKSCREEN_LANDSCAPE,
    APPEARANCE_LOCKSCREEN_PORTRAIT,
    APPEARANCE_MODES,
    LOCKSCREEN_DEFAULT_OPACITY,
    appearance_profile,
    default_appearance,
    dump_appearance,
    parse_appearance,
)
from viboard.constants import COLOR_CHOICES, SHIFTED_VALUES_OFF
from viboard.header_layout import HEADER_HEIGHT_DEFAULT


def test_default_appearance_contains_visual_and_header_defaults():
    appearance = default_appearance()
    assert set(appearance) == set(APPEARANCE_MODES)
    assert len(appearance) == 6

    for mode in APPEARANCE_MODES:
        data = appearance[mode]
        assert data["style_variant"] == "onboard"
        assert data["bg_color"] == "0,0,0"
        if mode in (APPEARANCE_LOCKSCREEN_PORTRAIT, APPEARANCE_LOCKSCREEN_LANDSCAPE):
            assert data["opacity"] == LOCKSCREEN_DEFAULT_OPACITY
        else:
            assert data["opacity"] == "0.90"
        assert data["show_altgr_values"] is False
        assert data["show_shifted_values"] == SHIFTED_VALUES_OFF
        assert data["key_font_family"] == ""
        header = data["header"]
        assert header["enabled"] is True
        assert header["show_close"] is True
        assert header["height"] == HEADER_HEIGHT_DEFAULT
        if mode in (APPEARANCE_LOCKSCREEN_PORTRAIT, APPEARANCE_LOCKSCREEN_LANDSCAPE):
            assert [item["id"] for item in header["left"]] == [
                "layout_lock",
                "key_repeat",
                "layout_selector",
            ]
            assert [item["id"] for item in header["center"]] == ["title"]
            assert [item["id"] for item in header["right"]] == ["opacity"]
        else:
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
    floating = appearance[APPEARANCE_FLOATING_PORTRAIT]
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
    assert appearance[APPEARANCE_DOCKED_PORTRAIT] == default_appearance()[
        APPEARANCE_DOCKED_PORTRAIT
    ]


def test_parse_dump_roundtrip_preserves_appearance_and_header():
    appearance = default_appearance()
    appearance[APPEARANCE_FLOATING_PORTRAIT]["style_variant"] = "enhanced"
    appearance[APPEARANCE_FLOATING_PORTRAIT]["bg_color"] = "10,20,30"
    appearance[APPEARANCE_FLOATING_PORTRAIT]["opacity"] = "0.55"
    appearance[APPEARANCE_FLOATING_PORTRAIT]["show_altgr_values"] = True
    appearance[APPEARANCE_FLOATING_PORTRAIT]["show_shifted_values"] = "all"
    appearance[APPEARANCE_FLOATING_PORTRAIT]["key_font_family"] = "Noto Sans"
    appearance[APPEARANCE_DOCKED_PORTRAIT]["header"]["show_close"] = False
    appearance[APPEARANCE_DOCKED_PORTRAIT]["header"]["height"] = 96

    parsed = parse_appearance(dump_appearance(appearance))

    assert parsed[APPEARANCE_FLOATING_PORTRAIT] == appearance[APPEARANCE_FLOATING_PORTRAIT]
    assert parsed[APPEARANCE_DOCKED_PORTRAIT] == appearance[APPEARANCE_DOCKED_PORTRAIT]


def test_inactive_mode_changes_do_not_touch_the_live_window(keyboard):
    appearance_ui = keyboard.appearance_ui
    target_label, target_color = COLOR_CHOICES[1]

    assert appearance_ui.set_theme(APPEARANCE_DOCKED_PORTRAIT, target_label)
    assert keyboard.style_variant == "onboard"
    assert keyboard.bg_color == "0,0,0"
    assert keyboard.appearance[APPEARANCE_DOCKED_PORTRAIT]["style_variant"] == (
        "enhanced"
    )
    assert keyboard.appearance[APPEARANCE_DOCKED_PORTRAIT]["bg_color"] == (
        target_color[1]
    )
    assert keyboard.appearance[APPEARANCE_FLOATING_PORTRAIT]["style_variant"] == (
        "onboard"
    )

    assert appearance_ui.set_opacity(APPEARANCE_DOCKED_PORTRAIT, 0.40)
    assert keyboard.theme.opacity == "0.90"
    assert keyboard.appearance[APPEARANCE_DOCKED_PORTRAIT]["opacity"] == "0.40"

    assert appearance_ui.set_show_altgr_values(APPEARANCE_DOCKED_PORTRAIT, True)
    assert keyboard.show_altgr_values is False
    assert keyboard.appearance[APPEARANCE_DOCKED_PORTRAIT]["show_altgr_values"] is (
        True
    )

    assert appearance_ui.set_show_shifted_values(
        APPEARANCE_DOCKED_PORTRAIT, "all"
    )
    assert keyboard.show_shifted_values == "off"
    assert keyboard.appearance[APPEARANCE_DOCKED_PORTRAIT]["show_shifted_values"] == (
        "all"
    )
    assert appearance_ui.set_key_font_family(APPEARANCE_DOCKED_PORTRAIT, "Noto Sans")
    assert keyboard.key_font_family == ""
    assert keyboard.appearance[APPEARANCE_DOCKED_PORTRAIT]["key_font_family"] == (
        "Noto Sans"
    )
    assert (
        keyboard.config["settings"]["appearance"][APPEARANCE_DOCKED_PORTRAIT][
            "show_shifted_values"
        ]
        == "all"
    )


def test_active_mode_changes_update_live_window_and_controls(keyboard):
    appearance_ui = keyboard.appearance_ui
    target_label, target_color = COLOR_CHOICES[2]

    assert appearance_ui.set_theme(APPEARANCE_FLOATING_PORTRAIT, target_label)
    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == target_color[1]
    assert keyboard.header_ui.theme_selector.get_label() == target_label

    assert appearance_ui.set_opacity(APPEARANCE_FLOATING_PORTRAIT, 0.55)
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.header_ui.opacity_scale.get_value() == pytest.approx(0.55)

    assert appearance_ui.set_show_altgr_values(APPEARANCE_FLOATING_PORTRAIT, True)
    assert keyboard.show_altgr_values is True

    assert appearance_ui.set_show_shifted_values(
        APPEARANCE_FLOATING_PORTRAIT, "all"
    )
    assert keyboard.show_shifted_values == "all"

    assert appearance_ui.set_key_font_family(
        APPEARANCE_FLOATING_PORTRAIT, "Noto Sans"
    )
    assert keyboard.key_font_family == "Noto Sans"


def test_sync_live_from_store_applies_the_new_active_mode(keyboard):
    appearance_ui = keyboard.appearance_ui
    target_label, target_color = COLOR_CHOICES[3]

    appearance_ui.set_theme(APPEARANCE_DOCKED_PORTRAIT, target_label)
    appearance_ui.set_opacity(APPEARANCE_DOCKED_PORTRAIT, 0.45)
    appearance_ui.set_show_altgr_values(APPEARANCE_DOCKED_PORTRAIT, True)
    appearance_ui.set_show_shifted_values(APPEARANCE_DOCKED_PORTRAIT, "non_letters")
    appearance_ui.set_key_font_family(APPEARANCE_DOCKED_PORTRAIT, "Noto Sans")

    keyboard.window_mode = "dock_bottom"
    appearance_ui.sync_live_from_store()

    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == target_color[1]
    assert keyboard.theme.opacity == "0.45"
    assert keyboard.show_altgr_values is True
    assert keyboard.show_shifted_values == "non_letters"
    assert keyboard.key_font_family == "Noto Sans"


def test_lockscreen_uses_its_own_configurable_appearance(make_keyboard):
    normal = make_keyboard()
    normal.appearance_ui.set_theme(
        APPEARANCE_DOCKED_PORTRAIT, COLOR_CHOICES[1][0]
    )
    normal.appearance_ui.set_opacity(APPEARANCE_DOCKED_PORTRAIT, 0.40)
    normal.appearance_ui.set_theme(
        APPEARANCE_LOCKSCREEN_PORTRAIT, COLOR_CHOICES[2][0]
    )
    normal.appearance_ui.set_opacity(APPEARANCE_LOCKSCREEN_PORTRAIT, 0.55)
    normal.appearance_ui.set_show_altgr_values(
        APPEARANCE_LOCKSCREEN_PORTRAIT, True
    )
    normal.appearance_ui.set_show_shifted_values(
        APPEARANCE_LOCKSCREEN_PORTRAIT, "all"
    )
    normal.appearance_ui.set_key_font_family(
        APPEARANCE_LOCKSCREEN_PORTRAIT, "Noto Sans"
    )
    normal.window_mode = "dock_bottom"

    lockscreen = make_keyboard(
        role="lockscreen",
        keyboard_settings=normal.keyboard_settings,
    )

    assert lockscreen.theme.opacity == "0.55"
    assert lockscreen.style_variant == "enhanced"
    assert lockscreen.bg_color == COLOR_CHOICES[2][1][1]
    assert lockscreen.show_altgr_values is True
    assert lockscreen.show_shifted_values == "all"
    assert lockscreen.key_font_family == "Noto Sans"
    assert normal.theme.opacity == "0.90"


def test_header_configuration_is_stored_inside_appearance(keyboard):
    header_ui = keyboard.header_ui
    header_ui.set_header_height(APPEARANCE_FLOATING_PORTRAIT, 72)
    header_ui.set_header_show_close(APPEARANCE_FLOATING_PORTRAIT, False)

    saved = keyboard.config["settings"]["appearance"][APPEARANCE_FLOATING_PORTRAIT][
        "header"
    ]
    assert saved["height"] == 72
    assert saved["show_close"] is False
    assert "header_layout" not in keyboard.config["settings"]


def test_parse_appearance_migrates_legacy_modes_to_both_orientations():
    raw = {
        "floating": {
            "style_variant": "enhanced",
            "bg_color": "10,20,30",
            "opacity": "0.60",
            "header": {"height": 80},
        },
        "docked": {
            "style_variant": "onboard",
            "bg_color": "40,50,60",
            "opacity": "0.80",
            "header": {"height": 120},
        },
    }
    appearance = parse_appearance(raw)

    for profile in (
        APPEARANCE_FLOATING_PORTRAIT,
        APPEARANCE_FLOATING_LANDSCAPE,
    ):
        assert appearance[profile]["style_variant"] == "enhanced"
        assert appearance[profile]["bg_color"] == "10,20,30"
        assert appearance[profile]["opacity"] == "0.60"
        assert appearance[profile]["header"]["height"] == 80
    for profile in (
        APPEARANCE_DOCKED_PORTRAIT,
        APPEARANCE_DOCKED_LANDSCAPE,
    ):
        assert appearance[profile]["style_variant"] == "onboard"
        assert appearance[profile]["bg_color"] == "40,50,60"
        assert appearance[profile]["opacity"] == "0.80"
        assert appearance[profile]["header"]["height"] == 120


def test_parse_appearance_prefers_new_profiles_over_legacy_entries():
    raw = {
        "floating": {"opacity": "0.30"},
        "floating_portrait": {
            "opacity": "0.55",
            "header": {"height": 64},
        },
        "docked_landscape": {"style_variant": "enhanced"},
    }
    appearance = parse_appearance(raw)

    assert appearance[APPEARANCE_FLOATING_PORTRAIT]["opacity"] == "0.55"
    assert appearance[APPEARANCE_FLOATING_PORTRAIT]["header"]["height"] == 64
    # A missing orientation still falls back to the legacy window mode.
    assert appearance[APPEARANCE_FLOATING_LANDSCAPE]["opacity"] == "0.30"
    assert appearance[APPEARANCE_DOCKED_LANDSCAPE]["style_variant"] == (
        "enhanced"
    )
    assert appearance[APPEARANCE_DOCKED_PORTRAIT] == (
        default_appearance()[APPEARANCE_DOCKED_PORTRAIT]
    )


def test_appearance_profile_combines_window_mode_and_orientation():
    assert appearance_profile("floating", "portrait") == (
        APPEARANCE_FLOATING_PORTRAIT
    )
    assert appearance_profile("floating", "landscape") == (
        APPEARANCE_FLOATING_LANDSCAPE
    )
    assert appearance_profile("dock_top", "portrait") == (
        APPEARANCE_DOCKED_PORTRAIT
    )
    assert appearance_profile("dock_bottom", "landscape") == (
        APPEARANCE_DOCKED_LANDSCAPE
    )
    assert appearance_profile("floating", "sideways") == (
        APPEARANCE_FLOATING_PORTRAIT
    )


def test_orientation_change_applies_the_matching_profile(keyboard, monkeypatch):
    keyboard.layouts.current_orientation = "portrait"
    keyboard.layouts.layout_lock = True
    appearance_ui = keyboard.appearance_ui
    header_ui = keyboard.header_ui

    portrait_label, portrait_color = COLOR_CHOICES[1]
    landscape_label, landscape_color = COLOR_CHOICES[2]
    appearance_ui.set_theme(APPEARANCE_FLOATING_PORTRAIT, portrait_label)
    appearance_ui.set_opacity(APPEARANCE_FLOATING_PORTRAIT, 0.55)
    appearance_ui.set_key_font_family(
        APPEARANCE_FLOATING_PORTRAIT, "Noto Sans"
    )
    appearance_ui.set_theme(APPEARANCE_FLOATING_LANDSCAPE, landscape_label)
    appearance_ui.set_opacity(APPEARANCE_FLOATING_LANDSCAPE, 0.70)
    appearance_ui.set_key_font_family(
        APPEARANCE_FLOATING_LANDSCAPE, "DejaVu Serif"
    )
    appearance_ui.set_show_altgr_values(
        APPEARANCE_FLOATING_LANDSCAPE, True
    )
    header_ui.set_header_show_close(APPEARANCE_FLOATING_LANDSCAPE, False)
    header_ui.set_header_height(APPEARANCE_FLOATING_LANDSCAPE, 72)

    monkeypatch.setattr(
        keyboard.layouts, "get_screen_orientation", lambda: "landscape"
    )
    keyboard.layouts.refresh_orientation()

    assert keyboard.layouts.current_orientation == "landscape"
    assert appearance_ui.active_mode() == APPEARANCE_FLOATING_LANDSCAPE
    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == landscape_color[1]
    assert keyboard.theme.opacity == "0.70"
    assert keyboard.key_font_family == "DejaVu Serif"
    assert keyboard.show_altgr_values is True
    assert header_ui.header.get_show_close_button() is False
    assert "min-height: 72px" in keyboard.theme.css_provider.to_string()

    monkeypatch.setattr(
        keyboard.layouts, "get_screen_orientation", lambda: "portrait"
    )
    keyboard.layouts.refresh_orientation()

    assert appearance_ui.active_mode() == APPEARANCE_FLOATING_PORTRAIT
    assert keyboard.bg_color == portrait_color[1]
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.key_font_family == "Noto Sans"
    assert keyboard.show_altgr_values is False
    assert header_ui.header.get_show_close_button() is True


def test_copy_appearance_keeps_target_header_and_persists(keyboard):
    appearance_ui = keyboard.appearance_ui
    target = APPEARANCE_DOCKED_PORTRAIT
    source = APPEARANCE_FLOATING_LANDSCAPE
    label, color = COLOR_CHOICES[2]

    appearance_ui.set_theme(source, label)
    appearance_ui.set_opacity(source, 0.50)
    appearance_ui.set_show_altgr_values(source, True)
    appearance_ui.set_show_shifted_values(source, "all")
    appearance_ui.set_key_font_family(source, "Noto Sans")
    keyboard.header_ui.set_header_height(target, 88)
    keyboard.header_ui.set_header_show_close(target, False)

    assert appearance_ui.copy_appearance(source, target) is True
    assert appearance_ui.copy_appearance(source, source) is False
    assert appearance_ui.copy_appearance("missing", target) is False

    copied = appearance_ui.get_mode(target)
    assert copied["style_variant"] == "enhanced"
    assert copied["bg_color"] == color[1]
    assert copied["opacity"] == "0.50"
    assert copied["show_altgr_values"] is True
    assert copied["show_shifted_values"] == "all"
    assert copied["key_font_family"] == "Noto Sans"
    assert copied["header"]["height"] == 88
    assert copied["header"]["show_close"] is False
    assert keyboard.appearance[source]["opacity"] == "0.50"

    # Editing the source afterwards leaves the copied target untouched.
    appearance_ui.set_opacity(source, 0.20)
    copied["header"]["height"] = 16
    assert keyboard.appearance[target]["opacity"] == "0.50"
    assert keyboard.appearance[target]["header"]["height"] == 88
    saved = keyboard.config["settings"]["appearance"][target]
    assert saved["opacity"] == "0.50"
    assert saved["header"]["height"] == 88


def test_copy_header_keeps_target_visuals_and_applies_when_active(keyboard):
    appearance_ui = keyboard.appearance_ui
    target = APPEARANCE_FLOATING_PORTRAIT
    source = APPEARANCE_DOCKED_LANDSCAPE

    appearance_ui.set_theme(target, COLOR_CHOICES[1][0])
    appearance_ui.set_opacity(target, 0.45)
    appearance_ui.set_theme(source, COLOR_CHOICES[2][0])
    keyboard.header_ui.set_header_height(source, 80)
    keyboard.header_ui.set_header_show_close(source, False)
    keyboard.header_ui.set_header_title_text(source, "Copied title")

    assert appearance_ui.copy_header(source, target) is True
    assert appearance_ui.copy_header(source, source) is False

    target_data = keyboard.appearance[target]
    assert target_data["style_variant"] == "enhanced"
    assert target_data["opacity"] == "0.45"
    assert target_data["header"]["height"] == 80
    assert target_data["header"]["show_close"] is False
    assert keyboard.header_ui.get_header_title_text(target) == "Copied title"
    assert keyboard.header_ui.header.get_show_close_button() is False
    assert keyboard.appearance[source]["header"]["height"] == 80
    # The source appearance is untouched by the header copy.
    assert keyboard.appearance[source]["opacity"] == "0.90"

    keyboard.header_ui.set_header_title_text(target, "Changed")
    assert keyboard.header_ui.get_header_title_text(source) == "Copied title"


def test_copy_appearance_to_active_profile_updates_live_window(keyboard):
    appearance_ui = keyboard.appearance_ui
    source = APPEARANCE_FLOATING_LANDSCAPE
    target = appearance_ui.active_mode()
    label, color = COLOR_CHOICES[3]

    appearance_ui.set_theme(source, label)
    appearance_ui.set_opacity(source, 0.35)
    appearance_ui.set_show_altgr_values(source, True)
    appearance_ui.set_key_font_family(source, "Noto Sans")
    keyboard.header_ui.set_header_height(source, 90)
    target_header_height = keyboard.header_ui.get_header_height(target)

    assert appearance_ui.copy_appearance(source, target) is True

    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == color[1]
    assert keyboard.theme.opacity == "0.35"
    assert keyboard.show_altgr_values is True
    assert keyboard.key_font_family == "Noto Sans"
    assert keyboard.header_ui.get_header_height(target) == target_header_height


def test_parse_lockscreen_profiles_strips_invalid_lockscreen_items():
    appearance = parse_appearance(
        {
            "lockscreen_portrait": {
                "opacity": "0.40",
                "header": {
                    "left": [
                        "menu",
                        "auto_visibility",
                        "dock_bottom",
                        "dock_top",
                        "theme_selector",
                        "layout_selector",
                        "layout_lock",
                    ],
                    "right": ["opacity", "menu"],
                },
            }
        }
    )
    portrait = appearance[APPEARANCE_LOCKSCREEN_PORTRAIT]
    assert portrait["opacity"] == "0.40"
    header = portrait["header"]
    assert [item["id"] for item in header["left"]] == [
        "theme_selector",
        "layout_selector",
        "layout_lock",
    ]
    assert [item["id"] for item in header["right"]] == ["opacity"]


def test_legacy_appearance_migrates_lockscreen_profiles_with_opaque_look():
    appearance = parse_appearance(
        {
            "docked": {
                "style_variant": "enhanced",
                "bg_color": "51,65,85",
                "opacity": "0.70",
                "key_font_family": "Noto Sans",
                "header": {
                    "left": ["layout_selector", "auto_visibility", "menu"],
                    "right": ["opacity", "menu"],
                },
            }
        },
        lockscreen_source_mode="dock_bottom",
    )
    for profile in (
        APPEARANCE_LOCKSCREEN_PORTRAIT,
        APPEARANCE_LOCKSCREEN_LANDSCAPE,
    ):
        data = appearance[profile]
        assert data["style_variant"] == "enhanced"
        assert data["bg_color"] == "51,65,85"
        assert data["key_font_family"] == "Noto Sans"
        assert data["opacity"] == LOCKSCREEN_DEFAULT_OPACITY
        assert [item["id"] for item in data["header"]["left"]] == [
            "layout_selector"
        ]
        assert [item["id"] for item in data["header"]["right"]] == [
            "opacity"
        ]


def test_lockscreen_header_uses_shared_controller_and_backend_features(
    make_keyboard,
):
    from dataclasses import replace

    normal = make_keyboard()
    layout = normal.appearance_ui.get_header(
        APPEARANCE_LOCKSCREEN_PORTRAIT
    )
    layout["left"] = [
        {"id": "layout_lock", "options": {}},
        {"id": "theme_selector", "options": {}},
        {"id": "layout_selector", "options": {}},
    ]
    layout["right"] = [
        {"id": "opacity", "options": {}},
        {"id": "menu", "options": {}},
    ]
    layout["show_close"] = False
    normal.appearance_ui.set_header(APPEARANCE_LOCKSCREEN_PORTRAIT, layout)

    lockscreen = make_keyboard(
        role="lockscreen",
        keyboard_settings=normal.keyboard_settings,
    )
    header_ui = lockscreen.header_ui
    assert header_ui.header is not None
    assert header_ui.header.get_parent() is lockscreen.get_child()
    assert header_ui.lock_button.get_parent() is header_ui.header
    assert header_ui.opacity_control.get_parent() is header_ui.header
    # Popup-menu widgets are configured in the profile but omitted on the
    # current Plasma lock-screen backend.
    assert header_ui.theme_selector.get_parent() is None
    assert header_ui.layout_selector.get_parent() is None
    assert header_ui.menu_button.get_parent() is None

    # A future backend advertising popup surfaces renders the same profile
    # with those widgets enabled, without changing the profile data.
    lockscreen.desktop.capabilities = replace(
        lockscreen.desktop.capabilities,
        lockscreen_overlay=True,
        lockscreen_features=frozenset({"popup_surfaces"}),
    )
    header_ui.apply_header_layout()
    assert header_ui.theme_selector.get_parent() is header_ui.header
    assert header_ui.layout_selector.get_parent() is header_ui.header
    assert header_ui.menu_button.get_parent() is None


def test_desktop_preview_renders_lockscreen_profile_with_desktop_capabilities(
    keyboard,
):
    layout = keyboard.appearance_ui.get_header(
        APPEARANCE_LOCKSCREEN_PORTRAIT
    )
    layout["left"] = [
        {"id": "layout_selector", "options": {}},
        {"id": "theme_selector", "options": {}},
        {"id": "layout_lock", "options": {}},
    ]
    layout["right"] = [{"id": "opacity", "options": {}}]
    keyboard.appearance_ui.set_header(APPEARANCE_LOCKSCREEN_PORTRAIT, layout)

    keyboard.appearance_ui.show_profile(APPEARANCE_LOCKSCREEN_PORTRAIT)

    assert keyboard.appearance_ui.active_mode() == (
        APPEARANCE_LOCKSCREEN_PORTRAIT
    )
    assert keyboard.appearance_profile_override == (
        APPEARANCE_LOCKSCREEN_PORTRAIT
    )
    header_ui = keyboard.header_ui
    assert header_ui.layout_selector.get_parent() is header_ui.header
    assert header_ui.theme_selector.get_parent() is header_ui.header
    assert header_ui.lock_button.get_parent() is header_ui.header


def test_lockscreen_profile_override_clears_on_orientation_change(
    keyboard, monkeypatch
):
    keyboard.layouts.current_orientation = "portrait"
    keyboard.appearance_ui.show_profile(APPEARANCE_LOCKSCREEN_PORTRAIT)
    assert keyboard.appearance_profile_override == (
        APPEARANCE_LOCKSCREEN_PORTRAIT
    )

    monkeypatch.setattr(
        keyboard.layouts, "get_screen_orientation", lambda: "landscape"
    )
    keyboard.layouts.refresh_orientation()

    assert keyboard.appearance_profile_override is None
    assert keyboard.window_mode == "dock_bottom"
    assert keyboard.appearance_ui.active_mode() == (
        APPEARANCE_DOCKED_LANDSCAPE
    )


def test_copy_header_into_lockscreen_profile_removes_forbidden_items(keyboard):
    source = APPEARANCE_FLOATING_PORTRAIT
    target = APPEARANCE_LOCKSCREEN_PORTRAIT
    layout = keyboard.appearance_ui.get_header(source)
    layout["left"] = [
        {"id": "layout_selector", "options": {}},
        {"id": "auto_visibility", "options": {}},
        {"id": "menu", "options": {}},
        {"id": "theme_selector", "options": {}},
    ]
    layout["right"] = [
        {"id": "dock_bottom", "options": {}},
        {"id": "opacity", "options": {}},
    ]
    keyboard.appearance_ui.set_header(source, layout)

    assert keyboard.appearance_ui.copy_header(source, target) is True
    header = keyboard.appearance_ui.get_header(target)
    assert [item["id"] for item in header["left"]] == [
        "layout_selector",
        "theme_selector",
    ]
    assert [item["id"] for item in header["right"]] == ["opacity"]

    header_ui = keyboard.header_ui
    assert not header_ui.add_header_item(target, "left", "menu")
    assert not header_ui.add_header_item(target, "left", "auto_visibility")
    assert not header_ui.add_header_item(target, "left", "dock_top")
    assert header_ui.add_header_item(target, "left", "key_repeat")


def test_lockscreen_orientation_switch_applies_matching_profile(
    make_keyboard, monkeypatch
):
    keyboard = make_keyboard(role="lockscreen")
    keyboard.layouts.current_orientation = "portrait"
    appearance_ui = keyboard.appearance_ui
    appearance_ui.set_opacity(APPEARANCE_LOCKSCREEN_LANDSCAPE, 0.45)
    appearance_ui.set_show_altgr_values(
        APPEARANCE_LOCKSCREEN_LANDSCAPE, True
    )
    keyboard.header_ui.set_header_height(
        APPEARANCE_LOCKSCREEN_LANDSCAPE, 72
    )

    monkeypatch.setattr(
        keyboard.layouts, "get_screen_orientation", lambda: "landscape"
    )
    keyboard.layouts.refresh_orientation()

    assert appearance_ui.active_mode() == APPEARANCE_LOCKSCREEN_LANDSCAPE
    assert keyboard.theme.opacity == "0.45"
    assert keyboard.show_altgr_values is True
    assert "min-height: 72px" in keyboard.theme.css_provider.to_string()


def test_profile_window_mode_mapping():
    from viboard.appearance import profile_window_mode

    assert profile_window_mode("floating_portrait", "dock_top") == "floating"
    assert profile_window_mode("docked_portrait", "floating") == "dock_bottom"
    assert profile_window_mode("docked_portrait", "dock_top") == "dock_top"
    assert (
        profile_window_mode("lockscreen_portrait", "floating")
        == "dock_bottom"
    )
    assert (
        profile_window_mode("lockscreen_portrait", "dock_top")
        == "dock_bottom"
    )


def test_show_switches_normal_window_mode_for_docked_profile(keyboard):
    assert keyboard.window_mode == "floating"
    assert keyboard.appearance_ui.show_profile("docked_portrait") is True
    assert keyboard.window_mode == "dock_bottom"
    assert keyboard.appearance_profile_override == "docked_portrait"
    assert keyboard.appearance_ui.active_mode() == "docked_portrait"

    # Switching back to a floating profile restores floating placement.
    assert keyboard.appearance_ui.show_profile("floating_landscape") is True
    assert keyboard.window_mode == "floating"
    assert keyboard.appearance_profile_override == "floating_landscape"


def test_show_lockscreen_profile_previews_in_docked_bottom_mode(keyboard):
    assert keyboard.window_mode == "floating"
    assert keyboard.appearance_ui.show_profile(
        "lockscreen_portrait"
    ) is True
    assert keyboard.window_mode == "dock_bottom"
    assert keyboard.appearance_profile_override == "lockscreen_portrait"


def test_lockscreen_header_and_close_button_cannot_be_disabled(keyboard):
    target = APPEARANCE_LOCKSCREEN_PORTRAIT
    layout = keyboard.appearance_ui.get_header(target)
    layout["enabled"] = False
    layout["show_close"] = False
    keyboard.appearance_ui.set_header(target, layout)

    stored = keyboard.appearance_ui.get_header(target)
    assert stored["enabled"] is True
    assert stored["show_close"] is True

    keyboard.header_ui.set_header_enabled(target, False)
    keyboard.header_ui.set_header_show_close(target, False)
    stored = keyboard.appearance_ui.get_header(target)
    assert stored["enabled"] is True
    assert stored["show_close"] is True

    parsed = parse_appearance(
        {
            "lockscreen_landscape": {
                "header": {"enabled": False, "show_close": False}
            }
        }
    )
    header = parsed[APPEARANCE_LOCKSCREEN_LANDSCAPE]["header"]
    assert header["enabled"] is True
    assert header["show_close"] is True
