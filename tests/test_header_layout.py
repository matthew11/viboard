"""Tests for the data-driven header layout."""

import json
from types import SimpleNamespace

from helpers import pump, pump_until

from viboard.appearance import (
    APPEARANCE_DOCKED_LANDSCAPE,
    APPEARANCE_DOCKED_PORTRAIT,
    APPEARANCE_FLOATING_LANDSCAPE,
    APPEARANCE_FLOATING_PORTRAIT,
    APPEARANCE_MODES,
    appearance_profile,
    default_appearance,
    dump_appearance,
    parse_appearance,
)
from viboard.constants import (
    MENU_ICON_ABOUT_FALLBACKS,
    MENU_ICON_HOMEPAGE_FALLBACKS,
    MENU_ICON_QUIT_FALLBACKS,
    MENU_ICON_REPORT_BUGS_FALLBACKS,
    MENU_ICON_SETTINGS_FALLBACKS,
)
from viboard.gtk import Gdk, Gtk
from viboard.header_layout import (
    HEADER_HEIGHT_DEFAULT,
    HEADER_HEIGHT_MAX,
    HEADER_HEIGHT_MIN,
    HEADER_ITEM_REGISTRY,
    HEADER_SECTION_CENTER,
    HEADER_SECTION_LEFT,
    get_item_option,
    normalize_header_height,
    normalize_header_mode,
    normalize_item_options,
)


def test_default_layout_reproduces_current_header():
    appearance = default_appearance()

    for mode in APPEARANCE_MODES:
        layout = appearance[mode]["header"]
        assert layout["enabled"] is True
        assert layout["show_close"] is True
        assert layout["height"] == HEADER_HEIGHT_DEFAULT
        if mode in ("lockscreen_portrait", "lockscreen_landscape"):
            assert [item["id"] for item in layout["left"]] == [
                "layout_lock",
                "key_repeat",
                "layout_selector",
            ]
            assert [item["id"] for item in layout["center"]] == ["title"]
            assert [item["id"] for item in layout["right"]] == ["opacity"]
        else:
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


def test_appearance_profile_mapping():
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


def test_optional_header_items_are_available_but_not_default(keyboard):
    appearance = default_appearance()
    default_ids = {
        item["id"]
        for mode in (APPEARANCE_FLOATING_PORTRAIT, APPEARANCE_DOCKED_PORTRAIT)
        for section in ("left", "center", "right")
        for item in appearance[mode]["header"][section]
    }

    header_ui = keyboard.header_ui
    for item_id, attribute in (
        ("dock_bottom", "dock_bottom_button"),
        ("dock_top", "dock_top_button"),
        ("theme_selector", "theme_selector"),
        ("reload_layout", "reload_layout_button"),
        ("close", "close_button"),
    ):
        assert item_id not in default_ids
        widget = getattr(header_ui, attribute)
        assert widget.get_parent() is None
        assert header_ui.create_header_item({"id": item_id}) is widget


def test_header_enabled_can_be_toggled_per_mode(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.get_header_enabled("floating_portrait") is True
    assert header_ui.get_header_enabled("docked_portrait") is True
    assert keyboard.get_titlebar() is header_ui.header

    assert keyboard.get_title() == "Viboard"
    header_ui.set_header_enabled("floating_portrait", False)
    assert keyboard.get_title() == "Viboard"
    assert header_ui.get_header_enabled("floating_portrait") is False
    assert header_ui.get_header_enabled("docked_portrait") is True
    # Floating keeps a minimal CSD titlebar widget so compositor resize
    # borders remain available while the visible header is detached.
    collapsed = keyboard.get_titlebar()
    assert collapsed is not None
    assert collapsed is not header_ui.header
    assert collapsed.get_name() == "collapsed-titlebar"
    assert header_ui.header.get_parent() is None
    assert header_ui.header.get_children() == []
    assert collapsed.get_visible() is False

    parsed = parse_appearance(keyboard.appearance)
    assert (
        parsed[APPEARANCE_FLOATING_PORTRAIT]["header"]["enabled"] is False
    )
    assert parsed[APPEARANCE_DOCKED_PORTRAIT]["header"]["enabled"] is True
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "enabled"
        ]
        is False
    )

    header_ui.set_header_enabled("floating_portrait", True)
    assert keyboard.get_title() == "Viboard"
    assert header_ui.get_header_enabled("floating_portrait") is True
    assert keyboard.get_titlebar() is header_ui.header
    assert header_ui.header.get_show_close_button() is True


