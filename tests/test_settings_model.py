"""Pure tests for the typed shared keyboard settings model."""

from viboard.settings import KeyboardSettings, shared_setting


class FakeHost:
    def __init__(self, settings):
        self.keyboard_settings = settings

    start_minimized = shared_setting("start_minimized")


def test_keyboard_settings_exposes_typed_defaults():
    settings = KeyboardSettings()

    assert settings.start_minimized is False
    assert settings.tray_icon_enabled is True
    assert settings.layout_lock is False
    assert settings.key_repeat_interval_ms == 100
    assert settings.window_mode == "floating"
    assert settings.dock_height == 320
    assert settings.hold_priority == "alternatives"
    assert settings.alternatives_enabled is True
    assert settings.language == "en"
    assert settings.auto_layout is True
    assert settings.appearance["floating_portrait"]["theme"]


def test_keyboard_settings_defaults_are_independent_per_instance():
    first = KeyboardSettings()
    second = KeyboardSettings()
    first.appearance["floating_portrait"]["theme"] = "custom"

    assert second.appearance["floating_portrait"]["theme"] != "custom"
    assert first.layout_preferences is not second.layout_preferences


def test_shared_setting_proxies_to_keyboard_settings():
    settings = KeyboardSettings()
    host = FakeHost(settings)

    assert host.start_minimized is False
    host.start_minimized = True

    assert settings.start_minimized is True
