"""Tests for X11 connection plumbing, output tracking, and panel backend."""

import ctypes
from types import SimpleNamespace

from viboard.platform import panel_x11
from viboard.platform.panel import RESIZE_GUIDE_HEIGHT


class FakeCall:
    """Callable ctypes stand-in that records calls and can raise."""

    def __init__(self, callback=None):
        self.callback = callback
        self.calls = []
        self.error = None

    def __call__(self, *args):
        self.calls.append(args)
        if self.error is not None:
            raise self.error
        if self.callback is None:
            return 0
        return self.callback(*args)


def target_of(reference):
    return getattr(reference, "_obj", reference)


def set_reference(reference, value):
    target_of(reference).value = value


class FakeX11Library:
    def __init__(self):
        self.display = 0x1111
        self.root = 0x2222
        self.open_display_result = self.display
        self.atom_ids = {}
        self.atom_names = {}
        self.next_atom = 500
        self.property_status = 0
        self.property_present = True
        self.property_format = 32
        self.property_values = []
        self.property_bytes = b""
        self.geometry_ok = 1
        self.geometry = (10, 20, 300, 40)
        self.translate_ok = 1
        self.translate = (15, 25)
        self.focus_value = 0
        self.old_handler = 77
        self.allocations = {}
        self.freed = []
        self.changes = []

        self.XOpenDisplay = FakeCall(lambda _name: self.open_display_result)
        self.XCloseDisplay = FakeCall()
        self.XDefaultRootWindow = FakeCall(lambda _display: self.root)
        self.XInternAtom = FakeCall(self.intern_atom)
        self.XGetWindowProperty = FakeCall(self.get_window_property)
        self.XChangeProperty = FakeCall(self.change_property)
        self.XGetGeometry = FakeCall(self.get_geometry)
        self.XTranslateCoordinates = FakeCall(self.translate_coordinates)
        self.XGetInputFocus = FakeCall(self.get_input_focus)
        self.XSetErrorHandler = FakeCall(lambda _handler: self.old_handler)
        self.XFlush = FakeCall()
        self.XSync = FakeCall()
        self.XFree = FakeCall(self.free_memory)
        self.XDeleteProperty = FakeCall()

    def intern_atom(self, _display, name, _only_if_exists):
        key = name.decode("ascii") if isinstance(name, bytes) else name
        atom = self.atom_ids.get(key)
        if atom is None:
            atom = self.next_atom
            self.next_atom += 1
            self.atom_ids[key] = atom
            self.atom_names[atom] = key
        return atom

    def get_window_property(
        self,
        _display,
        _window,
        atom,
        _offset,
        _length,
        _delete,
        _requested_type,
        actual_type_ref,
        actual_format_ref,
        nitems_ref,
        bytes_after_ref,
        prop_ref,
    ):
        if self.property_status != 0:
            return self.property_status
        if not self.property_present:
            return 0
        set_reference(actual_type_ref, 6)
        set_reference(actual_format_ref, self.property_format)
        set_reference(bytes_after_ref, 0)
        if self.property_format == 32:
            values = list(self.property_values)
            buffer = (ctypes.c_ulong * len(values))(*values)
            set_reference(nitems_ref, len(values))
        elif self.property_format == 8:
            data = bytes(self.property_bytes)
            buffer = ctypes.create_string_buffer(data)
            set_reference(nitems_ref, len(data))
        else:
            buffer = ctypes.create_string_buffer(b"x")
            set_reference(nitems_ref, 1)
        address = ctypes.cast(buffer, ctypes.c_void_p).value
        self.allocations[address] = buffer
        set_reference(prop_ref, address)
        self.last_property_atom = atom
        return 0

    def change_property(
        self,
        _display,
        window,
        atom,
        property_type,
        fmt,
        mode,
        data_pointer,
        count,
    ):
        address = data_pointer.value if hasattr(data_pointer, "value") else data_pointer
        values = list((ctypes.c_ulong * count).from_address(address))
        self.changes.append(
            (window, atom, property_type, fmt, mode, values)
        )
        return 1

    def get_geometry(
        self,
        _display,
        _window,
        root_ref,
        x_ref,
        y_ref,
        width_ref,
        height_ref,
        border_ref,
        depth_ref,
    ):
        if not self.geometry_ok:
            return 0
        x, y, width, height = self.geometry
        set_reference(root_ref, self.root)
        set_reference(x_ref, x)
        set_reference(y_ref, y)
        set_reference(width_ref, width)
        set_reference(height_ref, height)
        set_reference(border_ref, 0)
        set_reference(depth_ref, 24)
        return 1

    def translate_coordinates(
        self,
        _display,
        _window,
        _destination,
        _source_x,
        _source_y,
        dest_x_ref,
        dest_y_ref,
        child_ref,
    ):
        if not self.translate_ok:
            return 0
        abs_x, abs_y = self.translate
        set_reference(dest_x_ref, abs_x)
        set_reference(dest_y_ref, abs_y)
        set_reference(child_ref, 0)
        return 1

    def get_input_focus(self, _display, focus_ref, revert_ref):
        set_reference(focus_ref, self.focus_value)
        set_reference(revert_ref, 0)
        return 1

    def free_memory(self, pointer):
        address = pointer.value if hasattr(pointer, "value") else pointer
        self.freed.append(address)
        self.allocations.pop(address, None)


