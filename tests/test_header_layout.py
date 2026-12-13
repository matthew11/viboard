"""Tests for the data-driven header layout."""

import json

from helpers import pump

from viboard.constants import (
    MENU_ICON_ABOUT_FALLBACKS,
    MENU_ICON_HOMEPAGE_FALLBACKS,
    MENU_ICON_QUIT_FALLBACKS,
    MENU_ICON_REPORT_BUGS_FALLBACKS,
    MENU_ICON_SETTINGS_FALLBACKS,
)
from viboard.gtk import GLib, Gtk
from viboard.header_layout import (
    HEADER_HEIGHT_DEFAULT,
    HEADER_HEIGHT_MAX,
    HEADER_HEIGHT_MIN,
    HEADER_ITEM_REGISTRY,
    HEADER_LAYOUT_DOCKED,
    HEADER_LAYOUT_FLOATING,
    HEADER_SECTION_CENTER,
    HEADER_SECTION_LEFT,
    default_header_layouts,
    dump_header_layout,
    get_item_option,
    header_layout_mode,
    normalize_header_height,
    normalize_item_options,
    parse_header_layout,
)


def run_main_loop(milliseconds=250):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


def test_default_layout_reproduces_current_header():
    layouts = default_header_layouts()

    for mode in (HEADER_LAYOUT_FLOATING, HEADER_LAYOUT_DOCKED):
        layout = layouts[mode]
        assert layout["enabled"] is True
        assert layout["show_close"] is True
        assert layout["height"] == HEADER_HEIGHT_DEFAULT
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


def test_dock_buttons_are_available_but_not_default(keyboard):
    layouts = default_header_layouts()
    for mode in (HEADER_LAYOUT_FLOATING, HEADER_LAYOUT_DOCKED):
        ids = [
            item["id"]
            for section in ("left", "center", "right")
            for item in layouts[mode][section]
        ]
        assert "dock_bottom" not in ids
        assert "dock_top" not in ids

    header_ui = keyboard.header_ui
    assert header_ui.dock_bottom_button.get_parent() is None
    assert header_ui.dock_top_button.get_parent() is None
    assert (
        header_ui.create_header_item({"id": "dock_bottom"})
        is header_ui.dock_bottom_button
    )
    assert (
        header_ui.create_header_item({"id": "dock_top"})
        is header_ui.dock_top_button
    )


def test_theme_selector_is_available_but_not_default(keyboard):
    layouts = default_header_layouts()
    for mode in (HEADER_LAYOUT_FLOATING, HEADER_LAYOUT_DOCKED):
        ids = [
            item["id"]
            for section in ("left", "center", "right")
            for item in layouts[mode][section]
        ]
        assert "theme_selector" not in ids

    header_ui = keyboard.header_ui
    assert header_ui.theme_selector.get_parent() is None
    assert (
        header_ui.create_header_item({"id": "theme_selector"})
        is header_ui.theme_selector
    )


def test_close_widget_is_available_but_not_default(keyboard):
    layouts = default_header_layouts()
    for mode in (HEADER_LAYOUT_FLOATING, HEADER_LAYOUT_DOCKED):
        ids = [
            item["id"]
            for section in ("left", "center", "right")
            for item in layouts[mode][section]
        ]
        assert "close" not in ids

    header_ui = keyboard.header_ui
    assert header_ui.close_button.get_parent() is None
    assert (
        header_ui.create_header_item({"id": "close"})
        is header_ui.close_button
    )


