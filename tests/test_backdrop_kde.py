"""Tests for the KDE X11 and Wayland backdrop blur backends."""

import ctypes
from types import SimpleNamespace

import pytest

from viboard.platform import backdrop_kde as module
from viboard.platform.backdrop_kde import (
    BLUR_REGION_PROPERTY,
    WL_MARSHAL_FLAG_DESTROY,
    WaylandBackdropBlur,
    WlInterface,
    X11BackdropBlur,
    _gobject_pointer,
    _WaylandABI,
    create_kde_backdrop_blur,
)


def _capsule(pointer):
    pycapsule_new = ctypes.pythonapi.PyCapsule_New
    pycapsule_new.restype = ctypes.py_object
    pycapsule_new.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_void_p,
    ]
    return pycapsule_new(ctypes.c_void_p(pointer), None, None)


def _gobject(pointer):
    return SimpleNamespace(__gpointer__=_capsule(pointer))


_DEFAULT_DISPLAY = object()
_DEFAULT_WINDOW = object()


class FakeHost:
    def __init__(
        self,
        *,
        display=_DEFAULT_DISPLAY,
        window=_DEFAULT_WINDOW,
        visible=True,
        scale=1,
    ):
        self.display = display
        self.window = window
        self.visible = visible
        self.scale = scale
        self.visible_error = None
        self.display_error = None
        self.window_error = None
        self.scale_error = None
        self.redraw_error = None
        self.redraws = 0

    def get_display(self):
        if self.display_error is not None:
            raise self.display_error
        return self.display

    def get_window(self):
        if self.window_error is not None:
            raise self.window_error
        return self.window

    def get_visible(self):
        if self.visible_error is not None:
            raise self.visible_error
        return self.visible

    def queue_draw(self):
        if self.redraw_error is not None:
            raise self.redraw_error
        self.redraws += 1

    def get_scale_factor(self):
        if self.scale_error is not None:
            raise self.scale_error
        return self.scale


class FakeX11Connection:
    def __init__(self, open_result=True):
        self.open_result = open_result
        self.open_count = 0
        self.closed = False
        self.values_calls = []
        self.delete_calls = []
        self.set_result = True
        self.delete_result = True
        self.set_error = None
        self.delete_error = None

    def open(self):
        self.open_count += 1
        return self.open_result

    def close(self):
        self.closed = True

    def set_window_property_values(self, window, name, values):
        if self.set_error is not None:
            raise self.set_error
        self.values_calls.append((window, name, list(values)))
        return self.set_result

    def delete_window_property(self, window, name):
        if self.delete_error is not None:
            raise self.delete_error
        self.delete_calls.append((window, name))
        return self.delete_result


def test_gobject_pointer_handles_capsules_and_missing_pointers():
    assert _gobject_pointer(_gobject(0x1234)) == 0x1234
    assert _gobject_pointer(object()) is None
    assert _gobject_pointer(SimpleNamespace(__gpointer__=object())) is None


def test_x11_backdrop_scales_region_clears_and_closes():
    host = FakeHost(scale=2)
    connection = FakeX11Connection()
    backend = X11BackdropBlur(host, connection=connection, xid=0x55)

    assert backend.set_region(
        [
            (1, 2, 3, 4),
            (0, 0, 0, 5),
            (5, 5, -1, 2),
            (0.4, 1.6, 10, 20),
        ]
    ) is True
    assert connection.values_calls == [
        (
            0x55,
            BLUR_REGION_PROPERTY,
            [2, 4, 6, 8, 1, 3, 20, 40],
        )
    ]
    assert backend.clear() is True
    assert connection.delete_calls == [(0x55, BLUR_REGION_PROPERTY)]

    backend.close()
    assert connection.closed is True
    assert connection.delete_calls == [
        (0x55, BLUR_REGION_PROPERTY),
        (0x55, BLUR_REGION_PROPERTY),
    ]
    # Repeated close is a no-op and clear without a connection succeeds.
    backend.close()
    assert backend.clear() is True
    assert connection.delete_calls == [
        (0x55, BLUR_REGION_PROPERTY),
        (0x55, BLUR_REGION_PROPERTY),
    ]