class FakeXrandr:
    def __init__(self):
        self.outputs = [11, 22, 33]
        self.infos = {11: b"eDP-1", 22: None, 33: b"DP-1"}
        self.resources_available = True
        self.freed_infos = []
        self.freed_resources = []
        self.XRRGetScreenResourcesCurrent = FakeCall(
            self.get_screen_resources
        )
        self.XRRGetOutputInfo = FakeCall(self.get_output_info)
        self.XRRFreeOutputInfo = FakeCall(
            lambda info: self.freed_infos.append(info)
        )
        self.XRRFreeScreenResources = FakeCall(
            lambda resources: self.freed_resources.append(resources)
        )

    def get_screen_resources(self, _display, _root):
        if not self.resources_available:
            return None
        contents = SimpleNamespace(
            noutput=len(self.outputs), outputs=self.outputs
        )
        return SimpleNamespace(contents=contents)

    def get_output_info(self, _display, _resources, output_id):
        if output_id not in self.infos:
            return None
        name = self.infos[output_id]
        if name is None:
            return None
        return SimpleNamespace(contents=SimpleNamespace(name=name))


def build_connection(lib=None, xrandr=None, finder=None):
    lib = lib or FakeX11Library()
    xrandr = xrandr or FakeXrandr()
    loaded = []

    def default_finder(name):
        return f"lib{name}.so"

    def loader(name):
        loaded.append(name)
        if name == "libX11.so":
            return lib
        if name == "libXrandr.so":
            return xrandr
        raise RuntimeError(f"unexpected library {name}")

    connection = panel_x11.X11DisplayConnection(
        find_library=finder or default_finder,
        cdll_factory=loader,
    )
    return connection, lib, xrandr, loaded


def test_connection_open_handles_missing_library_and_display():
    missing = panel_x11.X11DisplayConnection(
        find_library=lambda _name: None
    )
    assert missing.open() is False

    def failing_loader(_name):
        raise OSError("no X11")

    broken = panel_x11.X11DisplayConnection(
        find_library=lambda _name: "libX11.so",
        cdll_factory=failing_loader,
    )
    assert broken.open() is False

    lib = FakeX11Library()
    lib.open_display_result = 0
    connection, lib, _xrandr, loaded = build_connection(lib=lib)
    assert connection.open() is False
    assert loaded == ["libX11.so"]
    assert lib.XOpenDisplay.calls
    assert not lib.XCloseDisplay.calls

    lib.open_display_result = lib.display
    assert connection.open() is True
    assert connection.open() is True
    assert connection.close() is None
    assert len(lib.XCloseDisplay.calls) == 1
    connection.close()
    assert len(lib.XCloseDisplay.calls) == 1


def test_connection_close_recovers_from_xlib_errors():
    lib = FakeX11Library()
    connection, lib, _xrandr, _loaded = build_connection(lib=lib)
    assert connection.open() is True
    lib.XCloseDisplay.error = RuntimeError("close failed")
    connection.close()
    assert lib.XCloseDisplay.calls


def test_connection_reads_property_formats_and_handles_failures():
    lib = FakeX11Library()
    connection, lib, _xrandr, _loaded = build_connection(lib=lib)
    lib.property_values = [42, 7]
    assert connection.get_property_values(123, "_NET_ACTIVE_WINDOW", 33) == [
        42,
        7,
    ]
    lib.property_values = [9]
    assert connection.get_property_values(123, "_NET_ACTIVE_WINDOW", 33) == [
        9
    ]
    assert len(lib.XInternAtom.calls) == 1
    assert len(lib.freed) == 2

    lib.property_format = 8
    lib.property_bytes = b"docked"
    assert connection.get_property_values(123, "_NET_WM_NAME", 0) == b"docked"

    lib.property_format = 16
    assert connection.get_property_values(123, "_NET_WM_NAME", 0) is None

    lib.property_status = 1
    assert connection.get_property_values(123, "_NET_WM_NAME", 0) is None

    lib.property_status = 0
    lib.property_present = False
    assert connection.get_property_values(123, "_NET_WM_NAME", 0) is None

    offline = panel_x11.X11DisplayConnection(
        find_library=lambda _name: None
    )
    assert offline.get_property_values(1, "_NET_WM_NAME", 0) is None


