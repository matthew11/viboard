"""KWin backdrop blur backends (X11 property and Wayland protocol)."""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
from collections.abc import Sequence
from typing import Any

from ..gtk import GLib
from .backdrop import BackdropBackend
from .panel_x11 import X11DisplayConnection

logger = logging.getLogger(__name__)

_BOUNDARY_ERRORS = (
    GLib.Error,
    OSError,
    RuntimeError,
    ValueError,
    TypeError,
    AttributeError,
    KeyError,
    IndexError,
    ctypes.ArgumentError,
)


BLUR_REGION_PROPERTY = "_KDE_NET_WM_BLUR_BEHIND_REGION"
WL_MARSHAL_FLAG_DESTROY = 1


def _gobject_pointer(obj: Any) -> int | None:
    """Return the underlying C pointer of a PyGObject wrapper."""
    capsule = getattr(obj, "__gpointer__", None)
    if capsule is None:
        return None
    try:
        pycapsule_get_pointer = ctypes.pythonapi.PyCapsule_GetPointer
        pycapsule_get_pointer.restype = ctypes.c_void_p
        pycapsule_get_pointer.argtypes = [
            ctypes.py_object,
            ctypes.c_char_p,
        ]
        return pycapsule_get_pointer(capsule, None)
    except _BOUNDARY_ERRORS:
        logger.debug("Recovered from error in _gobject_pointer", exc_info=True)
        return None


class X11BackdropBlur(BackdropBackend):
    """Set the KWin blur-behind region property on an X11 window."""

    def __init__(
        self,
        host: Any,
        *,
        connection: Any = None,
        xid: int | None = None,
        connection_factory: Any = None,
        xid_getter: Any = None,
    ) -> None:
        self.host = host
        self._connection: X11DisplayConnection | None = connection
        self._xid: int | None = xid
        self._connection_factory = connection_factory or X11DisplayConnection
        self._xid_getter = xid_getter

    def _ensure(self) -> bool:
        if self._xid is not None and self._connection is not None:
            return True
        gdk_window = self.host.get_window()
        if gdk_window is None:
            return False
        try:
            if self._xid_getter is not None:
                xid = int(self._xid_getter(gdk_window))
            else:
                import gi

                gi.require_version("GdkX11", "3.0")
                from gi.repository import GdkX11

                xid = int(GdkX11.X11Window.get_xid(gdk_window))
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in X11BackdropBlur._ensure", exc_info=True)
            return False
        connection = self._connection_factory()
        if not connection.open():
            return False
        self._connection = connection
        self._xid = xid
        return True

    def set_region(
        self, rects: Sequence[tuple[int, int, int, int]]
    ) -> bool:
        if not self._ensure():
            return False
        connection = self._connection
        xid = self._xid
        if connection is None or xid is None:
            return False
        try:
            scale = max(1, int(self.host.get_scale_factor()))
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in X11BackdropBlur.set_region", exc_info=True)
            scale = 1
        values = []
        for x, y, width, height in rects:
            if width <= 0 or height <= 0:
                continue
            values.extend(
                [
                    int(round(x * scale)),
                    int(round(y * scale)),
                    int(round(width * scale)),
                    int(round(height * scale)),
                ]
            )
        if not values:
            return self.clear()
        return connection.set_window_property_values(
            xid, BLUR_REGION_PROPERTY, values
        )

    def clear(self) -> bool:
        if self._connection is None or self._xid is None:
            return True
        return self._connection.delete_window_property(
            self._xid, BLUR_REGION_PROPERTY
        )

    def close(self) -> None:
        if self._connection is not None:
            try:
                self.clear()
            finally:
                self._connection.close()
        self._connection = None
        self._xid = None


class _WlMessage(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("signature", ctypes.c_char_p),
        ("types", ctypes.POINTER(ctypes.c_void_p)),
    ]


class _WlInterface(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("version", ctypes.c_int),
        ("method_count", ctypes.c_int),
        ("methods", ctypes.POINTER(_WlMessage)),
        ("event_count", ctypes.c_int),
        ("events", ctypes.POINTER(_WlMessage)),
    ]


WlInterface = _WlInterface


class _WlArgument(ctypes.Union):
    _fields_ = [
        ("i", ctypes.c_int32),
        ("u", ctypes.c_uint32),
        ("f", ctypes.c_int32),
        ("s", ctypes.c_char_p),
        ("o", ctypes.c_void_p),
        ("n", ctypes.c_uint32),
        ("a", ctypes.c_void_p),
        ("h", ctypes.c_int32),
    ]