def test_x11_backdrop_falls_back_to_scale_one_and_clears_empty_regions():
    host = FakeHost(scale=0)
    connection = FakeX11Connection()
    backend = X11BackdropBlur(host, connection=connection, xid=9)

    assert backend.set_region([(1, 2, 3, 4)]) is True
    assert connection.values_calls[-1] == (
        9,
        BLUR_REGION_PROPERTY,
        [1, 2, 3, 4],
    )

    connection.values_calls.clear()
    assert backend.set_region([(0, 0, 0, 4), (1, 1, -3, 5)]) is True
    assert connection.values_calls == []
    assert connection.delete_calls == [(9, BLUR_REGION_PROPERTY)]

    host.scale_error = ValueError("bad scale")
    assert backend.set_region([(2, 3, 4, 5)]) is True
    assert connection.values_calls == [
        (9, BLUR_REGION_PROPERTY, [2, 3, 4, 5])
    ]


def test_x11_backdrop_ensure_discovers_xid_and_opens_connection():
    connection = FakeX11Connection()
    seen_windows = []

    def xid_getter(window):
        seen_windows.append(window)
        return 0xABC

    gdk_window = object()
    host = SimpleNamespace(get_window=lambda: gdk_window)
    backend = X11BackdropBlur(
        host,
        connection_factory=lambda: connection,
        xid_getter=xid_getter,
    )

    assert backend.set_region([(0, 0, 10, 20)]) is True
    assert seen_windows == [gdk_window]
    assert connection.open_count == 1
    assert connection.values_calls == [
        (0xABC, BLUR_REGION_PROPERTY, [0, 0, 10, 20])
    ]


def test_x11_backdrop_ensure_failure_paths():
    connection = FakeX11Connection()
    backend = X11BackdropBlur(
        SimpleNamespace(get_window=lambda: None),
        connection_factory=lambda: connection,
    )
    assert backend.set_region([(0, 0, 1, 1)]) is False
    assert connection.open_count == 0
    assert backend.clear() is True

    failing_getter_opened = []

    def bad_xid(_window):
        raise ValueError("not an X11 window")

    def factory():
        failing_getter_opened.append(True)
        return connection

    backend = X11BackdropBlur(
        SimpleNamespace(get_window=lambda: object()),
        connection_factory=factory,
        xid_getter=bad_xid,
    )
    assert backend.set_region([(0, 0, 1, 1)]) is False
    assert failing_getter_opened == []

    closed_connection = FakeX11Connection(open_result=False)
    backend = X11BackdropBlur(
        SimpleNamespace(get_window=lambda: object()),
        connection_factory=lambda: closed_connection,
        xid_getter=lambda _window: 0x44,
    )
    assert backend.set_region([(0, 0, 1, 1)]) is False
    assert closed_connection.open_count == 1
    assert closed_connection.values_calls == []

    # The default discovery path imports GdkX11 and reports conversion
    # failures as an unavailable window instead of raising.
    default_backend = X11BackdropBlur(
        SimpleNamespace(get_window=lambda: object())
    )
    assert default_backend.set_region([(0, 0, 1, 1)]) is False