def test_connection_active_window_prefers_ewmh_and_falls_back_to_focus():
    lib = FakeX11Library()
    connection, lib, _xrandr, _loaded = build_connection(lib=lib)
    assert connection.open() is True
    lib.property_values = [0x456]
    assert connection.active_window() == 0x456
    assert not lib.XGetInputFocus.calls

    lib.property_values = [0]
    lib.focus_value = 0x789
    assert connection.active_window() == 0x789
    assert lib.XGetInputFocus.calls
    assert lib.XSync.calls
    assert len(lib.XSetErrorHandler.calls) == 2

    lib.focus_value = 1
    assert connection.active_window() is None
    lib.focus_value = 0
    assert connection.active_window() is None

    offline = panel_x11.X11DisplayConnection(
        find_library=lambda _name: None
    )
    assert offline.active_window() is None


def test_connection_window_rect_handles_geometry_and_translation():
    lib = FakeX11Library()
    connection, lib, _xrandr, _loaded = build_connection(lib=lib)
    assert connection.window_rect(0) is None

    offline = panel_x11.X11DisplayConnection(
        find_library=lambda _name: None
    )
    assert offline.window_rect(123) is None

    assert connection.window_rect(123) == (15, 25, 300, 40)
    assert lib.XGetGeometry.calls
    assert lib.XTranslateCoordinates.calls

    lib.geometry_ok = 0
    assert connection.window_rect(123) is None

    lib.geometry_ok = 1
    lib.translate_ok = 0
    assert connection.window_rect(123) is None


def test_connection_sets_and_deletes_window_properties():
    lib = FakeX11Library()
    connection, lib, _xrandr, _loaded = build_connection(lib=lib)
    assert connection.set_window_property_values(0, "_PROP", [1]) is False

    offline = panel_x11.X11DisplayConnection(
        find_library=lambda _name: None
    )
    assert offline.set_window_property_values(10, "_PROP", [1]) is False

    assert connection.set_window_property_values(10, "_PROP", [3, 4]) is True
    assert lib.changes == [
        (10, lib.atom_ids["_PROP"], 6, 32, 0, [3, 4])
    ]
    assert lib.XFlush.calls

    lib.XChangeProperty.error = RuntimeError("bad window")
    assert connection.set_window_property_values(10, "_PROP", [5]) is False

    assert connection.delete_window_property(0, "_PROP") is False
    assert offline.delete_window_property(10, "_PROP") is False
    assert connection.delete_window_property(10, "_PROP") is True
    assert lib.XDeleteProperty.calls

    lib.XDeleteProperty.error = RuntimeError("delete failed")
    assert connection.delete_window_property(10, "_PROP") is False
    assert len(lib.XSetErrorHandler.calls) >= 2


def test_connection_strut_set_deduplicates_and_clear_resets():
    lib = FakeX11Library()
    connection, lib, _xrandr, _loaded = build_connection(lib=lib)
    assert connection.clear_strut(10) is True
    assert connection.set_strut(0, "bottom", 260, (0, 0, 1920, 1080), (1920, 1080)) is False

    offline = panel_x11.X11DisplayConnection(
        find_library=lambda _name: None
    )
    assert offline.set_strut(10, "bottom", 260, (0, 0, 1920, 1080), (1920, 1080)) is False

    assert connection.set_strut(
        10, "bottom", 260, (0, 0, 1920, 1080), (1920, 1080)
    ) is True
    assert len(lib.changes) == 2
    partial_name, legacy_name = "_NET_WM_STRUT_PARTIAL", "_NET_WM_STRUT"
    assert lib.atom_names[lib.changes[0][1]] == partial_name
    assert lib.changes[0][5] == [0, 0, 0, 260, 0, 0, 0, 0, 0, 0, 0, 1919]
    assert lib.atom_names[lib.changes[1][1]] == legacy_name
    assert lib.changes[1][5] == [0, 0, 0, 260]

    assert connection.set_strut(
        10, "bottom", 260, (0, 0, 1920, 1080), (1920, 1080)
    ) is True
    assert len(lib.changes) == 2

    assert connection.set_strut(
        10, "top", 200, (0, 0, 1920, 1080), (1920, 1080)
    ) is True
    assert len(lib.changes) == 4
    assert lib.changes[2][5] == [0, 0, 200, 0, 0, 0, 0, 0, 0, 1919, 0, 0]
    assert lib.changes[3][5] == [0, 0, 200, 0]

    assert connection.clear_strut(0) is False
    assert connection.clear_strut(10) is True
    assert lib.changes[4][5] == [0] * 12
    assert lib.changes[5][5] == [0, 0, 0, 0]

    assert connection.set_strut(
        10, "bottom", 260, (0, 0, 1920, 1080), (1920, 1080)
    ) is True
    connection.close()
    lib.open_display_result = 0
    assert connection.clear_strut(10) is False