def test_header_show_close_can_be_toggled_per_mode(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.get_header_show_close("floating_portrait") is True
    assert header_ui.get_header_show_close("docked_portrait") is True
    assert header_ui.header.get_show_close_button() is True

    header_ui.set_header_show_close("floating_portrait", False)
    assert header_ui.get_header_show_close("floating_portrait") is False
    assert header_ui.get_header_show_close("docked_portrait") is True
    assert header_ui.header.get_show_close_button() is False

    parsed = parse_appearance(keyboard.appearance)
    assert (
        parsed[APPEARANCE_FLOATING_PORTRAIT]["header"]["show_close"] is False
    )
    assert parsed[APPEARANCE_DOCKED_PORTRAIT]["header"]["show_close"] is True

    header_ui.set_header_show_close("docked_portrait", False)
    parsed = parse_appearance(keyboard.appearance)
    assert (
        parsed[APPEARANCE_FLOATING_PORTRAIT]["header"]["show_close"] is False
    )
    assert (
        parsed[APPEARANCE_DOCKED_PORTRAIT]["header"]["show_close"] is False
    )

    header_ui.set_header_show_close("floating_portrait", True)
    assert header_ui.header.get_show_close_button() is True


def test_custom_close_widget_calls_window_close(keyboard, monkeypatch):
    called = []
    monkeypatch.setattr(keyboard, "close", lambda: called.append(True))

    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating_portrait", "left", "close")
    assert header_ui.close_button.get_parent() is header_ui.header
    header_ui.close_button.emit("clicked")
    assert called == [True]


def test_reload_layout_button_reloads_active_layout_from_disk(
    keyboard, isolated_home
):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    path = (
        isolated_home
        / "languages"
        / "qq"
        / "layouts"
        / "qq-compact.json"
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    data["keys"]["Tab"]["label"] = "Reloaded"
    path.write_text(json.dumps(data), encoding="utf-8")

    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating_portrait", "left", "reload_layout")
    assert header_ui.reload_layout_button.get_parent() is header_ui.header
    assert keyboard.layouts.get_active_key_labels()["Tab"] == "⇤\n⇥"

    header_ui.reload_layout_button.emit("clicked")
    pump()

    assert keyboard.layouts.get_active_key_labels()["Tab"] == "Reloaded"
    assert keyboard.grid_ui.key_label_cache["Tab"][0] == "Reloaded"


def test_reload_layout_button_rediscovers_layouts_only_when_enabled(
    keyboard, isolated_home
):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    layouts_dir = isolated_home / "languages" / "qq" / "layouts"
    (layouts_dir / "extra.json").write_text(
        json.dumps(
            {
                "id": "qq-extra",
                "label": "Extra",
                "language": "qq",
                "rows": [["a"]],
            }
        ),
        encoding="utf-8",
    )

    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating_portrait", "left", "reload_layout")
    button = header_ui.reload_layout_button
    assert button._rediscover_layouts is False
    button.emit("clicked")
    pump()
    assert "qq-extra" not in keyboard.layouts.keyboard_layouts

    left = header_ui.get_header_items("floating_portrait", "left")
    index = next(
        index
        for index, item in enumerate(left)
        if item["id"] == "reload_layout"
    )
    assert header_ui.set_header_item_option(
        "floating_portrait", "left", index, "rediscover_layouts", True
    )
    assert button._rediscover_layouts is True
    button.emit("clicked")
    pump()

    assert "qq-extra" in keyboard.layouts.keyboard_layouts
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "left"
        ][index]["options"]
        == {"rediscover_layouts": True}
    )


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
    assert HEADER_ITEM_REGISTRY["reload_layout"]["allow_multiple"] is False
    assert normalize_item_options(
        "reload_layout", {"rediscover_layouts": True}
    ) == {"rediscover_layouts": True}
    assert normalize_item_options(
        "reload_layout", {"rediscover_layouts": False}
    ) == {}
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
        "floating_portrait": {
            "header": {
                "right": [
                    {"id": "opacity", "options": {"width": 160}},
                    {"id": "spacer", "options": {"width": -5}},
                    "menu",
                ]
            }
        }
    }

    layout = parse_appearance(raw)[APPEARANCE_FLOATING_PORTRAIT]["header"]

    assert layout["right"][0]["options"] == {"width": 160}
    assert layout["right"][1]["options"] == {}
    assert layout["right"][2]["options"] == {}


