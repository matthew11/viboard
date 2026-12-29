"""Coverage for GNOME desktop backend fallback and support-status paths."""

import json
from dataclasses import replace

from viboard.platform import desktop_gnome
from viboard.platform.desktop import (
    DesktopCallbacks,
)
from viboard.platform.desktop_gnome import GnomeDesktopBackend
from viboard.platform.display_server import DisplayServerBackend


class FakeVariant:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return self.value


class FakeSettings:
    def __init__(self, values=None, fail_set=False):
        self.values = dict(values or {})
        self.fail_set = fail_set

    def get_value(self, key):
        value = self.values.get(key)
        if isinstance(value, Exception):
            raise value
        return FakeVariant(value)

    def get_boolean(self, key):
        return bool(self.values.get(key, False))

    def get_strv(self, key):
        return list(self.values.get(key, ()))

    def set_strv(self, key, value):
        self.values[key] = list(value)

    def connect(self, signal, callback):
        return 1

    def disconnect(self, connection_id):
        raise TypeError("disconnected")


class FakeBridge:
    def __init__(self, available=False, connected=False, capabilities=(), state=None, error=""):
        self.available = available
        self.connected = connected
        self.capabilities = tuple(capabilities)
        self.state = state
        self.last_error = error
        self.screen_keyboard_visible = None
        self.focus_active = None
        self.indicator_calls = []
        self.visible_calls = []

    def shutdown(self):
        raise RuntimeError("shutdown failed")

    def set_keyboard_visible(self, visible):
        self.visible_calls.append(visible)
        raise RuntimeError("visible failed")

    def set_indicator_visible(self, visible):
        self.indicator_calls.append(visible)
        raise RuntimeError("indicator failed")

    def start(self):
        return True


def configure_extension(desktop_env, tmp_path, source=True):
    extension_source = tmp_path / "gnome-extension" / desktop_gnome.EXTENSION_UUID
    if source:
        extension_source.mkdir(parents=True)
        (extension_source / "metadata.json").write_text(
            json.dumps(
                {
                    "uuid": desktop_gnome.EXTENSION_UUID,
                    "name": "Viboard",
                    "version": 1,
                }
            )
        )
        (extension_source / "extension.js").write_text("export default 1\n")
    desktop_env["VIBOARD_GNOME_EXTENSION_DIR"] = str(extension_source)
    desktop_env["VIBOARD_GNOME_EXTENSIONS_DIR"] = str(tmp_path / "extensions")
    return extension_source, tmp_path / "extensions" / desktop_gnome.EXTENSION_UUID


def test_prepare_environment_and_callback_guards(desktop_env):
    desktop_env["GDK_BACKEND"] = "wayland"
    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())
    backend.prepare_process_environment()
    assert desktop_env["GDK_BACKEND"] == "wayland"

    backend._dispatch_callback("on_focus_changed", True)
    backend.refresh_focus_state(lambda active: None)
    backend.set_keyboard_visible(True)
    backend.set_shell_indicator_visible(True)

    callbacks = DesktopCallbacks(on_focus_changed=lambda active: None)
    bridge = FakeBridge(available=True, capabilities=("focus_reporting", "keyboard_visibility_sync", "shell_indicator"))
    bridge.last_error = "bad"
    backend._bridge = bridge
    backend.capabilities = replace(
        backend.capabilities, shell_indicator=True
    )
    backend.callbacks = callbacks
    backend.set_keyboard_visible(True)
    backend.set_shell_indicator_visible(True)
    assert bridge.visible_calls == [True]
    assert bridge.indicator_calls == [True]

    backend._bridge = FakeBridge(available=False)
    backend.set_keyboard_visible(True)
    backend.set_shell_indicator_visible(True)
    backend._on_bridge_screen_keyboard_changed(True)
    backend._on_bridge_changed(backend._bridge)
    assert backend.capabilities.focus_reporting is False


def test_settings_layout_detection_and_reverse_lookup(monkeypatch, desktop_env):
    from viboard import gtk as gtk_module

    values = {
        "mru-sources": [("xkb", "us+intl")],
        "sources": [("xkb", "hu"), ("xkb", "us+intl")],
        "current": "not-an-int",
    }
    settings = FakeSettings(values)
    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())
    backend._settings = settings

    assert backend.detect_layout() == ("us", "intl")
    assert backend._parse_source(("ibus", "x")) is None
    assert backend._parse_source(("xkb", "us+intl")) == ("us", "intl")
    assert backend._parse_source("bad") is None

    settings.values = {
        "mru-sources": [],
        "sources": [("xkb", "hu"), ("xkb", "us+intl")],
        "current": "bad",
    }
    assert backend.detect_layout() == ("hu", "")
    settings.values = {
        "mru-sources": [("xkb", "us")],
        "sources": [],
        "current": 0,
    }
    assert backend._settings_value(settings, "current", 0) == 0

    error_settings = FakeSettings({"current": RuntimeError("bad")})
    assert backend._settings_value(error_settings, "current", 7) == 7
    settings.values = {
        "mru-sources": [],
        "sources": [("ibus", "x"), ("xkb", "us+")],
        "current": 0,
    }
    assert backend.detect_layout() == ("us", "")
    detected = []
    backend.detect_layout_async(detected.append)
    assert detected == [("us", "")]

    schema_settings = {
        "org.gnome.desktop.input-sources": FakeSettings(
            {
                "xkb-options": ["ctrl:nocaps"],
                "xkb-model": "pc104",
            }
        ),
        "org.gnome.shell": FakeSettings(
            {
                "enabled-extensions": [desktop_gnome.EXTENSION_UUID],
                "disabled-extensions": [],
                "disable-user-extensions": False,
            }
        ),
    }

    def fake_new(schema):
        return schema_settings[schema]

    monkeypatch.setattr(
        gtk_module.Gio.Settings, "new", staticmethod(fake_new)
    )
    assert backend.read_xkb_config() == (("ctrl:nocaps",), "pc104")
    schema_settings["org.gnome.desktop.input-sources"] = FakeSettings(
        {"xkb-options": RuntimeError("failed"), "xkb-model": ""}
    )
    assert backend.read_xkb_config() == ((), "pc105")

    backend._settings = None
    assert backend.detect_layout() is None
    backend._settings = FakeSettings(
        {"mru-sources": [], "sources": [], "current": 0}
    )
    assert backend.detect_layout() is None
    assert backend._shell_extension_settings() is schema_settings["org.gnome.shell"]