def test_connection_output_names_mapping_caching_and_failures():
    xrandr = FakeXrandr()
    connection, _lib, xrandr, loaded = build_connection(xrandr=xrandr)
    assert connection.output_names() == {11: "eDP-1", 33: "DP-1"}
    assert loaded == ["libX11.so", "libXrandr.so"]
    assert len(xrandr.XRRGetOutputInfo.calls) == 3
    assert len(xrandr.freed_infos) == 2
    assert len(xrandr.freed_resources) == 1

    assert connection.output_names() == {11: "eDP-1", 33: "DP-1"}
    assert len(xrandr.XRRGetOutputInfo.calls) == 3

    assert connection.refresh_outputs() is True
    xrandr.infos[33] = b"HDMI-1"
    assert connection.output_names()[33] == "HDMI-1"
    assert len(xrandr.XRRGetOutputInfo.calls) == 6

    missing_display = panel_x11.X11DisplayConnection(
        find_library=lambda _name: None
    )
    assert missing_display.output_names() == {}

    no_xrandr, _lib, _xrandr, loaded = build_connection(
        finder=lambda name: "libX11.so" if name == "X11" else None
    )
    assert no_xrandr.output_names() == {}
    assert loaded == ["libX11.so"]

    no_resources = FakeXrandr()
    no_resources.resources_available = False
    empty_connection, _lib, _xrandr, _loaded = build_connection(
        xrandr=no_resources
    )
    assert empty_connection.output_names() == {}

    broken = FakeXrandr()
    broken.XRRGetScreenResourcesCurrent.error = RuntimeError("xrandr failed")
    broken_connection, _lib, _xrandr, _loaded = build_connection(
        xrandr=broken
    )
    assert broken_connection.output_names() == {}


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
        self.geometry_error = None
        self.model_error = None

    def get_geometry(self):
        if self.geometry_error is not None:
            raise self.geometry_error
        return self.geometry

    def get_model(self):
        if self.model_error is not None:
            raise self.model_error
        return self.model


class X11Display:
    def __init__(self, monitors):
        self.monitors = monitors

    def get_n_monitors(self):
        return len(self.monitors)

    def get_monitor(self, index):
        return self.monitors[index]


class FakeScreen:
    def __init__(self, width, height):
        self.width = width
        self.height = height

    def get_width(self):
        return self.width

    def get_height(self):
        return self.height


class FakeGdkWindow:
    def __init__(self, xid=0x777, xid_error=None):
        self.xid = xid
        self.xid_error = xid_error
        self.moves = []
        self.pass_through = None
        self.input_region = None
        self.pass_through_error = None
        self.input_region_error = None

    def get_xid(self):
        if self.xid_error is not None:
            raise self.xid_error
        return self.xid

    def move_resize(self, x, y, width, height):
        self.moves.append((x, y, width, height))

    def set_pass_through(self, value):
        if self.pass_through_error is not None:
            raise self.pass_through_error
        self.pass_through = value

    def input_shape_combine_region(self, region, x, y):
        if self.input_region_error is not None:
            raise self.input_region_error
        self.input_region = (region, x, y)


class FakeWindow:
    def __init__(self, xid=0x123, has_xid=True, gdk_window=None, connect_error=None):
        if has_xid:
            self.xid = xid
        self.gdk_window = gdk_window
        self.connect_error = connect_error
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
        if self.connect_error is not None:
            raise self.connect_error
        self.signals[signal] = callback
        return len(self.signals)

    def get_window(self):
        return self.gdk_window

    def resize(self, width, height):
        self.resized = (width, height)

    def move(self, x, y):
        self.moved = (x, y)

    def set_size_request(self, width, height):
        self.size_request = (width, height)


class BareWindow:
    def __init__(self):
        self.resized = None
        self.moved = None
        self.size_request = None

    def set_decorated(self, value):
        pass

    def set_type_hint(self, value):
        pass

    def set_keep_above(self, value):
        pass

    def set_skip_taskbar_hint(self, value):
        pass

    def set_skip_pager_hint(self, value):
        pass

    def stick(self):
        pass

    def resize(self, width, height):
        self.resized = (width, height)

    def move(self, x, y):
        self.moved = (x, y)

    def set_size_request(self, width, height):
        self.size_request = (width, height)


