"""X11 EWMH docked-panel backend.

The panel is a normal X11 top-level window marked as a dock
(``_NET_WM_WINDOW_TYPE_DOCK``) and reserves its edge of the workspace through
``_NET_WM_STRUT_PARTIAL`` (plus the legacy ``_NET_WM_STRUT`` property for older
window managers).
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import re

from ..gtk import Gdk, GLib, Gtk
from .panel import (
    DOCK_MONITOR_BUILT_IN,
    DOCK_MONITOR_LAST_USED,
    RESIZE_GUIDE_HEIGHT,
    PanelBackend,
    PanelOutputProvider,
)
from .panel_geometry import (
    first_monitor,
    get_display,
    monitor_rect,
    screen_primary_monitor,
)

logger = logging.getLogger(__name__)

try:
    import gi

    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11
except Exception:  # pragma: no cover - defensive on non-X11 builds
    logger.debug("Recovered from error in <module>", exc_info=True)
    GdkX11 = None


_INTERNAL_CONNECTOR_PREFIXES = ("edp", "lvds", "dsi")
_CONNECTOR_RE = re.compile(
    r"^(?:eDP|LVDS|DSI|DP|HDMI|DVI|VGA|Virtual|XWAYLAND)(?:-\d+)?$"
)
_XA_CARDINAL = 6
_XA_WINDOW = 33
_ANY_PROPERTY_TYPE = 0
_PROP_MODE_REPLACE = 0


def _ignore_x_error(display, event):
    return 0


_IGNORE_X_ERROR = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p
)(_ignore_x_error)


class _XRRScreenResources(ctypes.Structure):
    _fields_ = [
        ("timestamp", ctypes.c_ulong),
        ("configTimestamp", ctypes.c_ulong),
        ("ncrtc", ctypes.c_int),
        ("crtcs", ctypes.POINTER(ctypes.c_ulong)),
        ("noutput", ctypes.c_int),
        ("outputs", ctypes.POINTER(ctypes.c_ulong)),
        ("nmode", ctypes.c_int),
        ("modes", ctypes.c_void_p),
    ]


class _XRROutputInfo(ctypes.Structure):
    _fields_ = [
        ("timestamp", ctypes.c_ulong),
        ("crtc", ctypes.c_ulong),
        ("name", ctypes.c_char_p),
        ("nameLen", ctypes.c_int),
        ("mm_width", ctypes.c_ulong),
        ("mm_height", ctypes.c_ulong),
        ("connection", ctypes.c_int),
        ("subpixel_order", ctypes.c_int),
        ("ncrtc", ctypes.c_int),
        ("crtcs", ctypes.POINTER(ctypes.c_ulong)),
        ("nclone", ctypes.c_int),
        ("clones", ctypes.POINTER(ctypes.c_ulong)),
        ("nmode", ctypes.c_int),
        ("npreferred", ctypes.c_int),
        ("modes", ctypes.POINTER(ctypes.c_ulong)),
    ]


def _is_internal_connector(name):
    if not name:
        return False
    lowered = str(name).lower()
    return any(lowered.startswith(prefix) for prefix in _INTERNAL_CONNECTOR_PREFIXES)


def _looks_like_connector(name):
    return bool(name and _CONNECTOR_RE.match(str(name)))


def compute_panel_geometry(edge, height, monitor_rect, screen_size):
    """Return ``(x, y, width, height)`` for an edge-docked panel."""
    mx, my, mw, mh = (int(round(value)) for value in monitor_rect)
    _sw, _sh = screen_size
    width = max(1, mw)
    height = max(1, min(int(round(height)), max(1, mh)))
    x = mx
    if edge == "top":
        y = my
    else:
        y = my + mh - height
    return x, y, width, height


def compute_struts(edge, height, monitor_rect, screen_size):
    """Return ``(_NET_WM_STRUT_PARTIAL, _NET_WM_STRUT)`` integer lists."""
    mx, my, mw, mh = (int(round(value)) for value in monitor_rect)
    screen_w, screen_h = (int(round(value)) for value in screen_size)
    height = max(1, min(int(round(height)), max(1, mh)))
    start_x = max(0, mx)
    end_x = max(start_x, mx + max(0, mw) - 1)
    left = right = top = bottom = 0
    if edge == "top":
        top = max(0, my + height)
        partial = [
            0, 0, top, 0,
            0, 0, 0, 0,
            start_x, end_x, 0, 0,
        ]
    else:
        bottom = max(0, screen_h - (my + mh - height))
        partial = [
            0, 0, 0, bottom,
            0, 0, 0, 0,
            0, 0, start_x, end_x,
        ]
    legacy = [left, right, top, bottom]
    return partial, legacy


def compute_guide_geometry(edge, monitor_rect, base_height, margin_top, screen_size):
    """Return the project panel-edge guide rectangle ``(x, y, width, height)``."""
    mx, my, mw, mh = (int(round(value)) for value in monitor_rect)
    delta = int(round(float(margin_top))) + RESIZE_GUIDE_HEIGHT // 2
    target_height = max(1, min(int(round(float(base_height) + delta)), max(1, mh)))
    if edge == "top":
        y = my + target_height - RESIZE_GUIDE_HEIGHT // 2
    else:
        y = my + mh - target_height - RESIZE_GUIDE_HEIGHT // 2
    return mx, y, max(1, mw), RESIZE_GUIDE_HEIGHT


class X11DisplayConnection:
    """Small ctypes wrapper around the Xlib/Xrandr calls needed by the panel."""

    def __init__(self):
        self._lib = None
        self._xrandr = None
        self._display = None
        self._root = None
        self._atoms = {}
        self._output_names = None
        self._last_strut = None

    def open(self):
        if self._display:
            return True
        try:
            library_name = ctypes.util.find_library("X11")
            if not library_name:
                return False
            lib = ctypes.CDLL(library_name)
            lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
            lib.XOpenDisplay.restype = ctypes.c_void_p
            lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
            lib.XCloseDisplay.restype = ctypes.c_int
            lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            lib.XDefaultRootWindow.restype = ctypes.c_ulong
            lib.XInternAtom.argtypes = [
                ctypes.c_void_p,
                ctypes.c_char_p,
                ctypes.c_int,
            ]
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
            lib.XChangeProperty.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_void_p,
                ctypes.c_int,
            ]
            lib.XChangeProperty.restype = ctypes.c_int
            lib.XGetGeometry.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_uint),
                ctypes.POINTER(ctypes.c_uint),
                ctypes.POINTER(ctypes.c_uint),
                ctypes.POINTER(ctypes.c_uint),
            ]
            lib.XGetGeometry.restype = ctypes.c_int
            lib.XTranslateCoordinates.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(ctypes.c_ulong),
            ]
            lib.XTranslateCoordinates.restype = ctypes.c_int
            lib.XGetInputFocus.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_ulong),
                ctypes.POINTER(ctypes.c_int),
            ]
            lib.XGetInputFocus.restype = ctypes.c_int
            lib.XSetErrorHandler.argtypes = [ctypes.c_void_p]
            lib.XSetErrorHandler.restype = ctypes.c_void_p
            lib.XFlush.argtypes = [ctypes.c_void_p]
            lib.XFlush.restype = ctypes.c_int
            lib.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib.XSync.restype = ctypes.c_int
            lib.XFree.argtypes = [ctypes.c_void_p]
            lib.XFree.restype = ctypes.c_int
            lib.XDeleteProperty.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
                ctypes.c_ulong,
            ]
            lib.XDeleteProperty.restype = ctypes.c_int

            display = lib.XOpenDisplay(None)
            if not display:
                return False
            self._lib = lib
            self._display = display
            self._root = lib.XDefaultRootWindow(display)
            return True
        except Exception:
            logger.debug("Recovered from error in X11DisplayConnection.open", exc_info=True)
            self.close()
            return False

    def _atom(self, name):
        atom = self._atoms.get(name)
        if atom is None:
            atom = int(
                self._lib.XInternAtom(
                    self._display, name.encode("ascii"), 0
                )
            )
            self._atoms[name] = atom
        return atom

    def _get_property_values(self, window, name, property_type):
        if not self.open():
            return None
        actual_type = ctypes.c_ulong()
        actual_format = ctypes.c_int()
        nitems = ctypes.c_ulong()
        bytes_after = ctypes.c_ulong()
        prop = ctypes.c_void_p()
        status = self._lib.XGetWindowProperty(
            self._display,
            int(window),
            self._atom(name),
            0,
            1024,
            0,
            property_type,
            ctypes.byref(actual_type),
            ctypes.byref(actual_format),
            ctypes.byref(nitems),
            ctypes.byref(bytes_after),
            ctypes.byref(prop),
        )
        if status != 0 or not prop.value:
            return None
        try:
            if actual_format.value == 32:
                values = (ctypes.c_ulong * nitems.value).from_address(
                    prop.value
                )
                return [int(value) for value in values]
            if actual_format.value == 8:
                return ctypes.string_at(prop.value, nitems.value)
            return None
        finally:
            self._lib.XFree(prop)

    def active_window(self):
        values = self._get_property_values(
            self._root, "_NET_ACTIVE_WINDOW", _XA_WINDOW
        )
        if values and values[0]:
            return int(values[0])
        if not self.open():
            return None
        focus = ctypes.c_ulong()
        revert = ctypes.c_int()
        old_handler = self._lib.XSetErrorHandler(_IGNORE_X_ERROR)
        try:
            self._lib.XGetInputFocus(
                self._display, ctypes.byref(focus), ctypes.byref(revert)
            )
            self._lib.XSync(self._display, 0)
        finally:
            self._lib.XSetErrorHandler(old_handler)
        # 0 = None, 1 = PointerRoot are not real client windows.
        if focus.value > 1:
            return int(focus.value)
        return None

    def window_rect(self, window):
        if not window or not self.open():
            return None
        lib = self._lib
        root_ret = ctypes.c_ulong()
        x = ctypes.c_int()
        y = ctypes.c_int()
        width = ctypes.c_uint()
        height = ctypes.c_uint()
        border = ctypes.c_uint()
        depth = ctypes.c_uint()
        old_handler = lib.XSetErrorHandler(_IGNORE_X_ERROR)
        try:
            ok = lib.XGetGeometry(
                self._display,
                int(window),
                ctypes.byref(root_ret),
                ctypes.byref(x),
                ctypes.byref(y),
                ctypes.byref(width),
                ctypes.byref(height),
                ctypes.byref(border),
                ctypes.byref(depth),
            )
            if not ok:
                lib.XSync(self._display, 0)
                return None
            abs_x = ctypes.c_int()
            abs_y = ctypes.c_int()
            child = ctypes.c_ulong()
            ok = lib.XTranslateCoordinates(
                self._display,
                int(window),
                self._root,
                0,
                0,
                ctypes.byref(abs_x),
                ctypes.byref(abs_y),
                ctypes.byref(child),
            )
            lib.XSync(self._display, 0)
            if not ok:
                return None
            return (
                abs_x.value,
                abs_y.value,
                width.value,
                height.value,
            )
        finally:
            lib.XSetErrorHandler(old_handler)

    def _set_cardinal_property(self, window, name, values):
        atom = self._atom(name)
        data = (ctypes.c_ulong * len(values))(
            *[int(value) for value in values]
        )
        old_handler = self._lib.XSetErrorHandler(_IGNORE_X_ERROR)
        try:
            self._lib.XChangeProperty(
                self._display,
                int(window),
                atom,
                _XA_CARDINAL,
                32,
                _PROP_MODE_REPLACE,
                ctypes.cast(data, ctypes.c_void_p),
                len(values),
            )
            self._lib.XSync(self._display, 0)
        finally:
            self._lib.XSetErrorHandler(old_handler)

    def set_window_property_values(self, window, name, values):
        """Set a CARDINAL-32 property on an X11 window."""
        if not window or not self.open():
            return False
        try:
            self._set_cardinal_property(window, name, values)
            self._lib.XFlush(self._display)
            return True
        except Exception:
            logger.debug("Recovered from error in X11DisplayConnection.set_window_property_values", exc_info=True)
            return False

    def delete_window_property(self, window, name):
        """Delete a property from an X11 window."""
        if not window or not self.open():
            return False
        old_handler = self._lib.XSetErrorHandler(_IGNORE_X_ERROR)
        try:
            self._lib.XDeleteProperty(
                self._display,
                int(window),
                self._atom(name),
            )
            self._lib.XSync(self._display, 0)
            return True
        except Exception:
            logger.debug("Recovered from error in X11DisplayConnection.delete_window_property", exc_info=True)
            return False
        finally:
            self._lib.XSetErrorHandler(old_handler)

    def set_strut(self, window, edge, height, monitor_rect, screen_size):
        if not window or not self.open():
            return False
        partial, legacy = compute_struts(
            edge, height, monitor_rect, screen_size
        )
        signature = (int(window), tuple(partial), tuple(legacy))
        if signature == self._last_strut:
            return True
        self._set_cardinal_property(
            window, "_NET_WM_STRUT_PARTIAL", partial
        )
        self._set_cardinal_property(window, "_NET_WM_STRUT", legacy)
        self._lib.XFlush(self._display)
        self._last_strut = signature
        return True

    def clear_strut(self, window):
        if self._last_strut is None:
            return True
        if not window or not self.open():
            return False
        zero_legacy = [0, 0, 0, 0]
        zero_partial = [0] * 12
        self._set_cardinal_property(
            window, "_NET_WM_STRUT_PARTIAL", zero_partial
        )
        self._set_cardinal_property(window, "_NET_WM_STRUT", zero_legacy)
        self._lib.XFlush(self._display)
        self._last_strut = None
        return True

    def output_names(self):
        if self._output_names is not None:
            return dict(self._output_names)
        self._output_names = {}
        if not self.open():
            return {}
        try:
            xrandr_name = ctypes.util.find_library("Xrandr")
            if not xrandr_name:
                return {}
            xrandr = ctypes.CDLL(xrandr_name)
            xrandr.XRRGetScreenResourcesCurrent.argtypes = [
                ctypes.c_void_p,
                ctypes.c_ulong,
            ]
            xrandr.XRRGetScreenResourcesCurrent.restype = (
                ctypes.POINTER(_XRRScreenResources)
            )
            xrandr.XRRGetOutputInfo.argtypes = [
                ctypes.c_void_p,
                ctypes.POINTER(_XRRScreenResources),
                ctypes.c_ulong,
            ]
            xrandr.XRRGetOutputInfo.restype = ctypes.POINTER(_XRROutputInfo)
            xrandr.XRRFreeOutputInfo.argtypes = [
                ctypes.POINTER(_XRROutputInfo)
            ]
            xrandr.XRRFreeOutputInfo.restype = None
            xrandr.XRRFreeScreenResources.argtypes = [
                ctypes.POINTER(_XRRScreenResources)
            ]
            xrandr.XRRFreeScreenResources.restype = None
            resources = xrandr.XRRGetScreenResourcesCurrent(
                self._display, self._root
            )
            if not resources:
                return {}
            try:
                names = {}
                for index in range(resources.contents.noutput):
                    output_id = int(resources.contents.outputs[index])
                    info = xrandr.XRRGetOutputInfo(
                        self._display, resources, output_id
                    )
                    if not info:
                        continue
                    try:
                        raw_name = info.contents.name
                        if raw_name:
                            names[output_id] = raw_name.decode(
                                "utf-8", "replace"
                            )
                    finally:
                        xrandr.XRRFreeOutputInfo(info)
                self._output_names = names
            finally:
                xrandr.XRRFreeScreenResources(resources)
            return dict(self._output_names)
        except Exception:
            logger.debug("Recovered from error in X11DisplayConnection.output_names", exc_info=True)
            self._output_names = {}
            return {}

    def refresh_outputs(self):
        self._output_names = None
        return True

    def close(self):
        if self._display and self._lib:
            try:
                self._lib.XCloseDisplay(self._display)
            except Exception:
                logger.debug("Could not close X11 display", exc_info=True)
        self._display = None
        self._root = None
        self._atoms = {}


def _monitor_output_id(monitor):
    if GdkX11 is None or monitor is None:
        return None
    try:
        return int(GdkX11.X11Monitor.get_output(monitor))
    except Exception:
        logger.debug("Recovered from error in _monitor_output_id", exc_info=True)
        return None


def _monitor_for_window_rect(display, rect):
    if display is None or rect is None:
        return None
    x, y, width, height = rect
    center_x = x + width / 2.0
    center_y = y + height / 2.0
    for index in range(display.get_n_monitors()):
        monitor = display.get_monitor(index)
        mx, my, mw, mh = monitor_rect(monitor)
        if mx <= center_x < mx + mw and my <= center_y < my + mh:
            return monitor
    best = None
    best_area = 0
    for index in range(display.get_n_monitors()):
        monitor = display.get_monitor(index)
        mx, my, mw, mh = monitor_rect(monitor)
        overlap_w = max(0, min(x + width, mx + mw) - max(x, mx))
        overlap_h = max(0, min(y + height, my + mh) - max(y, my))
        area = overlap_w * overlap_h
        if area > best_area:
            best = monitor
            best_area = area
    return best


class X11PanelOutputProvider(PanelOutputProvider):
    """Resolve X11 monitors and track the active output via EWMH."""

    def __init__(self, connection=None, display_getter=None):
        self._connection = connection or X11DisplayConnection()
        self._display_getter = display_getter or get_display
        self._active_callback = None
        self._active_source_id = None
        self._last_active_output = None

    def _display(self):
        try:
            return self._display_getter()
        except Exception:
            logger.debug("Recovered from error in X11PanelOutputProvider._display", exc_info=True)
            return None

    def connector_for_monitor(self, monitor):
        if monitor is None:
            return None
        output_id = _monitor_output_id(monitor)
        if output_id is not None:
            names = self._connection.output_names()
            name = names.get(output_id)
            if name:
                return name
        try:
            model = monitor.get_model()
        except Exception:
            logger.debug("Recovered from error in X11PanelOutputProvider.connector_for_monitor", exc_info=True)
            model = None
        if _looks_like_connector(model):
            return model
        return None

    def monitor_for_connector(self, name):
        if not name:
            return None
        display = self._display()
        if display is None:
            return None
        for index in range(display.get_n_monitors()):
            monitor = display.get_monitor(index)
            if self.connector_for_monitor(monitor) == name:
                return monitor
        return None

    def _internal_connector(self):
        display = self._display()
        if display is None:
            return None
        for index in range(display.get_n_monitors()):
            monitor = display.get_monitor(index)
            name = self.connector_for_monitor(monitor)
            if _is_internal_connector(name):
                return name
        return None

    def _first_connector(self):
        display = self._display()
        if display is None:
            return None
        for index in range(display.get_n_monitors()):
            name = self.connector_for_monitor(display.get_monitor(index))
            if name:
                return name
        return None

    def query_active_output(self):
        if not self._connection.open():
            return None
        window = self._connection.active_window()
        if not window:
            return None
        rect = self._connection.window_rect(window)
        if rect is None:
            return None
        display = self._display()
        monitor = _monitor_for_window_rect(display, rect)
        return self.connector_for_monitor(monitor)

    def resolve(self, policy, last_output=None):
        display = self._display()
        if display is None or display.get_n_monitors() < 1:
            return None, None
        internal = self._internal_connector()
        active = self.query_active_output()
        first = self._first_connector()
        candidates = []
        if policy == DOCK_MONITOR_BUILT_IN:
            candidates.extend([internal, last_output, active])
        elif policy == DOCK_MONITOR_LAST_USED:
            candidates.extend([last_output, internal, active])
        else:  # active
            candidates.extend([active, internal, last_output])
        candidates.append(first)
        for name in candidates:
            monitor = self.monitor_for_connector(name)
            if monitor is not None:
                return monitor, name
        monitor = screen_primary_monitor(display) or first_monitor(display)
        if monitor is not None:
            return monitor, self.connector_for_monitor(monitor)
        return None, None

    def refresh(self):
        if hasattr(self._connection, "refresh_outputs"):
            self._connection.refresh_outputs()
        return True

    def start_active_tracking(self, callback):
        self._active_callback = callback
        if self._active_source_id is None:
            self._active_source_id = GLib.timeout_add(
                1000, self._active_tick
            )
        self._active_tick()
        return True

    def stop_active_tracking(self):
        if self._active_source_id is not None:
            try:
                GLib.source_remove(self._active_source_id)
            except (AttributeError, TypeError):
                pass
            self._active_source_id = None
        self._active_callback = None
        return True

    def _active_tick(self):
        if self._active_callback is None:
            return False
        name = self.query_active_output()
        if name and name != self._last_active_output:
            self._last_active_output = name
            monitor = self.monitor_for_connector(name)
            if monitor is not None:
                self._active_callback(monitor, name)
        return True


class X11ResizeGuide:
    """Undecorated, click-through strip marking the projected panel edge."""

    def __init__(self, backend, monitor=None, edge="bottom"):
        self.backend = backend
        self.edge = edge if edge in ("top", "bottom") else "bottom"
        self._monitor = monitor
        self.window = Gtk.Window(title="Viboard resize guide")
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_can_focus(False)
        self.window.set_accept_focus(False)
        self.window.set_focus_on_map(False)
        self.window.set_skip_taskbar_hint(True)
        self.window.set_skip_pager_hint(True)
        self.window.set_keep_above(True)
        try:
            self.window.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        except (AttributeError, TypeError):
            pass
        self.window.set_size_request(-1, RESIZE_GUIDE_HEIGHT)
        self._area = Gtk.DrawingArea()
        self._area.connect("draw", self.on_draw)
        self.window.add(self._area)
        self.window.connect("realize", self.on_realize)
        self._update_monitor_size(monitor)

    def _update_monitor_size(self, monitor):
        if monitor is None:
            return
        try:
            geometry = monitor.get_geometry()
            width = int(geometry.width)
        except (AttributeError, TypeError, ValueError):
            width = 0
        if width > 1:
            self.window.set_size_request(width, RESIZE_GUIDE_HEIGHT)

    def on_realize(self, widget):
        gdk_window = widget.get_window()
        if gdk_window is None:
            return
        try:
            gdk_window.set_pass_through(True)
        except (AttributeError, TypeError):
            pass
        try:
            import cairo

            gdk_window.input_shape_combine_region(cairo.Region(), 0, 0)
        except Exception:
            logger.debug(
                "Could not clear X11 input shape", exc_info=True
            )

    def show(self, margin_top, monitor=None):
        if monitor is not None:
            self._monitor = monitor
            self._update_monitor_size(monitor)
        if self._monitor is None:
            return False
        geometry = self._monitor.get_geometry()
        monitor_rect = (
            geometry.x,
            geometry.y,
            geometry.width,
            geometry.height,
        )
        x, y, width, height = compute_guide_geometry(
            self.edge,
            monitor_rect,
            self.backend._height,
            margin_top,
            self.backend._get_screen_size(),
        )
        self.window.set_size_request(width, height)
        gdk_window = self.window.get_window()
        if gdk_window is not None and hasattr(gdk_window, "move_resize"):
            gdk_window.move_resize(x, y, width, height)
        else:
            self.window.resize(width, height)
            self.window.move(x, y)
        self.window.show_all()
        self.window.queue_draw()
        return True

    def hide(self):
        self.window.hide()
        return True

    def destroy(self):
        self.window.destroy()
        return True

    def on_draw(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        if width <= 0 or height <= 0:
            return False
        cr.set_source_rgba(0.04, 0.06, 0.09, 1.0)
        cr.rectangle(0, 0, width, height)
        cr.fill()
        if height > 2:
            cr.set_source_rgba(0.24, 0.82, 1.0, 1.0)
            cr.rectangle(0, 1, width, height - 2)
            cr.fill()
        return False


class X11PanelBackend(PanelBackend):
    """EWMH docked-panel backend for X11 sessions."""

    name = "x11-ewmh"
    manages_window_geometry = True

    def __init__(
        self,
        connection=None,
        output_provider=None,
        display_getter=None,
        screen_size_getter=None,
    ):
        self._connection = connection or X11DisplayConnection()
        self._owns_connection = connection is None
        self._display_getter = display_getter or get_display
        self._screen_size_getter = screen_size_getter
        self._output_provider = output_provider or X11PanelOutputProvider(
            connection=self._connection,
            display_getter=self._display_getter,
        )
        self._window = None
        self._window_xid = None
        self._realize_handler_id = None
        self._map_handler_id = None
        self._strut_signature = None
        self._edge = "bottom"
        self._height = 320
        self._monitor = None
        self.reason = None
        display = self._get_display()
        if display is None:
            self.reason = "no GDK display"
            self._available = False
        elif display.__class__.__name__ != "X11Display":
            self.reason = "the GDK display is not X11"
            self._available = False
        else:
            self._available = True

    @property
    def available(self):
        return self._available

    def _get_display(self):
        try:
            return self._display_getter()
        except Exception:
            logger.debug("Recovered from error in X11PanelBackend._get_display", exc_info=True)
            return None

    def _get_screen_size(self):
        if self._screen_size_getter is not None:
            return self._screen_size_getter()
        try:
            screen = Gdk.Screen.get_default()
            if screen is not None:
                width = int(screen.get_width())
                height = int(screen.get_height())
                if width > 0 and height > 0:
                    return width, height
        except (AttributeError, TypeError, ValueError):
            pass
        display = self._get_display()
        if display is not None and display.get_n_monitors() > 0:
            max_x = max_y = 0
            for index in range(display.get_n_monitors()):
                mx, my, mw, mh = monitor_rect(
                    display.get_monitor(index)
                )
                max_x = max(max_x, mx + mw)
                max_y = max(max_y, my + mh)
            if max_x > 0 and max_y > 0:
                return max_x, max_y
        return 0, 0

    def _window_xid_for(self, window):
        xid = getattr(window, "xid", None)
        if xid is not None:
            return int(xid)
        get_window = getattr(window, "get_window", None)
        if get_window is None:
            return None
        gdk_window = get_window()
        if gdk_window is None:
            return None
        if GdkX11 is not None:
            try:
                return int(GdkX11.X11Window.get_xid(gdk_window))
            except Exception:
                logger.debug(
                    "Could not read X11 window id via GdkX11", exc_info=True
                )
        try:
            return int(gdk_window.get_xid())
        except Exception:
            logger.debug("Recovered from error in X11PanelBackend._window_xid_for", exc_info=True)
            return None

    def _apply_geometry(self, window):
        if window is None or self._monitor is None:
            return False
        monitor_bounds = monitor_rect(self._monitor)
        x, y, width, height = compute_panel_geometry(
            self._edge,
            self._height,
            monitor_bounds,
            self._get_screen_size(),
        )
        set_size_request = getattr(window, "set_size_request", None)
        if set_size_request is not None:
            set_size_request(width, height)
        gdk_window = None
        get_window = getattr(window, "get_window", None)
        if get_window is not None:
            gdk_window = get_window()
        if gdk_window is not None and hasattr(gdk_window, "move_resize"):
            gdk_window.move_resize(x, y, width, height)
        else:
            window.resize(width, height)
            window.move(x, y)
        return True

    def _update_strut(self, window):
        xid = self._window_xid
        if xid is None:
            xid = self._window_xid_for(window)
            self._window_xid = xid
        if xid is None or self._monitor is None:
            return False
        if not self._connection.open():
            self.reason = "could not connect to the X server"
            return False
        monitor_bounds = monitor_rect(self._monitor)
        screen_size = self._get_screen_size()
        partial, legacy = compute_struts(
            self._edge, self._height, monitor_bounds, screen_size
        )
        signature = (int(xid), tuple(partial), tuple(legacy))
        if signature == self._strut_signature:
            return True
        if not self._connection.set_strut(
            xid,
            self._edge,
            self._height,
            monitor_bounds,
            screen_size,
        ):
            return False
        self._strut_signature = signature
        return True

    def _on_window_realize(self, widget):
        if widget is not self._window:
            return
        self._window_xid = self._window_xid_for(widget)
        self._apply_geometry(widget)
        self._update_strut(widget)

    def _on_window_map(self, widget, event=None):
        # Hide/show only unmaps and maps the window; realize is not emitted
        # again, so re-assert the panel position on every map as well.
        if widget is not self._window:
            return False
        self._window_xid = self._window_xid_for(widget)
        self._apply_geometry(widget)
        self._update_strut(widget)
        return False

    def attach(self, window, edge, height, monitor=None):
        if not self.available:
            return False
        if not self._connection.open():
            self.reason = "could not connect to the X server"
            return False
        if monitor is None:
            monitor = screen_primary_monitor(self._get_display())
        if monitor is None:
            self.reason = "no X11 monitor is available"
            return False
        self._window = window
        self._monitor = monitor
        self._edge = edge if edge in ("top", "bottom") else "bottom"
        try:
            self._height = max(1, int(round(float(height))))
        except (TypeError, ValueError):
            self._height = 320
        window.set_decorated(False)
        window.set_type_hint(Gdk.WindowTypeHint.DOCK)
        window.set_keep_above(True)
        window.set_skip_taskbar_hint(True)
        window.set_skip_pager_hint(True)
        window.stick()
        connect = getattr(window, "connect", None)
        if connect is not None:
            try:
                self._realize_handler_id = connect(
                    "realize", self._on_window_realize
                )
                self._map_handler_id = connect(
                    "map-event", self._on_window_map
                )
            except (TypeError, AttributeError):
                self._realize_handler_id = None
                self._map_handler_id = None
        self._window_xid = self._window_xid_for(window)
        self._apply_geometry(window)
        self._update_strut(window)
        return True

    def set_monitor(self, window, monitor):
        if window is not self._window or monitor is None:
            return False
        self._monitor = monitor
        self._apply_geometry(window)
        self._update_strut(window)
        return True

    def set_height(self, window, height):
        if window is not self._window:
            return False
        try:
            self._height = max(1, int(round(float(height))))
        except (TypeError, ValueError):
            return False
        self._apply_geometry(window)
        self._update_strut(window)
        return True

    def resolve_monitor(self, policy, last_output=None):
        return self._output_provider.resolve(policy, last_output)

    def refresh_outputs(self):
        return self._output_provider.refresh()

    def start_active_tracking(self, callback):
        return self._output_provider.start_active_tracking(callback)

    def stop_active_tracking(self):
        return self._output_provider.stop_active_tracking()

    def query_active_output(self):
        return self._output_provider.query_active_output()

    def create_resize_guide(self, monitor=None, edge="bottom"):
        if not self.available:
            return None
        monitor = monitor or self._monitor or screen_primary_monitor(
            self._get_display()
        )
        if monitor is None:
            return None
        try:
            return X11ResizeGuide(self, monitor, edge)
        except Exception:
            logger.debug("Recovered from error in X11PanelBackend.create_resize_guide", exc_info=True)
            return None

    def show_resize_guide(self, guide, margin_top, monitor=None):
        if guide is None:
            return False
        try:
            return bool(guide.show(margin_top, monitor or self._monitor))
        except Exception:
            logger.debug("Recovered from error in X11PanelBackend.show_resize_guide", exc_info=True)
            return False

    def hide_resize_guide(self, guide):
        if guide is None:
            return False
        try:
            return bool(guide.hide())
        except Exception:
            logger.debug("Recovered from error in X11PanelBackend.hide_resize_guide", exc_info=True)
            return False

    def destroy_resize_guide(self, guide):
        if guide is None:
            return False
        try:
            return bool(guide.destroy())
        except Exception:
            logger.debug("Recovered from error in X11PanelBackend.destroy_resize_guide", exc_info=True)
            return False

    def close(self):
        self.stop_active_tracking()
        if self._window_xid is not None:
            try:
                self._connection.clear_strut(self._window_xid)
            except Exception:
                logger.debug(
                    "Could not clear X11 window strut", exc_info=True
                )
        self._strut_signature = None
        if self._owns_connection:
            self._connection.close()
        self._window = None
        self._window_xid = None
        self._realize_handler_id = None
