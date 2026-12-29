"""Tests for the GNOME Shell extension docked-panel backend."""

from viboard.gtk import Gdk
from viboard.platform.panel import DOCK_MONITOR_ACTIVE, DOCK_MONITOR_BUILT_IN, DOCK_MONITOR_LAST_USED
from viboard.platform.panel_gnome import GnomeShellPanelBackend, GnomeShellResizeGuide

MONITORS = [
    {
        "index": 0,
        "connector": "DP-1",
        "label": 'Hewlett Packard 23"',
        "x": 0,
        "y": 0,
        "width": 1920,
        "height": 1080,
        "scale": 1,
        "primary": True,
        "builtin": False,
        "workarea": {"x": 55, "y": 29, "width": 1865, "height": 1051},
    },
    {
        "index": 1,
        "connector": "eDP-1",
        "label": "Built-in display",
        "x": 1920,
        "y": 120,
        "width": 960,
        "height": 1440,
        "scale": 2,
        "primary": False,
        "builtin": True,
        "workarea": {
            "x": 1920,
            "y": 120,
            "width": 960,
            "height": 1440,
        },
    },
]


class FakePanelBridge:
    def __init__(self):
        self.available = True
        self.capabilities = ("focus_reporting", "panel_docking")
        self.monitors = [dict(item) for item in MONITORS]
        self.active_connector = "DP-1"
        self.docked_calls = []
        self.cleared = 0
        self.visible_calls = []
        self.guide_shows = []
        self.guide_hides = 0
        self.active_listeners = []
        self.monitor_listeners = []

    def get_monitors(self):
        return [dict(item) for item in self.monitors]

    def get_active_monitor(self):
        return self.active_connector

    def set_docked(self, edge, height, connector=""):
        self.docked_calls.append((edge, height, connector))
        return True

    def clear_docked(self):
        self.cleared += 1
        return True

    def set_keyboard_visible(self, visible):
        self.visible_calls.append(bool(visible))
        return True

    def show_resize_guide(self, edge, target_height, connector=""):
        self.guide_shows.append((edge, target_height, connector))
        return True

    def hide_resize_guide(self):
        self.guide_hides += 1
        return True

    def add_active_monitor_listener(self, callback):
        self.active_listeners.append(callback)

    def remove_active_monitor_listener(self, callback):
        if callback in self.active_listeners:
            self.active_listeners.remove(callback)

    def add_monitors_changed_listener(self, callback):
        self.monitor_listeners.append(callback)

    def remove_monitors_changed_listener(self, callback):
        if callback in self.monitor_listeners:
            self.monitor_listeners.remove(callback)

    def emit_active_monitor(self, connector):
        self.active_connector = connector
        for callback in list(self.active_listeners):
            callback(connector)

    def emit_monitors_changed(self):
        for callback in list(self.monitor_listeners):
            callback()


class FakeWindow:
    def __init__(self):
        self.decorated = []
        self.type_hints = []
        self.keep_above = []
        self.skip_taskbar = []
        self.skip_pager = []
        self.stuck = 0

    def set_decorated(self, decorated):
        self.decorated.append(decorated)

    def set_type_hint(self, hint):
        self.type_hints.append(hint)

    def set_keep_above(self, value):
        self.keep_above.append(value)

    def set_skip_taskbar_hint(self, value):
        self.skip_taskbar.append(value)

    def set_skip_pager_hint(self, value):
        self.skip_pager.append(value)

    def stick(self):
        self.stuck += 1


def test_panel_backend_requires_extension_capability():
    bridge = FakePanelBridge()
    bridge.capabilities = ("focus_reporting",)
    backend = GnomeShellPanelBackend(bridge)
    assert backend.available is False
    assert "does not support" in backend.reason

    bridge.available = False
    assert backend.available is False
    assert "not active" in backend.reason


def test_resolve_monitor_policies():
    bridge = FakePanelBridge()
    backend = GnomeShellPanelBackend(bridge)

    monitor, connector = backend.resolve_monitor(DOCK_MONITOR_BUILT_IN, None)
    assert connector == "eDP-1"
    assert monitor.get_geometry().x == 1920
    assert monitor.scale == 2

    monitor, connector = backend.resolve_monitor(
        DOCK_MONITOR_LAST_USED, "DP-1"
    )
    assert connector == "DP-1"
    assert monitor.get_geometry().width == 1920

    bridge.active_connector = "eDP-1"
    monitor, connector = backend.resolve_monitor(
        DOCK_MONITOR_ACTIVE, "DP-1"
    )
    assert connector == "eDP-1"
    assert monitor.builtin is True


