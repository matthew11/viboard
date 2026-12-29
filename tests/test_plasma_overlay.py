"""Tests for the KDE lock-screen overlay helper."""

import ctypes
import ctypes.util
import os
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from viboard.platform import plasma_overlay
from viboard.platform.plasma_overlay import WlInterface, _gpointer

INTERFACE = plasma_overlay.INTERFACE_NAME

_PyCapsule_New = ctypes.pythonapi.PyCapsule_New
_PyCapsule_New.restype = ctypes.py_object
_PyCapsule_New.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]


class Pointer:
    """Object exposing the ``__gpointer__`` capsule expected by GDK wrappers."""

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


class FakeLayerShell:
    def __init__(self, *, supported=True, keyboard_mode=False):
        self.calls = []
        self.gtk_layer_is_supported = FakeFunction(
            "gtk_layer_is_supported",
            self.calls,
            result=1 if supported else 0,
        )
        for name in (
            "gtk_layer_init_for_window",
            "gtk_layer_set_namespace",
            "gtk_layer_set_layer",
            "gtk_layer_set_exclusive_zone",
            "gtk_layer_set_anchor",
        ):
            setattr(self, name, FakeFunction(name, self.calls))
        if keyboard_mode:
            self.gtk_layer_set_keyboard_mode = FakeFunction("gtk_layer_set_keyboard_mode", self.calls)
        else:
            self.gtk_layer_set_keyboard_interactivity = FakeFunction("gtk_layer_set_keyboard_interactivity", self.calls)


class FakeWl:
    def __init__(self, *, with_flags=True, registry_ptr=0x300):
        self.calls = []
        self.wl_proxy_get_version = FakeFunction(
            "wl_proxy_get_version", self.calls, result=1
        )
        self.wl_proxy_add_listener = FakeFunction(
            "wl_proxy_add_listener", self.calls
        )
        self.wl_display_flush = FakeFunction("wl_display_flush", self.calls)
        self.wl_display_roundtrip = FakeFunction(
            "wl_display_roundtrip", self.calls
        )
        self.wl_proxy_marshal = FakeFunction("wl_proxy_marshal", self.calls)
        self.wl_proxy_destroy = FakeFunction("wl_proxy_destroy", self.calls)
        if with_flags:
            self.wl_proxy_marshal_flags = FakeFunction(
                "wl_proxy_marshal_flags", self.calls, result=registry_ptr
            )
        else:
            self.wl_proxy_marshal_constructor = FakeFunction(
                "wl_proxy_marshal_constructor", self.calls, result=registry_ptr
            )


class FakeGdkLibrary:
    def __init__(self, *, display_ptr=0x200, surface_ptr=0x500):
        self.calls = []
        self.gdk_wayland_display_get_wl_display = FakeFunction(
            "gdk_wayland_display_get_wl_display",
            self.calls,
            result=display_ptr,
        )
        self.gdk_wayland_window_get_wl_surface = FakeFunction(
            "gdk_wayland_window_get_wl_surface",
            self.calls,
            result=surface_ptr,
        )


class FakeWindow(Pointer):
    def __init__(self, address=0x600, gdk_window=None):
        super().__init__(address)
        self.signals = {}
        self.gdk_window = gdk_window

    def connect(self, signal, callback):
        self.signals[signal] = callback
        return 1

    def get_window(self):
        return self.gdk_window


class RecordingOverlay(plasma_overlay.PlasmaLockscreenOverlay):
    created = []

    def __init__(self):
        super().__init__()
        type(self).created.append(self)


def configured_overlay(wl, layer_shell, *, gdk=None, registry_ptr=0x300):
    overlay = plasma_overlay.PlasmaLockscreenOverlay()
    overlay._wl = wl
    overlay._layer_shell = layer_shell
    overlay._gdk = gdk
    overlay.registry_ptr = registry_ptr
    overlay.overlay_name = 12
    overlay.overlay_version = 1
    return overlay


def fake_gdk(display):
    return SimpleNamespace(
        Display=SimpleNamespace(get_default=lambda: display)
    )


def value(argument):
    return getattr(argument, "value", argument)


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
def interface_symbols(names):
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
        "VIBOARD_GTK_LAYER_SHELL_LIBRARY": "libls.so",
    }
    values.update(overrides)
    return environment(values)


def raise_error(*_args):
    raise RuntimeError("boom")


def test_gpointer_reads_capsule_pointer():
    pointer = Pointer(0xCAFE)
    assert _gpointer(pointer) == 0xCAFE


def test_detect_returns_none_off_wayland():
    with environment({"XDG_SESSION_TYPE": "x11", "WAYLAND_DISPLAY": None}):
        assert plasma_overlay.PlasmaLockscreenOverlay.detect() is None