def test_item_option_setter_updates_only_the_target_item(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.set_header_item_option(
        "floating_portrait", "right", 0, "width", 160
    )

    right = header_ui.get_header_items("floating_portrait", "right")
    assert right[0]["id"] == "opacity"
    assert right[0]["options"] == {"width": 160}
    assert right[1]["options"] == {}
    assert get_item_option(right[0], "width") == 160

    parsed = parse_appearance(keyboard.appearance)
    assert parsed[APPEARANCE_FLOATING_PORTRAIT]["header"]["right"][0][
        "options"
    ] == {"width": 160}
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "right"
        ][0]["options"]
        == {"width": 160}
    )

    assert header_ui.set_header_item_option(
        "floating_portrait", "right", 0, "width", 0
    )
    right = header_ui.get_header_items("floating_portrait", "right")
    assert right[0]["options"] == {}


def test_invalid_item_option_setters_are_rejected(keyboard):
    header_ui = keyboard.header_ui
    assert not header_ui.set_header_item_option(
        "unknown", "right", 0, "width", 160
    )
    assert not header_ui.set_header_item_option(
        "floating_portrait", "right", 0, "unknown", 160
    )
    assert not header_ui.set_header_item_option(
        "floating_portrait", "right", 99, "width", 160
    )


def test_opacity_width_option_controls_expansion(keyboard):
    header_ui = keyboard.header_ui
    control = header_ui.opacity_control

    assert control.get_hexpand() is True
    assert control.get_property("width-request") == -1

    assert header_ui.set_header_item_option(
        "floating_portrait", "right", 0, "width", 160
    )
    assert control.get_hexpand() is False
    assert control.get_property("width-request") == 160

    assert header_ui.set_header_item_option(
        "floating_portrait", "right", 0, "width", 0
    )
    assert control.get_hexpand() is True
    assert control.get_property("width-request") == -1


def test_opacity_show_icon_option_toggles_the_icon(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.opacity_icon.get_visible() is True

    assert header_ui.set_header_item_option(
        "floating_portrait", "right", 0, "show_icon", False
    )
    assert header_ui.opacity_icon.get_visible() is False
    # show_all() must not bring the option-hidden icon back.
    keyboard.show_all()
    assert header_ui.opacity_icon.get_visible() is False
    keyboard.hide()
    keyboard.show_all()
    assert header_ui.opacity_icon.get_visible() is False
    assert header_ui.get_header_items("floating_portrait", "right")[0]["options"] == {
        "show_icon": False
    }
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "right"
        ][0]["options"]
        == {"show_icon": False}
    )

    assert header_ui.set_header_item_option(
        "floating_portrait", "right", 0, "show_icon", True
    )
    assert header_ui.opacity_icon.get_visible() is True
    keyboard.show_all()
    assert header_ui.opacity_icon.get_visible() is True
    assert header_ui.get_header_items("floating_portrait", "right")[0]["options"] == {}


def test_spacer_width_option_controls_expansion(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating_portrait", "left", "spacer")
    left = header_ui.get_header_items("floating_portrait", "left")
    spacer_index = [item["id"] for item in left].index("spacer")

    assert header_ui.set_header_item_option(
        "floating_portrait", "left", spacer_index, "width", 40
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
        "floating_portrait": {
            "header": {
                "left": [
                    "layout_lock",
                    "separator",
                    "separator",
                    "spacer",
                ],
                "right": ["opacity", "separator"],
            }
        }
    }

    layout = parse_appearance(raw)[APPEARANCE_FLOATING_PORTRAIT]["header"]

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
        "floating_portrait": {
            "header": {
                "left": ["layout_lock", "layout_lock"],
                "right": ["menu", "menu"],
            }
        }
    }

    layout = parse_appearance(raw)[APPEARANCE_FLOATING_PORTRAIT]["header"]

    assert [item["id"] for item in layout["left"]] == ["layout_lock"]
    assert [item["id"] for item in layout["right"]] == ["menu"]