class BackendConnection:
    def __init__(
        self,
        open_result=True,
        output_names_map=None,
        active_window_result=None,
        rect=None,
    ):
        self.open_result = open_result
        self.output_names_map = output_names_map or {}
        self.active_window_result = active_window_result
        self.rect = rect
        self.set_strut_result = True
        self.clear_strut_error = None
        self.struts = []
        self.cleared = []
        self.closed = False
        self.refreshed = 0

    def open(self):
        return self.open_result

    def close(self):
        self.closed = True

    def output_names(self):
        return dict(self.output_names_map)

    def refresh_outputs(self):
        self.refreshed += 1
        return True

    def active_window(self):
        return self.active_window_result

    def window_rect(self, window):
        return self.rect

    def set_strut(self, window, edge, height, monitor_rect, screen_size):
        self.struts.append((window, edge, height, monitor_rect, screen_size))
        return self.set_strut_result

    def clear_strut(self, window):
        if self.clear_strut_error is not None:
            raise self.clear_strut_error
        self.cleared.append(window)
        return True


class BackendProvider:
    def __init__(self, monitor=None, connector="eDP-1"):
        self.monitor = monitor
        self.connector = connector
        self.tracking_callback = None
        self.stopped = False
        self.refreshed = False
        self.last_policy = None
        self.last_output = None

    def resolve(self, policy, last_output=None):
        self.last_policy = policy
        self.last_output = last_output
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


class FakeGuide:
    def __init__(self, show_result=True, hide_result=True, destroy_result=True, error=None):
        self.show_result = show_result
        self.hide_result = hide_result
        self.destroy_result = destroy_result
        self.error = error
        self.show_calls = []
        self.hide_calls = 0
        self.destroy_calls = 0

    def show(self, margin_top, monitor=None):
        if self.error is not None:
            raise self.error
        self.show_calls.append((margin_top, monitor))
        return self.show_result

    def hide(self):
        if self.error is not None:
            raise self.error
        self.hide_calls += 1
        return self.hide_result

    def destroy(self):
        if self.error is not None:
            raise self.error
        self.destroy_calls += 1
        return self.destroy_result


DEFAULT_SCREEN_SIZE = object()


def default_screen_size():
    return (1920, 1080)


def build_backend(
    display,
    connection=None,
    provider=None,
    screen_size_getter=DEFAULT_SCREEN_SIZE,
    screen_getter=None,
    guide_factory=None,
):
    connection = connection or BackendConnection()
    provider = provider or BackendProvider(display.monitors[0] if display.monitors else None)
    if screen_size_getter is DEFAULT_SCREEN_SIZE:
        screen_size_getter = default_screen_size
    return panel_x11.X11PanelBackend(
        connection=connection,
        output_provider=provider,
        display_getter=lambda: display,
        screen_size_getter=screen_size_getter,
        screen_getter=screen_getter,
        guide_factory=guide_factory,
    )


def test_output_provider_handles_display_and_connection_failures():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])

    def raise_display_error():
        raise RuntimeError("no display")

    provider_raising = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(open_result=False),
        display_getter=raise_display_error,
    )
    assert provider_raising.resolve("built_in") == (None, None)
    assert provider_raising.monitor_for_connector("eDP-1") is None
    assert provider_raising.query_active_output() is None
    assert provider_raising.connector_for_monitor(None) is None

    no_window = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(active_window_result=None),
        display_getter=lambda: display,
    )
    assert no_window.query_active_output() is None

    no_rect = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(
            active_window_result=55, rect=None
        ),
        display_getter=lambda: display,
    )
    assert no_rect.query_active_output() is None

    no_display = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(
            active_window_result=55, rect=(0, 0, 100, 100)
        ),
        display_getter=lambda: None,
    )
    assert no_display.query_active_output() is None

    provider = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(),
        display_getter=lambda: display,
    )
    bad_model = FakeMonitor(0, 0, 1920, 1080, "bogus")
    bad_model.model_error = RuntimeError("model failed")
    assert provider.connector_for_monitor(bad_model) is None
    invalid_model = FakeMonitor(0, 0, 1920, 1080, "HDMI-A-1")
    assert provider.connector_for_monitor(invalid_model) is None
    valid_model = FakeMonitor(0, 0, 1920, 1080, "DP-2")
    assert provider.connector_for_monitor(valid_model) == "DP-2"
    assert provider.monitor_for_connector("") is None
    assert provider.monitor_for_connector("DP-2") is None

    empty = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(),
        display_getter=lambda: X11Display([]),
    )
    assert empty.resolve("built_in") == (None, None)


