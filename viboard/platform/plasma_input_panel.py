"""Minimal input-panel-v1 overlay used as a visibility proxy for KWin.

The Plasma on-screen keyboard applet shows its "hide keyboard" state only when
KWin's ``org.kde.kwin.VirtualKeyboard.visible`` property is true.  That property
is derived from a mapped ``zwp_input_panel_v1`` surface, which GTK cannot create
for its own window: Wayland surfaces have a single immutable role and GTK uses
an xdg-toplevel/layer-shell role.

This module creates a separate 1x1 transparent input-panel overlay surface.
Mapping it while the real keyboard window is visible makes KWin report the
keyboard as visible, so the Plasma applet tracks and can hide Viboard.
"""
import ctypes
import ctypes.util
import logging
import mmap
import os

from ..gtk import Gdk
from .plasma_overlay import (
    GLOBAL_CALLBACK,
    REMOVE_CALLBACK,
    WlInterface,
    WlMessage,
    WlRegistryListener,
    _gpointer,
)
from .session import is_wayland_session

logger = logging.getLogger(__name__)


def _interface_ptr(interface):
    return ctypes.cast(ctypes.pointer(interface), ctypes.c_void_p)


class WlArgument(ctypes.Union):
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


class _WaylandInterfaces:
    """Keep the wl_interface structs alive and provide their pointers."""

    def __init__(self, wl):
        self.wl = wl
        self.surface = WlInterface.in_dll(wl, "wl_surface_interface")
        self.region = WlInterface.in_dll(wl, "wl_region_interface")
        self.buffer = WlInterface.in_dll(wl, "wl_buffer_interface")
        self.shm_pool = WlInterface.in_dll(wl, "wl_shm_pool_interface")
        self.compositor = WlInterface.in_dll(wl, "wl_compositor_interface")
        self.shm = WlInterface.in_dll(wl, "wl_shm_interface")
        self.output = WlInterface.in_dll(wl, "wl_output_interface")

        self.surface_ptr = _interface_ptr(self.surface)
        self.region_ptr = _interface_ptr(self.region)
        self.buffer_ptr = _interface_ptr(self.buffer)
        self.shm_pool_ptr = _interface_ptr(self.shm_pool)
        self.compositor_ptr = _interface_ptr(self.compositor)
        self.shm_ptr = _interface_ptr(self.shm)
        self.output_ptr = _interface_ptr(self.output)

        # zwp_input_panel_v1 has one request:
        #   get_input_panel_surface(new_id zwp_input_panel_surface_v1, wl_surface)
        panel_surface = WlInterface(
            b"zwp_input_panel_surface_v1",
            1,
            2,
            None,
            0,
            None,
        )
        self.panel_surface = panel_surface
        panel_methods = (WlMessage * 2)()
        toplevel_types = (ctypes.c_void_p * 2)(
            self.output_ptr,
            None,
        )
        panel_methods[0] = WlMessage(
            b"set_toplevel",
            b"ou",
            ctypes.cast(toplevel_types, ctypes.POINTER(ctypes.c_void_p)),
        )
        panel_methods[1] = WlMessage(b"set_overlay_panel", b"", None)
        panel_surface.method_count = 2
        panel_surface.methods = panel_methods
        self._panel_methods = panel_methods
        self._toplevel_types = toplevel_types
        self.panel_surface_ptr = _interface_ptr(panel_surface)

        get_panel_types = (ctypes.c_void_p * 2)(
            self.panel_surface_ptr,
            self.surface_ptr,
        )
        panel_method = (WlMessage * 1)(
            WlMessage(
                b"get_input_panel_surface",
                b"no",
                ctypes.cast(
                    get_panel_types, ctypes.POINTER(ctypes.c_void_p)
                ),
            )
        )
        self.input_panel = WlInterface(
            b"zwp_input_panel_v1",
            1,
            1,
            panel_method,
            0,
            None,
        )
        self._panel_method = panel_method
        self._get_panel_types = get_panel_types
        self.input_panel_ptr = _interface_ptr(self.input_panel)


