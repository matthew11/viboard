"""Coverage for panel-mode transitions, guides and placement changes."""

from types import SimpleNamespace

from viboard.gtk import GLib
from viboard.panel_mode import PanelModeController
from viboard.platform.panel import (
    DOCK_HEIGHT_DEFAULT,
    DOCK_MONITOR_ACTIVE,
    DOCK_MONITOR_BUILT_IN,
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
)


class FakeGeometry:
    def __init__(self, width=1920, height=1080, x=0, y=0):
        self.width = width
        self.height = height
        self.x = x
        self.y = y


class FakeScreen:
    def __init__(self, monitors=1, geometry=None, workarea=None):
        self.monitors = monitors
        self.geometry = geometry or FakeGeometry()
        self.workarea = workarea or FakeGeometry(height=1040)
        self.connections = []

    def get_n_monitors(self):
        return self.monitors

    def get_primary_monitor(self):
        return 0

    def get_monitor_geometry(self, index):
        return self.geometry

    def get_monitor_workarea(self, index):
        return self.workarea

    def connect(self, signal, callback):
        self.connections.append((signal, callback))
        return 5


class FakeBackend:
    available = True
    reason = "unavailable reason"
    manages_window_geometry = False

    def __init__(self):
        self.calls = []
        self.attached = True
        self.raise_attach = False
        self.raise_resize = False
        self.monitor = (None, None)
        self.set_monitor_result = True
        self.refresh_error = False

    def resolve_monitor(self, policy, last_output=None):
        self.calls.append(("resolve", policy))
        return self.monitor

    def attach(self, window, edge, height, monitor=None):
        self.calls.append(("attach", edge, height, monitor))
        if self.raise_attach:
            raise RuntimeError("attach failed")
        return self.attached

    def set_height(self, host, height):
        self.calls.append(("set_height", height))
        return True

    def set_monitor(self, host, monitor):
        self.calls.append(("set_monitor", monitor))
        return self.set_monitor_result

    def refresh_outputs(self):
        if self.refresh_error:
            raise RuntimeError("refresh failed")
        return True

    def create_resize_guide(self, monitor=None, edge="bottom"):
        self.calls.append(("create_guide", edge))
        if self.raise_resize:
            raise RuntimeError("guide failed")
        return "guide"

    def show_resize_guide(self, guide, margin, monitor=None):
        if self.raise_resize:
            raise RuntimeError("show failed")
        self.calls.append(("show_guide", guide, margin, monitor))
        return True

    def hide_resize_guide(self, guide):
        if self.raise_resize:
            raise RuntimeError("hide failed")
        self.calls.append(("hide_guide", guide))
        return True

    def destroy_resize_guide(self, guide):
        if self.raise_resize:
            raise RuntimeError("destroy failed")
        self.calls.append(("destroy_guide", guide))
        return True

    def close(self):
        self.calls.append("close")
        if self.raise_resize:
            raise RuntimeError("close failed")

    def start_active_tracking(self, callback):
        self.calls.append(("start_tracking", callback))
        return True

    def stop_active_tracking(self):
        self.calls.append("stop_tracking")
        return True


