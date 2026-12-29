"""Query the active X11 keyboard layout without spawning helper processes.

The X server exposes the active XKB group through its XKB extension.  This
module talks to it through the optional ``libxkbcommon-x11`` (and ``libxcb``)
shared libraries using ``ctypes``, similarly to the existing libxkbcommon
bindings in :mod:`viboard.platform.xkb_layouts`.

The XKB keymap layout name is a human-readable description such as
``"Hungarian"`` or ``"English (US, intl., with dead keys)"``.  Those names
match the descriptions from xkeyboard-config's ``evdev.xml``, so they can be
mapped back to Viboard's ``(layout, variant)`` pair without invoking
``setxkbmap``, ``xkbcomp`` or any other external process.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
from functools import lru_cache

from .xkb_layouts import available_layouts

logger = logging.getLogger(__name__)

XKB_STATE_LAYOUT_EFFECTIVE = 1 << 7


def _normalize_description(value):
    return " ".join(str(value).split()).casefold()


@lru_cache(maxsize=1)
def _layout_description_map():
    mapping = {}
    for code, info in available_layouts().items():
        if info.description:
            mapping.setdefault(
                _normalize_description(info.description), (code, "")
            )
        for variant in info.variants:
            if variant.description:
                mapping.setdefault(
                    _normalize_description(variant.description),
                    (code, variant.name),
                )
    return mapping


def layout_from_description(description):
    """Return ``(layout, variant)`` for an XKB keymap layout name."""
    if not description:
        return None
    return _layout_description_map().get(_normalize_description(description))


_XA_STRING = 31


def parse_xkb_rules_names(raw):
    """Parse the X server ``_XKB_RULES_NAMES`` property.

    The property contains five NUL-terminated strings: rules, model, layout,
    variant and options.  Only the model and comma-separated options list are
    needed to compile generated layouts that match the session XKB setup.
    """
    if raw is None:
        return (), "pc105"
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    fields = raw.split(b"\0")
    if len(fields) < 5:
        fields.extend([b""] * (5 - len(fields)))
    model = fields[1].decode("utf-8", "replace").strip() or "pc105"
    options_text = fields[4].decode("utf-8", "replace").strip()
    options = []
    for item in options_text.split(","):
        option = item.strip()
        if option and option not in options:
            options.append(option)
    return tuple(options), model


@lru_cache(maxsize=1)
def _x11_property_library():
    library_name = ctypes.util.find_library("X11")
    if not library_name:
        return None
    lib = ctypes.CDLL(library_name)
    lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
    lib.XOpenDisplay.restype = ctypes.c_void_p
    lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
    lib.XCloseDisplay.restype = ctypes.c_int
    lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    lib.XDefaultRootWindow.restype = ctypes.c_ulong
    lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    lib.XInternAtom.restype = ctypes.c_ulong
    lib.XGetWindowProperty.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_long,
        ctypes.c_long,
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    lib.XGetWindowProperty.restype = ctypes.c_int
    lib.XFree.argtypes = [ctypes.c_void_p]
    lib.XFree.restype = ctypes.c_int
    return lib


def read_xkb_rules_names_raw():
    """Read the raw ``_XKB_RULES_NAMES`` root property, or ``None``."""
    try:
        lib = _x11_property_library()
        if lib is None:
            return None
        display = lib.XOpenDisplay(None)
        if not display:
            return None
        try:
            root = lib.XDefaultRootWindow(display)
            atom = lib.XInternAtom(display, b"_XKB_RULES_NAMES", 0)
            if not atom:
                return None
            actual_type = ctypes.c_ulong()
            actual_format = ctypes.c_int()
            nitems = ctypes.c_ulong()
            bytes_after = ctypes.c_ulong()
            prop = ctypes.c_void_p()
            status = lib.XGetWindowProperty(
                display,
                root,
                atom,
                0,
                1024,
                0,
                _XA_STRING,
                ctypes.byref(actual_type),
                ctypes.byref(actual_format),
                ctypes.byref(nitems),
                ctypes.byref(bytes_after),
                ctypes.byref(prop),
            )
            if status != 0 or not prop.value:
                return None
            try:
                if actual_format.value != 8:
                    return None
                return ctypes.string_at(prop.value, nitems.value)
            finally:
                lib.XFree(prop)
        finally:
            lib.XCloseDisplay(display)
    except Exception:
        logger.debug("Recovered from error in read_xkb_rules_names_raw", exc_info=True)
        return None


def read_xkb_config():
    """Return ``(xkb_options, xkb_model)`` from the X server properties."""
    try:
        return parse_xkb_rules_names(read_xkb_rules_names_raw())
    except Exception:
        logger.debug("Recovered from error in read_xkb_config", exc_info=True)
        return (), "pc105"


class X11LayoutDetector:
    """Lazily connect to XCB/XKB and query the active keyboard layout."""

    def __init__(self):
        self._xcb = None
        self._xkb_x11 = None
        self._xkb = None
        self._connection = None
        self._context = None
        self._device_id = None
        self._failed = False

    @staticmethod
    def _find_library(name):
        return ctypes.util.find_library(name)

    @staticmethod
    def _load_library(name):
        return ctypes.CDLL(name)

    def _load_libraries(self):
        xcb_name = self._find_library("xcb")
        xkb_x11_name = self._find_library("xkbcommon-x11")
        xkb_name = self._find_library("xkbcommon")
        if not xcb_name or not xkb_x11_name or not xkb_name:
            raise RuntimeError("X11 keyboard layout libraries are unavailable")

        xcb = self._load_library(xcb_name)
        xkb_x11 = self._load_library(xkb_x11_name)
        xkb = self._load_library(xkb_name)

        xcb.xcb_connect.argtypes = [
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_int),
        ]
        xcb.xcb_connect.restype = ctypes.c_void_p
        xcb.xcb_connection_has_error.argtypes = [ctypes.c_void_p]
        xcb.xcb_connection_has_error.restype = ctypes.c_int
        xcb.xcb_disconnect.argtypes = [ctypes.c_void_p]
        xcb.xcb_disconnect.restype = None

        xkb_x11.xkb_x11_setup_xkb_extension.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.POINTER(ctypes.c_uint8),
        ]
        xkb_x11.xkb_x11_setup_xkb_extension.restype = ctypes.c_int
        xkb_x11.xkb_x11_get_core_keyboard_device_id.argtypes = [
            ctypes.c_void_p
        ]
        xkb_x11.xkb_x11_get_core_keyboard_device_id.restype = ctypes.c_int32
        xkb_x11.xkb_x11_keymap_new_from_device.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int32,
            ctypes.c_int,
        ]
        xkb_x11.xkb_x11_keymap_new_from_device.restype = ctypes.c_void_p
        xkb_x11.xkb_x11_state_new_from_device.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int32,
        ]
        xkb_x11.xkb_x11_state_new_from_device.restype = ctypes.c_void_p

        xkb.xkb_context_new.argtypes = [ctypes.c_int]
        xkb.xkb_context_new.restype = ctypes.c_void_p
        xkb.xkb_context_unref.argtypes = [ctypes.c_void_p]
        xkb.xkb_context_unref.restype = None
        xkb.xkb_keymap_unref.argtypes = [ctypes.c_void_p]
        xkb.xkb_keymap_unref.restype = None
        xkb.xkb_state_unref.argtypes = [ctypes.c_void_p]
        xkb.xkb_state_unref.restype = None
        xkb.xkb_keymap_num_layouts.argtypes = [ctypes.c_void_p]
        xkb.xkb_keymap_num_layouts.restype = ctypes.c_uint32
        xkb.xkb_keymap_layout_get_name.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
        ]
        xkb.xkb_keymap_layout_get_name.restype = ctypes.c_char_p
        xkb.xkb_state_serialize_layout.argtypes = [ctypes.c_void_p, ctypes.c_int]
        xkb.xkb_state_serialize_layout.restype = ctypes.c_uint32

        self._xcb = xcb
        self._xkb_x11 = xkb_x11
        self._xkb = xkb

    def _open(self):
        connection = self._xcb.xcb_connect(None, None)
        if not connection:
            raise RuntimeError("could not connect to the X server")
        self._connection = connection
        if self._xcb.xcb_connection_has_error(connection):
            raise RuntimeError("could not connect to the X server")

        major = ctypes.c_uint16()
        minor = ctypes.c_uint16()
        base_event = ctypes.c_uint8()
        base_error = ctypes.c_uint8()
        if not self._xkb_x11.xkb_x11_setup_xkb_extension(
            connection,
            1,
            0,
            0,
            ctypes.byref(major),
            ctypes.byref(minor),
            ctypes.byref(base_event),
            ctypes.byref(base_error),
        ):
            raise RuntimeError("XKB extension is unavailable")

        device_id = self._xkb_x11.xkb_x11_get_core_keyboard_device_id(
            connection
        )
        if device_id < 0:
            raise RuntimeError("core keyboard XKB device is unavailable")
        self._device_id = device_id

        context = self._xkb.xkb_context_new(0)
        if not context:
            raise RuntimeError("could not create an XKB context")
        self._context = context

    def _ensure_ready(self):
        if self._failed:
            return False
        if self._connection is not None and self._context is not None:
            return True
        try:
            self._load_libraries()
            self._open()
            return True
        except Exception:
            logger.debug("Recovered from error in X11LayoutDetector._ensure_ready", exc_info=True)
            self._failed = True
            self.close()
            return False

    def detect(self):
        """Return ``(layout, variant)`` for the active XKB group or ``None``.

        The keymap is fetched from the server on every query.  ``setxkbmap``
        and similar tools can replace the server's keymap at runtime, so a
        cached keymap would keep reporting the layout from startup.  Fetching
        it is a single local XCB round-trip and compiling it takes well under
        a millisecond, which is negligible for the 2 second poll.
        """
        if not self._ensure_ready():
            return None
        keymap = None
        state = None
        try:
            keymap = self._xkb_x11.xkb_x11_keymap_new_from_device(
                self._context, self._connection, self._device_id, 0
            )
            if not keymap:
                return None
            state = self._xkb_x11.xkb_x11_state_new_from_device(
                keymap, self._connection, self._device_id
            )
            if not state:
                return None
            index = self._xkb.xkb_state_serialize_layout(
                state, XKB_STATE_LAYOUT_EFFECTIVE
            )
            if index >= self._xkb.xkb_keymap_num_layouts(keymap):
                return None
            raw_name = self._xkb.xkb_keymap_layout_get_name(keymap, index)
            if not raw_name:
                return None
            return layout_from_description(raw_name.decode("utf-8", "replace"))
        except Exception:
            logger.debug("Recovered from error in X11LayoutDetector.detect", exc_info=True)
            return None
        finally:
            if state:
                self._xkb.xkb_state_unref(state)
            if keymap:
                self._xkb.xkb_keymap_unref(keymap)

    def close(self):
        if self._context and self._xkb:
            self._xkb.xkb_context_unref(self._context)
        self._context = None
        if self._connection and self._xcb:
            self._xcb.xcb_disconnect(self._connection)
        self._connection = None
        self._device_id = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            logger.debug("X11 layout cleanup failed", exc_info=True)