class FakeWaylandLib:
    def __init__(
        self,
        globals_=None,
        *,
        create_queue="queue",
        add_listener_result=0,
        roundtrip_result=0,
    ):
        if globals_ is None:
            globals_ = [
                (1, b"org_kde_kwin_blur_manager", 3),
                (2, b"wl_compositor", 7),
            ]
        self.globals = list(globals_)
        self.create_queue_result = create_queue
        self.add_listener_result = add_listener_result
        self.roundtrip_result = roundtrip_result
        self.roundtrip_error = None
        self.flush_error = None
        self.queue_destroy_error = None
        self.destroy_errors = set()
        self.versions = {}
        self.create_queue_calls = []
        self.set_queue_calls = []
        self.add_listener_calls = []
        self.roundtrip_calls = []
        self.destroyed = []
        self.queues_destroyed = []
        self.flush_calls = []

    def wl_display_create_queue(self, display):
        self.create_queue_calls.append(display)
        return self.create_queue_result

    def wl_proxy_set_queue(self, proxy, queue):
        self.set_queue_calls.append((proxy, queue))
        return 0

    def wl_proxy_add_listener(self, proxy, listener_ptr, data):
        self.add_listener_calls.append((proxy, data))
        if self.add_listener_result != 0:
            return self.add_listener_result
        listener = ctypes.cast(
            listener_ptr, ctypes.POINTER(_RegistryListener)
        ).contents
        global_cb = _GLOBAL_CALLBACK(listener.global_cb)
        remove_cb = _REMOVE_CALLBACK(listener.global_remove_cb)
        for name, interface, version in self.globals:
            global_cb(None, 0, name, interface, version)
        remove_cb(None, 0, 999)
        return 0

    def wl_display_roundtrip_queue(self, display, queue):
        self.roundtrip_calls.append((display, queue))
        if self.roundtrip_error is not None:
            raise self.roundtrip_error
        return self.roundtrip_result

    def wl_proxy_destroy(self, proxy):
        self.destroyed.append(proxy)
        if proxy in self.destroy_errors:
            raise RuntimeError(f"destroy failed: {proxy}")

    def wl_event_queue_destroy(self, queue):
        self.queues_destroyed.append(queue)
        if self.queue_destroy_error is not None:
            raise self.queue_destroy_error

    def wl_proxy_get_version(self, proxy):
        return self.versions.get(proxy, 1)

    def wl_display_flush(self, display):
        self.flush_calls.append(display)
        if self.flush_error is not None:
            raise self.flush_error


class _RegistryListener(ctypes.Structure):
    _fields_ = [
        ("global_cb", ctypes.c_void_p),
        ("global_remove_cb", ctypes.c_void_p),
    ]


_GLOBAL_CALLBACK = ctypes.CFUNCTYPE(
    None,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.c_char_p,
    ctypes.c_uint32,
)
_REMOVE_CALLBACK = ctypes.CFUNCTYPE(
    None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32
)


class FakeAbi:
    def __init__(self, lib=None, handler=None):
        self.lib = lib or FakeWaylandLib()
        self.handler = handler
        self.calls = []
        self.flush_calls = []
        self.flush_error = None
        self.manager_interface = WlInterface()
        self.blur_interface = WlInterface()
        self.wl_registry_interface = 100
        self.wl_compositor_interface = 101
        self.wl_region_interface = 102
        self.bound_count = 0

    def marshal(
        self,
        proxy,
        opcode,
        interface,
        version,
        flags=0,
        args=(),
    ):
        args = list(args)
        self.calls.append((proxy, opcode, interface, version, flags, args))
        if self.handler is not None:
            return self.handler(
                proxy, opcode, interface, version, flags, args, self
            )
        return self._default_marshal(proxy, opcode)

    def _default_marshal(self, proxy, opcode):
        if proxy == "display" and opcode == 1:
            return "registry"
        if proxy == "registry" and opcode == 0:
            result = "manager" if self.bound_count == 0 else "compositor"
            self.bound_count += 1
            return result
        if proxy == "manager" and opcode == 0:
            return "blur"
        if proxy == "compositor" and opcode == 1:
            return "region"
        return 999

    def flush(self, display):
        self.flush_calls.append(display)
        if self.flush_error is not None:
            raise self.flush_error