def test_output_provider_resolve_falls_back_to_primary_and_overlap():
    first = FakeMonitor(0, 0, 1000, 1000, "bogus")
    internal = FakeMonitor(1000, 0, 1000, 1000, "eDP-1")
    display = X11Display([first, internal])
    connection = BackendConnection(
        active_window_result=10,
        rect=(900, 900, 400, 400),
    )
    provider = panel_x11.X11PanelOutputProvider(
        connection=connection,
        display_getter=lambda: display,
    )
    assert provider.query_active_output() == "eDP-1"
    assert provider.resolve("built_in") == (internal, "eDP-1")

    invalid_display = X11Display(
        [FakeMonitor(0, 0, 1920, 1080, "bogus")]
    )
    invalid_provider = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(),
        display_getter=lambda: invalid_display,
    )
    resolved_monitor, resolved_name = invalid_provider.resolve("active")
    assert resolved_monitor is invalid_display.monitors[0]
    assert resolved_name is None
    assert invalid_provider.monitor_for_connector("missing") is None


def test_output_provider_active_tracking_and_refresh_without_outputs():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    provider = panel_x11.X11PanelOutputProvider(
        connection=BackendConnection(),
        display_getter=lambda: display,
    )
    callbacks = []
    assert provider.start_active_tracking(
        lambda selected, name: callbacks.append((selected, name))
    ) is True
    assert provider.start_active_tracking(None) is True
    assert provider.stop_active_tracking() is True
    assert provider.stop_active_tracking() is True
    assert provider.start_active_tracking(None) is True
    assert provider.stop_active_tracking() is True

    provider_without_refresh = panel_x11.X11PanelOutputProvider(
        connection=object(),
        display_getter=lambda: display,
    )
    assert provider_without_refresh.refresh() is True


def test_backend_unavailable_display_and_provider_delegation():
    def raise_display_error():
        raise RuntimeError("display failed")

    unavailable = panel_x11.X11PanelBackend(
        connection=BackendConnection(),
        output_provider=BackendProvider(),
        display_getter=raise_display_error,
    )
    assert unavailable.available is False
    assert unavailable.reason == "no GDK display"
    assert unavailable.attach(FakeWindow(), "bottom", 200) is False
    assert unavailable.create_resize_guide() is None

    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    provider = BackendProvider(monitor)
    backend = build_backend(display, provider=provider)
    assert backend.resolve_monitor("last_used", "DP-1") == (monitor, "eDP-1")
    assert provider.last_policy == "last_used"
    assert provider.last_output == "DP-1"
    assert backend.refresh_outputs() is True
    assert provider.refreshed is True
    callback = object()
    assert backend.start_active_tracking(callback) is True
    assert provider.tracking_callback is callback
    assert backend.stop_active_tracking() is True
    assert provider.stopped is True
    assert backend.query_active_output() == "eDP-1"


def test_backend_screen_size_sources():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    connection = BackendConnection()
    backend = build_backend(
        display,
        connection=connection,
        screen_size_getter=None,
        screen_getter=lambda: FakeScreen(2560, 1440),
    )
    window = FakeWindow()
    assert backend.attach(window, "bottom", 200, monitor) is True
    assert connection.struts[-1][4] == (2560, 1440)

    def raise_screen_error():
        raise AttributeError("screen unavailable")

    wide_monitor = FakeMonitor(1920, 0, 1920, 1080, "DP-1")
    wide_display = X11Display([monitor, wide_monitor])
    connection = BackendConnection()
    backend = build_backend(
        wide_display,
        connection=connection,
        screen_size_getter=None,
        screen_getter=raise_screen_error,
    )
    window = FakeWindow()
    assert backend.attach(window, "bottom", 200, monitor) is True
    assert connection.struts[-1][4] == (3840, 1080)

    empty_display = X11Display([])
    connection = BackendConnection()
    backend = build_backend(
        empty_display,
        connection=connection,
        screen_size_getter=None,
        screen_getter=lambda: None,
    )
    window = FakeWindow()
    assert backend.attach(window, "bottom", 200, monitor) is True
    assert connection.struts[-1][4] == (0, 0)


