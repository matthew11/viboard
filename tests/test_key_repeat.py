"""Tests for the optional key repeat and its configuration."""

from viboard import window as window_module
from viboard.gtk import Gtk

from helpers import pump


class FakeEvent:
    def __init__(self, button=1, x=5, y=5):
        self.button = button
        self.x = x
        self.y = y
        self.type = None


def test_key_repeat_button_toggles_exactly_once_per_press(keyboard):
    assert keyboard.key_repeat_enabled is True

    keyboard.header_ui.on_key_repeat_button_press_event(
        keyboard.header_ui.key_repeat_button, FakeEvent()
    )
    keyboard.header_ui.on_key_repeat_button_release_event(
        keyboard.header_ui.key_repeat_button, FakeEvent()
    )
    assert keyboard.key_repeat_enabled is False

    # A release without a preceding press must not toggle again.
    keyboard.header_ui.on_key_repeat_button_release_event(
        keyboard.header_ui.key_repeat_button, FakeEvent()
    )
    assert keyboard.key_repeat_enabled is False

    keyboard.header_ui.on_key_repeat_button_press_event(
        keyboard.header_ui.key_repeat_button, FakeEvent()
    )
    keyboard.header_ui.on_key_repeat_button_release_event(
        keyboard.header_ui.key_repeat_button, FakeEvent()
    )
    assert keyboard.key_repeat_enabled is True


def test_key_repeat_button_ignores_non_primary_button(keyboard):
    keyboard.header_ui.on_key_repeat_button_press_event(
        keyboard.header_ui.key_repeat_button, FakeEvent(button=3)
    )
    keyboard.header_ui.on_key_repeat_button_release_event(
        keyboard.header_ui.key_repeat_button, FakeEvent(button=3)
    )
    assert keyboard.key_repeat_enabled is True


def test_key_repeat_button_checked_class_follows_state(keyboard):
    style = keyboard.header_ui.key_repeat_button.get_style_context()
    assert style.has_class("checked")

    keyboard.header_ui.set_key_repeat_enabled(False)
    assert not style.has_class("checked")

    keyboard.header_ui.set_key_repeat_enabled(True)
    assert style.has_class("checked")


def test_key_repeat_button_cannot_take_focus(keyboard):
    assert keyboard.header_ui.key_repeat_button.get_can_focus() is False


def test_disabled_repeat_does_not_schedule_a_delay(keyboard, monkeypatch):
    scheduled = []
    monkeypatch.setattr(
        window_module.GLib,
        "timeout_add",
        lambda ms, callback, *args: scheduled.append((ms, callback, args)),
    )
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)
    monkeypatch.setattr(
        keyboard.input, "emit_key",
        lambda key_event, modifiers=None, keep_modifiers=False: None,
    )
    keyboard.header_ui.set_key_repeat_enabled(False)

    keyboard.input.on_key_button_press_event(
        keyboard.header_ui.key_repeat_button, FakeEvent(), "a"
    )

    assert scheduled == []


def test_enabled_repeat_schedules_the_initial_delay(keyboard, monkeypatch):
    scheduled = []
    monkeypatch.setattr(
        window_module.GLib,
        "timeout_add",
        lambda ms, callback, *args: scheduled.append((ms, callback, args)) or 1,
    )
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)
    monkeypatch.setattr(
        keyboard.input, "emit_key",
        lambda key_event, modifiers=None, keep_modifiers=False: None,
    )

    keyboard.input.on_key_button_press_event(
        keyboard.header_ui.key_repeat_button, FakeEvent(), "a"
    )

    assert scheduled
    assert scheduled[0][0] == 400
    assert scheduled[0][2] == ("a",)
    keyboard.input.stop_key_repeat()


def test_repeat_uses_the_configured_interval(keyboard, monkeypatch):
    scheduled = []
    monkeypatch.setattr(
        window_module.GLib,
        "timeout_add",
        lambda ms, callback, *args: scheduled.append((ms, callback, args)) or 1,
    )
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)

    keyboard.input.start_repeat("a")
    assert scheduled[-1][0] == 100

    keyboard.input.set_key_repeat_interval(250)
    assert keyboard.key_repeat_interval_ms == 250
    assert scheduled[-1][0] == 250
    keyboard.input.stop_key_repeat()


def test_disabling_repeat_stops_an_active_repeat(keyboard, monkeypatch):
    monkeypatch.setattr(
        window_module.GLib, "timeout_add", lambda ms, callback, *args: 1
    )
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)

    keyboard.input.start_repeat("a")
    assert hasattr(keyboard.input, "repeat_source")

    keyboard.header_ui.set_key_repeat_enabled(False)

    assert not hasattr(keyboard.input, "repeat_source")
    assert not hasattr(keyboard.input, "delay_source")


