"""Tests for the configurable header key widget."""

import time

from viboard import window as window_module
from viboard.gtk import Gtk
from viboard.appearance import APPEARANCE_FLOATING_PORTRAIT
from viboard.header_layout import (
    get_item_option,
    normalize_item_options,
)
from viboard.layouts import KeyAlternative
from viboard.settings_dialog import header_key_completion_match

from helpers import pump


class FakeEvent:
    def __init__(self, button=1, x=5, y=5):
        self.button = button
        self.x = x
        self.y = y
        self.type = None


def patch_timers(monkeypatch):
    scheduled = []

    def fake_timeout_add(ms, callback, *args):
        scheduled.append((ms, callback, args))
        return len(scheduled)

    monkeypatch.setattr(window_module.GLib, "timeout_add", fake_timeout_add)
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)
    return scheduled


def add_header_key(
    keyboard,
    mode=APPEARANCE_FLOATING_PORTRAIT,
    section="left",
    options=None,
):
    header_ui = keyboard.header_ui
    assert header_ui.add_header_item(mode, section, "key")
    items = header_ui.get_header_items(mode, section)
    index = [
        item["id"] for item in items
    ].index("key")
    for key, value in (options or {}).items():
        assert header_ui.set_header_item_option(
            mode, section, index, key, value
        )
    return index


def get_header_key_widget(keyboard, index=0):
    entry = keyboard.header_ui.header_key_buttons[index]
    return entry["button"], entry["item"], entry["key"]


def press_header_key(keyboard, widget, item):
    keyboard.header_ui.on_header_key_button_press(widget, FakeEvent(), item)


def release_header_key(keyboard, widget, key):
    keyboard.input.on_key_button_release_event(widget, FakeEvent(), key)


def select_cell(keyboard, popup, index):
    pump()
    cell = popup.cells[index]
    rect = popup._get_cell_rect(cell)
    assert rect is not None
    center = (rect[0] + rect[2] / 2.0, rect[1] + rect[3] / 2.0)
    return popup.update_selection(center)


def test_key_item_options_are_normalized():
    assert normalize_item_options(
        "key",
        {
            "key": "  Tab ",
            "label": "  ",
            "width": "80",
            "alternatives": [
                {"key": "Enter", "label": " Send "},
                {"key": ""},
                "Esc",
            ],
        },
    ) == {
        "key": "Tab",
        "width": 80,
        "alternatives": [
            {"key": "Enter", "label": "Send"},
            {"key": "Esc"},
        ],
    }
    assert normalize_item_options(
        "key", {"key": "Esc", "label": "", "alternatives": []}
    ) == {}

    item = {"id": "key", "options": {}}
    assert get_item_option(item, "key") == "Esc"
    assert get_item_option(item, "label") == ""
    assert get_item_option(item, "alternatives") == []


def test_header_key_is_added_multiple_times_and_configured(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.add_header_item("floating_portrait", "left", "key")
    assert header_ui.add_header_item("floating_portrait", "right", "key")
    keys = [e for e in header_ui.header_key_buttons]
    assert len(keys) == 2
    assert all(
        e["button"].get_parent() is header_ui.header for e in keys
    )

    # Configure the first key on the left.
    items = header_ui.get_header_items("floating_portrait", "left")
    left_index = [item["id"] for item in items].index("key")
    assert header_ui.set_header_item_option(
        "floating_portrait", "left", left_index, "key", "Tab"
    )
    assert header_ui.set_header_item_option(
        "floating_portrait", "left", left_index, "label", "Next"
    )
    assert header_ui.set_header_item_option(
        "floating_portrait", "left", left_index, "width", 80
    )
    pump()

    entry = [
        e
        for e in header_ui.header_key_buttons
        if e["item"]["options"].get("key") == "Tab"
    ][0]
    assert entry["label"].get_text() == "Next"
    assert entry["button"].get_property("width-request") == 80
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "left"
        ][left_index]["options"]["key"]
        == "Tab"
    )