class FakeGdkWayland:
    def __init__(self, wl_display=333, wl_surface=444):
        self.wl_display = wl_display
        self.wl_surface = wl_surface
        self.display_args = []
        self.surface_args = []

    def gdk_wayland_display_get_wl_display(self, pointer):
        self.display_args.append(pointer)
        return self.wl_display

    def gdk_wayland_window_get_wl_surface(self, pointer):
        self.surface_args.append(pointer)
        return self.wl_surface


def _calls(abi, proxy, opcode):
    return [
        call
        for call in abi.calls
        if call[0] == proxy and call[1] == opcode
    ]


def test_wayland_get_pointers_uses_gdk_wayland_getters():
    gdk = FakeGdkWayland()
    display_obj = _gobject(111)
    window_obj = _gobject(222)
    host = FakeHost(display=display_obj, window=window_obj)
    abi = FakeAbi()
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        gdk=gdk,
        manager="manager",
    )

    assert backend.set_region([(1, 2, 3, 4)]) is True
    assert gdk.display_args == [111]
    assert gdk.surface_args == [222]
    create = _calls(abi, "manager", 0)[0]
    assert create[5] == [("o", None), 444]
    assert abi.flush_calls == [333]
    assert backend.surface_proxy == 444


@pytest.mark.parametrize(
    "host_kwargs, gdk, pointer_getter",
    [
        ({"display": None}, FakeGdkWayland(), None),
        ({"window": None}, FakeGdkWayland(), None),
        ({}, None, None),
        ({}, FakeGdkWayland(), None),
        (
            {"display": object(), "window": _gobject(222)},
            FakeGdkWayland(),
            None,
        ),
        (
            {"display": _gobject(111), "window": object()},
            FakeGdkWayland(),
            None,
        ),
        (
            {"display": _gobject(111), "window": _gobject(222)},
            FakeGdkWayland(wl_display=0),
            None,
        ),
        (
            {"display": _gobject(111), "window": _gobject(222)},
            FakeGdkWayland(wl_surface=0),
            None,
        ),
        ({}, None, lambda: (None, None)),
    ],
    ids=[
        "no-display",
        "no-window",
        "no-gdk",
        "missing-capsules",
        "display-without-capsule",
        "window-without-capsule",
        "no-wl-display",
        "no-wl-surface",
        "pointer-getter-none",
    ],
)
def test_wayland_get_pointers_missing_dependencies_fail(
    host_kwargs, gdk, pointer_getter
):
    host = FakeHost(**host_kwargs)
    abi = FakeAbi()
    kwargs = {"abi": abi}
    if gdk is not None:
        kwargs["gdk"] = gdk
    if pointer_getter is not None:
        kwargs["pointer_getter"] = pointer_getter
    backend = WaylandBackdropBlur(host, manager="manager", **kwargs)

    assert backend.set_region([(0, 0, 10, 10)]) is False
    assert backend.blur_proxy is None
    assert abi.calls == []