class _WlRegistryListener(ctypes.Structure):
    _fields_ = [
        ("global_cb", ctypes.c_void_p),
        ("global_remove_cb", ctypes.c_void_p),
    ]


def _symbol_address(lib: Any, name: str) -> int:
    return ctypes.addressof(ctypes.c_char.in_dll(lib, name))


class _WaylandABI:
    def __init__(self) -> None:
        name = ctypes.util.find_library("wayland-client") or "libwayland-client.so.0"
        self.lib = ctypes.CDLL(name)
        self.lib.wl_proxy_marshal_array_flags.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.POINTER(_WlArgument),
        ]
        self.lib.wl_proxy_marshal_array_flags.restype = ctypes.c_void_p
        self.lib.wl_proxy_get_version.argtypes = [ctypes.c_void_p]
        self.lib.wl_proxy_get_version.restype = ctypes.c_uint32
        self.lib.wl_proxy_destroy.argtypes = [ctypes.c_void_p]
        self.lib.wl_proxy_destroy.restype = None
        self.lib.wl_proxy_set_queue.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self.lib.wl_proxy_set_queue.restype = ctypes.c_int
        self.lib.wl_proxy_add_listener.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self.lib.wl_proxy_add_listener.restype = ctypes.c_int
        self.lib.wl_display_create_queue.argtypes = [ctypes.c_void_p]
        self.lib.wl_display_create_queue.restype = ctypes.c_void_p
        self.lib.wl_event_queue_destroy.argtypes = [ctypes.c_void_p]
        self.lib.wl_event_queue_destroy.restype = None
        self.lib.wl_display_roundtrip_queue.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self.lib.wl_display_roundtrip_queue.restype = ctypes.c_int
        self.lib.wl_display_flush.argtypes = [ctypes.c_void_p]
        self.lib.wl_display_flush.restype = ctypes.c_int

        self.wl_display_interface = _symbol_address(
            self.lib, "wl_display_interface"
        )
        self.wl_registry_interface = _symbol_address(
            self.lib, "wl_registry_interface"
        )
        self.wl_compositor_interface = _symbol_address(
            self.lib, "wl_compositor_interface"
        )
        self.wl_region_interface = _symbol_address(
            self.lib, "wl_region_interface"
        )
        self.wl_surface_interface = _symbol_address(
            self.lib, "wl_surface_interface"
        )
        self._keep = []
        self.blur_interface = self._make_interface(
            "org_kde_kwin_blur",
            1,
            [
                ("commit", "", []),
                ("set_region", "?o", [self.wl_region_interface]),
                ("release", "", []),
            ],
        )
        self.manager_interface = self._make_interface(
            "org_kde_kwin_blur_manager",
            1,
            [
                (
                    "create",
                    "no",
                    [
                        ctypes.addressof(self.blur_interface),
                        self.wl_surface_interface,
                    ],
                ),
                ("unset", "o", [self.wl_surface_interface]),
            ],
        )
        # The manager interface was built before its own address was known;
        # no message references the manager itself, so this is fine.
        self._keep.extend(
            [self.blur_interface, self.manager_interface]
        )

    def _make_interface(
        self,
        name: str,
        version: int,
        methods: Sequence[tuple[str, str, Sequence[int]]],
    ) -> Any:
        messages = (_WlMessage * len(methods))()
        method_arrays = []
        name_bytes = name.encode("ascii")
        self._keep.append(name_bytes)
        for index, (method_name, signature, type_addresses) in enumerate(methods):
            types_array = None
            if type_addresses:
                types_array = (ctypes.c_void_p * len(type_addresses))(
                    *[int(address) for address in type_addresses]
                )
                method_arrays.append(types_array)
            method_name_bytes = method_name.encode("ascii")
            signature_bytes = signature.encode("ascii")
            self._keep.extend([method_name_bytes, signature_bytes])
            messages[index] = _WlMessage(
                method_name_bytes,
                signature_bytes,
                types_array,
            )
        self._keep.extend(method_arrays)
        self._keep.append(messages)
        return _WlInterface(
            name_bytes,
            version,
            len(methods),
            messages,
            0,
            None,
        )

    def marshal(
        self,
        proxy: Any,
        opcode: int,
        interface: Any,
        version: int,
        flags: int = 0,
        args: Sequence[Any] = (),
    ) -> int:
        array = (_WlArgument * max(1, len(args)))()
        for index, value in enumerate(args):
            if isinstance(value, tuple):
                kind, item = value
                setattr(array[index], kind, item)
            else:
                array[index].o = value
        result = self.lib.wl_proxy_marshal_array_flags(
            proxy,
            opcode,
            interface,
            version,
            flags,
            array,
        )
        return int(result or 0)

    def flush(self, display: Any) -> None:
        try:
            self.lib.wl_display_flush(display)
        except _BOUNDARY_ERRORS:
            logger.debug("Wayland display flush failed", exc_info=True)