def test_attach_height_and_monitor_updates_extension():
    bridge = FakePanelBridge()
    backend = GnomeShellPanelBackend(bridge)
    window = FakeWindow()
    monitor, connector = backend.resolve_monitor(
        DOCK_MONITOR_BUILT_IN, None
    )

    assert backend.attach(window, "top", 320, monitor) is True
    assert window.decorated == [False]
    assert window.type_hints == [Gdk.WindowTypeHint.DOCK]
    assert window.keep_above == [True]
    assert window.skip_taskbar == [True]
    assert window.skip_pager == [True]
    assert window.stuck == 1
    assert bridge.docked_calls == [("top", 320, connector)]

    assert backend.set_height(window, 260) is True
    assert bridge.docked_calls[-1] == ("top", 260, connector)

    active_monitor, active_connector = backend.resolve_monitor(
        DOCK_MONITOR_ACTIVE, None
    )
    assert backend.set_monitor(window, active_monitor) is True
    assert bridge.docked_calls[-1] == ("top", 260, active_connector)
    assert backend.set_height(object(), 200) is False


def test_attach_failure_does_not_apply_dock_hints():
    class FailingBridge(FakePanelBridge):
        def set_docked(self, edge, height, connector=""):
            super().set_docked(edge, height, connector)
            return False

    bridge = FailingBridge()
    backend = GnomeShellPanelBackend(bridge)
    window = FakeWindow()
    monitor, _connector = backend.resolve_monitor(
        DOCK_MONITOR_BUILT_IN, None
    )

    assert backend.attach(window, "bottom", 300, monitor) is False
    assert window.decorated == []
    assert window.type_hints == []
    assert window.keep_above == []
    assert window.skip_taskbar == []
    assert window.skip_pager == []
    assert window.stuck == 0
    assert backend._window is None
    assert bridge.monitor_listeners == []


def test_monitors_changed_reaches_panel_mode_without_active_policy():
    from types import SimpleNamespace

    bridge = FakePanelBridge()
    backend = GnomeShellPanelBackend(bridge)
    calls = []
    panel_mode = SimpleNamespace(
        panel_backend=backend,
        is_docked=True,
        on_monitors_changed=lambda: calls.append("changed"),
    )
    window = FakeWindow()
    window.panel_mode = panel_mode
    monitor, _connector = backend.resolve_monitor(
        DOCK_MONITOR_BUILT_IN, None
    )

    assert backend.attach(window, "bottom", 300, monitor) is True
    assert len(bridge.monitor_listeners) == 1
    bridge.emit_monitors_changed()
    assert calls == ["changed"]

    backend.close()
    assert bridge.monitor_listeners == []


def test_resize_guide_uses_projected_height():
    bridge = FakePanelBridge()
    backend = GnomeShellPanelBackend(bridge)
    window = FakeWindow()
    monitor, _connector = backend.resolve_monitor(
        DOCK_MONITOR_BUILT_IN, None
    )
    backend.attach(window, "bottom", 300, monitor)

    guide = backend.create_resize_guide(monitor, "bottom")
    assert isinstance(guide, GnomeShellResizeGuide)
    assert backend.show_resize_guide(guide, 37, monitor) is True
    assert bridge.guide_shows == [("bottom", 340, "eDP-1")]
    assert backend.hide_resize_guide(guide) is True
    assert bridge.guide_hides == 1
    assert backend.destroy_resize_guide(guide) is True


def test_active_monitor_tracking_forwards_changes():
    bridge = FakePanelBridge()
    backend = GnomeShellPanelBackend(bridge)
    changes = []

    assert backend.start_active_tracking(
        lambda monitor, connector: changes.append((monitor.connector, connector))
    ) is True
    assert changes == [("DP-1", "DP-1")]

    bridge.emit_active_monitor("eDP-1")
    assert changes[-1] == ("eDP-1", "eDP-1")
    assert backend.query_active_output() == "eDP-1"

    assert backend.stop_active_tracking() is True
    assert bridge.active_listeners == []
    assert bridge.monitor_listeners == []


def test_close_clears_docked_state():
    bridge = FakePanelBridge()
    backend = GnomeShellPanelBackend(bridge)
    window = FakeWindow()
    monitor, _connector = backend.resolve_monitor(
        DOCK_MONITOR_BUILT_IN, None
    )
    backend.attach(window, "bottom", 300, monitor)

    backend.close()

    assert bridge.cleared == 1
    assert backend._window is None
    assert backend._monitor is None


def test_desktop_gnome_uses_extension_panel_backend(monkeypatch):
    from viboard.platform import desktop_gnome
    from viboard.platform.desktop_gnome import GnomeDesktopBackend
    from viboard.platform.display_server import DisplayServerBackend

    monkeypatch.setattr(desktop_gnome, "is_sandboxed", lambda: False)
    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())
    bridge = FakePanelBridge()
    bridge.state = {"apiVersion": 1, "extensionVersion": 4}
    bridge.focus_active = False
    bridge.last_error = ""
    backend._bridge = bridge

    capabilities = backend._compose_bridge_capabilities()
    assert capabilities.docked_panel is True
    panel = backend.create_panel_backend()
    assert isinstance(panel, GnomeShellPanelBackend)

    backend.set_keyboard_visible(True)
    backend.set_keyboard_visible(False)
    assert bridge.visible_calls == [True, False]