def test_wayland_full_init_and_region_lifecycle():
    lib = FakeWaylandLib(
        globals_=[
            (3, b"\xff", 1),
            (5, b"org_kde_kwin_blur_manager", 3),
            (9, b"wl_compositor", 9),
        ]
    )
    lib.versions = {"region": 3, "surface": 4}
    abi = FakeAbi(lib)
    host = FakeHost(visible=True)
    state = {"surface": "surface"}
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        gdk=object(),
        pointer_getter=lambda: ("display", state["surface"]),
    )

    assert backend.set_region(
        [(1, 2, 3, 4), (0, 0, 0, 9), (5, 5, -1, 2)]
    ) is True
    assert backend.blur_proxy == "blur"
    assert backend.surface_proxy == "surface"
    assert lib.create_queue_calls == ["display"]
    assert lib.set_queue_calls == [("registry", "queue")]
    assert lib.add_listener_calls == [("registry", None)]
    assert lib.roundtrip_calls == [("display", "queue")]
    assert lib.destroyed == ["registry"]
    assert lib.queues_destroyed == []
    assert abi.flush_calls == ["display"]
    assert host.redraws == 1
    assert abi.calls == [
        (
            "display",
            1,
            abi.wl_registry_interface,
            1,
            0,
            [("o", None)],
        ),
        (
            "registry",
            0,
            ctypes.addressof(abi.manager_interface),
            1,
            0,
            [
                ("u", 5),
                ("s", b"org_kde_kwin_blur_manager"),
                ("u", 1),
                ("o", None),
            ],
        ),
        (
            "registry",
            0,
            abi.wl_compositor_interface,
            1,
            0,
            [
                ("u", 9),
                ("s", b"wl_compositor"),
                ("u", 4),
                ("o", None),
            ],
        ),
        (
            "manager",
            0,
            ctypes.addressof(abi.blur_interface),
            1,
            0,
            [("o", None), "surface"],
        ),
        (
            "compositor",
            1,
            abi.wl_region_interface,
            4,
            0,
            [("o", None)],
        ),
        (
            "region",
            1,
            None,
            3,
            0,
            [("i", 1), ("i", 2), ("i", 3), ("i", 4)],
        ),
        ("blur", 1, None, 1, 0, ["region"]),
        ("region", 0, None, 3, WL_MARSHAL_FLAG_DESTROY, []),
        ("blur", 0, None, 1, 0, []),
        ("surface", 6, None, 4, 0, []),
    ]

    call_count = len(abi.calls)
    flush_count = len(abi.flush_calls)
    assert backend.set_region(
        [(1, 2, 3, 4), (0, 0, 0, 99)]
    ) is True
    assert len(abi.calls) == call_count
    assert len(abi.flush_calls) == flush_count

    # Changing the region recreates the blur object after unsetting the old
    # association on the current surface.
    abi.calls.clear()
    assert backend.set_region([(10, 20, 30, 40)]) is True
    assert _calls(abi, "manager", 1)[0][5] == ["surface"]
    assert _calls(abi, "blur", 2)[0][4] == WL_MARSHAL_FLAG_DESTROY
    create_calls = _calls(abi, "manager", 0)
    assert create_calls[0][5] == [("o", None), "surface"]
    assert ("surface", 6, None, 4, 0, []) in abi.calls

    # Changing only the surface also recreates the blur on the new surface.
    abi.calls.clear()
    state["surface"] = "surface2"
    assert backend.set_region([(10, 20, 30, 40)]) is True
    assert _calls(abi, "manager", 1)[0][5] == ["surface"]
    assert _calls(abi, "manager", 0)[0][5] == [("o", None), "surface2"]
    assert ("surface2", 6, None, 1, 0, []) in abi.calls
    assert backend.surface_proxy == "surface2"

    # Clearing unsets the blur on the active surface, releases it and commits.
    abi.calls.clear()
    host.redraws = 0
    abi.flush_calls.clear()
    assert backend.clear() is True
    assert _calls(abi, "manager", 1)[0][5] == ["surface2"]
    assert _calls(abi, "blur", 2)[0][4] == WL_MARSHAL_FLAG_DESTROY
    assert ("surface2", 6, None, 1, 0, []) in abi.calls
    assert host.redraws == 1
    assert abi.flush_calls == ["display"]
    assert backend.blur_proxy is None
    assert backend.surface_proxy is None

    # Suspend releases the blur without unsets, commits or redraws.
    assert backend.set_region([(1, 2, 3, 4)]) is True
    abi.calls.clear()
    host.redraws = 0
    backend.suspend()
    assert _calls(abi, "manager", 1) == []
    assert _calls(abi, "surface", 6) == []
    assert _calls(abi, "blur", 2)
    assert not _calls(abi, "blur", 0)
    assert host.redraws == 0
    assert backend.blur_proxy is None
    assert backend.surface_proxy is None

    # Close clears, destroys Wayland proxies and the queue, then resets state.
    assert backend.set_region([(1, 2, 3, 4)]) is True
    backend.close()
    assert backend.blur_proxy is None
    assert backend.surface_proxy is None
    assert lib.destroyed == ["registry", "manager", "compositor"]
    assert lib.queues_destroyed == ["queue"]
    destroyed_count = len(lib.destroyed)
    queues_count = len(lib.queues_destroyed)
    backend.close()
    assert len(lib.destroyed) == destroyed_count
    assert len(lib.queues_destroyed) == queues_count