def test_settings_dialog_exposes_hold_controls(keyboard):
    keyboard.header_ui.set_key_repeat_enabled(False)
    keyboard.header_ui.set_hold_mode("repeat")
    keyboard.input.set_alternatives_enabled(False)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    repeat_check = keyboard.settings_ui.settings_key_repeat_check
    repeat_button = keyboard.settings_ui.settings_hold_priority_buttons["repeat"]
    alternatives_button = keyboard.settings_ui.settings_hold_priority_buttons[
        "alternatives"
    ]
    alternatives_check = keyboard.settings_ui.settings_alternatives_check
    interval = keyboard.settings_ui.settings_key_repeat_interval
    assert repeat_check is not None
    assert repeat_button is not None
    assert alternatives_button is not None
    assert not hasattr(keyboard, "settings_hold_off_button")
    assert alternatives_check is not None
    assert interval is not None
    assert repeat_check.get_active() is False
    assert repeat_button.get_active() is True
    assert alternatives_check.get_active() is False
    assert interval.get_value() == 100
    # The interval stays editable even while repeats are switched off.
    assert interval.get_sensitive() is True

    repeat_check.set_active(True)
    assert keyboard.key_repeat_enabled is True
    assert keyboard.hold_priority == "repeat"

    alternatives_button.set_active(True)
    assert keyboard.hold_priority == "alternatives"
    assert keyboard.key_repeat_enabled is True
    assert repeat_button.get_active() is False

    alternatives_check.set_active(True)
    assert keyboard.alternatives_enabled is True

    interval.set_value(150)
    pump()
    assert keyboard.key_repeat_interval_ms == 150

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_typing_settings_rows_do_not_overlap(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    typing_page = keyboard.settings_ui.settings_notebook.get_nth_page(1)
    labels = {
        child.get_text(): child
        for child in typing_page.get_children()
        if isinstance(child, Gtk.Label)
    }
    interval = labels["Repeat Interval"].get_allocation()
    modifiers = labels["Modifier keys"].get_allocation()

    assert interval.y + interval.height <= modifiers.y

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_hold_action_model_matrix(keyboard):
    assert keyboard.input.get_hold_mode() == "alternatives"
    assert keyboard.input.get_hold_action("A") == window_module.HOLD_ACTION_REPEAT

    keyboard.layouts.key_alternatives = {"A": ("Á", "À")}
    assert keyboard.layouts.has_key_alternatives("A") is True
    assert keyboard.input.get_hold_action("A") == window_module.HOLD_ACTION_ALTERNATIVES
    assert keyboard.input.get_hold_action("B") == window_module.HOLD_ACTION_REPEAT

    keyboard.header_ui.set_hold_mode("repeat")
    assert keyboard.input.get_hold_mode() == "repeat"
    assert keyboard.input.get_hold_action("A") == window_module.HOLD_ACTION_REPEAT
    assert keyboard.input.get_hold_action("B") == window_module.HOLD_ACTION_REPEAT

    keyboard.header_ui.set_key_repeat_enabled(False)
    assert keyboard.input.get_hold_mode() == "repeat"
    assert keyboard.input.get_hold_action("A") == window_module.HOLD_ACTION_ALTERNATIVES
    assert keyboard.input.get_hold_action("B") is None

    keyboard.input.set_alternatives_enabled(False)
    assert keyboard.input.get_hold_action("A") is None
    assert keyboard.input.get_hold_action("B") is None

    keyboard.input.set_alternatives_enabled(True)
    keyboard.header_ui.set_key_repeat_enabled(True)
    keyboard.header_ui.set_hold_mode("alternatives")
    assert keyboard.input.get_hold_action("A") == window_module.HOLD_ACTION_ALTERNATIVES
    assert keyboard.input.get_hold_action("B") == window_module.HOLD_ACTION_REPEAT


def test_hold_priority_is_independent_of_repeat_toggle(keyboard):
    keyboard.header_ui.set_hold_mode("repeat")
    keyboard.header_ui.set_key_repeat_enabled(False)
    assert keyboard.hold_priority == "repeat"
    assert keyboard.input.get_hold_mode() == "repeat"

    keyboard.header_ui.set_hold_mode("alternatives")
    assert keyboard.hold_priority == "alternatives"
    assert keyboard.key_repeat_enabled is False

    keyboard.header_ui.set_key_repeat_enabled(True)
    assert keyboard.input.get_hold_mode() == "alternatives"
    assert keyboard.key_repeat_enabled is True


def test_key_repeat_settings_are_saved(keyboard, isolated_home):
    import configparser

    keyboard.header_ui.set_hold_mode("repeat")
    keyboard.header_ui.set_key_repeat_enabled(False)
    keyboard.input.set_key_repeat_interval(250)
    keyboard.input.set_alternatives_enabled(False)

    parser = configparser.ConfigParser()
    parser.read(isolated_home / "settings.conf")

    assert parser.getboolean("DEFAULT", "key_repeat_enabled") is False
    assert parser.getint("DEFAULT", "key_repeat_interval_ms") == 250
    assert parser.get("DEFAULT", "hold_priority") == "repeat"
    assert parser.getboolean("DEFAULT", "alternatives_enabled") is False
