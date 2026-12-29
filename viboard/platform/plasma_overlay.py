import ctypes
import ctypes.util
import logging
import os

from ..gtk import Gdk
from .session import is_wayland_session

logger = logging.getLogger(__name__)

INTERFACE_NAME = "kde_lockscreen_overlay_v1"


class WlMessage(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("signature", ctypes.c_char_p),
        ("types", ctypes.POINTER(ctypes.c_void_p)),
    ]


class WlInterface(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("version", ctypes.c_int),
        ("method_count", ctypes.c_int),
        ("methods", ctypes.POINTER(WlMessage)),
        ("event_count", ctypes.c_int),
        ("events", ctypes.POINTER(WlMessage)),
    ]


GLOBAL_CALLBACK = ctypes.CFUNCTYPE(
    None,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_uint32,
    ctypes.c_char_p,
    ctypes.c_uint32,
)
REMOVE_CALLBACK = ctypes.CFUNCTYPE(
    None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32
)


class WlRegistryListener(ctypes.Structure):
    _fields_ = [("global", GLOBAL_CALLBACK), ("global_remove", REMOVE_CALLBACK)]


def _gpointer(obj):
    python_api = ctypes.pythonapi
    python_api.PyCapsule_GetPointer.restype = ctypes.c_void_p
    python_api.PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
    return python_api.PyCapsule_GetPointer(obj.__gpointer__, None)


