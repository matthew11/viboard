"""Tests for runtime row visibility and its settings controls."""

import json

from helpers import pump

from viboard.gtk import Gtk
from viboard.ui import window as window_module


def install_hideable_row(keyboard, row_index=0, row_id="number_row"):
    """Mark one row of the active layout as hideable for the test."""
    keyboard.layouts.set_keyboard_layout("qq-compact")
    config = dict(keyboard.layouts.get_layout_config())
    settings = [
        {
            "id": f"row_{index}",
            "label": f"Row {index + 1}",
            "hideable": False,
        }
        for index in range(len(config["rows"]))
    ]
    settings[row_index] = {
        "id": row_id,
        "label": "Number row",
        "hideable": True,
    }
    config["row_settings"] = tuple(settings)
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.hidden_row_ids = set()
    return config


def test_layout_exposes_its_number_row_as_hideable(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")

    assert keyboard.layouts.get_row_visibility_options() == (
        {"id": "number_row", "label": "Number row", "hidden": False},
    )


def test_hideable_row_can_be_hidden_and_shown(keyboard):
    config = install_hideable_row(keyboard)

    assert keyboard.layouts.get_row_visibility_options() == (
        {"id": "number_row", "label": "Number row", "hidden": False},
    )

    assert keyboard.layouts.set_row_hidden("number_row", True) is True
    assert keyboard.layouts.get_active_key_rows() == config["rows"][1:]
    assert keyboard.layouts.get_row_visibility_options()[0]["hidden"] is True
    assert "Backspace" not in keyboard.grid_ui.key_buttons
    assert "Tab" in keyboard.grid_ui.key_buttons

    assert keyboard.layouts.set_row_hidden("number_row", False) is True
    assert keyboard.layouts.get_active_key_rows() == config["rows"]
    assert "Backspace" in keyboard.grid_ui.key_buttons


def test_non_hideable_and_unknown_rows_cannot_be_hidden(keyboard):
    install_hideable_row(keyboard)

    assert keyboard.layouts.set_row_hidden("row_1", True) is False
    assert keyboard.layouts.set_row_hidden("unknown", True) is False
    assert keyboard.layouts.hidden_row_ids == set()


def test_layout_change_clears_hidden_rows(keyboard):
    install_hideable_row(keyboard)
    assert keyboard.layouts.set_row_hidden("number_row", True) is True

    keyboard.layouts.set_keyboard_layout("qq-full")

    assert keyboard.layouts.hidden_row_ids == set()
    assert all(
        option["hidden"] is False
        for option in keyboard.layouts.get_row_visibility_options()
    )

    keyboard.layouts.set_keyboard_layout("qq-compact")
    assert keyboard.layouts.hidden_row_ids == {"number_row"}
    assert keyboard.layouts.get_row_visibility_options()[0]["hidden"] is True


def test_hidden_row_state_is_saved_under_the_language(keyboard, isolated_home):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    assert keyboard.layouts.set_row_hidden("number_row", True) is True

    with open(isolated_home / "settings.json", encoding="utf-8") as config_file:
        data = json.load(config_file)

    assert data["languages"]["qq"]["layout_states"]["qq-compact"]["rows"][
        "number_row"
    ]["hidden"] is True


def test_unhiding_row_removes_saved_state(keyboard, isolated_home):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    assert keyboard.layouts.set_row_hidden("number_row", True) is True
    assert keyboard.layouts.set_row_hidden("number_row", False) is True

    with open(isolated_home / "settings.json", encoding="utf-8") as config_file:
        data = json.load(config_file)

    language = data["languages"]["qq"]
    assert "layout_states" not in language


def test_layout_switch_loads_each_layout_state(keyboard, isolated_home):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    assert keyboard.layouts.set_row_hidden("number_row", True) is True

    keyboard.layouts.set_keyboard_layout("qq-full")
    assert keyboard.layouts.hidden_row_ids == set()
    assert keyboard.layouts.set_row_hidden("func", True) is True

    keyboard.layouts.set_keyboard_layout("qq-compact")
    assert keyboard.layouts.hidden_row_ids == {"number_row"}

    with open(isolated_home / "settings.json", encoding="utf-8") as config_file:
        states = json.load(config_file)["languages"]["qq"]["layout_states"]

    assert states["qq-compact"]["rows"]["number_row"]["hidden"] is True
    assert states["qq-full"]["rows"]["func"]["hidden"] is True


def test_hidden_row_state_survives_restart(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    assert keyboard.layouts.set_row_hidden("number_row", True) is True

    rebuilt = window_module.VirtualKeyboard()
    try:
        assert rebuilt.layouts.keyboard_layout == "qq-compact"
        assert rebuilt.layouts.hidden_row_ids == {"number_row"}
        assert "Backspace" not in rebuilt.grid_ui.key_buttons
    finally:
        rebuilt.destroy()
        pump()


def test_hidden_state_ignores_non_hideable_rows(make_keyboard):
    config = {
        "version": 1,
        "settings": {
            "language": "qq",
            "auto_layout": False,
        },
        "languages": {
            "qq": {
                "layout_preferences": {
                    "portrait": "qq-compact",
                    "landscape": "qq-compact",
                },
                "layout_states": {
                    "qq-compact": {
                        "rows": {
                            "row_1": {"hidden": True},
                        }
                    }
                },
            }
        },
    }
    keyboard = make_keyboard(config)
    assert keyboard.layouts.hidden_row_ids == set()


def test_settings_dialog_lists_and_toggles_hideable_rows(keyboard):
    config = install_hideable_row(keyboard)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    checks = keyboard.settings_ui.settings_row_visibility_checks
    assert set(checks) == {"number_row"}
    check = checks["number_row"]
    assert check.get_active() is False

    check.set_active(True)
    pump()
    assert keyboard.layouts.hidden_row_ids == {"number_row"}
    assert keyboard.layouts.get_active_key_rows() == config["rows"][1:]

    check.set_active(False)
    pump()
    assert keyboard.layouts.hidden_row_ids == set()
    assert keyboard.layouts.get_active_key_rows() == config["rows"]

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_dialog_shows_disabled_hint_without_hideable_rows(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-full")
    config = dict(keyboard.layouts.get_layout_config())
    config["row_settings"] = ()
    keyboard.layouts._active_layout_config = config
    keyboard.settings_ui.open_settings_dialog()
    pump()

    frame = keyboard.settings_ui.settings_row_visibility_frame
    box = keyboard.settings_ui.settings_row_visibility_box
    assert frame.get_visible() is True
    assert keyboard.settings_ui.settings_row_visibility_checks == {}

    children = box.get_children()
    assert len(children) == 1
    assert isinstance(children[0], Gtk.Label)
    assert children[0].get_sensitive() is False
    assert "can be hidden" in children[0].get_text()

    keyboard.settings_ui.settings_dialog.destroy()
    pump()