def test_header_show_close_can_be_toggled_per_mode(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.get_header_show_close("floating") is True
    assert header_ui.get_header_show_close("docked") is True
    assert header_ui.header.get_show_close_button() is True

    header_ui.set_header_show_close("floating", False)
    assert header_ui.get_header_show_close("floating") is False
    assert header_ui.get_header_show_close("docked") is True
    assert header_ui.header.get_show_close_button() is False

    parsed = parse_header_layout(keyboard.header_layout)
    assert parsed[HEADER_LAYOUT_FLOATING]["show_close"] is False
    assert parsed[HEADER_LAYOUT_DOCKED]["show_close"] is True

    header_ui.set_header_show_close("docked", False)
    parsed = parse_header_layout(keyboard.header_layout)
    assert parsed[HEADER_LAYOUT_FLOATING]["show_close"] is False
    assert parsed[HEADER_LAYOUT_DOCKED]["show_close"] is False

    header_ui.set_header_show_close("floating", True)
    assert header_ui.header.get_show_close_button() is True


def test_custom_close_widget_calls_window_close(keyboard, monkeypatch):
    called = []
    monkeypatch.setattr(keyboard, "close", lambda: called.append(True))

    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating", "left", "close")
    assert header_ui.close_button.get_parent() is header_ui.header
    header_ui.close_button.emit("clicked")
    assert called == [True]


def test_header_item_registry_metadata_is_complete():
    for item_id, spec in HEADER_ITEM_REGISTRY.items():
        assert spec["label"]
        assert spec["sections"]
        assert isinstance(spec["allow_multiple"], bool)

    assert HEADER_ITEM_REGISTRY["separator"]["allow_multiple"] is True
    assert HEADER_ITEM_REGISTRY["spacer"]["allow_multiple"] is True
    assert HEADER_ITEM_REGISTRY["layout_lock"]["allow_multiple"] is False
    assert HEADER_ITEM_REGISTRY["dock_bottom"]["allow_multiple"] is False
    assert HEADER_ITEM_REGISTRY["dock_top"]["allow_multiple"] is False
    assert HEADER_ITEM_REGISTRY["theme_selector"]["allow_multiple"] is False
    assert (
        HEADER_SECTION_LEFT
        not in HEADER_ITEM_REGISTRY["title"]["sections"]
    )
    assert HEADER_SECTION_CENTER in HEADER_ITEM_REGISTRY["title"]["sections"]


def test_item_options_are_normalized_and_clamped():
    width = HEADER_ITEM_REGISTRY["opacity"]["options"]["width"]
    assert width["type"] == "int"
    assert width["default"] == 0
    assert width["min"] == 0
    assert width["max"] == 400

    assert normalize_item_options("opacity", {"width": 160}) == {
        "width": 160
    }
    assert normalize_item_options("opacity", {"width": "160"}) == {
        "width": 160
    }
    assert normalize_item_options("opacity", {"width": 9999}) == {
        "width": 400
    }
    assert normalize_item_options("opacity", {"width": -10}) == {}
    assert normalize_item_options("opacity", {"width": "bad"}) == {}
    assert normalize_item_options("opacity", {"unknown": 10}) == {}
    assert normalize_item_options("opacity", {"show_icon": False}) == {
        "show_icon": False
    }
    assert normalize_item_options("opacity", {"show_icon": True}) == {}

    item = {"id": "opacity", "options": {}}
    assert get_item_option(item, "width") == 0
    assert get_item_option(item, "show_icon") is True
    item["options"] = {"width": 160}
    assert get_item_option(item, "width") == 160
    assert get_item_option(item, "missing") is None


def test_parse_keeps_valid_item_options_and_drops_invalid_ones():
    raw = {
        "version": 1,
        "modes": {
            "floating": {
                "right": [
                    {"id": "opacity", "options": {"width": 160}},
                    {"id": "spacer", "options": {"width": -5}},
                    "menu",
                ]
            }
        },
    }

    layout = parse_header_layout(raw)[HEADER_LAYOUT_FLOATING]

    assert layout["right"][0]["options"] == {"width": 160}
    assert layout["right"][1]["options"] == {}
    assert layout["right"][2]["options"] == {}


def test_item_option_setter_updates_only_the_target_item(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.set_header_item_option(
        "floating", "right", 0, "width", 160
    )

    right = header_ui.get_header_items("floating", "right")
    assert right[0]["id"] == "opacity"
    assert right[0]["options"] == {"width": 160}
    assert right[1]["options"] == {}
    assert get_item_option(right[0], "width") == 160

    parsed = parse_header_layout(keyboard.header_layout)
    assert parsed[HEADER_LAYOUT_FLOATING]["right"][0]["options"] == {
        "width": 160
    }
    assert (
        keyboard.config["settings"]["header_layout"]["modes"]["floating"][
            "right"
        ][0]["options"]
        == {"width": 160}
    )

    assert header_ui.set_header_item_option(
        "floating", "right", 0, "width", 0
    )
    right = header_ui.get_header_items("floating", "right")
    assert right[0]["options"] == {}


def test_invalid_item_option_setters_are_rejected(keyboard):
    header_ui = keyboard.header_ui
    assert not header_ui.set_header_item_option(
        "unknown", "right", 0, "width", 160
    )
    assert not header_ui.set_header_item_option(
        "floating", "right", 0, "unknown", 160
    )
    assert not header_ui.set_header_item_option(
        "floating", "right", 99, "width", 160
    )


def test_opacity_width_option_controls_expansion(keyboard):
    header_ui = keyboard.header_ui
    control = header_ui.opacity_control

    assert control.get_hexpand() is True
    assert control.get_property("width-request") == -1

    assert header_ui.set_header_item_option(
        "floating", "right", 0, "width", 160
    )
    assert control.get_hexpand() is False
    assert control.get_property("width-request") == 160

    assert header_ui.set_header_item_option(
        "floating", "right", 0, "width", 0
    )
    assert control.get_hexpand() is True
    assert control.get_property("width-request") == -1


def test_opacity_show_icon_option_toggles_the_icon(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.opacity_icon.get_visible() is True

    assert header_ui.set_header_item_option(
        "floating", "right", 0, "show_icon", False
    )
    assert header_ui.opacity_icon.get_visible() is False
    assert header_ui.get_header_items("floating", "right")[0]["options"] == {
        "show_icon": False
    }
    assert (
        keyboard.config["settings"]["header_layout"]["modes"]["floating"][
            "right"
        ][0]["options"]
        == {"show_icon": False}
    )

    assert header_ui.set_header_item_option(
        "floating", "right", 0, "show_icon", True
    )
    assert header_ui.opacity_icon.get_visible() is True
    assert header_ui.get_header_items("floating", "right")[0]["options"] == {}


def test_spacer_width_option_controls_expansion(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating", "left", "spacer")
    left = header_ui.get_header_items("floating", "left")
    spacer_index = [item["id"] for item in left].index("spacer")

    assert header_ui.set_header_item_option(
        "floating", "left", spacer_index, "width", 40
    )
    spacer = next(
        child
        for child in header_ui.header.get_children()
        if child.get_name() == "header-spacer"
    )
    assert spacer.get_hexpand() is False
    assert spacer.get_property("width-request") == 40


def test_repeated_separators_and_spacers_are_kept():
    raw = {
        "version": 1,
        "modes": {
            "floating": {
                "left": [
                    "layout_lock",
                    "separator",
                    "separator",
                    "spacer",
                ],
                "right": ["opacity", "separator"],
            }
        },
    }

    layout = parse_header_layout(raw)[HEADER_LAYOUT_FLOATING]

    assert [item["id"] for item in layout["left"]] == [
        "layout_lock",
        "separator",
        "separator",
        "spacer",
    ]
    assert [item["id"] for item in layout["right"]] == [
        "opacity",
        "separator",
    ]


def test_repeated_singleton_items_are_still_dropped():
    raw = {
        "version": 1,
        "modes": {
            "floating": {
                "left": ["layout_lock", "layout_lock"],
                "right": ["menu", "menu"],
            }
        },
    }

    layout = parse_header_layout(raw)[HEADER_LAYOUT_FLOATING]

    assert [item["id"] for item in layout["left"]] == ["layout_lock"]
    assert [item["id"] for item in layout["right"]] == ["menu"]


def test_header_height_is_normalized_and_independent_per_mode():
    assert normalize_header_height(64) == 64
    assert normalize_header_height("72") == 72
    assert normalize_header_height(-5) == HEADER_HEIGHT_MIN
    assert normalize_header_height(99999) == HEADER_HEIGHT_MAX
    assert normalize_header_height("not a number") == HEADER_HEIGHT_DEFAULT
    assert normalize_header_height(True) == HEADER_HEIGHT_DEFAULT

    layouts = parse_header_layout(
        '{"version":1,"modes":{'
        '"floating":{"height":80},'
        '"docked":{"height":120}}}'
    )

    assert layouts[HEADER_LAYOUT_FLOATING]["height"] == 80
    assert layouts[HEADER_LAYOUT_DOCKED]["height"] == 120
    # Sections that were not provided still inherit the defaults.
    assert layouts[HEADER_LAYOUT_FLOATING]["enabled"] is True
    assert layouts[HEADER_LAYOUT_DOCKED]["left"]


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
    layouts[HEADER_LAYOUT_DOCKED]["height"] = 96

    parsed = parse_header_layout(dump_header_layout(layouts))

    assert parsed[HEADER_LAYOUT_DOCKED]["show_close"] is False
    assert parsed[HEADER_LAYOUT_DOCKED]["height"] == 96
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


def test_set_header_height_updates_only_the_selected_mode(keyboard):
    keyboard.header_ui.set_header_height(HEADER_LAYOUT_FLOATING, 80)

    assert keyboard.header_ui.get_header_height(HEADER_LAYOUT_FLOATING) == 80
    assert keyboard.header_ui.get_header_height(HEADER_LAYOUT_DOCKED) == (
        HEADER_HEIGHT_DEFAULT
    )

    parsed = parse_header_layout(keyboard.header_layout)
    assert parsed[HEADER_LAYOUT_FLOATING]["height"] == 80
    assert parsed[HEADER_LAYOUT_DOCKED]["height"] == HEADER_HEIGHT_DEFAULT
    assert (
        keyboard.config["settings"]["header_layout"]["modes"]["floating"][
            "height"
        ]
        == 80
    )


def test_set_header_height_ignores_invalid_mode_and_values(keyboard):
    keyboard.header_ui.set_header_height("unknown", 90)
    assert keyboard.header_ui.get_header_height(HEADER_LAYOUT_FLOATING) == (
        HEADER_HEIGHT_DEFAULT
    )

    keyboard.header_ui.set_header_height(HEADER_LAYOUT_DOCKED, -10)
    assert keyboard.header_ui.get_header_height(HEADER_LAYOUT_DOCKED) == (
        HEADER_HEIGHT_MIN
    )


def test_header_item_operations_update_only_the_selected_mode(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.add_header_item("floating", "right", "separator")
    assert header_ui.add_header_item("floating", "right", "separator")
    assert [
        item["id"] for item in header_ui.get_header_items(
            "floating", "right"
        )
    ] == ["opacity", "menu", "separator", "separator"]

    # Stateful controls stay unique; title is not allowed on a side.
    assert not header_ui.add_header_item("floating", "left", "layout_lock")
    assert not header_ui.add_header_item("floating", "left", "title")

    # The other mode keeps its own layout.
    assert [
        item["id"] for item in header_ui.get_header_items("docked", "right")
    ] == ["opacity", "menu"]

    assert header_ui.move_header_item("floating", "right", 0, 1)
    right_ids = [
        item["id"]
        for item in header_ui.get_header_items("floating", "right")
    ]
    assert right_ids[:3] == ["menu", "opacity", "separator"]

    assert header_ui.move_header_item_to_other_side("floating", "right", 0)
    assert header_ui.get_header_items("floating", "left")[0]["id"] == "menu"
    assert header_ui.get_header_items("floating", "right")[0]["id"] == (
        "opacity"
    )

    assert header_ui.remove_header_item("floating", "left", 0)
    assert header_ui.get_header_items("floating", "left")[0]["id"] == (
        "layout_lock"
    )

    saved = keyboard.config["settings"]["header_layout"]["modes"][
        "floating"
    ]
    assert [item["id"] for item in saved["left"]][0] == "layout_lock"
    assert [item["id"] for item in saved["right"]].count("separator") == 2


def test_header_item_operations_reject_invalid_requests(keyboard):
    header_ui = keyboard.header_ui

    assert not header_ui.add_header_item("unknown", "left", "menu")
    assert not header_ui.add_header_item("floating", "center", "layout_lock")
    assert not header_ui.add_header_item("floating", "left", "unknown")
    assert not header_ui.remove_header_item("floating", "left", 99)
    assert not header_ui.move_header_item("floating", "left", 0, 99)
    assert not header_ui.move_header_item_to_other_side(
        "floating", "center", 0
    )


def test_header_item_options_survive_move_and_side_change(make_keyboard):
    config = """\
[DEFAULT]
header_layout = {"version":1,"modes":{"floating":{"left":[{"id":"spacer","options":{"width":20}},{"id":"layout_lock"}],"right":[]}}}
"""
    keyboard = make_keyboard(config_text=config)
    header_ui = keyboard.header_ui

    assert header_ui.move_header_item("floating", "left", 0, 1)
    left = header_ui.get_header_items("floating", "left")
    assert [item["id"] for item in left] == ["layout_lock", "spacer"]
    assert left[1]["options"] == {"width": 20}

    assert header_ui.move_header_item_to_other_side("floating", "left", 1)
    right = header_ui.get_header_items("floating", "right")
    assert right[0]["id"] == "spacer"
    assert right[0]["options"] == {"width": 20}


def test_multiple_separators_render_as_separate_widgets(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.add_header_item("floating", "right", "separator")
    assert header_ui.add_header_item("floating", "right", "separator")

    separators = [
        child
        for child in header_ui.header.get_children()
        if isinstance(child, Gtk.Separator)
    ]
    assert len(separators) == 2


def test_header_title_has_a_theme_hook(keyboard):
    assert keyboard.header_ui.title_label.get_name() == "header-title"


def test_menu_button_labels_do_not_expand(keyboard):
    for button in (
        keyboard.header_ui.layout_selector,
        keyboard.header_ui.menu_button,
    ):
        labels = [
            child
            for child in button.get_children()
            if isinstance(child, Gtk.Label)
        ]
        assert labels
        assert all(label.get_hexpand() is False for label in labels)

    # The title still expands so long names can be ellipsized.
    assert keyboard.header_ui.title_label.get_hexpand() is True


def test_menu_button_width_tracks_its_allocated_height(keyboard):
    button = keyboard.header_ui.menu_button

    class Allocation:
        height = 42

    keyboard.header_ui.on_menu_button_size_allocate(button, Allocation())
    margin = button.get_style_context().get_property(
        "margin", Gtk.StateFlags.NORMAL
    )
    expected_width = (
        42 - margin.top - margin.bottom + margin.left + margin.right
    )
    assert button.get_property("width-request") == expected_width


def test_added_header_item_is_visible_immediately(make_keyboard):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
header_layout = {"version":1,"modes":{"floating":{"right":["menu"]}}}
"""
    keyboard = make_keyboard(config_text=config)
    opacity = keyboard.header_ui.opacity_control
    assert opacity.get_visible() is False
    assert opacity.get_parent() is None

    assert keyboard.header_ui.add_header_item(
        "floating", "right", "opacity"
    )

    assert opacity.get_parent() is keyboard.header_ui.header
    assert opacity.get_visible() is True


def test_menu_button_stays_square_after_reinsert(make_keyboard):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
header_layout = {"version":1,"modes":{"floating":{"height":16}}}
"""
    keyboard = make_keyboard(config_text=config)
    keyboard.show_all()
    run_main_loop()

    header_ui = keyboard.header_ui
    button = header_ui.menu_button
    right_ids = [
        item["id"] for item in header_ui.get_header_items("floating", "right")
    ]
    menu_index = right_ids.index("menu")
    assert header_ui.remove_header_item("floating", "right", menu_index)
    run_main_loop()
    assert header_ui.add_header_item("floating", "right", "menu")
    run_main_loop()

    margin = button.get_style_context().get_property(
        "margin", Gtk.StateFlags.NORMAL
    )
    visible_width = (
        button.get_allocated_width() - margin.left - margin.right
    )
    visible_height = (
        button.get_allocated_height() - margin.top - margin.bottom
    )
    assert visible_width == visible_height


def test_opacity_icon_does_not_expand(keyboard):
    assert keyboard.header_ui.opacity_icon.get_hexpand() is False
    assert keyboard.header_ui.opacity_control.get_hexpand() is True


def test_opacity_icon_stays_next_to_the_slider(make_keyboard):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
width = 1200
height = 400
"""
    keyboard = make_keyboard(config_text=config)
    keyboard.show_all()
    run_main_loop()

    icon = keyboard.header_ui.opacity_icon
    scale = keyboard.header_ui.opacity_scale
    icon_right = icon.get_allocation().x + icon.get_allocated_width()
    gap = scale.get_allocation().x - icon_right

    assert gap <= 12
    assert keyboard.header_ui.opacity_control.get_allocated_width() > 114


def test_layout_selector_and_hamburger_menu_are_themed(keyboard):
    selector = keyboard.header_ui.layout_selector
    assert isinstance(selector, Gtk.MenuButton)
    assert selector.get_label()

    layout_menu = keyboard.header_ui.layout_selector_menu
    assert "viboard-menu" in layout_menu.get_style_context().list_classes()
    assert layout_menu.get_children()

    hamburger = keyboard.header_ui.menu_button.get_popup()
    assert "viboard-menu" in hamburger.get_style_context().list_classes()


def test_hamburger_menu_items_have_icons(keyboard):
    menu = keyboard.header_ui.menu_button.get_popup()
    items = {
        child.get_label(): child
        for child in menu.get_children()
        if isinstance(child, Gtk.MenuItem)
    }
    for label, icon_names in (
        ("Settings", MENU_ICON_SETTINGS_FALLBACKS),
        ("About", MENU_ICON_ABOUT_FALLBACKS),
        ("Homepage", MENU_ICON_HOMEPAGE_FALLBACKS),
        ("Report bugs", MENU_ICON_REPORT_BUGS_FALLBACKS),
        ("Quit", MENU_ICON_QUIT_FALLBACKS),
    ):
        item = items[label]
        assert isinstance(item, Gtk.ImageMenuItem)
        image = item.get_image()
        assert image is not None
        assert image.get_icon_name().icon_name in icon_names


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


def test_removed_auto_visibility_item_is_not_reinserted():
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