def test_probe_uses_marshal_flags_and_reports_success():
    RecordingOverlay.created.clear()
    shell = FakeLayerShell()
    gdk_lib = FakeGdkLibrary(display_ptr=0x200)
    wl = FakeWl(with_flags=True, registry_ptr=0x300)

    def announce(_display):
        current = RecordingOverlay.created[-1]
        current.overlay_name = 12
        current.overlay_version = 1

    wl.wl_display_roundtrip.on_call = announce
    libraries = {
        "libcustom-layer-shell.so": shell,
        "libgdk-3.so.0": gdk_lib,
        "libwayland-client.so.0": wl,
    }
    with (
        wayland_env(
            VIBOARD_GTK_LAYER_SHELL_LIBRARY="libcustom-layer-shell.so"
        ),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x100))),
        fake_libraries(
            libraries,
            find_results={"gtk-layer-shell": "unused", "gdk-3": None},
        ) as loaded,
        interface_symbols(("wl_registry_interface",)),
    ):
        result = RecordingOverlay.detect()

    assert isinstance(result, RecordingOverlay)
    assert result is RecordingOverlay.created[-1]
    assert result.overlay_name == 12
    assert result.overlay_version == 1
    assert result.registry_ptr == 0x300
    assert loaded == [
        "libcustom-layer-shell.so",
        "libgdk-3.so.0",
        "libwayland-client.so.0",
    ]
    assert shell.calls == [("gtk_layer_is_supported",)]
    assert gdk_lib.calls == [
        ("gdk_wayland_display_get_wl_display", 0x100)
    ]
    assert ("wl_proxy_get_version", 0x200) in wl.calls
    add_listener = next(
        call for call in wl.calls if call[0] == "wl_proxy_add_listener"
    )
    assert add_listener[1] == 0x300
    assert add_listener[3] is None
    marshal = next(
        call for call in wl.calls if call[0] == "wl_proxy_marshal_flags"
    )
    assert value(marshal[1]) == 0x200
    assert value(marshal[2]) == 1
    assert value(marshal[4]) == 1
    assert value(marshal[5]) == 0
    assert marshal[6] is None
    assert [
        call for call in wl.calls if call[0] == "wl_display_roundtrip"
    ] == [("wl_display_roundtrip", 0x200)]
    assert wl.wl_proxy_marshal_flags.restype is ctypes.c_void_p


def test_detect_supports_layer_shell_lookup_and_legacy_constructor():
    RecordingOverlay.created.clear()
    shell = FakeLayerShell()
    gdk_lib = FakeGdkLibrary(display_ptr=0x220)
    wl = FakeWl(with_flags=False, registry_ptr=0x330)

    def announce(_display):
        current = RecordingOverlay.created[-1]
        current.overlay_name = 7
        current.overlay_version = 3

    wl.wl_display_roundtrip.on_call = announce
    libraries = {
        "libls.so": shell,
        "libgdk3.so": gdk_lib,
        "libwayland-client.so.0": wl,
    }
    with (
        wayland_env(VIBOARD_GTK_LAYER_SHELL_LIBRARY=None),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x110))),
        fake_libraries(
            libraries,
            find_results={
                "gtk-layer-shell": "libls.so",
                "gdk-3": "libgdk3.so",
            },
        ) as loaded,
        interface_symbols(("wl_registry_interface",)),
    ):
        result = RecordingOverlay.detect()

    assert result is not None
    assert result.overlay_name == 7
    assert result.overlay_version == 3
    assert loaded == ["libls.so", "libgdk3.so", "libwayland-client.so.0"]
    marshal = next(
        call
        for call in wl.calls
        if call[0] == "wl_proxy_marshal_constructor"
    )
    assert value(marshal[1]) == 0x220
    assert value(marshal[2]) == 1
    assert value(marshal[4]) == 1
    assert marshal[5] is None
    assert wl.wl_proxy_marshal_constructor.restype is ctypes.c_void_p


def test_detect_stops_when_layer_shell_is_unsupported():
    shell = FakeLayerShell(supported=False)
    with (
        wayland_env(),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x100))),
        fake_libraries({"libls.so": shell}) as loaded,
    ):
        assert plasma_overlay.PlasmaLockscreenOverlay.detect() is None
    assert loaded == ["libls.so"]
    assert shell.calls == [("gtk_layer_is_supported",)]


def test_detect_stops_when_no_gdk_display_is_available():
    shell = FakeLayerShell()
    with (
        wayland_env(),
        patched(plasma_overlay, "Gdk", fake_gdk(None)),
        fake_libraries({"libls.so": shell}) as loaded,
    ):
        assert plasma_overlay.PlasmaLockscreenOverlay.detect() is None
    assert loaded == ["libls.so"]


