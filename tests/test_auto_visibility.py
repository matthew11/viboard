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


def test_header_button_drives_master_setting_and_controller(
    keyboard, monkeypatch
):
    auto_show = FakeAutoShow()
    fake_app = type("FakeApp", (), {"auto_show": auto_show})()
    monkeypatch.setattr(keyboard, "get_application", lambda: fake_app)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    header_ui = keyboard.header_ui
    button = header_ui.auto_visibility_button
    style = button.get_style_context()
    master = keyboard.settings_ui.settings_auto_visibility_check
    assert keyboard.auto_visibility_enabled is True
    assert style.has_class("checked")
    assert button.get_can_focus() is False
    assert master.get_active() is True

    click(button, header_ui)

    assert keyboard.auto_visibility_enabled is False
    assert keyboard.config["settings"]["auto_visibility_enabled"] is False
    assert not style.has_class("checked")
    assert master.get_active() is False

    # A release without a press must not toggle again.
    header_ui.on_auto_visibility_button_release_event(button, FakeEvent())
    assert keyboard.auto_visibility_enabled is False

    click(button, header_ui)

    assert keyboard.auto_visibility_enabled is True
    assert keyboard.config["settings"]["auto_visibility_enabled"] is True
    assert style.has_class("checked")
    assert master.get_active() is True
    assert auto_show.enabled == [False, True]

    keyboard.settings_ui.settings_dialog.destroy()
    pump()