def test_header_height_is_normalized_and_independent_per_mode():
    assert normalize_header_height(64) == 64
    assert normalize_header_height("72") == 72
    assert normalize_header_height(-5) == HEADER_HEIGHT_MIN
    assert normalize_header_height(99999) == HEADER_HEIGHT_MAX
    assert normalize_header_height("not a number") == HEADER_HEIGHT_DEFAULT
    assert normalize_header_height(True) == HEADER_HEIGHT_DEFAULT

    layouts = parse_appearance(
        {
            "floating_portrait": {"header": {"height": 80}},
            "docked_portrait": {"header": {"height": 120}},
        }
    )

    assert layouts[APPEARANCE_FLOATING_PORTRAIT]["header"]["height"] == 80
    assert layouts[APPEARANCE_DOCKED_PORTRAIT]["header"]["height"] == 120
    # Sections that were not provided still inherit the defaults.
    assert layouts[APPEARANCE_FLOATING_PORTRAIT]["header"]["enabled"] is True
    assert layouts[APPEARANCE_DOCKED_PORTRAIT]["header"]["left"]


def test_invalid_appearance_falls_back_to_defaults():
    assert parse_appearance("not json") == default_appearance()
    assert parse_appearance("") == default_appearance()
    assert parse_appearance(None) == default_appearance()
    assert normalize_header_mode(None) == default_appearance()[
        APPEARANCE_FLOATING_PORTRAIT
    ]["header"]


def test_unknown_and_misplaced_items_are_dropped():
    raw = {
        "floating_portrait": {
            "header": {
                "left": [
                    "menu",
                    "does_not_exist",
                    "title",
                    {"id": "opacity", "width": 90},
                ],
                "center": ["layout_lock", "title"],
                "right": ["menu", "opacity"],
            }
        }
    }

    layouts = parse_appearance(raw)
    layout = layouts[APPEARANCE_FLOATING_PORTRAIT]["header"]

    assert [item["id"] for item in layout["left"]] == ["menu", "opacity"]
    assert layout["left"][1]["options"] == {"width": 90}
    assert [item["id"] for item in layout["center"]] == ["title"]
    # Duplicates across sections are kept only where they first appeared.
    assert [item["id"] for item in layout["right"]] == []


def test_partial_mode_config_inherits_default_sections():
    layouts = parse_appearance(
        {"floating_portrait": {"header": {"show_close": False}}}
    )
    layout = layouts[APPEARANCE_FLOATING_PORTRAIT]["header"]

    assert layout["show_close"] is False
    assert [item["id"] for item in layout["left"]] == [
        "layout_lock",
        "key_repeat",
        "auto_visibility",
        "layout_selector",
    ]
    assert [item["id"] for item in layout["right"]] == ["opacity", "menu"]


def test_explicit_empty_section_clears_it():
    layouts = parse_appearance(
        {"floating_portrait": {"header": {"left": []}}}
    )
    assert layouts[APPEARANCE_FLOATING_PORTRAIT]["header"]["left"] == []


def test_dump_and_parse_roundtrip():
    appearance = default_appearance()
    appearance[APPEARANCE_DOCKED_PORTRAIT]["header"]["show_close"] = False
    appearance[APPEARANCE_DOCKED_PORTRAIT]["header"]["height"] = 96

    parsed = parse_appearance(dump_appearance(appearance))

    assert parsed[APPEARANCE_DOCKED_PORTRAIT]["header"]["show_close"] is False
    assert parsed[APPEARANCE_DOCKED_PORTRAIT]["header"]["height"] == 96
    assert [
        item["id"]
        for item in parsed[APPEARANCE_DOCKED_PORTRAIT]["header"]["right"]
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
    keyboard.header_ui.set_header_height(APPEARANCE_FLOATING_PORTRAIT, 80)

    assert keyboard.header_ui.get_header_height(APPEARANCE_FLOATING_PORTRAIT) == 80
    assert keyboard.header_ui.get_header_height(APPEARANCE_DOCKED_PORTRAIT) == (
        HEADER_HEIGHT_DEFAULT
    )

    parsed = parse_appearance(keyboard.appearance)
    assert parsed[APPEARANCE_FLOATING_PORTRAIT]["header"]["height"] == 80
    assert (
        parsed[APPEARANCE_DOCKED_PORTRAIT]["header"]["height"]
        == HEADER_HEIGHT_DEFAULT
    )
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "height"
        ]
        == 80
    )


