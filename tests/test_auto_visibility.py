"""Tests for the automatic visibility kill switch."""

from helpers import pump


class FakeEvent:
    def __init__(self, button=1):
        self.button = button
        self.x = 5
        self.y = 5
        self.type = None


class FakeAutoShow:
    def __init__(self):
        self.enabled = []

    def set_enabled(self, enabled):
        self.enabled.append(enabled)


def click(button, header):
    header.on_auto_visibility_button_press_event(button, FakeEvent())
    header.on_auto_visibility_button_release_event(button, FakeEvent())


def test_header_button_toggles_the_master_setting(keyboard):
    button = keyboard.header_ui.auto_visibility_button
    style = button.get_style_context()

    assert keyboard.auto_visibility_enabled is True
    assert style.has_class("checked")
    assert button.get_can_focus() is False

    click(button, keyboard.header_ui)

    assert keyboard.auto_visibility_enabled is False
    assert keyboard.config["settings"]["auto_visibility_enabled"] is False
    assert not style.has_class("checked")

    # A release without a press must not toggle again.
    keyboard.header_ui.on_auto_visibility_button_release_event(
        button, FakeEvent()
    )
    assert keyboard.auto_visibility_enabled is False

    click(button, keyboard.header_ui)

    assert keyboard.auto_visibility_enabled is True
    assert keyboard.config["settings"]["auto_visibility_enabled"] is True
    assert style.has_class("checked")


def test_header_button_drives_the_auto_show_controller(keyboard, monkeypatch):
    auto_show = FakeAutoShow()
    fake_app = type("FakeApp", (), {"auto_show": auto_show})()
    monkeypatch.setattr(keyboard, "get_application", lambda: fake_app)
    button = keyboard.header_ui.auto_visibility_button

    click(button, keyboard.header_ui)
    click(button, keyboard.header_ui)

    assert auto_show.enabled == [False, True]


def test_header_button_syncs_the_settings_master(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()
    master = keyboard.settings_ui.settings_auto_visibility_check
    button = keyboard.header_ui.auto_visibility_button
    assert master is not None
    assert master.get_active() is True

    click(button, keyboard.header_ui)
    pump()

    assert master.get_active() is False

    keyboard.settings_ui.settings_dialog.destroy()
    pump()