def test_tapping_header_key_emits_configured_key(keyboard):
    add_header_key(keyboard, options={"key": "Tab", "label": "Next"})
    widget, item, key = get_header_key_widget(keyboard)
    keyboard.input.backend.events.clear()

    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)

    assert keyboard.input.backend.events == [
        ("Tab", {mod: False for mod in keyboard.input.modifiers})
    ]


def test_header_key_label_falls_back_to_layout_and_refreshes(keyboard):
    add_header_key(keyboard, options={"key": "PageUp"})
    widget, item, key = get_header_key_widget(keyboard)
    assert widget.get_child().get_text() == "PgUp"

    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()
    assert widget.get_child().get_text() == "PageUp"

    # An explicit label must win over the layout label and survive switching.
    header_ui = keyboard.header_ui
    items = header_ui.get_header_items("floating_portrait", "left")
    index = [entry["id"] for entry in items].index("key")
    assert header_ui.set_header_item_option(
        "floating_portrait", "left", index, "label", "My page"
    )
    keyboard.layouts.set_keyboard_layout("en")
    pump()
    entries = header_ui.header_key_buttons
    assert entries[-1]["label"].get_text() == "My page"


def test_header_key_long_press_shows_configured_alternatives(
    keyboard, monkeypatch
):
    patch_timers(monkeypatch)
    add_header_key(
        keyboard,
        options={
            "key": "Esc",
            "alternatives": [
                {"key": "Tab", "label": "Tab"},
                {"key": "Enter", "label": "Send"},
            ],
        },
    )
    widget, item, key = get_header_key_widget(keyboard)
    keyboard.input.backend.events.clear()

    press_header_key(keyboard, widget, item)
    assert keyboard.input.backend.events == []
    assert keyboard.input.show_alternatives_for_press(key) is False
    popup = keyboard.input.alternatives_popup
    assert popup.labels == ["Tab", "Send"]
    assert popup.values == [
        KeyAlternative("Tab", "Tab"),
        KeyAlternative("Enter", "Send"),
    ]

    select_cell(keyboard, popup, 1)
    release_header_key(keyboard, widget, key)

    assert keyboard.input.backend.events == [
        ("Enter", {mod: False for mod in keyboard.input.modifiers})
    ]
    assert not popup.grid.get_visible()


def test_header_key_release_without_alternative_emits_primary(
    keyboard, monkeypatch
):
    patch_timers(monkeypatch)
    add_header_key(
        keyboard,
        options={
            "key": "Esc",
            "alternatives": [{"key": "Tab"}],
        },
    )
    widget, item, key = get_header_key_widget(keyboard)
    keyboard.input.backend.events.clear()

    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)

    assert keyboard.input.backend.events == [
        ("Esc", {mod: False for mod in keyboard.input.modifiers})
    ]


def test_header_key_character_uses_layout_lookup(keyboard):
    add_header_key(keyboard, options={"key": "a"})
    widget, item, key = get_header_key_widget(keyboard)
    keyboard.input.backend.events.clear()

    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)

    assert len(keyboard.input.backend.events) == 1
    emitted_key, modifiers = keyboard.input.backend.events[0]
    assert emitted_key == "A"
    assert modifiers["Shift_L"] is False


def test_header_key_respects_active_modifier(keyboard):
    add_header_key(keyboard, options={"key": "Tab"})
    widget, item, key = get_header_key_widget(keyboard)
    keyboard.input.set_modifier_state(
        "Ctrl_L", window_module.MODIFIER_ONESHOT
    )
    keyboard.input.backend.events.clear()

    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)

    assert len(keyboard.input.backend.events) == 1
    emitted_key, modifiers = keyboard.input.backend.events[0]
    assert emitted_key == "Tab"
    assert modifiers["Ctrl_L"] is True
    assert keyboard.input.modifier_states["Ctrl_L"] == window_module.MODIFIER_OFF


def test_header_key_character_keeps_active_shift(keyboard):
    add_header_key(keyboard, options={"key": "a"})
    widget, item, key = get_header_key_widget(keyboard)
    keyboard.input.set_modifier_state(
        "Shift_L", window_module.MODIFIER_ONESHOT
    )
    keyboard.input.backend.events.clear()

    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)

    assert len(keyboard.input.backend.events) == 1
    emitted_key, modifiers = keyboard.input.backend.events[0]
    assert emitted_key == "A"
    assert modifiers["Shift_L"] is True