class FakeHost:
    def __init__(self):
        self.screen = FakeScreen()
        self.lockscreen_mode = False
        self.lockscreen_height = 400
        self.width = 0
        self.height = 0
        self.pos_x = 0
        self.pos_y = 0
        self.config_pos_x = 0
        self.config_pos_y = 0
        self.window_mode = WINDOW_MODE_FLOATING
        self.dock_height = 260
        self.dock_monitor = DOCK_MONITOR_BUILT_IN
        self.dock_last_output = ""
        self.events = []
        self.child = SimpleNamespace(
            children=[],
            get_children=lambda: self.child.children,
        )
        self.child.pack_start = lambda widget, *args: self.child.children.append(widget)
        self.child.reorder_child = lambda widget, index: self.events.append(
            ("reorder", widget, index)
        )
        self.dock_resize_handle = None
        self.warning_banner = SimpleNamespace(
            show_warning=lambda *args, **kwargs: self.events.append(
                ("warning", args, kwargs)
            )
        )
        self.header_ui = SimpleNamespace(
            use_content_header=lambda enabled: self.events.append(
                ("content_header", enabled)
            )
        )
        self.desktop = SimpleNamespace(
            create_panel_backend=lambda: self.panel_backend
        )
        self.panel_backend = None
        self.settings_io = SimpleNamespace(save_settings=lambda: self.events.append("save"))
        self.settings_ui = SimpleNamespace(settings_dock_height=None)
        self.grid_ui = SimpleNamespace(
            prepare_for_window_height=lambda height: self.events.append(
                ("prepare", height)
            )
        )
        self.backdrop_ui = None
        self.size_request = None
        self.resizable = False
        self.window = None
        self.screen_callback = None
        self.application = None
        self.keep_above = False
        self.stuck = False
        self.queued = 0

    def get_screen(self):
        return self.screen

    def set_size_request(self, width, height):
        self.size_request = (width, height)

    def set_resizable(self, value):
        self.resizable = value

    def resize(self, width, height):
        self.events.append(("resize", width, height))

    def move(self, x, y):
        self.events.append(("move", x, y))

    def get_child(self):
        return self.child

    def connect_tracking(self):
        pass

    def get_size(self):
        return (self.width, self.height)

    def get_window(self):
        return self.window

    def queue_resize(self):
        self.queued += 1

    def get_application(self):
        return self.application

    def set_keep_above(self, value):
        self.keep_above = value

    def stick(self):
        self.stuck = True


def make_mode(backend=None):
    host = FakeHost()
    backend = backend or FakeBackend()
    host.panel_backend = backend
    mode = PanelModeController(host, panel_backend=backend)
    host.desktop.create_panel_backend = lambda: backend
    return mode, host, backend


def test_place_geometry_and_setup_fallback_paths():
    mode, host, backend = make_mode()
    host.screen.monitors = 0
    mode.place_at_bottom_full_width()
    host.screen.monitors = 1
    host.screen.geometry = FakeGeometry(width=0)
    mode.place_at_bottom_full_width()
    host.screen.geometry = FakeGeometry()
    host.lockscreen_mode = True
    mode.setup_panel_mode()
    assert backend.calls == []
    host.lockscreen_mode = False
    host.window_mode = WINDOW_MODE_DOCK_BOTTOM
    backend.available = False
    mode.setup_panel_mode()
    assert mode.is_docked is False

    backend.available = True
    backend.attached = False
    host.screen_callback = lambda *args: None
    mode.setup_panel_mode()
    assert mode.is_docked is False

    backend.attached = True
    backend.manages_window_geometry = True
    host.window_mode = WINDOW_MODE_DOCK_TOP
    backend.monitor = (
        SimpleNamespace(get_geometry=lambda: FakeGeometry(800, 600)),
        "DP-1",
    )
    mode.setup_panel_mode()
    assert mode.is_docked is True
    assert mode.current_output_name == "DP-1"
    assert mode.initial_dock_geometry_pending is True
    assert host.events.count("save") == 1


