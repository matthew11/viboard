"""Tests for GNOME support installation and extension-backed capabilities."""

import json
import zipfile
from types import SimpleNamespace

from viboard.platform import desktop_gnome
from viboard.platform.desktop_gnome import GnomeDesktopBackend
from viboard.platform.display_server import DisplayServerBackend


class FakeSettings:
    def __init__(self, enabled=None, disabled=None, user_disabled=False):
        self.values = {
            "enabled-extensions": list(enabled or []),
            "disabled-extensions": list(disabled or []),
            "disable-user-extensions": bool(user_disabled),
        }
        self.writes = []

    def get_boolean(self, key):
        return self.values[key]

    def get_strv(self, key):
        return list(self.values[key])

    def set_strv(self, key, value):
        self.values[key] = list(value)
        self.writes.append((key, list(value)))


class FakeBridge:
    def __init__(
        self,
        connected=False,
        available=False,
        state=None,
        capabilities=(),
        focus_active=None,
        last_error="",
        screen_keyboard_visible=None,
    ):
        self.connected = connected
        self.available = available
        self.state = state
        self.capabilities = tuple(capabilities)
        self.focus_active = focus_active
        self.last_error = last_error
        self.screen_keyboard_visible = screen_keyboard_visible
        self.indicator_calls = []
        self.started = False
        self.shutdown_called = False

    def start(self):
        self.started = True
        return True

    def shutdown(self):
        self.shutdown_called = True

    def set_indicator_visible(self, visible):
        self.indicator_calls.append(bool(visible))
        return True


def make_extension_source(tmp_path, version=1):
    source = tmp_path / "gnome-extension" / "viboard@matthew11.github.io"
    source.mkdir(parents=True)
    (source / "metadata.json").write_text(
        json.dumps(
            {
                "uuid": "viboard@matthew11.github.io",
                "name": "Viboard",
                "version": version,
            }
        ),
        encoding="utf-8",
    )
    (source / "extension.js").write_text(
        "export default class Viboard {}\n", encoding="utf-8"
    )
    return source


def configure_paths(tmp_path, monkeypatch, version=1):
    source = make_extension_source(tmp_path, version=version)
    extensions = tmp_path / "user-extensions"
    monkeypatch.setenv("VIBOARD_GNOME_EXTENSION_DIR", str(source))
    monkeypatch.setenv("VIBOARD_GNOME_EXTENSIONS_DIR", str(extensions))
    return source, extensions / "viboard@matthew11.github.io"


def make_backend(monkeypatch, settings=None, sandboxed=False):
    monkeypatch.setattr(desktop_gnome, "is_sandboxed", lambda: sandboxed)
    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())
    if settings is not None:
        monkeypatch.setattr(
            backend, "_shell_extension_settings", lambda: settings
        )
    return backend


def test_gnome_sandbox_disables_direct_install(tmp_path, monkeypatch):
    configure_paths(tmp_path, monkeypatch)
    backend = make_backend(monkeypatch, FakeSettings(), sandboxed=True)

    assert backend.capabilities.support_install is False
    assert backend.capabilities.support_export is True
    assert backend.install_support_script(force=True) is False


def test_gnome_support_install_status_and_reenable(tmp_path, monkeypatch):
    source, destination = configure_paths(tmp_path, monkeypatch)
    settings = FakeSettings(disabled=["viboard@matthew11.github.io"])
    backend = make_backend(monkeypatch, settings)

    assert backend.capabilities.support_install is True
    assert backend.capabilities.support_export is True
    assert backend.get_support_status().state == "not-installed"

    assert backend.install_support_script() is True
    assert (destination / "extension.js").is_file()
    assert "viboard@matthew11.github.io" in settings.values[
        "enabled-extensions"
    ]
    assert "viboard@matthew11.github.io" not in settings.values[
        "disabled-extensions"
    ]

    assert backend.install_support_script() is False
    status = backend.get_support_status()
    assert status.state == "restart-required"
    assert "installed" in status.label
    assert "Log out" in status.detail


def test_gnome_status_detects_update_pending(tmp_path, monkeypatch):
    source, _destination = configure_paths(tmp_path, monkeypatch, version=1)
    settings = FakeSettings()
    backend = make_backend(monkeypatch, settings)
    backend.install_support_script()

    (source / "metadata.json").write_text(
        json.dumps(
            {
                "uuid": "viboard@matthew11.github.io",
                "name": "Viboard",
                "version": 2,
            }
        ),
        encoding="utf-8",
    )
    status = backend.get_support_status()
    assert status.state == "update-pending"
    assert backend.install_support_script() is True
    assert backend.get_support_status().state == "restart-required"


