"""Tests for the wlr-layer-shell panel backend and resize guide."""

import ctypes
import os
from types import SimpleNamespace

import pytest

from viboard.platform.panel import (
    EDGE_BOTTOM,
    EDGE_LEFT,
    EDGE_RIGHT,
    EDGE_TOP,
    KEYBOARD_MODE_NONE,
    LAYER_OVERLAY,
    LAYER_TOP,
    RESIZE_GUIDE_HEIGHT,
)
from viboard.platform.panel_layer_shell import (
    LayerShellPanelBackend,
    LayerShellResizeGuide,
    _gpointer,
)


class FakeFunction:
    def __init__(self, name, calls, result=False, error=None):
        self.name = name
        self.calls = calls
        self.argtypes = None
        self.restype = None
        self.result = result
        self.error = error

    def __call__(self, *args):
        self.calls.append((self.name, *args))
        if self.error is not None:
            raise self.error
        return self.result


class FakeLibrary:
    def __init__(
        self,
        *,
        keyboard_mode=True,
        keyboard_interactivity=False,
        auto_zone=True,
        exclusive_zone=True,
        margin=True,
        supported=True,
        init_error=None,
    ):
        self.calls = []

        def add(name, result=False, error=None):
            function = FakeFunction(name, self.calls, result, error)
            setattr(self, name, function)
            return function

        add("gtk_layer_is_supported", supported)
        add("gtk_layer_init_for_window", error=init_error)
        add("gtk_layer_set_namespace")
        add("gtk_layer_set_layer")
        add("gtk_layer_set_anchor")
        add("gtk_layer_set_monitor")
        if keyboard_mode:
            add("gtk_layer_set_keyboard_mode")
        elif keyboard_interactivity:
            add("gtk_layer_set_keyboard_interactivity")
        if auto_zone:
            add("gtk_layer_auto_exclusive_zone_enable")
        if exclusive_zone:
            add("gtk_layer_set_exclusive_zone")
        if margin:
            add("gtk_layer_set_margin")


def _ptr_object(pointer):
    return SimpleNamespace(ptr=pointer)


def _pointer_getter(obj):
    return obj.ptr


_PRESENT_DISPLAY = object()


def _load_backend(lib, *, display=_PRESENT_DISPLAY, **kwargs):
    seen_paths = []

    def loader(path):
        seen_paths.append(path)
        return lib

    backend = LayerShellPanelBackend(
        library_loader=loader,
        display_getter=lambda: display,
        pointer_getter=_pointer_getter,
        **kwargs,
    )
    return backend, seen_paths


def _calls(lib, name):
    return [call[1:] for call in lib.calls if call[0] == name]


def test_gpointer_reads_a_pycapsule_pointer():
    pycapsule_new = ctypes.pythonapi.PyCapsule_New
    pycapsule_new.restype = ctypes.py_object
    pycapsule_new.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
    capsule = pycapsule_new(ctypes.c_void_p(0x1234), None, None)
    obj = SimpleNamespace(__gpointer__=capsule)

    assert _gpointer(obj) == 0x1234