def test_header_key_modifier_key_uses_modifier_behaviour(keyboard):
    add_header_key(keyboard, options={"key": "Ctrl_L"})
    widget, item, key = get_header_key_widget(keyboard)
    keyboard.input.modifier_states["Ctrl_L"] = window_module.MODIFIER_OFF
    keyboard.input.modifiers["Ctrl_L"] = False
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_LOCKED)
    keyboard.input._modifier_last_single.clear()

    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)

    assert keyboard.input.modifier_states["Ctrl_L"] == window_module.MODIFIER_LOCKED


def test_header_key_modifier_toggle_tracks_modifier_state(keyboard):
    index = add_header_key(keyboard, options={"key": "Ctrl_L"})
    widget, item, key = get_header_key_widget(keyboard)
    style = widget.get_style_context()
    state_classes = (
        "modifier-oneshot",
        "modifier-locked",
        "modifier-direct-locked",
        "checked",
    )
    assert not any(style.has_class(name) for name in state_classes)

    keyboard.input.set_modifier_action(
        "single", window_module.MODIFIER_ONESHOT
    )
    keyboard.input._modifier_last_single.clear()
    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)

    assert keyboard.input.modifier_states["Ctrl_L"] == window_module.MODIFIER_ONESHOT
    assert style.has_class("modifier-oneshot")
    assert not style.has_class("modifier-locked")

    keyboard.input.backend.events.clear()
    keyboard.input.emit_key("A")
    assert keyboard.input.modifier_states["Ctrl_L"] == window_module.MODIFIER_OFF
    assert not any(style.has_class(name) for name in state_classes)

    keyboard.input.set_modifier_action(
        "single", window_module.MODIFIER_LOCKED
    )
    keyboard.input._modifier_last_single.clear()
    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)
    assert keyboard.input.modifier_states["Ctrl_L"] == window_module.MODIFIER_LOCKED
    assert style.has_class("modifier-locked")

    keyboard.input.set_modifier_state(
        "Ctrl_L", window_module.MODIFIER_DIRECT_LOCKED
    )
    assert style.has_class("modifier-direct-locked")
    assert not style.has_class("modifier-locked")
    keyboard.input.set_modifier_state(
        "Ctrl_L", window_module.MODIFIER_LOCKED
    )

    # Rebuilding the header while the modifier is active restores the toggle.
    header_ui = keyboard.header_ui
    assert header_ui.set_header_item_option(
        "floating_portrait", "left", index, "label", "Control"
    )
    pump()
    rebuilt = [
        entry
        for entry in header_ui.header_key_buttons
        if entry["key"] == "Ctrl_L"
    ][-1]
    assert (
        rebuilt["button"].get_style_context().has_class("modifier-locked")
    )

    keyboard.input.set_modifier_state("Ctrl_L", window_module.MODIFIER_OFF)
    assert not (
        rebuilt["button"].get_style_context().has_class("modifier-locked")
    )


def test_non_modifier_header_key_is_not_a_toggle(keyboard):
    add_header_key(keyboard, options={"key": "Tab"})
    widget, item, key = get_header_key_widget(keyboard)
    style = widget.get_style_context()
    state_classes = (
        "modifier-oneshot",
        "modifier-locked",
        "modifier-direct-locked",
        "checked",
    )
    assert not any(style.has_class(name) for name in state_classes)
    press_header_key(keyboard, widget, item)
    release_header_key(keyboard, widget, key)
    assert not any(style.has_class(name) for name in state_classes)


def test_lockscreen_modifier_header_key_toggles_without_tooltip(
    make_keyboard,
):
    keyboard = make_keyboard(role="lockscreen")
    header_ui = keyboard.header_ui
    button = header_ui.create_header_key_button(
        {"id": "key", "options": {"key": "Ctrl_L"}}
    )
    header_ui.header.pack_start(button)
    button.show_all()
    pump()
    assert button.get_tooltip_text() is None

    keyboard.input.set_modifier_state(
        "Ctrl_L", window_module.MODIFIER_LOCKED
    )
    assert button.get_style_context().has_class("modifier-locked")
    assert button.get_tooltip_text() is None