def test_extension_settings_and_shutdown_error_paths(monkeypatch):
    from viboard import gtk as gtk_module

    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())
    settings = FakeSettings(
        {"enabled-extensions": [], "disabled-extensions": [desktop_gnome.EXTENSION_UUID]}
    )
    backend._shell_extension_settings = lambda: settings
    assert backend._extension_enabled_state() == "disabled"
    assert backend._ensure_extension_enabled() is True
    assert settings.values["enabled-extensions"] == [desktop_gnome.EXTENSION_UUID]
    assert settings.values["disabled-extensions"] == []

    settings.values = {"disable-user-extensions": True}
    assert backend._extension_enabled_state() == "user-extensions-disabled"
    settings.values = {"enabled-extensions": [desktop_gnome.EXTENSION_UUID], "disabled-extensions": []}
    assert backend._extension_enabled_state() == "enabled"

    def fail_settings():
        raise RuntimeError("no settings")

    backend._shell_extension_settings = fail_settings
    assert backend._extension_enabled_state() == "unknown"
    assert backend._ensure_extension_enabled() is False

    backend._bridge = FakeBridge()
    backend._settings = FakeSettings()
    backend._settings_signal_id = 1
    backend.callbacks = None
    backend.shutdown()

    schema_settings = FakeSettings({"xkb-options": [], "xkb-model": ""})
    monkeypatch.setattr(
        gtk_module.Gio.Settings,
        "new",
        staticmethod(lambda schema: schema_settings),
    )
    backend._settings = None
    assert backend.read_xkb_config() == ((), "pc105")
    detected = []
    backend.detect_layout_async(detected.append)
    assert detected == [None]
    monkeypatch.setattr(
        gtk_module.Gio.Settings,
        "new",
        staticmethod(lambda schema: (_ for _ in ()).throw(RuntimeError("missing"))),
    )
    assert backend._detect_from_settings() is None


def test_extension_install_and_support_status_paths(desktop_env, tmp_path):
    desktop_env.clear()
    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())
    source, destination = configure_extension(desktop_env, tmp_path)

    assert backend.get_support_status().state == "not-installed"
    assert backend.install_support_script() is True
    status = backend.get_support_status()
    assert status.state == "restart-required"

    backend._bridge = FakeBridge(
        connected=True,
        available=False,
        state={"extensionVersion": 2},
        error="unsupported",
    )
    assert backend.get_support_status().state == "incompatible"
    backend._bridge = FakeBridge(
        connected=True,
        available=True,
        state={"extensionVersion": 2},
    )
    assert backend.get_support_status().state == "update-required"

    backend._bridge = None
    backend._shell_extension_settings = lambda: FakeSettings(
        {"disable-user-extensions": True}
    )
    assert backend.get_support_status().state == "disabled"
    backend._shell_extension_settings = lambda: FakeSettings(
        {"enabled-extensions": [], "disabled-extensions": []}
    )
    assert backend.get_support_status().state == "disabled"

    backend.capabilities = replace(backend.capabilities, support_install=False)
    status = backend.get_support_status()
    assert status.state == "export-only"
    assert "installed but not active" in status.label
    import shutil
    shutil.rmtree(destination)
    status = backend.get_support_status()
    assert status.state == "export-only"
    assert "not active" in status.label

    assert backend.export_support_script(str(tmp_path / "out.zip"))
    backend.capabilities = replace(backend.capabilities, support_export=False)
    assert backend.export_support_script(str(tmp_path / "out2.zip")) is False
    assert backend.get_support_export_info().suffix == ".zip"
    assert "GNOME Shell extension" in backend.get_sandbox_support_warning()[0]

    missing_source = tmp_path / "missing"
    desktop_env["VIBOARD_GNOME_EXTENSION_DIR"] = str(missing_source)
    backend.capabilities = replace(
        backend.capabilities, support_install=True, support_export=True
    )
    assert backend.install_support_script(force=True) is False
    assert backend.get_support_status().state == "unavailable"

    desktop_env["VIBOARD_GNOME_EXTENSION_DIR"] = str(source)
    assert backend._bridge_support_status(
        FakeBridge(connected=True, available=False, error="bad"), "1"
    ).state == "incompatible"