def test_backend_guide_factory_paths():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    created = []

    def factory(backend, selected_monitor, edge):
        created.append((backend, selected_monitor, edge))
        return "guide"

    backend = build_backend(display, guide_factory=factory)
    assert backend.create_resize_guide(monitor, "top") == "guide"
    assert created[-1] == (backend, monitor, "top")

    window = FakeWindow()
    assert backend.attach(window, "bottom", 200, monitor) is True
    assert backend.create_resize_guide() == "guide"
    assert created[-1] == (backend, monitor, "bottom")

    detached = build_backend(display, guide_factory=factory)
    assert detached.create_resize_guide() == "guide"
    assert created[-1][1] is monitor

    empty_backend = build_backend(
        X11Display([]), guide_factory=factory
    )
    assert empty_backend.create_resize_guide() is None

    def broken_factory(backend, selected_monitor, edge):
        raise RuntimeError("cannot build guide")

    broken_backend = build_backend(
        display, guide_factory=broken_factory
    )
    assert broken_backend.create_resize_guide(monitor) is None


def test_backend_attach_edges_events_and_xid_fallbacks():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])

    connection = BackendConnection()
    backend = build_backend(display, connection=connection)
    connect_error_window = FakeWindow(connect_error=TypeError("bind failed"))
    assert backend.attach(
        connect_error_window, "sideways", "not-a-number"
    ) is True
    assert connect_error_window.signals == {}
    assert connect_error_window.resized == (1920, 320)
    assert connect_error_window.moved == (0, 760)
    assert connection.struts[-1][:3] == (0x123, "bottom", 320)

    connection = BackendConnection()
    backend = build_backend(display, connection=connection)
    window = FakeWindow(xid=0x123)
    assert backend.attach(window, "top", 200) is True
    assert set(window.signals) == {"realize", "map-event"}
    other = FakeWindow(xid=0x999)
    assert window.signals["map-event"](other, None) is False
    window.signals["realize"](other)

    window.xid = 0x456
    window.resized = None
    window.moved = None
    window.signals["realize"](window)
    assert window.resized == (1920, 200)
    assert window.moved == (0, 0)
    assert connection.struts[-1][0] == 0x456

    connection.open_result = False
    assert window.signals["map-event"](window, None) is False
    assert backend.reason == "could not connect to the X server"

    connection = BackendConnection()
    connection.set_strut_result = False
    backend = build_backend(display, connection=connection)
    window = FakeWindow()
    assert backend.attach(window, "bottom", 200, monitor) is True
    assert connection.struts

    connection = BackendConnection()
    backend = build_backend(display, connection=connection)
    bare = BareWindow()
    assert backend.attach(bare, "bottom", 200, monitor) is True
    assert connection.struts == []
    assert bare.resized == (1920, 200)

    connection = BackendConnection()
    backend = build_backend(display, connection=connection)
    gdk_window = FakeGdkWindow(xid=0x777)
    window = FakeWindow(has_xid=False, gdk_window=gdk_window)
    assert backend.attach(window, "bottom", 150, monitor) is True
    assert gdk_window.moves == [(0, 930, 1920, 150)]
    assert connection.struts[-1][0] == 0x777

    connection = BackendConnection()
    backend = build_backend(display, connection=connection)
    broken_gdk = FakeGdkWindow(xid_error=RuntimeError("no xid"))
    window = FakeWindow(has_xid=False, gdk_window=broken_gdk)
    assert backend.attach(window, "bottom", 150, monitor) is True
    assert broken_gdk.moves
    assert connection.struts == []


def test_backend_attach_without_monitor_and_set_method_validation():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    second = FakeMonitor(1920, 0, 1920, 1080, "DP-1")
    display = X11Display([monitor])

    empty_connection = BackendConnection()
    backend = build_backend(X11Display([]), connection=empty_connection)
    assert backend.attach(FakeWindow(), "bottom", 200) is False
    assert backend.reason == "no X11 monitor is available"
    assert empty_connection.struts == []

    connection = BackendConnection()
    backend = build_backend(display, connection=connection)
    window = FakeWindow()
    assert backend.attach(window, "bottom", 300, monitor) is True
    other = FakeWindow()
    assert backend.set_monitor(other, monitor) is False
    assert backend.set_monitor(window, None) is False
    assert backend.set_height(other, 100) is False
    assert backend.set_height(window, "bad") is False
    assert backend.set_height(window, None) is False
    assert backend.set_height(window, 120) is True
    assert backend.set_monitor(window, second) is True
    assert window.moved == (1920, 960)


def test_backend_close_handles_strut_errors_and_owned_connection():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    connection = BackendConnection()
    backend = build_backend(display, connection=connection)
    window = FakeWindow(xid=0x321)
    assert backend.attach(window, "bottom", 200, monitor) is True
    connection.clear_strut_error = RuntimeError("clear failed")
    backend.close()
    assert connection.cleared == []
    assert connection.closed is False

    owned = panel_x11.X11PanelBackend(
        display_getter=lambda: display,
        screen_size_getter=lambda: (1920, 1080),
    )
    owned.close()