def test_gnome_status_reports_active_and_update_required(
    tmp_path, monkeypatch
):
    _source, _destination = configure_paths(tmp_path, monkeypatch)
    backend = make_backend(monkeypatch, FakeSettings())

    bridge = FakeBridge(
        connected=True,
        available=True,
        state={"apiVersion": 1, "extensionVersion": 1},
    )
    backend._bridge = bridge
    assert backend.get_support_status().state == "active"

    bridge.state["extensionVersion"] = 2
    status = backend.get_support_status()
    assert status.state == "update-required"
    assert "v2 is running" in status.label


def test_gnome_bridge_capabilities_trigger_callback(tmp_path, monkeypatch):
    configure_paths(tmp_path, monkeypatch)
    backend = make_backend(monkeypatch, FakeSettings())
    calls = []
    backend.callbacks = SimpleNamespace(
        on_capabilities_changed=lambda: calls.append("changed")
    )
    bridge = FakeBridge(
        connected=True,
        available=True,
        state={"apiVersion": 1, "extensionVersion": 1},
        capabilities=(
            "focus_reporting",
            "keyboard_visibility_sync",
            "shell_indicator",
        ),
    )
    backend._bridge = bridge

    backend._on_bridge_changed(bridge)

    assert backend.capabilities.focus_reporting is True
    assert backend.capabilities.keyboard_visibility_sync is True
    assert backend.capabilities.shell_indicator is True
    assert calls == ["changed"]
    backend.set_shell_indicator_visible(False)
    assert bridge.indicator_calls == [False]
    bridge.available = False
    bridge.capabilities = ()
    backend._on_bridge_changed(bridge)
    assert backend.capabilities.focus_reporting is False
    assert backend.capabilities.keyboard_visibility_sync is False
    assert backend.capabilities.shell_indicator is False


def test_gnome_bridge_screen_keyboard_state_and_callback(
    tmp_path, monkeypatch
):
    configure_paths(tmp_path, monkeypatch)
    backend = make_backend(monkeypatch, FakeSettings())
    bridge = FakeBridge(
        connected=True,
        available=True,
        state={"apiVersion": 1, "extensionVersion": 1},
        capabilities=("focus_reporting", "keyboard_visibility_sync"),
        screen_keyboard_visible=True,
    )
    backend._bridge = bridge
    events = []
    backend.callbacks = SimpleNamespace(
        on_capabilities_changed=lambda: None,
        on_screen_keyboard_changed=events.append,
    )

    backend._on_bridge_changed(bridge)
    assert events == [True]

    backend._on_bridge_screen_keyboard_changed(False)
    assert events == [True, False]

    bridge.available = False
    backend._on_bridge_changed(bridge)
    assert events[-1] is False


def test_gnome_bridge_focus_state_and_callbacks(tmp_path, monkeypatch):
    configure_paths(tmp_path, monkeypatch)
    backend = make_backend(monkeypatch, FakeSettings())
    bridge = FakeBridge(
        connected=True,
        available=True,
        state={"apiVersion": 1, "extensionVersion": 1},
        capabilities=("focus_reporting",),
        focus_active=True,
    )
    backend._bridge = bridge
    received = []
    refreshed = []
    backend.callbacks = SimpleNamespace(
        on_focus_changed=lambda active: received.append(active),
    )

    backend._on_bridge_changed(bridge)
    assert backend.capabilities.focus_reporting is True
    backend._on_bridge_focus_changed(True)
    backend._on_bridge_focus_changed(False)
    assert received == [True, False]

    backend.refresh_focus_state(lambda active: refreshed.append(active))
    assert refreshed == [True]
    bridge.available = False
    backend.refresh_focus_state(lambda active: refreshed.append(active))
    assert refreshed == [True]


def test_gnome_support_install_failure_does_not_enable(
    tmp_path, monkeypatch
):
    _source, destination = configure_paths(tmp_path, monkeypatch)
    settings = FakeSettings()
    backend = make_backend(monkeypatch, settings)
    monkeypatch.setattr(
        desktop_gnome, "install_extension", lambda *args, **kwargs: False
    )

    assert backend.install_support_script(force=True) is False
    assert not destination.exists()
    assert "viboard@matthew11.github.io" not in settings.values[
        "enabled-extensions"
    ]
    assert settings.writes == []


def test_gnome_missing_screen_keyboard_state_clears_suppression(
    tmp_path, monkeypatch
):
    configure_paths(tmp_path, monkeypatch)
    backend = make_backend(monkeypatch, FakeSettings())
    bridge = FakeBridge(
        connected=True,
        available=True,
        state={"apiVersion": 1, "extensionVersion": 1},
        capabilities=("keyboard_visibility_sync",),
        screen_keyboard_visible=None,
    )
    backend._bridge = bridge
    events = []
    backend.callbacks = SimpleNamespace(
        on_capabilities_changed=lambda: None,
        on_screen_keyboard_changed=events.append,
    )

    backend._on_bridge_changed(bridge)

    assert events == [False]