def test_header_key_works_in_lockscreen_without_tooltips(
    make_keyboard, monkeypatch
):
    patch_timers(monkeypatch)
    keyboard = make_keyboard(role="lockscreen")
    header_ui = keyboard.header_ui
    assert header_ui.header is not None
    assert header_ui.header.get_parent() is keyboard.get_child()

    button = header_ui.create_header_key_button(
        {
            "id": "key",
            "options": {
                "key": "Tab",
                "alternatives": [{"key": "Enter", "label": "Send"}],
            },
        }
    )
    header_ui.header.pack_start(button)
    button.show_all()
    pump()

    entry = header_ui.header_key_buttons[0]
    assert button.get_tooltip_text() is None
    keyboard.input.backend.events.clear()

    press_header_key(keyboard, button, entry["item"])
    assert keyboard.input.show_alternatives_for_press("Tab") is False
    popup = keyboard.input.alternatives_popup
    assert popup.layer.get_parent() is keyboard.grid_ui.grid_overlay
    assert all(
        cell.get_tooltip_text() is None for cell in popup.cells
    )
    select_cell(keyboard, popup, 0)
    release_header_key(keyboard, button, "Tab")

    assert keyboard.input.backend.events == [
        ("Enter", {mod: False for mod in keyboard.input.modifiers})
    ]


def test_settings_header_key_controls(keyboard):
    header_ui = keyboard.header_ui
    settings_ui = keyboard.settings_ui
    add_header_key(keyboard)
    settings_ui.open_settings_dialog()
    pump()

    items = header_ui.get_header_items("floating_portrait", "left")
    index = [entry["id"] for entry in items].index("key")
    settings_ui.show_header_options("floating_portrait", "left", index)
    pump()

    controls = settings_ui.settings_header_option_controls
    key_entry = controls[("floating_portrait", "key")]
    label_entry = controls[("floating_portrait", "label")]
    width_spin = controls[("floating_portrait", "width")]
    key_entry.set_text("Tab")
    pump()
    label_entry.set_text("Next")
    pump()
    width_spin.set_value(90)
    pump()

    options = header_ui.get_header_items("floating_portrait", "left")[index][
        "options"
    ]
    assert options == {
        "key": "Tab",
        "label": "Next",
        "width": 90,
    }
    assert (
        header_ui.header_key_buttons[-1]["label"].get_text() == "Next"
    )

    editor_box = controls[("floating_portrait", "alternatives")]
    add_button = editor_box.get_children()[-1]
    add_button.emit("clicked")
    pump()
    editor = settings_ui.settings_header_alternative_editors[
        ("floating_portrait", "alternatives")
    ]
    assert len(editor["rows"]) == 1
    row = editor["rows"][0]
    row["key_entry"].set_text("Enter")
    pump()
    row["label_entry"].set_text("Send")
    pump()

    options = header_ui.get_header_items("floating_portrait", "left")[index][
        "options"
    ]
    assert options["alternatives"] == [
        {"key": "Enter", "label": "Send"}
    ]
    spec = header_ui._build_header_key_spec(
        header_ui.get_header_items("floating_portrait", "left")[index]
    )
    assert spec["alternatives"] == (
        {"key": "Enter", "label": "Send"},
    )

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_alternative_editors == {}


def find_completion_row(model, value):
    for row in model:
        if row[0] == value:
            return row.iter
    return None


def test_header_key_suggestions_include_named_and_layout_keys(keyboard):
    suggestions = dict(keyboard.settings_ui.get_header_key_suggestions())
    assert suggestions["Esc"] == "Esc"
    assert suggestions["Tab"] == "Tab — ⇤ ⇥"
    assert suggestions["PageUp"] == "PageUp — PgUp"
    assert suggestions["F1"] == "F1"
    assert "←" in suggestions

    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()
    suggestions = dict(keyboard.settings_ui.get_header_key_suggestions())
    assert suggestions["Tab"] == "Tab — ⇤ ⇥"
    assert "Ő" in suggestions
    assert "é" in suggestions