def test_load_configures_full_library_and_uses_environment_path():
    lib = FakeLibrary()
    seen = []
    old = os.environ.get("VIBOARD_GTK_LAYER_SHELL_LIBRARY")
    os.environ["VIBOARD_GTK_LAYER_SHELL_LIBRARY"] = "/opt/lib.so"
    try:
        backend = LayerShellPanelBackend(
            library_loader=lambda path: seen.append(path) or lib,
            display_getter=object,
            pointer_getter=_pointer_getter,
        )
    finally:
        if old is None:
            os.environ.pop("VIBOARD_GTK_LAYER_SHELL_LIBRARY", None)
        else:
            os.environ["VIBOARD_GTK_LAYER_SHELL_LIBRARY"] = old

    assert seen == ["/opt/lib.so"]
    assert backend.available is True
    assert backend.reason is None
    assert lib.gtk_layer_is_supported.restype is ctypes.c_int
    assert lib.gtk_layer_set_namespace.argtypes == [
        ctypes.c_void_p,
        ctypes.c_char_p,
    ]
    assert lib.gtk_layer_set_keyboard_mode.argtypes == [
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    assert lib.gtk_layer_auto_exclusive_zone_enable.argtypes == [
        ctypes.c_void_p
    ]
    assert lib.gtk_layer_set_exclusive_zone.argtypes == [
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    assert lib.gtk_layer_set_margin.argtypes == [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
    ]


def test_load_accepts_legacy_keyboard_mode_and_exclusive_zone():
    lib = FakeLibrary(
        keyboard_mode=False,
        keyboard_interactivity=True,
        auto_zone=False,
        exclusive_zone=True,
        margin=False,
    )
    backend, _paths = _load_backend(lib)
    assert backend.available is True
    assert lib.gtk_layer_set_keyboard_interactivity.argtypes == [
        ctypes.c_void_p,
        ctypes.c_int,
    ]

    window = _ptr_object(101)
    monitor = _ptr_object(201)
    assert backend.attach(window, "top", 240, monitor) is True

    assert _calls(lib, "gtk_layer_set_keyboard_interactivity") == [
        (101, KEYBOARD_MODE_NONE)
    ]
    assert _calls(lib, "gtk_layer_set_exclusive_zone") == [(101, 240)]
    assert _calls(lib, "gtk_layer_set_margin") == []
    assert _calls(lib, "gtk_layer_set_anchor") == [
        (101, EDGE_LEFT, 1),
        (101, EDGE_RIGHT, 1),
        (101, EDGE_TOP, 1),
    ]
    assert backend.set_height(window, 0) is True
    assert backend.set_height(window, 99.9) is True
    assert _calls(lib, "gtk_layer_set_exclusive_zone")[-2:] == [
        (101, 1),
        (101, 99),
    ]


def test_load_accepts_auto_zone_only_and_reports_missing_features():
    auto_only = FakeLibrary(exclusive_zone=False, margin=False)
    backend, _paths = _load_backend(auto_only)
    assert backend.available is True
    assert backend.create_resize_guide() is None
    window = _ptr_object(102)
    assert backend.attach(window, "bottom", 100) is True
    assert _calls(auto_only, "gtk_layer_auto_exclusive_zone_enable") == [
        (102,)
    ]
    assert _calls(auto_only, "gtk_layer_set_exclusive_zone") == []
    assert backend.set_height(window, 150) is False

    no_keyboard = FakeLibrary(
        keyboard_mode=False, keyboard_interactivity=False
    )
    backend, _paths = _load_backend(no_keyboard)
    assert backend.available is False
    assert backend.reason == "gtk-layer-shell has no keyboard mode function"

    no_exclusive = FakeLibrary(auto_zone=False, exclusive_zone=False)
    backend, _paths = _load_backend(no_exclusive)
    assert backend.available is False
    assert (
        backend.reason
        == "gtk-layer-shell has no exclusive zone function"
    )


def test_load_reports_missing_display_unsupported_compositor_and_oserror():
    lib = FakeLibrary()
    backend, _paths = _load_backend(lib, display=None)
    assert backend.available is False
    assert backend.reason == "no GDK display"

    unsupported = FakeLibrary(supported=False)
    backend, _paths = _load_backend(unsupported)
    assert backend.available is False
    assert (
        backend.reason
        == "the compositor does not support wlr-layer-shell"
    )

    def missing_loader(_path):
        raise OSError("not found")

    backend = LayerShellPanelBackend(
        library_loader=missing_loader,
        display_getter=object,
        pointer_getter=_pointer_getter,
    )
    assert backend.available is False
    assert backend.reason == "libgtk-layer-shell could not be loaded: not found"


def test_load_without_loading_is_unavailable_and_rejects_operations():
    backend = LayerShellPanelBackend(load=False)
    window = _ptr_object(1)
    monitor = _ptr_object(2)

    assert backend.available is False
    assert backend.reason is None
    assert backend.attach(window, "bottom", 200, monitor) is False
    assert backend.set_monitor(window, monitor) is False
    assert backend.set_height(window, 200) is False
    assert backend.create_resize_guide() is None
    assert backend.show_resize_guide(object(), 5) is False
    assert backend.hide_resize_guide(None) is False
    assert backend.destroy_resize_guide(None) is False


def test_attach_configures_layer_surface_for_bottom_and_top_edges():
    lib = FakeLibrary()
    backend, _paths = _load_backend(lib)
    window = _ptr_object(301)
    monitor = _ptr_object(302)

    assert backend.attach(window, "bottom", 320, monitor) is True
    assert _calls(lib, "gtk_layer_init_for_window") == [(301,)]
    assert _calls(lib, "gtk_layer_set_namespace") == [
        (301, b"viboard-panel")
    ]
    assert _calls(lib, "gtk_layer_set_layer") == [(301, LAYER_TOP)]
    assert _calls(lib, "gtk_layer_set_anchor") == [
        (301, EDGE_LEFT, 1),
        (301, EDGE_RIGHT, 1),
        (301, EDGE_BOTTOM, 1),
    ]
    assert _calls(lib, "gtk_layer_set_monitor") == [(301, 302)]
    assert _calls(lib, "gtk_layer_set_keyboard_mode") == [
        (301, KEYBOARD_MODE_NONE)
    ]
    assert _calls(lib, "gtk_layer_auto_exclusive_zone_enable") == [(301,)]
    assert _calls(lib, "gtk_layer_set_margin") == [
        (301, EDGE_LEFT, 0),
        (301, EDGE_RIGHT, 0),
        (301, EDGE_TOP, 0),
        (301, EDGE_BOTTOM, 0),
    ]

    lib.calls.clear()
    assert backend.attach(window, "top", 180) is True
    assert _calls(lib, "gtk_layer_set_anchor") == [
        (301, EDGE_LEFT, 1),
        (301, EDGE_RIGHT, 1),
        (301, EDGE_TOP, 1),
    ]
    assert _calls(lib, "gtk_layer_set_monitor") == []

    assert backend.set_monitor(window, monitor) is True
    assert _calls(lib, "gtk_layer_set_monitor") == [(301, 302)]
    assert backend.set_monitor(window, None) is False


class FakeGtkWindow:
    def __init__(self):
        self.ptr = 501
        self.signals = {}
        self.children = []
        self.size_requests = []
        self.decorated = None
        self.resizable = None
        self.can_focus = None
        self.accept_focus = None
        self.focus_on_map = None
        self.skip_taskbar = None
        self.skip_pager = None
        self.visible = False
        self.destroyed = False
        self.draw_count = 0
        self.gdk_window = FakeGdkWindow()
        self.window_error = None

    def set_decorated(self, value):
        self.decorated = value

    def set_resizable(self, value):
        self.resizable = value

    def set_can_focus(self, value):
        self.can_focus = value

    def set_accept_focus(self, value):
        self.accept_focus = value

    def set_focus_on_map(self, value):
        self.focus_on_map = value

    def set_skip_taskbar_hint(self, value):
        self.skip_taskbar = value

    def set_skip_pager_hint(self, value):
        self.skip_pager = value

    def set_size_request(self, width, height):
        self.size_requests.append((width, height))

    def add(self, child):
        self.children.append(child)

    def connect(self, signal, callback):
        self.signals[signal] = callback
        return len(self.signals)

    def show_all(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def destroy(self):
        self.destroyed = True

    def queue_draw(self):
        self.draw_count += 1

    def get_window(self):
        if self.window_error is not None:
            raise self.window_error
        return self.gdk_window


class FakeGdkWindow:
    def __init__(self):
        self.pass_through = None
        self.input_region = None
        self.pass_through_error = None
        self.input_error = None

    def set_pass_through(self, value):
        if self.pass_through_error is not None:
            raise self.pass_through_error
        self.pass_through = value

    def input_shape_combine_region(self, region, x, y):
        if self.input_error is not None:
            raise self.input_error
        self.input_region = (region, x, y)


class FakeDrawingArea:
    def __init__(self):
        self.signals = {}
        self.allocated_width = 320
        self.allocated_height = RESIZE_GUIDE_HEIGHT

    def connect(self, signal, callback):
        self.signals[signal] = callback
        return len(self.signals)

    def get_allocated_width(self):
        return self.allocated_width

    def get_allocated_height(self):
        return self.allocated_height


def _fake_gtk():
    return SimpleNamespace(Window=FakeGtkWindow, DrawingArea=FakeDrawingArea)


class FakeScreen:
    def __init__(self, *, primary=0, geometry=None, error=None):
        self.primary = primary
        self.geometry = geometry
        self.error = error
        self.indices = []

    def get_primary_monitor(self):
        if self.error is not None:
            raise self.error
        return self.primary

    def get_monitor_geometry(self, index):
        self.indices.append(index)
        return self.geometry


def _fake_gdk(screen=None):
    return SimpleNamespace(
        Screen=SimpleNamespace(get_default=lambda: screen)
    )


def _guide_backend(
    lib=None,
    *,
    gtk=None,
    gdk=None,
    auto_zone=True,
    exclusive_zone=True,
    margin=True,
):
    lib = lib or FakeLibrary(
        auto_zone=auto_zone,
        exclusive_zone=exclusive_zone,
        margin=margin,
    )
    seen_paths = []
    backend = LayerShellPanelBackend(
        library_loader=lambda path: seen_paths.append(path) or lib,
        display_getter=object,
        pointer_getter=_pointer_getter,
        gtk=gtk or _fake_gtk(),
        gdk=gdk or _fake_gdk(FakeScreen(geometry=SimpleNamespace(width=1280))),
    )
    return backend, lib


class FakeMonitor:
    def __init__(self, width=800, pointer=601, error=None):
        self.geometry = SimpleNamespace(width=width)
        self.ptr = pointer
        self.error = error

    def get_geometry(self):
        if self.error is not None:
            raise self.error
        return self.geometry


def test_create_resize_guide_configures_window_and_layer_surface():
    monitor = FakeMonitor(width=900, pointer=701)
    backend, lib = _guide_backend()
    guide = backend.create_resize_guide(monitor, "top")

    assert isinstance(guide, LayerShellResizeGuide)
    assert guide.edge == "top"
    window = guide.window
    assert window.decorated is False
    assert window.resizable is False
    assert window.can_focus is False
    assert window.accept_focus is False
    assert window.focus_on_map is False
    assert window.skip_taskbar is True
    assert window.skip_pager is True
    assert window.size_requests == [
        (-1, RESIZE_GUIDE_HEIGHT),
        (900, RESIZE_GUIDE_HEIGHT),
    ]
    assert len(window.children) == 1
    assert "draw" in window.children[0].signals
    assert "realize" in window.signals

    assert _calls(lib, "gtk_layer_init_for_window") == [(501,)]
    assert _calls(lib, "gtk_layer_set_namespace") == [
        (501, b"viboard-resize-guide")
    ]
    assert _calls(lib, "gtk_layer_set_layer") == [(501, LAYER_OVERLAY)]
    assert _calls(lib, "gtk_layer_set_anchor") == [
        (501, EDGE_LEFT, 1),
        (501, EDGE_RIGHT, 1),
        (501, EDGE_TOP, 1),
    ]
    assert _calls(lib, "gtk_layer_set_monitor") == [(501, 701)]
    assert _calls(lib, "gtk_layer_set_keyboard_mode") == [
        (501, KEYBOARD_MODE_NONE)
    ]
    assert _calls(lib, "gtk_layer_set_exclusive_zone") == [(501, 0)]
    assert _calls(lib, "gtk_layer_set_margin") == [
        (501, EDGE_LEFT, 0),
        (501, EDGE_RIGHT, 0),
        (501, EDGE_TOP, 0),
        (501, EDGE_BOTTOM, 0),
    ]


def test_resize_guide_defaults_edge_and_skips_missing_exclusive_zone():
    lib = FakeLibrary(auto_zone=True, exclusive_zone=False, margin=True)
    backend, _lib = _guide_backend(lib=lib)
    guide = backend.create_resize_guide(edge="left")

    assert guide.edge == "bottom"
    assert _calls(lib, "gtk_layer_set_anchor")[-1] == (
        501,
        EDGE_BOTTOM,
        1,
    )
    assert _calls(lib, "gtk_layer_set_exclusive_zone") == []


@pytest.mark.parametrize(
    "monitor, screen, expected_width",
    [
        (
            FakeMonitor(width=0),
            FakeScreen(primary=-2, geometry=SimpleNamespace(width=1366)),
            1366,
        ),
        (
            FakeMonitor(error=AttributeError("gone")),
            FakeScreen(primary=1, geometry=SimpleNamespace(width=1440)),
            1440,
        ),
        (
            FakeMonitor(error=TypeError("bad")),
            FakeScreen(geometry=None),
            None,
        ),
        (
            FakeMonitor(error=ValueError("bad")),
            FakeScreen(error=ValueError("no screen")),
            None,
        ),
        (
            FakeMonitor(width="wide"),
            FakeScreen(error=TypeError("bad screen")),
            None,
        ),
        (
            FakeMonitor(width=640),
            None,
            640,
        ),
    ],
    ids=[
        "screen-fallback-clamps-index",
        "monitor-attribute-error-falls-back",
        "monitor-type-error-falls-back-to-missing-geometry",
        "monitor-value-error-and-screen-error",
        "non-numeric-monitor-width",
        "monitor-width-wins-over-screen",
    ],
)
def test_resize_guide_monitor_sizing_fallback(monitor, screen, expected_width):
    backend, _lib = _guide_backend(gdk=_fake_gdk(screen))
    guide = backend.create_resize_guide(monitor)

    expected = [(-1, RESIZE_GUIDE_HEIGHT)]
    if expected_width is not None:
        expected.append((expected_width, RESIZE_GUIDE_HEIGHT))
    assert guide.window.size_requests == expected


def test_resize_guide_without_screen_keeps_default_width():
    backend, _lib = _guide_backend(gdk=_fake_gdk(None))
    guide = backend.create_resize_guide(None)
    assert guide.window.size_requests == [(-1, RESIZE_GUIDE_HEIGHT)]


def test_resize_guide_show_updates_monitor_margin_and_hides_destroys():
    backend, lib = _guide_backend()
    guide = backend.create_resize_guide(FakeMonitor(width=800, pointer=601))
    first = guide.window
    lib.calls.clear()

    other = FakeMonitor(width=1024, pointer=602)
    assert backend.show_resize_guide(guide, 12.6, other) is True
    assert _calls(lib, "gtk_layer_set_monitor") == [(501, 602)]
    assert _calls(lib, "gtk_layer_set_margin") == [(501, EDGE_BOTTOM, 13)]
    assert first.size_requests[-1] == (1024, RESIZE_GUIDE_HEIGHT)
    assert first.visible is True
    assert first.draw_count == 1

    lib.calls.clear()
    assert guide.show(-3.4) is None
    assert _calls(lib, "gtk_layer_set_monitor") == []
    assert _calls(lib, "gtk_layer_set_margin") == [(501, EDGE_BOTTOM, -3)]
    assert first.draw_count == 2

    assert backend.hide_resize_guide(guide) is True
    assert first.visible is False
    assert backend.destroy_resize_guide(guide) is True
    assert first.destroyed is True


def test_resize_guide_top_edge_margin_and_explicit_show():
    backend, lib = _guide_backend()
    guide = LayerShellResizeGuide(backend, edge="top")
    lib.calls.clear()
    guide.show(20)

    assert _calls(lib, "gtk_layer_set_margin") == [(501, EDGE_TOP, 20)]
    assert guide.window.visible is True


def test_resize_guide_on_realize_sets_passthrough_and_clears_input_shape():
    backend, _lib = _guide_backend()
    guide = backend.create_resize_guide()
    widget = SimpleNamespace(get_window=lambda: None)
    guide.on_realize(widget)

    gdk_window = FakeGdkWindow()
    guide.on_realize(SimpleNamespace(get_window=lambda: gdk_window))
    assert gdk_window.pass_through is True
    assert gdk_window.input_region is not None

    gdk_window = FakeGdkWindow()
    gdk_window.pass_through_error = AttributeError("unsupported")
    guide.on_realize(SimpleNamespace(get_window=lambda: gdk_window))
    assert gdk_window.pass_through is None
    assert gdk_window.input_region is not None

    gdk_window = FakeGdkWindow()
    gdk_window.input_error = RuntimeError("no input shape")
    guide.on_realize(SimpleNamespace(get_window=lambda: gdk_window))
    assert gdk_window.pass_through is True
    assert gdk_window.input_region is None


def test_resize_guide_on_draw_delegates_to_shared_painter():
    backend, _lib = _guide_backend()
    guide = backend.create_resize_guide()
    area = guide.window.children[0]
    area.allocated_width = 400
    area.allocated_height = 6
    events = []

    class FakeContext:
        def set_source_rgba(self, *values):
            events.append(("rgba", values))

        def rectangle(self, *values):
            events.append(("rect", values))

        def fill(self):
            events.append(("fill",))

    result = guide.on_draw(area, FakeContext())

    assert result is False
    assert events[0] == ("rgba", (0.04, 0.06, 0.09, 1.0))
    assert ("rect", (0, 0, 400, 6)) in events
    assert ("rect", (0, 1, 400, 4)) in events
    assert events.count(("fill",)) == 2


def test_backend_guide_operations_survive_failures():
    lib = FakeLibrary(init_error=RuntimeError("cannot init"))
    backend, _lib = _guide_backend(lib=lib)
    assert backend.create_resize_guide() is None

    class BrokenGuide:
        def show(self, margin_top, monitor=None):
            raise RuntimeError("show failed")

        def hide(self):
            raise RuntimeError("hide failed")

        def destroy(self):
            raise RuntimeError("destroy failed")

    broken = BrokenGuide()
    assert backend.show_resize_guide(broken, 5) is False
    assert backend.hide_resize_guide(broken) is False
    assert backend.destroy_resize_guide(broken) is False