def test_set_header_height_ignores_invalid_mode_and_values(keyboard):
    keyboard.header_ui.set_header_height("unknown", 90)
    assert keyboard.header_ui.get_header_height(APPEARANCE_FLOATING_PORTRAIT) == (
        HEADER_HEIGHT_DEFAULT
    )

    keyboard.header_ui.set_header_height(APPEARANCE_DOCKED_PORTRAIT, -10)
    assert keyboard.header_ui.get_header_height(APPEARANCE_DOCKED_PORTRAIT) == (
        HEADER_HEIGHT_MIN
    )


def test_header_item_operations_update_only_the_selected_mode(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.add_header_item("floating_portrait", "right", "separator")
    assert header_ui.add_header_item("floating_portrait", "right", "separator")
    assert [
        item["id"] for item in header_ui.get_header_items(
            "floating_portrait", "right"
        )
    ] == ["opacity", "menu", "separator", "separator"]

    # Stateful controls stay unique; title is not allowed on a side.
    assert not header_ui.add_header_item("floating_portrait", "left", "layout_lock")
    assert not header_ui.add_header_item("floating_portrait", "left", "title")

    # The other mode keeps its own layout.
    assert [
        item["id"] for item in header_ui.get_header_items("docked_portrait", "right")
    ] == ["opacity", "menu"]

    assert header_ui.move_header_item("floating_portrait", "right", 0, 1)
    right_ids = [
        item["id"]
        for item in header_ui.get_header_items("floating_portrait", "right")
    ]
    assert right_ids[:3] == ["menu", "opacity", "separator"]

    assert header_ui.move_header_item_to_other_side("floating_portrait", "right", 0)
    assert header_ui.get_header_items("floating_portrait", "left")[0]["id"] == "menu"
    assert header_ui.get_header_items("floating_portrait", "right")[0]["id"] == (
        "opacity"
    )

    assert header_ui.remove_header_item("floating_portrait", "left", 0)
    assert header_ui.get_header_items("floating_portrait", "left")[0]["id"] == (
        "layout_lock"
    )

    saved = keyboard.config["settings"]["appearance"]["floating_portrait"]["header"]
    assert [item["id"] for item in saved["left"]][0] == "layout_lock"
    assert [item["id"] for item in saved["right"]].count("separator") == 2


def test_header_item_operations_reject_invalid_requests(keyboard):
    header_ui = keyboard.header_ui

    assert not header_ui.add_header_item("unknown", "left", "menu")
    assert not header_ui.add_header_item("floating_portrait", "center", "layout_lock")
    assert not header_ui.add_header_item("floating_portrait", "left", "unknown")
    assert not header_ui.remove_header_item("floating_portrait", "left", 99)
    assert not header_ui.move_header_item("floating_portrait", "left", 0, 99)
    assert not header_ui.move_header_item_to_other_side(
        "floating_portrait", "center", 0
    )


def test_header_item_options_survive_move_and_side_change(make_keyboard):
    config = """\
[DEFAULT]
appearance = {"floating_portrait":{"header":{"left":[{"id":"spacer","options":{"width":20}},{"id":"layout_lock"}],"right":[]}}}
"""
    keyboard = make_keyboard(config_text=config)
    header_ui = keyboard.header_ui

    assert header_ui.move_header_item("floating_portrait", "left", 0, 1)
    left = header_ui.get_header_items("floating_portrait", "left")
    assert [item["id"] for item in left] == ["layout_lock", "spacer"]
    assert left[1]["options"] == {"width": 20}

    assert header_ui.move_header_item_to_other_side("floating_portrait", "left", 1)
    right = header_ui.get_header_items("floating_portrait", "right")
    assert right[0]["id"] == "spacer"
    assert right[0]["options"] == {"width": 20}


def test_multiple_separators_render_as_separate_widgets(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.add_header_item("floating_portrait", "right", "separator")
    assert header_ui.add_header_item("floating_portrait", "right", "separator")

    separators = [
        child
        for child in header_ui.header.get_children()
        if isinstance(child, Gtk.Separator)
    ]
    assert len(separators) == 2


def test_added_header_item_is_visible_immediately(make_keyboard):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
appearance = {"floating_portrait":{"header":{"right":["menu"]}}}
"""
    keyboard = make_keyboard(config_text=config)
    opacity = keyboard.header_ui.opacity_control
    assert opacity.get_visible() is False
    assert opacity.get_parent() is None

    assert keyboard.header_ui.add_header_item(
        "floating_portrait", "right", "opacity"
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
appearance = {"floating_portrait":{"header":{"height":16}}}
"""
    keyboard = make_keyboard(config_text=config)
    keyboard.show_all()
    pump()

    header_ui = keyboard.header_ui
    button = header_ui.menu_button

    def visible_size():
        margin = button.get_style_context().get_property(
            "margin", Gtk.StateFlags.NORMAL
        )
        return (
            button.get_allocated_width() - margin.left - margin.right,
            button.get_allocated_height() - margin.top - margin.bottom,
        )

    def is_square():
        width, height = visible_size()
        return width > 1 and width == height

    right_ids = [
        item["id"] for item in header_ui.get_header_items("floating_portrait", "right")
    ]
    menu_index = right_ids.index("menu")
    assert header_ui.remove_header_item("floating_portrait", "right", menu_index)
    pump()
    assert header_ui.add_header_item("floating_portrait", "right", "menu")
    assert pump_until(is_square)

    assert visible_size()[0] == visible_size()[1]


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
    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()

    menu = keyboard.header_ui.layout_selector_menu
    items = menu.get_children()
    active = next(item for item in items if item.get_active())
    target = next(item for item in items if item is not active)
    target.activate()
    pump()

    assert keyboard.header_ui.layout_selector.get_label() == target.get_label()


def test_disabled_floating_header_keeps_collapsed_csd_titlebar(
    make_keyboard,
):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
appearance = {"floating_portrait":{"header":{"enabled":false}}}
"""
    keyboard = make_keyboard(config_text=config)
    keyboard.show_all()
    pump()

    assert keyboard.get_title() == "Viboard"
    titlebar = keyboard.get_titlebar()
    assert titlebar is not None
    assert titlebar is not keyboard.header_ui.header
    assert titlebar.get_name() == "collapsed-titlebar"
    assert keyboard.header_ui.header.get_parent() is None
    assert keyboard.header_ui.header.get_children() == []
    assert titlebar.get_visible() is False
    assert titlebar.get_mapped() is False


def test_show_close_can_be_disabled(make_keyboard):
    config = """\
[DEFAULT]
text_prediction_enabled = False
gesture_enabled = False
auto_layout = False
tray_icon_enabled = False
appearance = {"floating_portrait":{"header":{"show_close":false}}}
"""
    keyboard = make_keyboard(config_text=config)
    pump()

    assert keyboard.header_ui.header is not None
    assert keyboard.header_ui.header.get_show_close_button() is False


def test_separator_style_and_thickness_options(keyboard):
    assert normalize_item_options(
        "separator", {"style": "accent", "thickness": "4"}
    ) == {"style": "accent", "thickness": 4}
    assert normalize_item_options(
        "separator", {"style": "bogus", "thickness": 99}
    ) == {"thickness": 8}
    assert normalize_item_options(
        "separator", {"style": "subtle", "thickness": 2}
    ) == {}

    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating_portrait", "right", "separator")
    right = header_ui.get_header_items("floating_portrait", "right")
    index = [item["id"] for item in right].index("separator")
    separators = [
        child
        for child in header_ui.header.get_children()
        if isinstance(child, Gtk.Separator)
    ]
    assert len(separators) == 1
    separator = separators[0]
    assert separator.get_name() == "header-separator"
    assert separator.get_style_context().has_class(
        "header-separator-subtle"
    )
    assert separator.get_hexpand() is False
    assert separator.get_property("width-request") == 2
    assert separator.get_property("height-request") == 24

    assert header_ui.set_header_item_option(
        "floating_portrait", "right", index, "style", "dashed"
    )
    assert header_ui.set_header_item_option(
        "floating_portrait", "right", index, "thickness", 4
    )
    separators = [
        child
        for child in header_ui.header.get_children()
        if isinstance(child, Gtk.Separator)
    ]
    separator = separators[0]
    style = separator.get_style_context()
    assert style.has_class("header-separator-dashed")
    assert not style.has_class("header-separator-subtle")
    assert separator.get_property("width-request") == 4
    assert separator.get_property("height-request") == 24
    assert header_ui.get_header_items("floating_portrait", "right")[index][
        "options"
    ] == {"style": "dashed", "thickness": 4}
    saved = keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
        "right"
    ][index]["options"]
    assert saved == {"style": "dashed", "thickness": 4}


def test_title_options_are_normalized():
    assert normalize_item_options(
        "title", {"show": False, "text": "  My keyboard  "}
    ) == {"show": False, "text": "My keyboard"}
    assert normalize_item_options(
        "title", {"show": True, "text": "   "}
    ) == {}


def test_header_title_can_be_hidden_and_customized(keyboard):
    header_ui = keyboard.header_ui

    assert header_ui.get_header_title_visible("floating_portrait") is True
    assert header_ui.get_header_title_text("floating_portrait") == ""
    assert header_ui.title_label.get_text() == "Viboard"
    assert header_ui.header.get_custom_title() is header_ui.title_label

    header_ui.set_header_title_text("floating_portrait", "Saját cím")
    assert header_ui.title_label.get_text() == "Saját cím"
    assert header_ui.header.get_custom_title() is header_ui.title_label
    layout = parse_appearance(keyboard.appearance)[APPEARANCE_FLOATING_PORTRAIT][
        "header"
    ]
    assert layout["center"][0]["options"] == {"text": "Saját cím"}
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "center"
        ][0]["options"]
        == {"text": "Saját cím"}
    )

    header_ui.set_header_title_visible("floating_portrait", False)
    assert header_ui.get_header_title_visible("floating_portrait") is False
    assert header_ui.header.get_custom_title() is header_ui.empty_title_label
    assert header_ui.empty_title_label.get_text() == ""
    assert keyboard.get_title() == "Viboard"
    layout = parse_appearance(keyboard.appearance)[APPEARANCE_FLOATING_PORTRAIT][
        "header"
    ]
    assert layout["center"][0]["options"] == {
        "show": False,
        "text": "Saját cím",
    }
    assert header_ui.get_header_title_visible("docked_portrait") is True
    assert header_ui.get_header_title_text("docked_portrait") == ""

    header_ui.set_header_title_visible("floating_portrait", True)
    assert header_ui.get_header_title_visible("floating_portrait") is True
    assert header_ui.header.get_custom_title() is header_ui.title_label
    assert header_ui.title_label.get_text() == "Saját cím"

    header_ui.set_header_title_text("floating_portrait", "   ")
    assert header_ui.get_header_title_text("floating_portrait") == ""
    assert header_ui.title_label.get_text() == "Viboard"
    layout = parse_appearance(keyboard.appearance)[APPEARANCE_FLOATING_PORTRAIT][
        "header"
    ]
    assert layout["center"][0]["options"] == {}


def test_header_title_supports_pango_markup(keyboard):
    header_ui = keyboard.header_ui
    markup = "<b>Saját</b> <i>cím</i>"

    header_ui.set_header_title_text("floating_portrait", markup)
    assert header_ui.title_label.get_text() == "Saját cím"
    attributes = header_ui.title_label.get_attributes()
    assert attributes is not None
    attribute_text = attributes.to_string()
    assert "weight bold" in attribute_text
    assert "style italic" in attribute_text
    layout = parse_appearance(keyboard.appearance)[APPEARANCE_FLOATING_PORTRAIT][
        "header"
    ]
    assert layout["center"][0]["options"] == {"text": markup}
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "center"
        ][0]["options"]["text"]
        == markup
    )

    # Markup survives hiding/showing the title.
    header_ui.set_header_title_visible("floating_portrait", False)
    header_ui.set_header_title_visible("floating_portrait", True)
    assert header_ui.title_label.get_text() == "Saját cím"
    attributes = header_ui.title_label.get_attributes()
    assert "weight bold" in attributes.to_string()
    assert "style italic" in attributes.to_string()

    # Valid markup can use named entities; invalid markup falls back to text.
    header_ui.set_header_title_text("floating_portrait", "A &amp; B")
    assert header_ui.title_label.get_text() == "A & B"
    header_ui.set_header_title_text("floating_portrait", "<b>broken")
    assert header_ui.title_label.get_text() == "<b>broken"
    attributes = header_ui.title_label.get_attributes()
    assert attributes is None or attributes.to_string() == ""

    # Switching back to plain text clears previous formatting.
    header_ui.set_header_title_text("floating_portrait", "Plain")
    assert header_ui.title_label.get_text() == "Plain"
    attributes = header_ui.title_label.get_attributes()
    assert attributes is None or attributes.to_string() == ""

    header_ui.set_header_title_text("floating_portrait", "   ")
    assert header_ui.title_label.get_text() == "Viboard"


def _background_press_event(**overrides):
    values = {
        "type": Gdk.EventType.BUTTON_PRESS,
        "button": 1,
        "x_root": 120.4,
        "y_root": 80.6,
        "time": 4321,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_floating_background_press_starts_window_move_drag(keyboard, monkeypatch):
    calls = []
    monkeypatch.setattr(
        keyboard,
        "begin_move_drag",
        lambda *args: calls.append(args),
    )
    background = keyboard.get_child()
    monkeypatch.setattr(
        keyboard, "_event_target_widget", lambda event: background
    )

    assert keyboard.on_background_button_press(
        keyboard, _background_press_event()
    ) is True
    assert calls == [(1, 120, 81, 4321)]


def test_window_move_drag_is_blocked_on_interactive_widgets(
    keyboard, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        keyboard,
        "begin_move_drag",
        lambda *args: calls.append(args),
    )
    button = next(iter(keyboard.grid_ui.key_buttons.values()))
    label = button.get_child()
    assert label is not None
    monkeypatch.setattr(
        keyboard, "_event_target_widget", lambda event: label
    )

    assert keyboard.on_background_button_press(
        keyboard, _background_press_event()
    ) is False
    assert calls == []


def test_window_move_drag_ignores_docked_lockscreen_and_other_buttons(
    keyboard, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        keyboard,
        "begin_move_drag",
        lambda *args: calls.append(args),
    )
    background = keyboard.get_child()
    monkeypatch.setattr(
        keyboard, "_event_target_widget", lambda event: background
    )
    event = _background_press_event()

    assert keyboard.on_background_button_press(
        keyboard, _background_press_event(button=3)
    ) is False
    assert keyboard.on_background_button_press(
        keyboard,
        _background_press_event(type=Gdk.EventType._2BUTTON_PRESS),
    ) is False

    keyboard.panel_mode.is_docked = True
    assert keyboard.on_background_button_press(keyboard, event) is False
    keyboard.panel_mode.is_docked = False

    keyboard.lockscreen_mode = True
    assert keyboard.on_background_button_press(keyboard, event) is False
    keyboard.lockscreen_mode = False
    assert calls == []

    assert keyboard.on_background_button_press(keyboard, event) is True
    assert len(calls) == 1


def test_background_press_near_resize_edges_does_not_start_move(
    keyboard, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        keyboard,
        "begin_move_drag",
        lambda *args: calls.append(args),
    )
    background = keyboard.get_child()
    monkeypatch.setattr(
        keyboard, "_event_target_widget", lambda event: background
    )
    monkeypatch.setattr(
        keyboard, "get_allocated_width", lambda: 400
    )
    monkeypatch.setattr(
        keyboard, "get_allocated_height", lambda: 300
    )

    for x, y in (
        (2, 150),
        (398, 150),
        (200, 2),
        (200, 298),
        (5, 5),
        (395, 295),
        # GTK uses larger 24 px corner handles.
        (380, 290),
        (20, 290),
        (380, 20),
        (20, 20),
    ):
        event = _background_press_event(x=x, y=y)
        assert keyboard.on_background_button_press(
            keyboard, event
        ) is False
        assert calls == []

    # Interior empty-area presses still start a window move drag.
    event = _background_press_event(x=200, y=150)
    assert keyboard.on_background_button_press(keyboard, event) is True
    assert len(calls) == 1