def test_detect_stops_when_gdk_wayland_display_is_missing():
    shell = FakeLayerShell()
    gdk_lib = FakeGdkLibrary(display_ptr=0)
    with (
        wayland_env(),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x100))),
        fake_libraries(
            {
                "libls.so": shell,
                "libgdk-3.so.0": gdk_lib,
            },
            find_results={"gdk-3": None},
        ) as loaded,
    ):
        assert plasma_overlay.PlasmaLockscreenOverlay.detect() is None
    assert loaded == ["libls.so", "libgdk-3.so.0"]
    assert gdk_lib.calls == [
        ("gdk_wayland_display_get_wl_display", 0x100)
    ]


def test_detect_stops_when_registry_creation_fails():
    shell = FakeLayerShell()
    gdk_lib = FakeGdkLibrary(display_ptr=0x200)
    wl = FakeWl(with_flags=True, registry_ptr=0)
    with (
        wayland_env(),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x100))),
        fake_libraries(
            {
                "libls.so": shell,
                "libgdk-3.so.0": gdk_lib,
                "libwayland-client.so.0": wl,
            },
            find_results={"gdk-3": None},
        ),
        interface_symbols(("wl_registry_interface",)),
    ):
        assert plasma_overlay.PlasmaLockscreenOverlay.detect() is None
    assert ("wl_proxy_get_version", 0x200) in wl.calls
    assert not any(
        call[0] == "wl_proxy_add_listener" for call in wl.calls
    )


def test_detect_destroys_registry_when_overlay_global_is_missing():
    RecordingOverlay.created.clear()
    shell = FakeLayerShell()
    gdk_lib = FakeGdkLibrary(display_ptr=0x200)
    wl = FakeWl(with_flags=True, registry_ptr=0x340)
    with (
        wayland_env(),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x100))),
        fake_libraries(
            {
                "libls.so": shell,
                "libgdk-3.so.0": gdk_lib,
                "libwayland-client.so.0": wl,
            },
            find_results={"gdk-3": None},
        ) as loaded,
        interface_symbols(("wl_registry_interface",)),
    ):
        result = RecordingOverlay.detect()

    assert result is None
    assert loaded == ["libls.so", "libgdk-3.so.0", "libwayland-client.so.0"]
    assert RecordingOverlay.created[-1].registry_ptr is None
    destroy = next(
        call for call in wl.calls if call[0] == "wl_proxy_destroy"
    )
    assert value(destroy[1]) == 0x340


def test_detect_destroys_registry_after_probe_exception():
    RecordingOverlay.created.clear()
    shell = FakeLayerShell()
    gdk_lib = FakeGdkLibrary(display_ptr=0x200)
    wl = FakeWl(with_flags=True, registry_ptr=0x350)
    wl.wl_proxy_add_listener.on_call = raise_error
    with (
        wayland_env(),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x100))),
        fake_libraries(
            {
                "libls.so": shell,
                "libgdk-3.so.0": gdk_lib,
                "libwayland-client.so.0": wl,
            },
            find_results={"gdk-3": None},
        ),
        interface_symbols(("wl_registry_interface",)),
    ):
        result = RecordingOverlay.detect()

    assert result is None
    assert RecordingOverlay.created[-1].registry_ptr is None
    destroy = next(
        call for call in wl.calls if call[0] == "wl_proxy_destroy"
    )
    assert value(destroy[1]) == 0x350


def test_detect_recovers_when_layer_shell_check_raises():
    shell = FakeLayerShell()
    shell.gtk_layer_is_supported.on_call = raise_error
    with (
        wayland_env(),
        patched(plasma_overlay, "Gdk", fake_gdk(Pointer(0x100))),
        fake_libraries({"libls.so": shell}) as loaded,
    ):
        assert plasma_overlay.PlasmaLockscreenOverlay.detect() is None
    assert loaded == ["libls.so"]


def test_on_global_records_only_overlay_global():
    overlay = plasma_overlay.PlasmaLockscreenOverlay()
    observations = [
        (None, 1),
        (b"wl_surface", 2),
        (INTERFACE.encode(), 3),
        (b"wl_other", 4),
    ]
    for interface, name in observations:
        overlay._on_global(None, None, name, interface, name + 10)
    assert overlay.overlay_name == 3
    assert overlay.overlay_version == 13