class PlasmaLockscreenOverlay:
    def __init__(self):
        self.display_ptr = None
        self.registry_ptr = None
        self.overlay_name = None
        self.overlay_version = None
        self.overlay_proxy = None
        self._wl = None
        self._layer_shell = None
        self._gdk = None
        self._global_callback = None
        self._remove_callback = None
        self._listener = None
        self._interface = None
        self._methods = None
        self._types = None

    @classmethod
    def detect(cls):
        if not is_wayland_session():
            return None
        overlay = cls()
        try:
            return overlay._probe()
        except Exception:
            logger.debug("Recovered from error in PlasmaLockscreenOverlay.detect", exc_info=True)
            if overlay._wl is not None:
                overlay._destroy_registry()
            return None

    def _probe(self):
        library_path = (
            os.environ.get("VIBOARD_GTK_LAYER_SHELL_LIBRARY")
            or ctypes.util.find_library("gtk-layer-shell")
            or "libgtk-layer-shell.so.0"
        )
        self._layer_shell = ctypes.CDLL(library_path)
        self._layer_shell.gtk_layer_is_supported.restype = ctypes.c_int
        self._layer_shell.gtk_layer_init_for_window.argtypes = [ctypes.c_void_p]
        self._layer_shell.gtk_layer_set_namespace.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
        ]
        self._layer_shell.gtk_layer_set_layer.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        self._layer_shell.gtk_layer_set_anchor.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
        ]
        self._layer_shell.gtk_layer_set_exclusive_zone.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        if not self._layer_shell.gtk_layer_is_supported():
            return None

        display = Gdk.Display.get_default()
        if display is None:
            return None

        self._gdk = ctypes.CDLL(ctypes.util.find_library("gdk-3") or "libgdk-3.so.0")
        self._gdk.gdk_wayland_display_get_wl_display.argtypes = [ctypes.c_void_p]
        self._gdk.gdk_wayland_display_get_wl_display.restype = ctypes.c_void_p
        self._gdk.gdk_wayland_window_get_wl_surface.argtypes = [ctypes.c_void_p]
        self._gdk.gdk_wayland_window_get_wl_surface.restype = ctypes.c_void_p

        self.display_ptr = self._gdk.gdk_wayland_display_get_wl_display(
            _gpointer(display)
        )
        if not self.display_ptr:
            return None

        self._wl = ctypes.CDLL("libwayland-client.so.0")
        self._wl.wl_proxy_get_version.argtypes = [ctypes.c_void_p]
        self._wl.wl_proxy_get_version.restype = ctypes.c_uint32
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
        self._wl.wl_proxy_marshal.restype = None
        self._wl.wl_proxy_destroy.argtypes = [ctypes.c_void_p]
        self._wl.wl_proxy_destroy.restype = None

        self._global_callback = GLOBAL_CALLBACK(self._on_global)
        self._remove_callback = REMOVE_CALLBACK(lambda _data, _registry, _name: None)
        self._listener = WlRegistryListener(
            self._global_callback, self._remove_callback
        )
        self.registry_ptr = self._create_registry()
        if not self.registry_ptr:
            return None
        self._wl.wl_proxy_add_listener(
            self.registry_ptr,
            ctypes.byref(self._listener),
            None,
        )
        self._wl.wl_display_roundtrip(self.display_ptr)
        if self.overlay_name is None:
            self._destroy_registry()
            return None
        return self

    def _destroy_registry(self):
        if self.registry_ptr:
            self._wl.wl_proxy_destroy(ctypes.c_void_p(self.registry_ptr))
            self.registry_ptr = None
        self._global_callback = None
        self._remove_callback = None
        self._listener = None

    def _create_registry(self):
        registry_interface = WlInterface.in_dll(self._wl, "wl_registry_interface")
        interface_ptr = ctypes.cast(
            ctypes.pointer(registry_interface),
            ctypes.c_void_p,
        )
        version = self._wl.wl_proxy_get_version(self.display_ptr)
        if hasattr(self._wl, "wl_proxy_marshal_flags"):
            self._wl.wl_proxy_marshal_flags.restype = ctypes.c_void_p
            return self._wl.wl_proxy_marshal_flags(
                ctypes.c_void_p(self.display_ptr),
                ctypes.c_uint32(1),
                interface_ptr,
                ctypes.c_uint32(version),
                ctypes.c_uint32(0),
                None,
            )
        self._wl.wl_proxy_marshal_constructor.restype = ctypes.c_void_p
        return self._wl.wl_proxy_marshal_constructor(
            ctypes.c_void_p(self.display_ptr),
            ctypes.c_uint32(1),
            interface_ptr,
            ctypes.c_uint32(version),
            None,
        )

    def _on_global(self, _data, _registry, name, interface, version):
        if interface == INTERFACE_NAME.encode():
            self.overlay_name = name
            self.overlay_version = version

    def attach(self, window):
        window_ptr = _gpointer(window)
        self._layer_shell.gtk_layer_init_for_window(window_ptr)
        self._layer_shell.gtk_layer_set_namespace(
            window_ptr,
            b"viboard",
        )
        self._layer_shell.gtk_layer_set_layer(window_ptr, 3)
        # Ignore other panels' struts (such as a docked viboard panel) so the
        # lock-screen keyboard is anchored to the real bottom of the output
        # instead of the reduced work area.
        self._layer_shell.gtk_layer_set_exclusive_zone(window_ptr, -1)
        for edge in (0, 1, 3):
            self._layer_shell.gtk_layer_set_anchor(window_ptr, edge, 1)
        if hasattr(self._layer_shell, "gtk_layer_set_keyboard_mode"):
            self._layer_shell.gtk_layer_set_keyboard_mode.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
            ]
            self._layer_shell.gtk_layer_set_keyboard_mode(window_ptr, 0)
        else:
            self._layer_shell.gtk_layer_set_keyboard_interactivity.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
            ]
            self._layer_shell.gtk_layer_set_keyboard_interactivity(window_ptr, 0)
        self.overlay_proxy = self._bind_overlay()
        window.connect("map-event", self._on_map_event)

    def _bind_overlay(self):
        surface_interface = WlInterface.in_dll(self._wl, "wl_surface_interface")
        surface_interface_ptr = ctypes.cast(
            ctypes.pointer(surface_interface),
            ctypes.c_void_p,
        )
        self._types = (ctypes.c_void_p * 1)(surface_interface_ptr)
        self._methods = (WlMessage * 2)(
            WlMessage(
                b"allow",
                b"o",
                ctypes.cast(self._types, ctypes.POINTER(ctypes.c_void_p)),
            ),
            WlMessage(b"destroy", b"", None),
        )
        self._interface = WlInterface(
            INTERFACE_NAME.encode(),
            1,
            2,
            self._methods,
            0,
            None,
        )
        interface_ptr = ctypes.cast(
            ctypes.pointer(self._interface),
            ctypes.c_void_p,
        )
        args = (
            ctypes.c_void_p(self.registry_ptr),
            ctypes.c_uint32(0),
            interface_ptr,
            ctypes.c_uint32(self.overlay_version),
            ctypes.c_uint32(0),
            ctypes.c_uint32(self.overlay_name),
            ctypes.c_char_p(self._interface.name),
            ctypes.c_uint32(self.overlay_version),
            None,
        )
        if hasattr(self._wl, "wl_proxy_marshal_flags"):
            self._wl.wl_proxy_marshal_flags.restype = ctypes.c_void_p
            return self._wl.wl_proxy_marshal_flags(*args)
        self._wl.wl_proxy_marshal_constructor.restype = ctypes.c_void_p
        return self._wl.wl_proxy_marshal_constructor(
            ctypes.c_void_p(self.registry_ptr),
            ctypes.c_uint32(0),
            interface_ptr,
            ctypes.c_uint32(self.overlay_version),
            ctypes.c_uint32(self.overlay_name),
            ctypes.c_char_p(self._interface.name),
            ctypes.c_uint32(self.overlay_version),
            None,
        )

    def _on_map_event(self, window, _event):
        gdk_window = window.get_window()
        if gdk_window is None or self.overlay_proxy is None:
            return False
        surface_ptr = self._gdk.gdk_wayland_window_get_wl_surface(_gpointer(gdk_window))
        if not surface_ptr:
            return False
        self._wl.wl_proxy_marshal(
            ctypes.c_void_p(self.overlay_proxy),
            0,
            ctypes.c_void_p(surface_ptr),
        )
        self._wl.wl_display_flush(ctypes.c_void_p(self.display_ptr))
        self._wl.wl_display_roundtrip(ctypes.c_void_p(self.display_ptr))
        return False
