"""Tests for the X11 EWMH docked-panel backend helpers."""


import pytest

from viboard.gtk import Gdk
from viboard.platform import panel_x11
from viboard.platform.display_server import X11DisplayServerBackend
from viboard.platform.panel_layer_shell import LayerShellResizeGuide


class FakeGeometry:
    def __init__(self, x, y, width, height):
        self.x = x
        self.y = y
        self.width = width
        self.height = height


class FakeMonitor:
    def __init__(self, x, y, width, height, model):
        self.geometry = FakeGeometry(x, y, width, height)
        self.model = model

    def get_geometry(self):
        return self.geometry

    def get_model(self):
        return self.model


class X11Display:
    def __init__(self, monitors):
        self.monitors = monitors

    def get_n_monitors(self):
        return len(self.monitors)

    def get_monitor(self, index):
        return self.monitors[index]


class WaylandDisplay(X11Display):
    pass


class FakeConnection:
    def __init__(self, open_result=True, output_names=None, active_window=None, rect=None):
        self.open_result = open_result
        self._output_names = output_names or {}
        self._active_window = active_window
        self._rect = rect
        self.struts = []
        self.cleared = []
        self.closed = False
        self.refreshed = 0

    def open(self):
        return self.open_result

    def close(self):
        self.closed = True

    def output_names(self):
        return dict(self._output_names)

    def refresh_outputs(self):
        self.refreshed += 1
        return True

    def active_window(self):
        return self._active_window

    def window_rect(self, window):
        return self._rect

    def set_strut(self, window, edge, height, monitor_rect, screen_size):
        self.struts.append((window, edge, height, monitor_rect, screen_size))
        return True

    def clear_strut(self, window):
        self.cleared.append(window)
        return True


class FakeWindow:
    def __init__(self, xid=0x123):
        self.xid = xid
        self.decorated = None
        self.type_hint = None
        self.keep_above = None
        self.skip_taskbar = None
        self.skip_pager = None
        self.stuck = None
        self.resized = None
        self.moved = None
        self.size_request = None
        self.signals = {}

    def set_decorated(self, value):
        self.decorated = value

    def set_type_hint(self, value):
        self.type_hint = value

    def set_keep_above(self, value):
        self.keep_above = value

    def set_skip_taskbar_hint(self, value):
        self.skip_taskbar = value

    def set_skip_pager_hint(self, value):
        self.skip_pager = value

    def stick(self):
        self.stuck = True

    def connect(self, signal, callback):
        self.signals[signal] = callback
        return 1

    def get_window(self):
        return None

    def resize(self, width, height):
        self.resized = (width, height)

    def move(self, x, y):
        self.moved = (x, y)

    def set_size_request(self, width, height):
        self.size_request = (width, height)


class FakeProvider:
    def __init__(self, monitor=None, connector="eDP-1"):
        self.monitor = monitor
        self.connector = connector
        self.tracking_callback = None
        self.stopped = False
        self.refreshed = False

    def resolve(self, policy, last_output=None):
        return self.monitor, self.connector

    def refresh(self):
        self.refreshed = True
        return True

    def query_active_output(self):
        return self.connector

    def start_active_tracking(self, callback):
        self.tracking_callback = callback
        return True

    def stop_active_tracking(self):
        self.stopped = True
        return True


def test_panel_geometry_for_top_and_bottom_edges():
    assert panel_x11.compute_panel_geometry(
        "bottom", 260, (0, 0, 1920, 1080), (1920, 1080)
    ) == (0, 820, 1920, 260)
    assert panel_x11.compute_panel_geometry(
        "top", 260, (0, 0, 1920, 1080), (1920, 1080)
    ) == (0, 0, 1920, 260)


def test_panel_struts_reserve_full_monitor_edge():
    partial, legacy = panel_x11.compute_struts(
        "bottom", 260, (0, 0, 1920, 1080), (1920, 1080)
    )
    assert legacy == [0, 0, 0, 260]
    assert partial == [0, 0, 0, 260, 0, 0, 0, 0, 0, 0, 0, 1919]

    partial, legacy = panel_x11.compute_struts(
        "top", 200, (1920, 0, 1920, 1080), (3840, 1080)
    )
    assert legacy == [0, 0, 200, 0]
    assert partial == [0, 0, 200, 0, 0, 0, 0, 0, 1920, 3839, 0, 0]


def test_panel_struts_on_vertically_stacked_monitor():
    partial, legacy = panel_x11.compute_struts(
        "bottom", 260, (0, 1080, 1920, 1080), (1920, 2160)
    )
    assert legacy == [0, 0, 0, 260]
    assert partial == [0, 0, 0, 260, 0, 0, 0, 0, 0, 0, 0, 1919]


def test_guide_geometry_follows_projected_panel_edge():
    # Target height 400 from base 300: delta=100, margin passed by panel mode
    # is delta - guide_height // 2 = 97.
    assert panel_x11.compute_guide_geometry(
        "bottom", (0, 0, 1920, 1080), 300, 97, (1920, 1080)
    ) == (0, 677, 1920, 6)
    assert panel_x11.compute_guide_geometry(
        "top", (0, 0, 1920, 1080), 300, 97, (1920, 1080)
    ) == (0, 397, 1920, 6)


def test_x11_backend_requires_an_x11_display():
    wayland = WaylandDisplay([FakeMonitor(0, 0, 1920, 1080, "eDP-1")])
    backend = panel_x11.X11PanelBackend(
        connection=FakeConnection(),
        display_getter=lambda: wayland,
    )

    assert backend.available is False
    assert "not X11" in backend.reason
    assert backend.attach(FakeWindow(), "bottom", 260) is False