def test_header_key_completion_filters_and_inserts_value(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    add_header_key(keyboard)
    settings_ui.open_settings_dialog()
    pump()
    items = header_ui.get_header_items("floating_portrait", "left")
    index = [entry["id"] for entry in items].index("key")
    settings_ui.show_header_options("floating_portrait", "left", index)
    pump()

    controls = settings_ui.settings_header_option_controls
    key_entry = controls[("floating_portrait", "key")]
    label_entry = controls[("floating_portrait", "label")]
    assert label_entry.get_completion() is None
    completion = key_entry.get_completion()
    assert completion is not None
    assert completion.get_minimum_key_length() == 0
    model = completion.get_model()
    assert find_completion_row(model, "Esc") is not None
    assert find_completion_row(model, "PageUp") is not None

    tab_iter = find_completion_row(model, "Tab")
    assert header_key_completion_match(completion, "ta", tab_iter) is True
    assert header_key_completion_match(completion, "TAB", tab_iter) is True
    assert header_key_completion_match(completion, "zzz", tab_iter) is False
    assert (
        settings_ui.on_header_key_completion_match_selected(
            completion,
            model,
            find_completion_row(model, "PageUp"),
            key_entry,
        )
        is True
    )
    pump()

    assert key_entry.get_text() == "PageUp"
    options = header_ui.get_header_items("floating_portrait", "left")[index][
        "options"
    ]
    assert options["key"] == "PageUp"
    assert header_ui.header_key_buttons[-1]["label"].get_text() == "PgUp"

    settings_ui.settings_dialog.destroy()
    pump()


def test_header_key_completion_refreshes_for_layout_changes(keyboard):
    settings_ui = keyboard.settings_ui
    add_header_key(keyboard)
    settings_ui.open_settings_dialog()
    pump()
    items = keyboard.header_ui.get_header_items("floating_portrait", "left")
    index = [entry["id"] for entry in items].index("key")
    settings_ui.show_header_options("floating_portrait", "left", index)
    pump()

    key_entry = settings_ui.settings_header_option_controls[
        ("floating_portrait", "key")
    ]
    completion = key_entry.get_completion()
    model = completion.get_model()
    assert find_completion_row(model, "Ő") is None

    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()
    settings_ui.on_header_key_entry_focus_in(key_entry, None)
    tab_iter = find_completion_row(model, "Tab")
    assert tab_iter is not None
    assert model.get_value(tab_iter, 1) == "Tab — ⇤ ⇥"
    assert header_key_completion_match(completion, "⇤", tab_iter) is True
    assert find_completion_row(model, "Ő") is not None

    settings_ui.settings_dialog.destroy()
    pump()


def test_alternative_key_entries_get_completion(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    add_header_key(keyboard)
    settings_ui.open_settings_dialog()
    pump()
    items = header_ui.get_header_items("floating_portrait", "left")
    index = [entry["id"] for entry in items].index("key")
    settings_ui.show_header_options("floating_portrait", "left", index)
    pump()

    editor_box = settings_ui.settings_header_option_controls[
        ("floating_portrait", "alternatives")
    ]
    editor_box.get_children()[-1].emit("clicked")
    pump()
    editor = settings_ui.settings_header_alternative_editors[
        ("floating_portrait", "alternatives")
    ]
    alt_entry = editor["rows"][0]["key_entry"]
    completion = alt_entry.get_completion()
    assert completion is not None
    model = completion.get_model()
    enter_iter = find_completion_row(model, "Enter")
    assert enter_iter is not None

    assert (
        settings_ui.on_header_key_completion_match_selected(
            completion, model, enter_iter, alt_entry
        )
        is True
    )
    pump()

    assert alt_entry.get_text() == "Enter"
    options = header_ui.get_header_items("floating_portrait", "left")[index][
        "options"
    ]
    assert options["alternatives"] == [{"key": "Enter"}]

    settings_ui.settings_dialog.destroy()
    pump()