@pytest.mark.parametrize(
    "case",
    [
        "display",
        "queue",
        "registry",
        "listener",
        "roundtrip",
        "missing-manager",
        "missing-compositor",
        "manager-bind",
        "compositor-bind",
    ],
)
def test_wayland_init_failures_clean_up_and_do_not_retry(case):
    lib = FakeWaylandLib()
    abi = FakeAbi(lib)
    pointer_calls = []

    def pointer_getter():
        pointer_calls.append(True)
        if case == "display":
            return None, None
        return "display", "surface"

    if case == "queue":
        lib.create_queue_result = 0
    elif case == "registry":
        abi.handler = lambda proxy, opcode, *_args: (
            0 if (proxy == "display" and opcode == 1) else 999
        )
    elif case == "listener":
        lib.add_listener_result = -1
    elif case == "roundtrip":
        lib.roundtrip_result = -1
    elif case == "missing-manager":
        lib.globals = [(2, b"wl_compositor", 3)]
    elif case == "missing-compositor":
        lib.globals = [(1, b"org_kde_kwin_blur_manager", 3)]
    elif case == "manager-bind":
        abi.handler = lambda proxy, opcode, *_args: (
            "registry" if proxy == "display" else 0
        )
    elif case == "compositor-bind":

        def handler(proxy, opcode, _interface, _version, _flags, args, _abi):
            if proxy == "display" and opcode == 1:
                return "registry"
            if proxy == "registry" and opcode == 0:
                if b"org_kde_kwin_blur_manager" in args:
                    return "manager"
                return 0
            return 999

        abi.handler = handler

    host = FakeHost(visible=True)
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        gdk=object(),
        pointer_getter=pointer_getter,
    )

    assert backend.set_region([(1, 2, 3, 4)]) is False
    assert backend.blur_proxy is None
    assert backend.surface_proxy is None
    calls_after_failure = len(abi.calls)
    pointer_calls_after_failure = len(pointer_calls)
    assert backend.set_region([(1, 2, 3, 4)]) is False
    assert len(abi.calls) == calls_after_failure
    assert len(pointer_calls) == pointer_calls_after_failure

    if case == "display":
        assert lib.create_queue_calls == []
        assert lib.destroyed == []
        assert lib.queues_destroyed == []
    elif case == "queue":
        assert lib.add_listener_calls == []
        assert lib.destroyed == []
        assert lib.queues_destroyed == []
    elif case == "registry":
        assert lib.add_listener_calls == []
        assert lib.destroyed == []
        assert lib.queues_destroyed == ["queue"]
    else:
        assert lib.destroyed == ["registry"]
        assert lib.queues_destroyed == ["queue"]


def test_wayland_init_shortcut_with_injected_manager():
    lib = FakeWaylandLib()
    abi = FakeAbi(lib)
    backend = WaylandBackdropBlur(
        FakeHost(visible=True),
        abi=abi,
        manager="manager",
        compositor="compositor",
        display="display",
        surface="surface",
        pointer_getter=lambda: ("display", "surface"),
    )

    assert backend.set_region([(1, 2, 3, 4)]) is True
    assert lib.create_queue_calls == []
    assert lib.add_listener_calls == []
    assert _calls(abi, "manager", 0)[0][5] == [("o", None), "surface"]