def test_x11_backend_attach_and_resize_update_properties():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    connection = FakeConnection()
    provider = FakeProvider(monitor)
    backend = panel_x11.X11PanelBackend(
        connection=connection,
        output_provider=provider,
        display_getter=lambda: display,
        screen_size_getter=lambda: (1920, 1080),
    )
    window = FakeWindow()

    assert backend.available is True
    assert backend.manages_window_geometry is True
    assert backend.resolve_monitor("built_in") == (monitor, "eDP-1")
    assert backend.attach(window, "bottom", 300, monitor) is True

    assert window.decorated is False
    assert window.type_hint == Gdk.WindowTypeHint.DOCK
    assert window.keep_above is True
    assert window.skip_taskbar is True
    assert window.skip_pager is True
    assert window.stuck is True
    assert window.resized == (1920, 300)
    assert window.moved == (0, 780)
    assert window.size_request == (1920, 300)
    assert connection.struts[-1] == (
        window.xid,
        "bottom",
        300,
        (0, 0, 1920, 1080),
        (1920, 1080),
    )

    # Hide/show only triggers map, not realize. The panel must re-apply its
    # geometry on map without rewriting identical strut properties.
    window.resized = None
    window.moved = None
    window.signals["map-event"](window, None)
    assert window.resized == (1920, 300)
    assert window.moved == (0, 780)
    assert len(connection.struts) == 1

    assert backend.set_height(window, 220) is True
    assert window.resized == (1920, 220)
    assert window.moved == (0, 860)
    assert connection.struts[-1][2:] == (
        220,
        (0, 0, 1920, 1080),
        (1920, 1080),
    )

    second = FakeMonitor(1920, 0, 1920, 1080, "DP-1")
    display.monitors.append(second)
    assert backend.set_monitor(window, second) is True
    assert window.resized == (1920, 220)
    assert window.moved == (1920, 860)
    assert connection.struts[-1][3] == (1920, 0, 1920, 1080)

    backend.close()
    assert connection.cleared == [window.xid]


def test_x11_backend_fails_when_x_connection_unavailable():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    connection = FakeConnection(open_result=False)
    backend = panel_x11.X11PanelBackend(
        connection=connection,
        output_provider=FakeProvider(monitor),
        display_getter=lambda: display,
        screen_size_getter=lambda: (1920, 1080),
    )

    assert backend.attach(FakeWindow(), "bottom", 260, monitor) is False
    assert "X server" in backend.reason


def test_x11_output_provider_resolves_policies_and_tracks_active_monitor(monkeypatch):
    builtin = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    external = FakeMonitor(1920, 0, 1920, 1080, "DP-1")
    display = X11Display([builtin, external])
    connection = FakeConnection(
        active_window=44,
        rect=(1920, 0, 1920, 1080),
    )
    provider = panel_x11.X11PanelOutputProvider(
        connection=connection,
        display_getter=lambda: display,
    )

    assert provider.resolve("built_in") == (builtin, "eDP-1")
    assert provider.resolve("active") == (external, "DP-1")
    assert provider.resolve("last_used", "DP-1") == (external, "DP-1")

    callbacks = []
    timer = {}
    monkeypatch.setattr(
        panel_x11.GLib,
        "timeout_add",
        lambda ms, callback: timer.update(ms=ms, callback=callback) or 7,
    )
    monkeypatch.setattr(
        panel_x11.GLib,
        "source_remove",
        lambda source_id: timer.update(removed=source_id),
    )
    provider.start_active_tracking(
        lambda monitor, name: callbacks.append((monitor, name))
    )
    assert timer["ms"] == 1000
    assert callbacks == [(external, "DP-1")]

    provider.stop_active_tracking()
    assert timer["removed"] == 7
    assert provider.refresh() is True
    assert connection.refreshed == 1


@pytest.mark.parametrize(
    "guide_class",
    [panel_x11.X11ResizeGuide, LayerShellResizeGuide],
    ids=["x11", "layer-shell"],
)
def test_resize_guide_is_input_passthrough(guide_class):
    class FakeGdkWindow:
        def __init__(self):
            self.pass_through = False
            self.input_region = None

        def set_pass_through(self, value):
            self.pass_through = value

        def input_shape_combine_region(self, region, x, y):
            self.input_region = region

    class FakeWidget:
        def __init__(self):
            self.gdk_window = FakeGdkWindow()

        def get_window(self):
            return self.gdk_window

    widget = FakeWidget()
    guide_class.on_realize(None, widget)
    assert widget.gdk_window.pass_through is True
    assert widget.gdk_window.input_region is not None


def test_x11_display_server_exposes_docked_panel_capability():
    server = X11DisplayServerBackend()

    assert server.capabilities.docked_panel is True

def test_kde_x11_backend_uses_the_shared_x11_panel_backend():
    from viboard.platform.desktop_kde import KdeDesktopBackend

    sentinel = object()

    from viboard.platform.display_server import DisplayServerCapabilities

    class FakeDisplayServer:
        name = "x11"
        capabilities = DisplayServerCapabilities(docked_panel=True)

        def create_panel_backend(self):
            return sentinel

        def shutdown(self):
            pass

    backend = KdeDesktopBackend(display_server=FakeDisplayServer())

    assert backend.capabilities.docked_panel is True
    assert backend.create_panel_backend() is sentinel