def test_gnome_backend_start_shutdown_smoke(tmp_path, monkeypatch):
    from viboard import gtk as gtk_module
    from viboard.platform import gnome_bridge
    from viboard.platform.desktop import DesktopCallbacks

    configure_paths(tmp_path, monkeypatch)

    class FakeInputSettings:
        def __init__(self):
            self.connections = []
            self.disconnected = []
            self._next_id = 1

        def connect(self, signal, callback):
            connection_id = self._next_id
            self._next_id += 1
            self.connections.append((connection_id, signal, callback))
            return connection_id

        def disconnect(self, connection_id):
            self.disconnected.append(connection_id)

        def emit_changed(self):
            for _connection_id, _signal, callback in self.connections:
                callback(self, "mru-sources")

    settings = FakeInputSettings()
    monkeypatch.setattr(
        gtk_module,
        "Gio",
        SimpleNamespace(
            Settings=SimpleNamespace(
                new=lambda schema: settings
            )
        ),
    )
    created = []

    def bridge_factory(**kwargs):
        bridge = FakeBridge(
            connected=True,
            available=True,
            state={"apiVersion": 1, "extensionVersion": 1},
            capabilities=(
                "focus_reporting",
                "keyboard_visibility_sync",
                "shell_indicator",
            ),
            focus_active=True,
        )
        bridge.kwargs = kwargs
        created.append(bridge)
        return bridge

    monkeypatch.setattr(gnome_bridge, "GnomeBridge", bridge_factory)
    events = []
    callbacks = DesktopCallbacks(
        on_focus_changed=lambda active: events.append(("focus", active)),
        on_screen_locked_changed=lambda locked: events.append(
            ("locked", locked)
        ),
        on_layout_changed=lambda: events.append("layout"),
        on_capabilities_changed=lambda: events.append("capabilities"),
        on_screen_keyboard_changed=lambda visible: events.append(
            ("osk", visible)
        ),
    )
    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())

    backend.start(callbacks)

    assert len(created) == 1
    bridge = created[0]
    assert bridge.started is True
    assert backend.supports_layout_signals() is True
    assert backend.capabilities.focus_reporting is True
    assert backend.capabilities.keyboard_visibility_sync is True
    assert backend.capabilities.shell_indicator is True
    assert callable(bridge.kwargs["on_changed"])

    bridge.kwargs["on_focus_changed"](True)
    bridge.kwargs["on_screen_keyboard_changed"](True)
    settings.emit_changed()
    assert ("focus", True) in events
    assert ("osk", True) in events
    assert events.count("layout") == 1

    bridge.capabilities = ("focus_reporting",)
    bridge.kwargs["on_changed"](bridge)
    assert backend.capabilities.focus_reporting is True
    assert backend.capabilities.shell_indicator is False
    assert events.count("capabilities") == 1

    bridge.state["extensionVersion"] = 2
    assert backend.get_support_status().state == "update-required"

    backend.shutdown()

    assert bridge.shutdown_called is True
    assert settings.disconnected == [1]
    assert backend.supports_layout_signals() is False


def test_gnome_backend_start_handles_unavailable_services(
    tmp_path, monkeypatch
):
    from viboard import gtk as gtk_module
    from viboard.platform import gnome_bridge
    from viboard.platform.desktop import DesktopCallbacks

    configure_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(
        gtk_module,
        "Gio",
        SimpleNamespace(
            Settings=SimpleNamespace(
                new=lambda schema: (_ for _ in ()).throw(
                    RuntimeError("no gsettings")
                )
            )
        ),
    )

    def fail_bridge(**kwargs):
        raise RuntimeError("no session bus")

    monkeypatch.setattr(gnome_bridge, "GnomeBridge", fail_bridge)
    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())

    backend.start(DesktopCallbacks())

    assert backend.supports_layout_signals() is False
    assert backend.capabilities.focus_reporting is False
    assert backend.capabilities.keyboard_visibility_sync is False
    backend.shutdown()

    assert backend.supports_layout_signals() is False


def test_gnome_export_bundle_and_export_info(tmp_path, monkeypatch):
    configure_paths(tmp_path, monkeypatch)
    backend = make_backend(monkeypatch, FakeSettings())
    info = backend.get_support_export_info()
    assert info.default_filename.endswith(".zip")
    assert info.suffix == ".zip"

    target = tmp_path / "viboard.zip"
    assert backend.export_support_script(str(target)) is True
    with zipfile.ZipFile(target) as archive:
        assert set(archive.namelist()) == {
            "metadata.json",
            "extension.js",
        }
    assert "gnome-extensions install" in info.help_text