def test_wayland_set_region_rejects_missing_abi_or_surface():
    abi = FakeAbi()
    backend = WaylandBackdropBlur(
        FakeHost(),
        abi=None,
        manager="manager",
        pointer_getter=lambda: ("display", "surface"),
    )
    assert backend.set_region([(0, 0, 4, 4)]) is False
    assert backend.blur_proxy is None

    backend = WaylandBackdropBlur(
        FakeHost(),
        abi=abi,
        manager="manager",
        pointer_getter=lambda: (None, None),
    )
    assert backend.set_region([(0, 0, 4, 4)]) is False
    assert abi.calls == []


def test_wayland_set_region_creation_failures():
    host = FakeHost(visible=True)

    def fail_blur(proxy, opcode, *_args):
        if proxy == "manager" and opcode == 0:
            return 0
        return 999

    abi = FakeAbi(handler=fail_blur)
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        manager="manager",
        compositor="compositor",
        pointer_getter=lambda: ("display", "surface"),
    )
    assert backend.set_region([(0, 0, 4, 4)]) is False
    assert backend.blur_proxy is None
    assert _calls(abi, "compositor", 1) == []

    def fail_region(proxy, opcode, *_args):
        if proxy == "manager" and opcode == 0:
            return "blur"
        if proxy == "compositor" and opcode == 1:
            return 0
        return 999

    abi = FakeAbi(handler=fail_region)
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        manager="manager",
        compositor="compositor",
        pointer_getter=lambda: ("display", "surface"),
    )
    assert backend.set_region([(0, 0, 4, 4)]) is False
    assert backend.blur_proxy == "blur"
    assert _calls(abi, "blur", 1) == []


def test_wayland_replaces_blur_without_manager_unset_when_manager_missing():
    def handler(proxy, opcode, *_args):
        if proxy == "" and opcode == 0:
            return "blur"
        if proxy == "compositor" and opcode == 1:
            return "region"
        return 999

    abi = FakeAbi(handler=handler)
    backend = WaylandBackdropBlur(
        FakeHost(visible=True),
        abi=abi,
        manager="",
        compositor="compositor",
        display="display",
        surface="surface",
        pointer_getter=lambda: ("display", "surface"),
    )
    assert backend.set_region([(1, 2, 3, 4)]) is True
    abi.calls.clear()
    assert backend.set_region([(5, 6, 7, 8)]) is True
    assert _calls(abi, "manager", 1) == []
    assert backend.blur_proxy == "blur"

    abi.calls.clear()
    assert backend.clear() is True
    assert _calls(abi, "manager", 1) == []
    assert _calls(abi, "blur", 2)
    assert _calls(abi, "surface", 6)


def test_wayland_clear_without_blur_only_flushes():
    abi = FakeAbi()
    backend = WaylandBackdropBlur(
        FakeHost(visible=True),
        abi=abi,
        display="display",
        manager="manager",
        pointer_getter=lambda: ("display", "surface"),
    )
    assert backend.clear() is True
    assert abi.calls == []
    assert abi.flush_calls == ["display"]


def test_wayland_clear_handles_hidden_or_failing_surface_queries():
    host = FakeHost(visible=True)
    abi = FakeAbi()
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        manager="manager",
        compositor="compositor",
        display="display",
        pointer_getter=lambda: ("display", "surface"),
    )
    assert backend.set_region([(1, 2, 3, 4)]) is True
    host.visible = False
    abi.calls.clear()
    host.redraws = 0

    assert backend.clear() is True
    assert _calls(abi, "manager", 1) == []
    assert _calls(abi, "surface", 6) == []
    assert _calls(abi, "blur", 2)
    assert host.redraws == 0
    assert backend.blur_proxy is None

    host.visible = True
    host.visible_error = RuntimeError("cannot query visibility")
    assert backend.set_region([(1, 2, 3, 4)]) is True
    abi.calls.clear()
    host.redraws = 0
    assert backend.clear() is True
    assert _calls(abi, "manager", 1) == []
    assert _calls(abi, "surface", 6) == []
    assert _calls(abi, "blur", 2)
    assert host.redraws == 0
    assert backend.blur_proxy is None