def test_attach_configures_layer_shell_and_binds_overlay_proxy():
    shell = FakeLayerShell(keyboard_mode=True)
    wl = FakeWl(with_flags=True, registry_ptr=0x300)
    wl.wl_proxy_marshal_flags.result = 0x700
    overlay = configured_overlay(wl, shell)
    window = FakeWindow(address=0x800)

    with interface_symbols(("wl_surface_interface",)):
        overlay.attach(window)

    assert overlay.overlay_proxy == 0x700
    assert list(window.signals) == ["map-event"]
    assert shell.calls == [
        ("gtk_layer_init_for_window", 0x800),
        ("gtk_layer_set_namespace", 0x800, b"viboard"),
        ("gtk_layer_set_layer", 0x800, 3),
        ("gtk_layer_set_exclusive_zone", 0x800, -1),
        ("gtk_layer_set_anchor", 0x800, 0, 1),
        ("gtk_layer_set_anchor", 0x800, 1, 1),
        ("gtk_layer_set_anchor", 0x800, 3, 1),
        ("gtk_layer_set_keyboard_mode", 0x800, 0),
    ]
    assert shell.gtk_layer_set_keyboard_mode.argtypes == [
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    marshal = next(
        call for call in wl.calls if call[0] == "wl_proxy_marshal_flags"
    )
    assert value(marshal[1]) == 0x300
    assert value(marshal[2]) == 0
    assert value(marshal[4]) == 1
    assert value(marshal[5]) == 0
    assert value(marshal[6]) == 12
    assert marshal[7].value == INTERFACE.encode()
    assert value(marshal[8]) == 1
    assert marshal[9] is None


def test_attach_supports_legacy_keyboard_interactivity_and_constructor():
    shell = FakeLayerShell(keyboard_mode=False)
    wl = FakeWl(with_flags=False, registry_ptr=0x310)
    wl.wl_proxy_marshal_constructor.result = 0x710
    overlay = configured_overlay(
        wl, shell, registry_ptr=0x310
    )
    overlay.overlay_name = 8
    overlay.overlay_version = 2
    window = FakeWindow(address=0x810)

    with interface_symbols(("wl_surface_interface",)):
        overlay.attach(window)

    assert overlay.overlay_proxy == 0x710
    interactivity = next(
        call
        for call in shell.calls
        if call[0] == "gtk_layer_set_keyboard_interactivity"
    )
    assert interactivity == (
        "gtk_layer_set_keyboard_interactivity",
        0x810,
        0,
    )
    assert shell.gtk_layer_set_keyboard_interactivity.argtypes == [
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    marshal = next(
        call
        for call in wl.calls
        if call[0] == "wl_proxy_marshal_constructor"
    )
    assert value(marshal[1]) == 0x310
    assert value(marshal[2]) == 0
    assert value(marshal[4]) == 2
    assert value(marshal[5]) == 8
    assert marshal[6].value == INTERFACE.encode()
    assert value(marshal[7]) == 2
    assert marshal[8] is None


def test_map_event_binds_surface_and_flushes():
    wl = FakeWl(with_flags=True, registry_ptr=0x300)
    gdk_lib = FakeGdkLibrary(surface_ptr=0x900)
    overlay = configured_overlay(wl, FakeLayerShell(), gdk=gdk_lib)
    overlay.display_ptr = 0x110
    overlay.overlay_proxy = 0x700
    window = FakeWindow(address=0x810, gdk_window=Pointer(0x820))

    assert overlay._on_map_event(window, None) is False

    assert gdk_lib.calls == [
        ("gdk_wayland_window_get_wl_surface", 0x820)
    ]
    marshal = next(
        call for call in wl.calls if call[0] == "wl_proxy_marshal"
    )
    assert value(marshal[1]) == 0x700
    assert marshal[2] == 0
    assert value(marshal[3]) == 0x900
    flush = next(
        call for call in wl.calls if call[0] == "wl_display_flush"
    )
    assert value(flush[1]) == 0x110
    roundtrip = next(
        call for call in wl.calls if call[0] == "wl_display_roundtrip"
    )
    assert value(roundtrip[1]) == 0x110


@pytest.mark.parametrize(
    ("proxy", "gdk_window", "surface_ptr"),
    [
        (0x700, None, 0x900),
        (None, Pointer(0x820), 0x900),
        (0x700, Pointer(0x820), 0),
    ],
)
def test_map_event_ignores_incomplete_windows(
    proxy, gdk_window, surface_ptr
):
    wl = FakeWl(with_flags=True, registry_ptr=0x300)
    gdk_lib = FakeGdkLibrary(surface_ptr=surface_ptr)
    overlay = configured_overlay(wl, FakeLayerShell(), gdk=gdk_lib)
    overlay.display_ptr = 0x110
    overlay.overlay_proxy = proxy
    window = FakeWindow(address=0x810, gdk_window=gdk_window)

    assert overlay._on_map_event(window, None) is False
    assert wl.calls == []
    if gdk_window is not None and proxy is not None:
        assert gdk_lib.calls == [
            ("gdk_wayland_window_get_wl_surface", 0x820)
        ]
    else:
        assert gdk_lib.calls == []