def test_resize_handle_geometry_and_guide_helpers():
    mode, host, backend = make_mode()
    mode.dock_edge = "bottom"
    mode.install_resize_handle()
    handle = SimpleNamespace(
        edge=None,
        parent=None,
        set_edge=lambda edge: setattr(handle, "edge", edge),
        get_parent=lambda: handle.parent,
        show_all=lambda: None,
    )
    host.dock_resize_handle = handle
    host.child.children = []
    mode.install_resize_handle()
    assert handle.edge == "bottom"
    assert host.child.children == [handle]
    handle.parent = SimpleNamespace(remove=lambda widget: host.events.append("remove"))
    mode.install_resize_handle()
    assert "remove" in host.events
    host.child.children = []
    mode.dock_edge = "top"
    mode.install_resize_handle()
    assert any(isinstance(event, tuple) and event[0] == "reorder" for event in host.events)

    host.dock_resize_handle = None
    assert mode.install_resize_handle() is None

    mode.current_monitor = SimpleNamespace(
        get_geometry=lambda: (_ for _ in ()).throw(TypeError("bad"))
    )
    assert mode.get_dock_monitor_geometry() is host.screen.geometry
    host.screen = None
    assert mode.get_dock_monitor_geometry() is None
    assert mode.get_dock_height_limit() == 1200
    host.screen = FakeScreen(geometry=FakeGeometry(width=0, height=0))
    assert mode.get_dock_height_limit() == 1200

    backend.raise_resize = True
    assert mode.ensure_resize_guide() is None
    backend.raise_resize = False
    mode.panel_backend = None
    assert mode.ensure_resize_guide() is None
    assert mode.update_resize_guide(300) is False
    assert mode.hide_resize_guide() is False
    assert mode.destroy_resize_guide() is False
    assert mode.get_dock_resize_start_height() == 260

    mode, host, backend = make_mode()
    assert mode.update_resize_guide(300) is True
    assert mode.ensure_resize_guide() == "guide"
    backend.raise_resize = True
    assert mode.update_resize_guide(300) is False
    assert mode.hide_resize_guide() is False
    assert mode.destroy_resize_guide() is False


def test_resize_session_and_warning_paths():
    mode, host, backend = make_mode()
    assert mode.begin_dock_resize() is False
    assert mode.preview_dock_resize(10) is None
    assert mode.commit_dock_resize() is False
    assert mode.reset_dock_height() is False
    assert mode.cancel_dock_resize() is False

    mode.is_docked = True
    host.warning_banner = None
    mode.show_dock_warning("reason")
    assert not any(
        isinstance(event, tuple) and event[0] == "warn"
        for event in host.events
    )
    host.warning_banner = SimpleNamespace(
        show_warning=lambda *args, **kwargs: host.events.append(("warn", args))
    )
    mode.show_dock_warning("reason")
    before = len(host.events)
    mode.show_dock_warning("reason")
    assert len(host.events) == before

    assert mode.begin_dock_resize() is True
    assert mode.preview_dock_resize(20) is not None
    assert mode.commit_dock_resize() is True
    assert mode.flush_pending_dock_commit() is True
    assert mode.flush_pending_dock_commit() is False
    assert mode.commit_dock_resize() is False

    mode.host.dock_height = 260
    host.dock_height = 260
    assert mode.reset_dock_height() is True
    host.dock_height = DOCK_HEIGHT_DEFAULT
    assert mode.reset_dock_height() is False


def test_monitor_tracking_and_active_output_paths():
    mode, host, backend = make_mode()
    assert mode.on_monitors_changed() is False
    mode.is_docked = True
    mode.connect_monitor_tracking()
    assert len(host.screen.connections) == 1
    mode.connect_monitor_tracking()
    assert len(host.screen.connections) == 1

    raising_host = FakeHost()
    raising_host.screen = SimpleNamespace(
        connect=lambda signal, callback: (_ for _ in ()).throw(TypeError("no"))
    )
    raising_mode = PanelModeController(raising_host, panel_backend=backend)
    raising_mode.connect_monitor_tracking()

    backend.refresh_error = True
    backend.monitor = (None, None)
    assert mode.on_monitors_changed() is False
    backend.refresh_error = False
    monitor = SimpleNamespace(name="monitor")
    backend.monitor = (monitor, "DP-1")
    mode.current_output_name = "DP-1"
    assert mode.on_monitors_changed() is False
    assert mode.current_monitor is monitor
    backend.set_monitor_result = False
    mode.current_output_name = "other"
    assert mode.on_monitors_changed() is False
    backend.set_monitor_result = True
    host.dock_last_output = "old"
    mode.current_output_name = "other"
    mode.on_monitors_changed()
    assert mode.current_output_name == "DP-1"

    host.dock_monitor = DOCK_MONITOR_ACTIVE
    mode.update_active_tracking(True)
    assert any(
        isinstance(call, tuple) and call[0] == "start_tracking"
        for call in backend.calls
    )
    mode.on_active_output_changed(None, "DP-1")
    mode.on_active_output_changed(monitor, "")
    mode.on_active_output_changed(monitor, mode.current_output_name)
    backend.set_monitor_result = False
    mode.on_active_output_changed(monitor, "HDMI-1")
    backend.set_monitor_result = True
    host.dock_last_output = "old"
    mode.on_active_output_changed(monitor, "HDMI-1")
    assert host.dock_last_output == "HDMI-1"
    mode.update_active_tracking(False)
    assert "stop_tracking" in backend.calls
    mode.update_active_tracking(True)
    mode.update_active_tracking(False)

    backend.monitor = (monitor, "HDMI-2")
    mode.current_output_name = "HDMI-1"
    mode.apply_dock_monitor_policy()
    assert mode.current_output_name == "HDMI-2"
    mode.panel_backend = None
    mode.apply_dock_monitor_policy()
    mode.update_active_tracking(True)
    mode.on_active_output_changed(monitor, "HDMI-2")
    assert mode.on_monitors_changed() is False