class PlasmaInputPanel:
    """Create and map a transparent input-panel overlay surface."""

    def __init__(self):
        self._wl = None
        self._display = None
        self._own_display = False
        self._gdk = None
        self._interfaces = None
        self._registry = None
        self._compositor = None
        self._shm = None
        self._input_panel = None
        self._surface = None
        self._panel_surface = None
        self._pool = None
        self._buffer = None
        self._shm_map = None
        self._global_callback = None
        self._remove_callback = None
        self._listener = None
        self._globals = {}
        self._mapped = False

    @classmethod
    def detect(cls):
        if not is_wayland_session():
            return None
        panel = cls()
        try:
            result = panel._probe()
        except Exception as exc:
            panel.destroy()
            logger.warning(
                "Could not create the Plasma input-panel surface (%s); "
                "the Plasma keyboard applet will not track Viboard.",
                exc,
            )
            return None
        if result is None:
            panel.destroy()
        return result

    # -- Wayland plumbing -------------------------------------------------

    def _probe(self):
        self._wl = ctypes.CDLL("libwayland-client.so.0")
        self._setup_functions()

        # KWin exposes zwp_input_panel_v1 only to its input-method connection.
        # The development launcher preserves that socket in
        # VIBOARD_IM_SOCKET_FD because GTK itself is forced onto the normal
        # display.  Installed builds keep WAYLAND_SOCKET for GTK, so the
        # input-panel global is already present on GDK's connection.
        socket_fd = os.environ.get("VIBOARD_IM_SOCKET_FD")
        if socket_fd:
            try:
                fd = int(socket_fd)
            except ValueError:
                fd = -1
            if fd >= 0:
                self._display = self._wl.wl_display_connect_to_fd(fd)
                if self._display:
                    self._own_display = True

        if not self._display:
            display = Gdk.Display.get_default()
            if display is None:
                return None
            self._gdk = ctypes.CDLL(
                ctypes.util.find_library("gdk-3") or "libgdk-3.so.0"
            )
            self._gdk.gdk_wayland_display_get_wl_display.argtypes = [
                ctypes.c_void_p
            ]
            self._gdk.gdk_wayland_display_get_wl_display.restype = (
                ctypes.c_void_p
            )
            self._display = self._gdk.gdk_wayland_display_get_wl_display(
                _gpointer(display)
            )
            if not self._display:
                return None

        self._interfaces = _WaylandInterfaces(self._wl)
        self._registry = self._create_registry()
        if not self._registry:
            return None
        self._global_callback = GLOBAL_CALLBACK(self._on_global)
        self._remove_callback = REMOVE_CALLBACK(
            lambda _data, _registry, _name: None
        )
        self._listener = WlRegistryListener(
            self._global_callback, self._remove_callback
        )
        self._wl.wl_proxy_add_listener(
            self._registry,
            ctypes.byref(self._listener),
            None,
        )
        self._wl.wl_display_roundtrip(self._display)
        if not all(
            name in self._globals
            for name in ("wl_compositor", "wl_shm", "zwp_input_panel_v1")
        ):
            return None

        self._bind_globals()
        if not all(
            (self._compositor, self._shm, self._input_panel)
        ):
            return None

        self._create_surface()
        self._wl.wl_display_roundtrip(self._display)
        return self

    def _setup_functions(self):
        self._wl.wl_proxy_add_listener.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self._wl.wl_proxy_add_listener.restype = ctypes.c_int
        self._wl.wl_display_flush.argtypes = [ctypes.c_void_p]
        self._wl.wl_display_flush.restype = ctypes.c_int
        self._wl.wl_display_roundtrip.argtypes = [ctypes.c_void_p]
        self._wl.wl_display_roundtrip.restype = ctypes.c_int
        self._wl.wl_display_connect_to_fd.argtypes = [ctypes.c_int]
        self._wl.wl_display_connect_to_fd.restype = ctypes.c_void_p
        self._wl.wl_display_disconnect.argtypes = [ctypes.c_void_p]
        self._wl.wl_display_disconnect.restype = None
        self._wl.wl_proxy_destroy.argtypes = [ctypes.c_void_p]
        self._wl.wl_proxy_destroy.restype = None
        self._wl.wl_proxy_marshal_array.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        self._wl.wl_proxy_marshal_array.restype = None
        self._wl.wl_proxy_marshal_array_flags.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        self._wl.wl_proxy_marshal_array_flags.restype = ctypes.c_void_p

    def _create_registry(self):
        registry_interface = WlInterface.in_dll(
            self._wl, "wl_registry_interface"
        )
        interface_ptr = _interface_ptr(registry_interface)
        return self._new_id_via_display(
            1, interface_ptr, 1, [("o", None)]
        )

    def _new_id_via_display(
        self, opcode, interface_ptr, version, entries=()
    ):
        return self._new_id(
            self._display, opcode, interface_ptr, version, entries
        )

    def _on_global(self, _data, _registry, name, interface, version):
        if interface is None:
            return
        name_text = interface.decode(errors="replace")
        if name_text in (
            "wl_compositor",
            "wl_shm",
            "zwp_input_panel_v1",
        ):
            self._globals[name_text] = (name, version)

    def _bind(self, name, interface_name, interface_ptr, version):
        interface_name = interface_name.encode()
        return self._new_id(
            self._registry,
            0,
            interface_ptr,
            version,
            [
                ("u", name),
                ("s", interface_name),
                ("u", version),
                ("o", None),
            ],
        )

    def _bind_globals(self):
        interfaces = self._interfaces
        name, version = self._globals["wl_compositor"]
        self._compositor = self._bind(
            name, "wl_compositor", interfaces.compositor_ptr, min(version, 1)
        )
        name, version = self._globals["wl_shm"]
        self._shm = self._bind(
            name, "wl_shm", interfaces.shm_ptr, min(version, 1)
        )
        name, version = self._globals["zwp_input_panel_v1"]
        self._input_panel = self._bind(
            name,
            "zwp_input_panel_v1",
            interfaces.input_panel_ptr,
            min(version, 1),
        )

    @staticmethod
    def _build_args(entries):
        args = (WlArgument * len(entries))()
        for index, (kind, value) in enumerate(entries):
            if kind == "s":
                args[index].s = value
            elif kind == "u":
                args[index].u = value
            elif kind == "i":
                args[index].i = value
            elif kind == "h":
                args[index].h = value
            else:
                args[index].o = (
                    ctypes.c_void_p(value) if value else None
                )
        return args

    def _marshal(self, proxy, opcode, entries=()):
        args = self._build_args(entries)
        self._wl.wl_proxy_marshal_array(
            ctypes.c_void_p(proxy),
            ctypes.c_uint32(opcode),
            ctypes.cast(args, ctypes.c_void_p) if entries else None,
        )

    def _new_id(
        self, proxy, opcode, interface_ptr, version, entries=()
    ):
        args = self._build_args(entries)
        self._wl.wl_proxy_marshal_array_flags.restype = ctypes.c_void_p
        return self._wl.wl_proxy_marshal_array_flags(
            ctypes.c_void_p(proxy),
            ctypes.c_uint32(opcode),
            interface_ptr,
            ctypes.c_uint32(version),
            ctypes.c_uint32(0),
            ctypes.cast(args, ctypes.c_void_p) if entries else None,
        )

    def _create_surface(self):
        interfaces = self._interfaces
        self._surface = self._new_id(
            self._compositor,
            0,
            interfaces.surface_ptr,
            1,
            [("o", None)],
        )
        region = self._new_id(
            self._compositor,
            1,
            interfaces.region_ptr,
            1,
            [("o", None)],
        )
        self._marshal(self._surface, 5, [("o", region)])
        self._marshal(region, 0)
        self._create_buffer()
        self._panel_surface = self._new_id(
            self._input_panel,
            0,
            interfaces.panel_surface_ptr,
            1,
            [("o", None), ("o", self._surface)],
        )
        self._marshal(self._panel_surface, 1)
        self._flush()

    def _create_buffer(self):
        interfaces = self._interfaces
        fd = os.memfd_create("viboard-input-panel", os.MFD_CLOEXEC)
        try:
            os.ftruncate(fd, 4)
            self._shm_map = mmap.mmap(fd, 4)
            self._shm_map[:] = b"\x00\x00\x00\x00"
            self._pool = self._new_id(
                self._shm,
                0,
                interfaces.shm_pool_ptr,
                1,
                [("o", None), ("h", fd), ("i", 4)],
            )
            self._buffer = self._new_id(
                self._pool,
                0,
                interfaces.buffer_ptr,
                1,
                [
                    ("o", None),
                    ("i", 0),
                    ("i", 1),
                    ("i", 1),
                    ("i", 4),
                    ("u", 0),
                ],
            )
        finally:
            os.close(fd)

    def _flush(self):
        if self._display:
            self._wl.wl_display_flush(ctypes.c_void_p(self._display))

    # -- Public API -------------------------------------------------------

    def show(self):
        if self._surface is None or self._buffer is None or self._mapped:
            return
        self._marshal(
            self._surface,
            1,
            [("o", self._buffer), ("i", 0), ("i", 0)],
        )
        self._marshal(
            self._surface,
            2,
            [("i", 0), ("i", 0), ("i", 1), ("i", 1)],
        )
        self._marshal(self._surface, 6)
        self._flush()
        self._mapped = True

    def hide(self):
        if self._surface is None or not self._mapped:
            return
        self._marshal(
            self._surface,
            1,
            [("o", None), ("i", 0), ("i", 0)],
        )
        self._marshal(self._surface, 6)
        self._flush()
        self._mapped = False

    def destroy(self):
        if self._wl is None or self._display is None:
            return
        try:
            if self._surface:
                self._marshal(self._surface, 0)
            if self._buffer:
                self._marshal(self._buffer, 0)
            if self._pool:
                self._marshal(self._pool, 1)
            for proxy in (
                self._panel_surface,
                self._input_panel,
                self._shm,
                self._compositor,
                self._registry,
            ):
                if proxy:
                    self._wl.wl_proxy_destroy(ctypes.c_void_p(proxy))
            self._flush()
            if self._own_display:
                self._wl.wl_display_disconnect(
                    ctypes.c_void_p(self._display)
                )
        except Exception:
            logger.debug(
                "Could not disconnect Wayland display", exc_info=True
            )
        self._display = None
        self._own_display = False
        if self._shm_map is not None:
            try:
                self._shm_map.close()
            except (BufferError, ValueError):
                pass
        self._shm_map = None
        self._surface = None
        self._panel_surface = None
        self._pool = None
        self._buffer = None
        self._compositor = None
        self._shm = None
        self._input_panel = None
        self._registry = None
        self._global_callback = None
        self._remove_callback = None
        self._listener = None
