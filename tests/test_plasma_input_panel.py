"""Tests for the Plasma input-panel Wayland overlay helper."""

import ctypes
import ctypes.util
import logging
import os
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from viboard.platform import plasma_input_panel
from viboard.platform.plasma_input_panel import (
    PlasmaInputPanel,
    WlArgument,
    _WaylandInterfaces,
)
from viboard.platform.plasma_overlay import WlInterface

WAYLAND_INTERFACE_NAMES = (
    "wl_surface_interface",
    "wl_region_interface",
    "wl_buffer_interface",
    "wl_shm_pool_interface",
    "wl_compositor_interface",
    "wl_shm_interface",
    "wl_output_interface",
)
PROBE_INTERFACE_NAMES = WAYLAND_INTERFACE_NAMES + (
    "wl_registry_interface",
)

_PyCapsule_New = ctypes.pythonapi.PyCapsule_New
_PyCapsule_New.restype = ctypes.py_object
_PyCapsule_New.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]


class Pointer:
    def __init__(self, address):
        self.address = address
        self.__gpointer__ = _PyCapsule_New(
            ctypes.c_void_p(address), None, None
        )


class FakeFunction:
    def __init__(self, name, calls, result=None, on_call=None):
        self.name = name
        self.calls = calls
        self.result = result
        self.on_call = on_call
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        self.calls.append((self.name, *args))
        if self.on_call is not None:
            self.on_call(*args)
        if callable(self.result):
            return self.result(*args)
        return self.result


class FakeWl:
    def __init__(self, *, results=(), connect_result=0):
        self.calls = []
        self.results = list(results)
        self.wl_proxy_add_listener = FakeFunction(
            "wl_proxy_add_listener", self.calls
        )
        self.wl_display_flush = FakeFunction("wl_display_flush", self.calls)
        self.wl_display_roundtrip = FakeFunction(
            "wl_display_roundtrip", self.calls
        )
        self.wl_display_connect_to_fd = FakeFunction(
            "wl_display_connect_to_fd",
            self.calls,
            result=connect_result,
        )
        self.wl_display_disconnect = FakeFunction(
            "wl_display_disconnect", self.calls
        )
        self.wl_proxy_destroy = FakeFunction(
            "wl_proxy_destroy", self.calls
        )
        self.wl_proxy_marshal_array = FakeFunction(
            "wl_proxy_marshal_array", self.calls
        )
        self.wl_proxy_marshal_array_flags = FakeFunction(
            "wl_proxy_marshal_array_flags",
            self.calls,
            result=self.next_proxy,
        )

    def next_proxy(self, *_args):
        if self.results:
            return self.results.pop(0)
        return 0


class FakeGdkLibrary:
    def __init__(self, display_ptr=0x444):
        self.calls = []
        self.gdk_wayland_display_get_wl_display = FakeFunction(
            "gdk_wayland_display_get_wl_display",
            self.calls,
            result=display_ptr,
        )


class FakeGdkModule:
    def __init__(self, display):
        self.calls = []
        self.display = display
        self.Display = SimpleNamespace(get_default=self.get_default)

    def get_default(self):
        self.calls.append(("get_default",))
        return self.display


class RecordingPanel(PlasmaInputPanel):
    created = []

    def __init__(self):
        super().__init__()
        type(self).created.append(self)


class FailingPanel(PlasmaInputPanel):
    def _probe(self):
        raise RuntimeError("boom")


def value(argument):
    return getattr(argument, "value", argument)


def named(fake, name):
    return [call for call in fake.calls if call[0] == name]


def registry_of(panel):
    return panel._registry


def full_proxies():
    return [
        0x1001,  # registry
        0x2001,  # compositor bind
        0x2002,  # shm bind
        0x2003,  # input-panel bind
        0x3001,  # surface
        0x3002,  # region
        0x3003,  # shm pool
        0x3004,  # buffer
        0x3005,  # panel surface
    ]


def raise_error(*_args):
    raise RuntimeError("boom")


@contextmanager
def patched(obj, name, replacement):
    original = getattr(obj, name)
    setattr(obj, name, replacement)
    try:
        yield
    finally:
        setattr(obj, name, original)


@contextmanager
def environment(values):
    previous = {key: os.environ.get(key) for key in values}
    for key, new_value in values.items():
        if new_value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = new_value
    try:
        yield
    finally:
        for key, old_value in previous.items():
            if old_value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_value