def test_dock_height_width_backdrop_and_placement_paths():
    mode, host, backend = make_mode()
    assert mode.apply_dock_height() is False
    mode.is_docked = True
    host.width = 1920
    host.height = 260
    host.window = SimpleNamespace(resize=lambda w, h: host.events.append(("gdk_resize", w, h)))
    mode.apply_dock_height(320, persist=False)
    assert ("gdk_resize", 1920, 320) in host.events
    host.backdrop_ui = SimpleNamespace(
        refresh=lambda: host.events.append("backdrop_refresh")
    )
    mode.apply_dock_height(320, persist=False)
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    assert "backdrop_refresh" in host.events

    host.width = 1
    mode.current_monitor = SimpleNamespace(get_geometry=lambda: FakeGeometry(width=640))
    assert mode.get_dock_window_width() == 640
    mode.current_monitor = None
    host.screen = None
    assert mode.get_dock_window_width() == 0

    backend.raise_resize = True
    assert mode.release_dock() is True
    assert mode.is_docked is False
    backend.raise_resize = False

    mode, host, backend = make_mode()
    assert mode.apply_placement_changes(None) is False
    assert mode.apply_placement_changes(
        (host.window_mode, host.dock_height, host.dock_monitor)
    ) is False
    host.lockscreen_mode = True
    assert mode.apply_placement_changes(("other", 1, "x")) is False
    host.lockscreen_mode = False
    assert mode.apply_placement_changes(("other", 1, "x")) is False
    rebuilt = []
    host.application = SimpleNamespace(
        rebuild_normal_window=lambda: rebuilt.append(True)
    )
    assert mode.apply_placement_changes(("other", 1, "x")) is False
    assert rebuilt == [True]
    host.application = None
    assert mode.apply_placement_changes(("other", 1, "x")) is False

    mode.is_docked = True
    host.window_mode = WINDOW_MODE_DOCK_BOTTOM
    old_monitor = host.dock_monitor
    host.dock_height = 300
    host.dock_monitor = "active"
    mode.apply_dock_height = lambda *args, **kwargs: host.events.append(("apply", args, kwargs))
    mode.apply_dock_monitor_policy = lambda: host.events.append("monitor_policy")
    mode.apply_placement_changes((host.window_mode, 260, old_monitor))
    assert any(isinstance(e, tuple) and e[0] == "apply" for e in host.events)
    assert "monitor_policy" in host.events

    assert isinstance(mode.initial_dock_geometry_pending, bool)
    mode.on_map_keep_above(None, None)
    assert mode.initial_dock_geometry_pending is False
    mode.request_keep_above()
    mode.keep_above_tick()
    mode.on_window_state_changed(None, None)
    mode.is_docked = False
    host.screen = FakeScreen()
    mode.on_map_keep_above(None, None)
    assert mode.keep_above_tick() is True
    for _ in range(40):
        if not mode.keep_above_tick():
            break
    assert mode.on_window_state_changed(None, None) is False
    assert mode.request_keep_above() is None