def test_backend_guide_wrapper_methods():
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    other_monitor = FakeMonitor(1920, 0, 1920, 1080, "DP-1")
    display = X11Display([monitor])
    backend = build_backend(display)
    window = FakeWindow()
    assert backend.attach(window, "bottom", 300, monitor) is True

    assert backend.show_resize_guide(None, 10) is False
    assert backend.hide_resize_guide(None) is False
    assert backend.destroy_resize_guide(None) is False

    guide = FakeGuide()
    assert backend.show_resize_guide(guide, 10) is True
    assert guide.show_calls == [(10, monitor)]
    assert backend.show_resize_guide(guide, 20, other_monitor) is True
    assert guide.show_calls[-1] == (20, other_monitor)
    assert backend.hide_resize_guide(guide) is True
    assert guide.hide_calls == 1
    assert backend.destroy_resize_guide(guide) is True
    assert guide.destroy_calls == 1

    failing = FakeGuide(error=RuntimeError("guide failed"))
    assert backend.show_resize_guide(failing, 10) is False
    assert backend.hide_resize_guide(failing) is False
    assert backend.destroy_resize_guide(failing) is False


class DrawWidget:
    def __init__(self, width=200, height=6):
        self.width = width
        self.height = height

    def get_allocated_width(self):
        return self.width

    def get_allocated_height(self):
        return self.height


class FakeCairo:
    def __init__(self):
        self.calls = []

    def set_source_rgba(self, *args):
        self.calls.append(("color", args))

    def rectangle(self, *args):
        self.calls.append(("rect", args))

    def fill(self):
        self.calls.append(("fill",))


class RealizeHost:
    def __init__(self, gdk_window):
        self.gdk_window = gdk_window

    def get_window(self):
        return self.gdk_window


def test_resize_guide_realize_edge_paths_and_draw():
    panel_x11.X11ResizeGuide.on_realize(None, RealizeHost(None))

    gdk_window = FakeGdkWindow()
    gdk_window.pass_through_error = AttributeError("no pass through")
    gdk_window.input_region_error = RuntimeError("no input shape")
    panel_x11.X11ResizeGuide.on_realize(None, RealizeHost(gdk_window))
    assert gdk_window.pass_through is None
    assert gdk_window.input_region is None

    cairo = FakeCairo()
    assert panel_x11.X11ResizeGuide.on_draw(
        None, DrawWidget(), cairo
    ) is False
    assert cairo.calls == [
        ("color", (0.04, 0.06, 0.09, 1.0)),
        ("rect", (0, 0, 200, 6)),
        ("fill",),
        ("color", (0.24, 0.82, 1.0, 1.0)),
        ("rect", (0, 1, 200, 4)),
        ("fill",),
    ]


def test_resize_guide_real_window_show_hide_and_monitor_updates(gtk):
    monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    display = X11Display([monitor])
    backend = build_backend(display)
    window = FakeWindow(gdk_window=FakeGdkWindow())
    assert backend.attach(window, "bottom", 300, monitor) is True

    empty = panel_x11.X11ResizeGuide(backend, monitor=None, edge="bottom")
    try:
        assert empty.edge == "bottom"
        assert empty.show(10) is False
    finally:
        empty.destroy()

    bad_monitor = FakeMonitor(0, 0, 1920, 1080, "eDP-1")
    bad_monitor.geometry_error = ValueError("bad geometry")
    small = panel_x11.X11ResizeGuide(backend, bad_monitor, edge="weird")
    try:
        assert small.edge == "bottom"
        assert small.window.get_size_request() == (
            -1,
            RESIZE_GUIDE_HEIGHT,
        )
    finally:
        small.destroy()

    guide = panel_x11.X11ResizeGuide(backend, monitor, edge="top")
    destroyed = False
    try:
        assert guide.edge == "top"
        assert guide.window.get_size_request() == (
            1920,
            RESIZE_GUIDE_HEIGHT,
        )
        other = FakeMonitor(2560, 0, 2560, 1440, "DP-1")
        assert guide.show(100, other) is True
        assert guide.window.get_size_request() == (
            2560,
            RESIZE_GUIDE_HEIGHT,
        )
        assert guide.window.get_visible() is True
        assert guide.show(100) is True
        assert guide.hide() is True
        assert guide.window.get_visible() is False
        assert guide.destroy() is True
        destroyed = True
    finally:
        if not destroyed:
            guide.destroy()