@contextmanager
def fake_libraries(libraries, find_results=None):
    original_cdll = ctypes.CDLL
    original_find = ctypes.util.find_library
    loaded = []

    def load(name):
        loaded.append(name)
        return libraries[name]

    ctypes.CDLL = load
    if find_results is not None:
        ctypes.util.find_library = lambda name: find_results.get(name)
    try:
        yield loaded
    finally:
        ctypes.CDLL = original_cdll
        ctypes.util.find_library = original_find


@contextmanager
def interface_symbols(names=PROBE_INTERFACE_NAMES):
    symbols = {
        name: WlInterface(name.encode(), 1, 0, None, 0, None)
        for name in names
    }
    had_own = "in_dll" in vars(WlInterface)
    original = vars(WlInterface).get("in_dll")
    WlInterface.in_dll = classmethod(lambda cls, library, symbol: symbols[symbol])
    try:
        yield symbols
    finally:
        if had_own:
            WlInterface.in_dll = original
        else:
            delattr(WlInterface, "in_dll")


def wayland_env(**overrides):
    values = {
        "XDG_SESSION_TYPE": "wayland",
        "WAYLAND_DISPLAY": None,
        "VIBOARD_IM_SOCKET_FD": None,
    }
    values.update(overrides)
    return environment(values)


def announce_globals(panel_class):
    calls = []

    def roundtrip(_display):
        calls.append(_display)
        if len(calls) == 1:
            panel = panel_class.created[-1]
            for name, interface, version in (
                (3, b"wl_compositor", 6),
                (4, b"wl_shm", 1),
                (5, b"zwp_input_panel_v1", 4),
                (6, b"wl_seat", 1),
            ):
                panel._on_global(None, None, name, interface, version)

    return roundtrip


def probe_panel():
    RecordingPanel.created.clear()
    wl = FakeWl(results=full_proxies(), connect_result=0x555)
    wl.wl_display_roundtrip.on_call = announce_globals(RecordingPanel)
    gdk = FakeGdkModule(None)
    with (
        wayland_env(VIBOARD_IM_SOCKET_FD="7"),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries({"libwayland-client.so.0": wl}),
        interface_symbols(),
    ):
        panel = RecordingPanel.detect()
    assert panel is RecordingPanel.created[-1]
    return panel, wl


def test_detect_returns_none_off_wayland():
    with environment({"XDG_SESSION_TYPE": "x11", "WAYLAND_DISPLAY": None}):
        assert PlasmaInputPanel.detect() is None


def test_detect_logs_warning_when_probe_raises(caplog):
    with (
        wayland_env(),
        caplog.at_level(logging.WARNING),
    ):
        result = FailingPanel.detect()
    assert result is None
    assert "Could not create the Plasma input-panel surface" in caplog.text


def test_wayland_interfaces_build_protocol_descriptions():
    with interface_symbols(WAYLAND_INTERFACE_NAMES) as symbols:
        interfaces = _WaylandInterfaces(object())

    bindings = {
        "surface": "wl_surface_interface",
        "region": "wl_region_interface",
        "buffer": "wl_buffer_interface",
        "shm_pool": "wl_shm_pool_interface",
        "compositor": "wl_compositor_interface",
        "shm": "wl_shm_interface",
        "output": "wl_output_interface",
    }
    for attribute, symbol_name in bindings.items():
        interface = getattr(interfaces, attribute)
        pointer = getattr(interfaces, attribute + "_ptr")
        assert interface is symbols[symbol_name]
        assert pointer.value == ctypes.addressof(interface)

    panel = interfaces.panel_surface
    assert panel.name == b"zwp_input_panel_surface_v1"
    assert panel.version == 1
    assert panel.method_count == 2
    assert interfaces.panel_surface_ptr.value == ctypes.addressof(panel)
    assert panel.methods[0].name == b"set_toplevel"
    assert panel.methods[0].signature == b"ou"
    assert panel.methods[0].types[0] == interfaces.output_ptr.value
    assert panel.methods[0].types[1] is None
    assert panel.methods[1].name == b"set_overlay_panel"
    assert panel.methods[1].signature == b""
    assert not panel.methods[1].types

    input_panel = interfaces.input_panel
    assert input_panel.name == b"zwp_input_panel_v1"
    assert input_panel.version == 1
    assert input_panel.method_count == 1
    assert interfaces.input_panel_ptr.value == ctypes.addressof(input_panel)
    assert input_panel.methods[0].name == b"get_input_panel_surface"
    assert input_panel.methods[0].signature == b"no"
    assert input_panel.methods[0].types[0] == interfaces.panel_surface_ptr.value
    assert input_panel.methods[0].types[1] == interfaces.surface_ptr.value