def test_wayland_redraw_and_release_failures_are_swallowed():
    host = FakeHost(visible=True)
    abi = FakeAbi()
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        manager="manager",
        compositor="compositor",
        display="display",
        pointer_getter=lambda: ("display", "surface"),
    )
    host.redraw_error = RuntimeError("redraw failed")
    assert backend.set_region([(1, 2, 3, 4)]) is True
    assert backend.blur_proxy == "blur"

    def fail_marshal(*_args):
        raise RuntimeError("marshal failed")

    abi.handler = fail_marshal
    abi.flush_calls.clear()
    backend.suspend()
    assert backend.blur_proxy is None
    assert backend.surface_proxy is None
    assert abi.flush_calls == ["display"]


def test_wayland_close_swallows_cleanup_errors():
    lib = FakeWaylandLib()
    abi = FakeAbi(lib)
    host = FakeHost(visible=True)
    backend = WaylandBackdropBlur(
        host,
        abi=abi,
        gdk=object(),
        pointer_getter=lambda: ("display", "surface"),
    )
    assert backend.set_region([(1, 2, 3, 4)]) is True

    abi.flush_error = RuntimeError("flush failed")
    lib.destroy_errors = {"manager", "compositor"}
    lib.queue_destroy_error = RuntimeError("queue destroy failed")
    backend.close()

    assert backend.blur_proxy is None
    assert backend.surface_proxy is None
    assert lib.destroyed == ["registry", "manager", "compositor"]
    assert lib.queues_destroyed == ["queue"]


def test_wayland_backend_without_abi_is_passive():
    backend = WaylandBackdropBlur(FakeHost())
    assert backend.clear() is True
    backend.close()
    assert backend.close() is None
    assert backend.blur_proxy is None
    assert backend.surface_proxy is None


def test_wayland_abi_marshal_encodes_arguments_and_flush_is_safe():
    abi = _WaylandABI()

    class Lib:
        def __init__(self):
            self.calls = []
            self.flush_error = None

        def wl_proxy_marshal_array_flags(
            self, proxy, opcode, interface, version, flags, array
        ):
            self.calls.append(
                (proxy, opcode, interface, version, flags, array)
            )
            return None if proxy == "none" else 1234

        def wl_display_flush(self, display):
            self.calls.append(("flush", display))
            if self.flush_error is not None:
                raise self.flush_error

    lib = Lib()
    abi.lib = lib
    assert abi.marshal(
        "proxy",
        7,
        111,
        3,
        flags=1,
        args=[
            ("u", 5),
            ("s", b"abc"),
            ("i", -2),
            ("o", 999),
            42,
        ],
    ) == 1234
    call = lib.calls[-1]
    assert call[:5] == ("proxy", 7, 111, 3, 1)
    array = call[5]
    assert array[0].u == 5
    assert array[1].s == b"abc"
    assert array[2].i == -2
    assert array[3].o == 999
    assert array[4].o == 42
    assert abi.marshal("none", 1, None, 1) == 0

    abi.flush(44)
    assert lib.calls[-1] == ("flush", 44)
    lib.flush_error = RuntimeError("flush failed")
    abi.flush(44)


def test_lazy_wayland_and_gdk_libraries_are_cached():
    abi = module._wayland_abi()
    gdk = module._gdk_library()
    assert module._wayland_abi() is abi
    assert module._gdk_library() is gdk
    assert hasattr(gdk, "gdk_wayland_display_get_wl_display")


def test_create_kde_backdrop_blur_returns_none_for_unknown_displays():
    class CustomDisplay:
        pass

    assert create_kde_backdrop_blur(object()) is None
    assert (
        create_kde_backdrop_blur(
            SimpleNamespace(get_display=lambda: None)
        )
        is None
    )
    assert (
        create_kde_backdrop_blur(
            SimpleNamespace(get_display=CustomDisplay)
        )
        is None
    )
