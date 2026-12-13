"""Tests for the data-driven header layout."""

import json

from helpers import pump

from viboard.gtk import Gtk
from viboard.header_layout import (
    HEADER_LAYOUT_DOCKED,
    HEADER_LAYOUT_FLOATING,
    default_header_layouts,
    dump_header_layout,
    header_layout_mode,
    parse_header_layout,
)


def test_default_layout_reproduces_current_header():
    layouts = default_header_layouts()

    for mode in (HEADER_LAYOUT_FLOATING, HEADER_LAYOUT_DOCKED):
        layout = layouts[mode]
        assert layout["enabled"] is True
        assert layout["show_close"] is True
        assert [item["id"] for item in layout["left"]] == [
            "layout_lock",
            "key_repeat",
            "auto_visibility",
            "layout_selector",
        ]
        assert [item["id"] for item in layout["center"]] == ["title"]
        assert [item["id"] for item in layout["right"]] == [
            "opacity",
            "menu",
        ]


def test_header_layout_mode_mapping():
    assert header_layout_mode("floating") == HEADER_LAYOUT_FLOATING
    assert header_layout_mode("dock_top") == HEADER_LAYOUT_DOCKED
    assert header_layout_mode("dock_bottom") == HEADER_LAYOUT_DOCKED


def test_invalid_json_falls_back_to_defaults():
    assert parse_header_layout("not json") == default_header_layouts()
    assert parse_header_layout("") == default_header_layouts()
    assert parse_header_layout(None) == default_header_layouts()


def test_unknown_and_misplaced_items_are_dropped():
    raw = json.dumps(
        {
            "version": 1,
            "modes": {
                "floating": {
                    "left": [
                        "menu",
                        "does_not_exist",
                        "title",
                        {"id": "opacity", "width": 90},
                    ],
                    "center": ["layout_lock", "title"],
                    "right": ["menu", "opacity"],
                }
            },
        }
    )

    layouts = parse_header_layout(raw)
    layout = layouts[HEADER_LAYOUT_FLOATING]

    assert [item["id"] for item in layout["left"]] == ["menu", "opacity"]
    assert layout["left"][1]["options"] == {"width": 90}
    assert [item["id"] for item in layout["center"]] == ["title"]
    # Duplicates across sections are kept only where they first appeared.
    assert [item["id"] for item in layout["right"]] == []


def test_partial_mode_config_inherits_default_sections():
    layouts = parse_header_layout(
        '{"version":1,"modes":{"floating":{"show_close":false}}}'
    )
    layout = layouts[HEADER_LAYOUT_FLOATING]

    assert layout["show_close"] is False
    assert [item["id"] for item in layout["left"]] == [
        "layout_lock",
        "key_repeat",
        "auto_visibility",
        "layout_selector",
    ]
    assert [item["id"] for item in layout["right"]] == ["opacity", "menu"]


def test_explicit_empty_section_clears_it():
    layouts = parse_header_layout(
        '{"version":1,"modes":{"floating":{"left":[]}}}'
    )
    assert layouts[HEADER_LAYOUT_FLOATING]["left"] == []


def test_dump_and_parse_roundtrip():
    layouts = default_header_layouts()
    layouts[HEADER_LAYOUT_DOCKED]["show_close"] = False

    parsed = parse_header_layout(dump_header_layout(layouts))

    assert parsed[HEADER_LAYOUT_DOCKED]["show_close"] is False
    assert [
        item["id"] for item in parsed[HEADER_LAYOUT_DOCKED]["right"]
    ] == ["opacity", "menu"]


def test_header_layout_can_be_reapplied_without_duplicates(keyboard):
    keyboard.header_ui.apply_header_layout()
    keyboard.header_ui.apply_header_layout()

    children = keyboard.header_ui.header.get_children()
    assert children.count(keyboard.header_ui.menu_button) == 1
    assert children.count(keyboard.header_ui.opacity_control) == 1
    assert children.count(keyboard.header_ui.layout_selector) == 1
    assert children.count(keyboard.header_ui.auto_visibility_button) == 1


def test_header_title_has_a_theme_hook(keyboard):
    assert keyboard.header_ui.title_label.get_name() == "header-title"


def test_layout_selector_and_hamburger_menu_are_themed(keyboard):
    selector = keyboard.header_ui.layout_selector
    assert isinstance(selector, Gtk.MenuButton)
    assert selector.get_label()

    layout_menu = keyboard.header_ui.layout_selector_menu
    assert "viboard-menu" in layout_menu.get_style_context().list_classes()
    assert layout_menu.get_children()

    hamburger = keyboard.header_ui.menu_button.get_popup()
    assert "viboard-menu" in hamburger.get_style_context().list_classes()


def test_layout_menu_item_switches_layout(keyboard):
    keyboard.layouts.set_keyboard_layout("hu")
    pump()

    menu = keyboard.header_ui.layout_selector_menu
    items = menu.get_children()
    active = next(item for item in items if item.get_active())
    target = next(item for item in items if item is not active)
    target.activate()
    pump()

    assert keyboard.header_ui.layout_selector.get_label() == target.get_label()


def test_disabled_header_removes_the_titlebar(make_keyboard):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
header_layout = {"version":1,"modes":{"floating":{"enabled":false}}}
"""
    keyboard = make_keyboard(config_text=config)
    pump()

    assert keyboard.get_titlebar() is None


def test_show_close_can_be_disabled(make_keyboard):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
header_layout = {"version":1,"modes":{"floating":{"show_close":false}}}
"""
    keyboard = make_keyboard(config_text=config)
    pump()

    assert keyboard.header_ui.header is not None
    assert keyboard.header_ui.header.get_show_close_button() is False


def test_legacy_default_layout_gains_the_auto_visibility_item():
    raw = {
        "version": 1,
        "modes": {
            "floating": {
                "left": [
                    {"id": "layout_lock", "options": {"options": {}}},
                    {"id": "key_repeat", "options": {"options": {}}},
                    {"id": "layout_selector", "options": {"options": {}}},
                ],
                "center": ["title"],
                "right": ["opacity", "menu"],
            }
        },
    }

    layout = parse_header_layout(raw)[HEADER_LAYOUT_FLOATING]

    assert [item["id"] for item in layout["left"]] == [
        "layout_lock",
        "key_repeat",
        "auto_visibility",
        "layout_selector",
    ]
    assert all(item["options"] == {} for item in layout["left"])


def test_custom_left_section_does_not_gain_the_auto_visibility_item():
    raw = {
        "version": 1,
        "modes": {
            "floating": {
                "left": ["layout_lock"],
                "center": ["title"],
                "right": ["opacity", "menu"],
            }
        },
    }

    layout = parse_header_layout(raw)[HEADER_LAYOUT_FLOATING]

    assert [item["id"] for item in layout["left"]] == ["layout_lock"]


def test_parse_dump_roundtrip_does_not_nest_item_options():
    layouts = parse_header_layout(default_header_layouts())

    dumped = dump_header_layout(layouts)
    reparsed = parse_header_layout(dumped)

    for mode in (HEADER_LAYOUT_FLOATING, HEADER_LAYOUT_DOCKED):
        for section in ("left", "center", "right"):
            for item in reparsed[mode][section]:
                assert item["options"] == {}