def test_build_args_encodes_each_wayland_argument_kind():
    args = PlasmaInputPanel._build_args(
        [
            ("s", b"name"),
            ("u", 7),
            ("i", -3),
            ("h", 5),
            ("o", 0x1234),
            ("o", None),
        ]
    )
    assert len(args) == 6
    assert isinstance(args[0], WlArgument)
    assert args[0].s == b"name"
    assert args[1].u == 7
    assert args[2].i == -3
    assert args[3].h == 5
    assert args[4].o == 0x1234
    assert args[5].o is None


def test_public_methods_are_noops_before_probe():
    panel = PlasmaInputPanel()
    panel.show()
    panel.hide()
    panel.destroy()
    panel.show()
    panel.hide()


def test_detect_probes_over_input_method_socket_and_maps_panel():
    RecordingPanel.created.clear()
    wl = FakeWl(results=full_proxies(), connect_result=0x555)
    wl.wl_display_roundtrip.on_call = announce_globals(RecordingPanel)
    gdk = FakeGdkModule(None)
    with (
        wayland_env(VIBOARD_IM_SOCKET_FD="7"),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries({"libwayland-client.so.0": wl}) as loaded,
        interface_symbols(),
    ):
        panel = RecordingPanel.detect()

    assert isinstance(panel, RecordingPanel)
    assert panel is RecordingPanel.created[-1]
    assert loaded == ["libwayland-client.so.0"]
    assert gdk.calls == []
    connect = named(wl, "wl_display_connect_to_fd")
    assert connect == [("wl_display_connect_to_fd", 7)]
    assert wl.wl_proxy_add_listener.argtypes == [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    assert wl.wl_proxy_add_listener.restype is ctypes.c_int
    assert wl.wl_display_flush.argtypes == [ctypes.c_void_p]
    assert wl.wl_display_flush.restype is ctypes.c_int
    assert wl.wl_display_roundtrip.argtypes == [ctypes.c_void_p]
    assert wl.wl_display_roundtrip.restype is ctypes.c_int
    assert wl.wl_display_connect_to_fd.argtypes == [ctypes.c_int]
    assert wl.wl_display_connect_to_fd.restype is ctypes.c_void_p
    assert wl.wl_display_disconnect.argtypes == [ctypes.c_void_p]
    assert wl.wl_display_disconnect.restype is None
    assert wl.wl_proxy_destroy.argtypes == [ctypes.c_void_p]
    assert wl.wl_proxy_destroy.restype is None
    assert wl.wl_proxy_marshal_array.argtypes == [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    assert wl.wl_proxy_marshal_array.restype is None
    assert wl.wl_proxy_marshal_array_flags.argtypes == [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    assert wl.wl_proxy_marshal_array_flags.restype is ctypes.c_void_p

    flags_calls = named(wl, "wl_proxy_marshal_array_flags")
    assert len(flags_calls) == 9
    registry_call = flags_calls[0]
    assert value(registry_call[1]) == 0x555
    assert value(registry_call[2]) == 1
    assert registry_call[3] is not None
    assert value(registry_call[4]) == 1
    assert value(registry_call[5]) == 0
    assert registry_call[6] is not None
    compositor_bind = flags_calls[1]
    assert value(compositor_bind[1]) == 0x1001
    assert value(compositor_bind[2]) == 0
    assert value(compositor_bind[4]) == 1

    listener = named(wl, "wl_proxy_add_listener")
    assert listener[0][1] == 0x1001
    assert listener[0][3] is None
    roundtrips = named(wl, "wl_display_roundtrip")
    assert [call[1] for call in roundtrips] == [0x555, 0x555]

    marshals = named(wl, "wl_proxy_marshal_array")
    assert [value(call[2]) for call in marshals] == [5, 0, 1]
    assert [value(call[1]) for call in marshals] == [
        0x3001,
        0x3002,
        0x3005,
    ]
    assert marshals[0][3] is not None
    assert marshals[1][3] is None
    assert marshals[2][3] is None
    flushes = named(wl, "wl_display_flush")
    assert len(flushes) == 1
    assert value(flushes[0][1]) == 0x555

    shm_map = panel._shm_map
    assert shm_map is not None
    assert bytes(shm_map) == b"\x00\x00\x00\x00"

    panel.show()
    marshals = named(wl, "wl_proxy_marshal_array")
    assert [value(call[2]) for call in marshals[3:]] == [1, 2, 6]
    assert marshals[3][3] is not None
    assert marshals[4][3] is not None
    assert marshals[5][3] is None
    flush_count = len(named(wl, "wl_display_flush"))
    panel.show()
    assert len(named(wl, "wl_proxy_marshal_array")) == 6
    assert len(named(wl, "wl_display_flush")) == flush_count

    panel.hide()
    marshals = named(wl, "wl_proxy_marshal_array")
    assert [value(call[2]) for call in marshals[6:]] == [1, 6]
    assert marshals[6][3] is not None
    assert marshals[7][3] is None
    flush_count = len(named(wl, "wl_display_flush"))
    panel.hide()
    assert len(named(wl, "wl_proxy_marshal_array")) == 8
    assert len(named(wl, "wl_display_flush")) == flush_count

    panel.destroy()
    marshals = named(wl, "wl_proxy_marshal_array")
    assert [value(call[2]) for call in marshals[8:]] == [0, 0, 1]
    assert [value(call[1]) for call in marshals[8:]] == [
        0x3001,
        0x3004,
        0x3003,
    ]
    assert [value(call[1]) for call in named(wl, "wl_proxy_destroy")] == [
        0x3005,
        0x2003,
        0x2002,
        0x2001,
        0x1001,
    ]
    disconnect = named(wl, "wl_display_disconnect")
    assert len(disconnect) == 1
    assert value(disconnect[0][1]) == 0x555
    total_calls = len(wl.calls)
    panel.show()
    panel.hide()
    panel.destroy()
    assert len(wl.calls) == total_calls


@pytest.mark.parametrize(
    ("socket_fd", "connect_result", "expect_connect"),
    [
        ("bogus", 0x555, False),
        ("7", 0, True),
        (None, 0x555, False),
    ],
    ids=["invalid-socket-fd", "connection-failed", "socket-fd-unset"],
)
def test_detect_falls_back_to_gdk_display(
    socket_fd, connect_result, expect_connect
):
    RecordingPanel.created.clear()
    wl = FakeWl(results=full_proxies(), connect_result=connect_result)
    wl.wl_display_roundtrip.on_call = announce_globals(RecordingPanel)
    gdk_lib = FakeGdkLibrary(display_ptr=0x444)
    gdk = FakeGdkModule(Pointer(0x111))
    libraries = {
        "libwayland-client.so.0": wl,
        "libgdk3.so": gdk_lib,
    }
    with (
        wayland_env(VIBOARD_IM_SOCKET_FD=socket_fd),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries(
            libraries, find_results={"gdk-3": "libgdk3.so"}
        ) as loaded,
        interface_symbols(),
    ):
        panel = RecordingPanel.detect()

    assert panel is not None
    assert loaded == ["libwayland-client.so.0", "libgdk3.so"]
    assert gdk.calls == [("get_default",)]
    connect_calls = named(wl, "wl_display_connect_to_fd")
    if expect_connect:
        assert connect_calls == [("wl_display_connect_to_fd", 7)]
    else:
        assert connect_calls == []
    assert gdk_lib.calls == [
        ("gdk_wayland_display_get_wl_display", 0x111)
    ]
    assert gdk_lib.gdk_wayland_display_get_wl_display.argtypes == [
        ctypes.c_void_p
    ]
    assert (
        gdk_lib.gdk_wayland_display_get_wl_display.restype
        is ctypes.c_void_p
    )
    first_flags = named(wl, "wl_proxy_marshal_array_flags")[0]
    assert value(first_flags[1]) == 0x444

    panel.destroy()
    assert named(wl, "wl_display_disconnect") == []


def test_detect_returns_none_without_gdk_display():
    RecordingPanel.created.clear()
    wl = FakeWl(results=full_proxies())
    gdk = FakeGdkModule(None)
    with (
        wayland_env(),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries({"libwayland-client.so.0": wl}) as loaded,
        interface_symbols(),
    ):
        result = RecordingPanel.detect()

    assert result is None
    assert loaded == ["libwayland-client.so.0"]
    assert gdk.calls == [("get_default",)]
    assert registry_of(RecordingPanel.created[-1]) is None


def test_detect_returns_none_without_wayland_gdk_connection():
    RecordingPanel.created.clear()
    wl = FakeWl(results=full_proxies())
    gdk_lib = FakeGdkLibrary(display_ptr=0)
    gdk = FakeGdkModule(Pointer(0x111))
    with (
        wayland_env(),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries(
            {
                "libwayland-client.so.0": wl,
                "libgdk-3.so.0": gdk_lib,
            },
            find_results={"gdk-3": None},
        ) as loaded,
        interface_symbols(),
    ):
        result = RecordingPanel.detect()

    assert result is None
    assert loaded == ["libwayland-client.so.0", "libgdk-3.so.0"]
    assert gdk_lib.calls == [
        ("gdk_wayland_display_get_wl_display", 0x111)
    ]
    assert registry_of(RecordingPanel.created[-1]) is None


def test_detect_returns_none_when_registry_cannot_be_created():
    RecordingPanel.created.clear()
    wl = FakeWl(results=[0], connect_result=0x555)
    gdk = FakeGdkModule(None)
    with (
        wayland_env(VIBOARD_IM_SOCKET_FD="7"),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries({"libwayland-client.so.0": wl}),
        interface_symbols(),
    ):
        result = RecordingPanel.detect()

    assert result is None
    assert len(named(wl, "wl_proxy_marshal_array_flags")) == 1
    assert named(wl, "wl_proxy_add_listener") == []
    assert registry_of(RecordingPanel.created[-1]) is None
    assert len(named(wl, "wl_display_disconnect")) == 1


def test_detect_returns_none_when_required_global_is_missing():
    RecordingPanel.created.clear()
    wl = FakeWl(results=full_proxies(), connect_result=0x555)

    def roundtrip(_display):
        panel = RecordingPanel.created[-1]
        for name, interface, version in (
            (3, b"wl_compositor", 6),
            (4, b"wl_shm", 1),
        ):
            panel._on_global(None, None, name, interface, version)

    wl.wl_display_roundtrip.on_call = roundtrip
    gdk = FakeGdkModule(None)
    with (
        wayland_env(VIBOARD_IM_SOCKET_FD="7"),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries({"libwayland-client.so.0": wl}),
        interface_symbols(),
    ):
        result = RecordingPanel.detect()

    assert result is None
    assert registry_of(RecordingPanel.created[-1]) is None
    destroyed = named(wl, "wl_proxy_destroy")
    assert [value(call[1]) for call in destroyed] == [0x1001]
    disconnect = named(wl, "wl_display_disconnect")
    assert len(disconnect) == 1
    assert value(disconnect[0][1]) == 0x555


def test_detect_returns_none_when_global_bind_fails():
    RecordingPanel.created.clear()
    wl = FakeWl(
        results=[0x1001, 0x2001, 0x2002, 0],
        connect_result=0x555,
    )
    wl.wl_display_roundtrip.on_call = announce_globals(RecordingPanel)
    gdk = FakeGdkModule(None)
    with (
        wayland_env(VIBOARD_IM_SOCKET_FD="7"),
        patched(plasma_input_panel, "Gdk", gdk),
        fake_libraries({"libwayland-client.so.0": wl}),
        interface_symbols(),
    ):
        result = RecordingPanel.detect()

    assert result is None
    assert registry_of(RecordingPanel.created[-1]) is None
    destroyed = named(wl, "wl_proxy_destroy")
    assert [value(call[1]) for call in destroyed] == [
        0x2002,
        0x2001,
        0x1001,
    ]
    assert len(named(wl, "wl_display_disconnect")) == 1


def test_on_global_tracks_only_supported_globals():
    panel = PlasmaInputPanel()
    for name, interface, version in (
        (1, None, 1),
        (2, b"wl_seat", 1),
        (3, b"wl_compositor", 6),
        (4, b"wl_shm", 1),
        (5, b"zwp_input_panel_v1", 2),
    ):
        panel._on_global(None, None, name, interface, version)
    assert panel._globals == {
        "wl_compositor": (3, 6),
        "wl_shm": (4, 1),
        "zwp_input_panel_v1": (5, 2),
    }


def test_destroy_swallows_wayland_errors():
    panel, wl = probe_panel()
    wl.wl_proxy_destroy.on_call = raise_error

    panel.destroy()

    assert registry_of(panel) is None
    total_calls = len(wl.calls)
    panel.show()
    panel.destroy()
    assert len(wl.calls) == total_calls


def test_destroy_ignores_busy_shared_memory_mapping():
    panel, _wl = probe_panel()
    view = memoryview(panel._shm_map)
    try:
        panel.destroy()
    finally:
        view.release()
    assert registry_of(panel) is None