_ABI = None
_GDK = None


def _wayland_abi() -> _WaylandABI:
    global _ABI
    if _ABI is None:
        _ABI = _WaylandABI()
    return _ABI


def _gdk_library() -> Any:
    global _GDK
    if _GDK is None:
        name = ctypes.util.find_library("gdk-3") or "libgdk-3.so.0"
        lib = ctypes.CDLL(name)
        lib.gdk_wayland_display_get_wl_display.argtypes = [ctypes.c_void_p]
        lib.gdk_wayland_display_get_wl_display.restype = ctypes.c_void_p
        lib.gdk_wayland_window_get_wl_surface.argtypes = [ctypes.c_void_p]
        lib.gdk_wayland_window_get_wl_surface.restype = ctypes.c_void_p
        _GDK = lib
    return _GDK


class WaylandBackdropBlur(BackdropBackend):
    """Request KWin blur behind a native Wayland surface."""

    def __init__(
        self,
        host: Any,
        *,
        abi: Any = None,
        gdk: Any = None,
        display: Any = None,
        queue: Any = None,
        manager: Any = None,
        compositor: Any = None,
        compositor_version: int = 1,
        surface: Any = None,
        pointer_getter: Any = None,
    ) -> None:
        self.host = host
        self._abi: _WaylandABI | None = abi
        self._gdk: Any = gdk
        self._display: Any = display
        self._queue: Any = queue
        self._manager: Any = manager
        self._compositor: Any = compositor
        self._compositor_version = compositor_version
        self._surface: Any = surface
        self._pointer_getter = pointer_getter
        self._blur: Any = None
        self._region_rects: tuple[
            tuple[int, int, int, int], ...
        ] | None = None
        self._failed = False
        self._listener: Any = None
        self._listener_callbacks: Any = None

    @property
    def blur_proxy(self) -> Any:
        """The active org_kde_kwin_blur proxy, if any."""
        return self._blur

    @property
    def surface_proxy(self) -> Any:
        """The Wayland surface currently associated with the blur object."""
        return self._surface

    def _get_pointers(self) -> tuple[Any, Any]:
        if self._pointer_getter is not None:
            return self._pointer_getter()
        gdk_display = self.host.get_display()
        gdk_window = self.host.get_window()
        if gdk_display is None or gdk_window is None:
            return None, None
        gdk = self._gdk
        if gdk is None:
            return None, None
        display_ptr = _gobject_pointer(gdk_display)
        window_ptr = _gobject_pointer(gdk_window)
        if not display_ptr or not window_ptr:
            return None, None
        display = gdk.gdk_wayland_display_get_wl_display(display_ptr)
        surface = gdk.gdk_wayland_window_get_wl_surface(window_ptr)
        if not display or not surface:
            return None, None
        return int(display), int(surface)

    def _init(self) -> bool:
        if self._manager is not None:
            return True
        if self._failed:
            return False
        try:
            if self._abi is None:
                self._abi = _wayland_abi()
            if self._gdk is None:
                self._gdk = _gdk_library()
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in WaylandBackdropBlur._init", exc_info=True)
            self._failed = True
            return False
        display, _surface = self._get_pointers()
        if not display:
            self._failed = True
            return False
        abi = self._abi
        queue = abi.lib.wl_display_create_queue(display)
        if not queue:
            self._failed = True
            return False
        registry = abi.marshal(
            display,
            1,  # WL_DISPLAY_GET_REGISTRY
            abi.wl_registry_interface,
            1,
            0,
            [("o", None)],
        )
        if not registry:
            abi.lib.wl_event_queue_destroy(queue)
            self._failed = True
            return False
        abi.lib.wl_proxy_set_queue(registry, queue)
        globals_by_name = {}

        def on_global(
            _data: Any,
            _registry: Any,
            name: int,
            interface_name: bytes,
            version: int,
        ) -> None:
            try:
                iface = interface_name.decode("utf-8")
            except _BOUNDARY_ERRORS:
                logger.debug("Recovered from error in WaylandBackdropBlur._init.on_global", exc_info=True)
                return
            globals_by_name[iface] = (int(name), int(version))

        def on_remove(_data: Any, _registry: Any, name: int) -> None:
            pass

        global_cb = ctypes.CFUNCTYPE(
            None,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_uint32,
        )(on_global)
        remove_cb = ctypes.CFUNCTYPE(
            None,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
        )(on_remove)
        listener = _WlRegistryListener(
            ctypes.cast(global_cb, ctypes.c_void_p).value,
            ctypes.cast(remove_cb, ctypes.c_void_p).value,
        )
        if abi.lib.wl_proxy_add_listener(
            registry, ctypes.byref(listener), None
        ) != 0:
            abi.lib.wl_proxy_destroy(registry)
            abi.lib.wl_event_queue_destroy(queue)
            self._failed = True
            return False
        if abi.lib.wl_display_roundtrip_queue(display, queue) < 0:
            abi.lib.wl_proxy_destroy(registry)
            abi.lib.wl_event_queue_destroy(queue)
            self._failed = True
            return False
        manager_global = globals_by_name.get(
            "org_kde_kwin_blur_manager"
        )
        compositor_global = globals_by_name.get("wl_compositor")
        if manager_global is None or compositor_global is None:
            abi.lib.wl_proxy_destroy(registry)
            abi.lib.wl_event_queue_destroy(queue)
            self._failed = True
            return False
        manager = abi.marshal(
            registry,
            0,  # WL_REGISTRY_BIND
            ctypes.addressof(abi.manager_interface),
            1,
            0,
            [
                ("u", manager_global[0]),
                ("s", b"org_kde_kwin_blur_manager"),
                ("u", 1),
                ("o", None),
            ],
        )
        compositor = abi.marshal(
            registry,
            0,
            abi.wl_compositor_interface,
            1,
            0,
            [
                ("u", compositor_global[0]),
                ("s", b"wl_compositor"),
                ("u", min(4, compositor_global[1])),
                ("o", None),
            ],
        )
        if not manager or not compositor:
            abi.lib.wl_proxy_destroy(registry)
            abi.lib.wl_event_queue_destroy(queue)
            self._failed = True
            return False
        abi.lib.wl_proxy_destroy(registry)
        self._listener = listener
        self._listener_callbacks = (global_cb, remove_cb)
        self._display = display
        self._queue = queue
        self._manager = manager
        self._compositor = compositor
        self._compositor_version = min(4, compositor_global[1])
        return True

    def _current_surface(self) -> Any:
        try:
            if not self.host.get_visible():
                return None
            _display, surface = self._get_pointers()
            return surface or None
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in WaylandBackdropBlur._current_surface", exc_info=True)
            return None

    def _queue_redraw(self) -> None:
        try:
            self.host.queue_draw()
        except _BOUNDARY_ERRORS:
            logger.debug("Backdrop redraw queueing failed", exc_info=True)

    def _surface_commit(self, surface: Any) -> None:
        abi = self._abi
        if abi is None:
            return
        version = abi.lib.wl_proxy_get_version(surface)
        abi.marshal(surface, 6, None, version, 0, [])

    def _release_blur(self) -> None:
        blur = self._blur
        self._blur = None
        self._surface = None
        self._region_rects = None
        if blur is None or self._abi is None:
            return
        try:
            self._abi.marshal(
                blur,
                2,  # release destructor
                None,
                1,
                WL_MARSHAL_FLAG_DESTROY,
                [],
            )
        except _BOUNDARY_ERRORS:
            logger.debug("Wayland surface commit failed", exc_info=True)

    def _clear_blur(self, commit: bool = True) -> None:
        if self._blur is None:
            return
        abi = self._abi
        if abi is None:
            return
        surface = self._surface
        current_surface = self._current_surface() if commit else None
        if (
            commit
            and self._manager
            and surface
            and current_surface == surface
        ):
            abi.marshal(
                self._manager,
                1,  # unset
                None,
                1,
                0,
                [surface],
            )
        self._release_blur()
        if (
            commit
            and surface
            and current_surface == surface
        ):
            self._surface_commit(surface)
            self._queue_redraw()

    def suspend(self) -> None:
        """Drop local blur resources while the surface is being unmapped."""
        self._release_blur()
        if self._display is not None and self._abi is not None:
            self._abi.flush(self._display)

    def set_region(
        self, rects: Sequence[tuple[int, int, int, int]]
    ) -> bool:
        if not self._init():
            return False
        display, surface = self._get_pointers()
        if not display or not surface:
            return False
        normalized = tuple(
            (int(x), int(y), int(width), int(height))
            for x, y, width, height in rects
            if int(width) > 0 and int(height) > 0
        )
        abi = self._abi
        if abi is None:
            return False
        if self._blur is not None:
            if self._surface == surface and self._region_rects == normalized:
                return True
            # KWin's blur effect only re-reads the cached blur region when the
            # surface's blur association changes (manager.unset/create +
            # surface commit). Recreate the blur object when the region grows
            # or shrinks instead of merely updating the existing object.
            if self._manager and self._surface:
                abi.marshal(
                    self._manager,
                    1,  # unset
                    None,
                    1,
                    0,
                    [self._surface],
                )
            self._release_blur()
            self._surface = surface
        else:
            self._surface = surface
        if self._blur is None:
            blur = abi.marshal(
                self._manager,
                0,  # create
                ctypes.addressof(abi.blur_interface),
                1,
                0,
                [("o", None), self._surface],
            )
            if not blur:
                return False
            self._blur = blur
        region = abi.marshal(
            self._compositor,
            1,  # wl_compositor.create_region
            abi.wl_region_interface,
            self._compositor_version,
            0,
            [("o", None)],
        )
        if not region:
            return False
        for x, y, width, height in rects:
            if width <= 0 or height <= 0:
                continue
            abi.marshal(
                region,
                1,  # wl_region.add
                None,
                abi.lib.wl_proxy_get_version(region),
                0,
                [
                    ("i", int(x)),
                    ("i", int(y)),
                    ("i", int(width)),
                    ("i", int(height)),
                ],
            )
        abi.marshal(
            self._blur,
            1,  # set_region
            None,
            1,
            0,
            [region],
        )
        abi.marshal(
            region,
            0,  # destroy
            None,
            abi.lib.wl_proxy_get_version(region),
            WL_MARSHAL_FLAG_DESTROY,
            [],
        )
        abi.marshal(self._blur, 0, None, 1, 0, [])  # commit
        self._surface_commit(self._surface)
        abi.flush(display)
        self._region_rects = normalized
        self._queue_redraw()
        return True

    def clear(self) -> bool:
        if self._abi is None:
            return True
        self._clear_blur(commit=True)
        if self._display:
            self._abi.flush(self._display)
        return True

    def close(self) -> None:
        if self._abi is None:
            return
        try:
            self.clear()
        except _BOUNDARY_ERRORS:
            logger.debug("Could not clear backdrop before close", exc_info=True)
        abi = self._abi
        if abi is None:
            return
        for proxy, _name in ((self._manager, "manager"),):
            if proxy:
                try:
                    abi.lib.wl_proxy_destroy(proxy)
                except _BOUNDARY_ERRORS:
                    logger.debug(
                        "Could not destroy Wayland proxy", exc_info=True
                    )
        if self._compositor:
            try:
                abi.lib.wl_proxy_destroy(self._compositor)
            except _BOUNDARY_ERRORS:
                logger.debug(
                    "Could not destroy Wayland compositor proxy",
                    exc_info=True,
                )
        self._manager = None
        self._compositor = None
        self._blur = None
        self._surface = None
        if self._queue:
            try:
                abi.lib.wl_event_queue_destroy(self._queue)
            except _BOUNDARY_ERRORS:
                logger.debug(
                    "Could not destroy Wayland event queue", exc_info=True
                )
        self._queue = None
        self._display = None
        self._listener = None
        self._listener_callbacks = None


def create_kde_backdrop_blur(window: Any) -> BackdropBackend | None:
    """Create the backend matching the current GDK display type."""
    display = window.get_display() if hasattr(window, "get_display") else None
    name = display.__class__.__name__ if display is not None else ""
    if "Wayland" in name:
        return WaylandBackdropBlur(window)
    if "X11" in name:
        return X11BackdropBlur(window)
    return None
