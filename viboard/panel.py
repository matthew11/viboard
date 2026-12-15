"""Screen-edge panel backends for the docked keyboard mode.

The first backend uses ``wlr-layer-shell`` through ``libgtk-layer-shell``.
KWin on Plasma Wayland implements the protocol, including exclusive zones,
so the compositor reserves the panel height from the workspace.

The interface is deliberately small and backend agnostic: a future GNOME
Shell extension backend can resolve monitors and reserve space without
touching ``window.py``.
"""

import ctypes
import ctypes.util
import os
import re

from .environment import is_kde_environment, is_wayland_session
from .gtk import Gdk, Gio, GLib, Gtk


WINDOW_MODE_FLOATING = "floating"
WINDOW_MODE_DOCK_TOP = "dock_top"
WINDOW_MODE_DOCK_BOTTOM = "dock_bottom"
WINDOW_MODES = (
    WINDOW_MODE_FLOATING,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_DOCK_BOTTOM,
)
DOCK_EDGES = {
    WINDOW_MODE_DOCK_TOP: "top",
    WINDOW_MODE_DOCK_BOTTOM: "bottom",
}

DOCK_MONITOR_BUILT_IN = "built_in"
DOCK_MONITOR_ACTIVE = "active"
DOCK_MONITOR_LAST_USED = "last_used"
DOCK_MONITOR_POLICIES = (
    DOCK_MONITOR_BUILT_IN,
    DOCK_MONITOR_ACTIVE,
    DOCK_MONITOR_LAST_USED,
)
DOCK_MONITOR_LABELS = {
    DOCK_MONITOR_BUILT_IN: "Built-in display",
    DOCK_MONITOR_ACTIVE: "Active display",
    DOCK_MONITOR_LAST_USED: "Last used display",
}

DOCK_HEIGHT_DEFAULT = 320
DOCK_HEIGHT_MIN = 120
DOCK_HEIGHT_MAX = 1200
DOCK_HEIGHT_STEP = 10

DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT = 12
DOCK_RESIZE_HANDLE_HEIGHT_MIN = 6
DOCK_RESIZE_HANDLE_HEIGHT_MAX = 48
DOCK_RESIZE_HANDLE_HEIGHT_STEP = 2

# Thin guide surface shown at the projected panel edge while dragging.
RESIZE_GUIDE_HEIGHT = 6

# wlr-layer-shell enums
LAYER_TOP = 2
LAYER_OVERLAY = 3
EDGE_LEFT = 0
EDGE_RIGHT = 1
EDGE_TOP = 2
EDGE_BOTTOM = 3
KEYBOARD_MODE_NONE = 0

_INTERNAL_CONNECTOR_PREFIXES = ("edp", "lvds", "dsi")


def _gpointer(obj):
    """Return the underlying C pointer of a PyGObject instance."""
    python_api = ctypes.pythonapi
    python_api.PyCapsule_GetPointer.restype = ctypes.c_void_p
    python_api.PyCapsule_GetPointer.argtypes = [
        ctypes.py_object,
        ctypes.c_char_p,
    ]
    return python_api.PyCapsule_GetPointer(obj.__gpointer__, None)


def _display():
    try:
        return Gdk.Display.get_default()
    except Exception:
        return None


def _screen_primary_monitor(display):
    """Return a sensible primary monitor without relying on Plasma tooling."""
    if display is None:
        return None
    try:
        screen = Gdk.Screen.get_default()
        if screen is not None:
            index = screen.get_primary_monitor()
            if index is not None and 0 <= index < display.get_n_monitors():
                return display.get_monitor(index)
    except (AttributeError, TypeError):
        pass
    if display.get_n_monitors() > 0:
        return display.get_monitor(0)
    return None


def _first_monitor(display):
    if display is None or display.get_n_monitors() < 1:
        return None
    return display.get_monitor(0)


def _monitor_rect(monitor):
    geometry = monitor.get_geometry()
    return (geometry.x, geometry.y, geometry.width, geometry.height)


def _find_monitor_for_rect(display, rect):
    if display is None or rect is None:
        return None
    x, y, width, height = rect
    best = None
    best_score = None
    for index in range(display.get_n_monitors()):
        monitor = display.get_monitor(index)
        mx, my, mw, mh = _monitor_rect(monitor)
        # Scaled logical geometry can round by a pixel; do not map a stale
        # output entry to an unrelated monitor.
        if abs(mx - x) > 2 or abs(my - y) > 2:
            continue
        if abs(mw - width) > 4 or abs(mh - height) > 4:
            continue
        score = abs(mx - x) + abs(my - y) + abs(mw - width) + abs(mh - height)
        if best_score is None or score < best_score:
            best = monitor
            best_score = score
    return best


def _is_internal_connector(name):
    if not name:
        return False
    lowered = name.lower()
    return any(lowered.startswith(prefix) for prefix in _INTERNAL_CONNECTOR_PREFIXES)


class PanelBackend:
    """Interface every docked-panel backend implements."""

    name = "none"
    available = False

    def attach(self, window, edge, height, monitor=None):
        return False

    def set_monitor(self, window, monitor):
        return False

    def set_height(self, window, height):
        return False

    def create_resize_guide(self, monitor=None, edge="bottom"):
        return None

    def show_resize_guide(self, guide, margin_top, monitor=None):
        return False

    def hide_resize_guide(self, guide):
        return False

    def destroy_resize_guide(self, guide):
        return False

    def resolve_monitor(self, policy, last_output=None):
        return None, None

    def refresh_outputs(self):
        return False

    def start_active_tracking(self, callback):
        return False

    def stop_active_tracking(self):
        return False


class NoopPanelBackend(PanelBackend):
    """Fallback used when the session has no layer-shell support."""

    name = "none"
    available = False

    def __init__(self, reason=None):
        self.reason = reason

    def resolve_monitor(self, policy, last_output=None):
        return _screen_primary_monitor(_display()), None


class LayerShellPanelBackend(PanelBackend):
    """Thin ctypes wrapper around the parts of gtk-layer-shell we need."""

    name = "gtk-layer-shell"
    available = False

    def __init__(self):
        self._lib = None
        self._available = False
        self._has_auto_zone = False
        self._has_margin = False
        self._keyboard_mode_name = "gtk_layer_set_keyboard_mode"
        self.reason = None
        self._load()

    def _load(self):
        try:
            library_path = (
                os.environ.get("VIBOARD_GTK_LAYER_SHELL_LIBRARY")
                or ctypes.util.find_library("gtk-layer-shell")
                or "libgtk-layer-shell.so.0"
            )
            lib = ctypes.CDLL(library_path)
            lib.gtk_layer_is_supported.restype = ctypes.c_int
            lib.gtk_layer_init_for_window.argtypes = [ctypes.c_void_p]
            lib.gtk_layer_set_namespace.argtypes = [
                ctypes.c_void_p,
                ctypes.c_char_p,
            ]
            lib.gtk_layer_set_layer.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
            ]
            lib.gtk_layer_set_anchor.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                ctypes.c_int,
            ]
            lib.gtk_layer_set_monitor.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
            ]
            if hasattr(lib, "gtk_layer_set_keyboard_mode"):
                lib.gtk_layer_set_keyboard_mode.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_int,
                ]
            elif hasattr(lib, "gtk_layer_set_keyboard_interactivity"):
                self._keyboard_mode_name = (
                    "gtk_layer_set_keyboard_interactivity"
                )
                lib.gtk_layer_set_keyboard_interactivity.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_int,
                ]
            else:
                self.reason = "gtk-layer-shell has no keyboard mode function"
                return

            if hasattr(lib, "gtk_layer_auto_exclusive_zone_enable"):
                lib.gtk_layer_auto_exclusive_zone_enable.argtypes = [
                    ctypes.c_void_p
                ]
                self._has_auto_zone = True
            if hasattr(lib, "gtk_layer_set_exclusive_zone"):
                lib.gtk_layer_set_exclusive_zone.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_int,
                ]
            elif not self._has_auto_zone:
                self.reason = "gtk-layer-shell has no exclusive zone function"
                return

            if hasattr(lib, "gtk_layer_set_margin"):
                lib.gtk_layer_set_margin.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_int,
                    ctypes.c_int,
                ]
                self._has_margin = True

            self._lib = lib
            if _display() is None:
                self.reason = "no GDK display"
                return
            self._available = bool(lib.gtk_layer_is_supported())
            if not self._available:
                self.reason = "the compositor does not support wlr-layer-shell"
        except OSError as exc:
            self.reason = f"libgtk-layer-shell could not be loaded: {exc}"
        except Exception as exc:  # pragma: no cover - defensive
            self.reason = f"gtk-layer-shell initialisation failed: {exc}"

    @property
    def available(self):
        return self._available

    def attach(self, window, edge, height, monitor=None):
        if not self._available or self._lib is None:
            return False
        window_ptr = _gpointer(window)
        self._lib.gtk_layer_init_for_window(window_ptr)
        self._lib.gtk_layer_set_namespace(window_ptr, b"viboard-panel")
        self._lib.gtk_layer_set_layer(window_ptr, LAYER_TOP)
        vertical_edge = EDGE_TOP if edge == "top" else EDGE_BOTTOM
        for anchor_edge in (EDGE_LEFT, EDGE_RIGHT, vertical_edge):
            self._lib.gtk_layer_set_anchor(window_ptr, anchor_edge, 1)
        if monitor is not None:
            self._lib.gtk_layer_set_monitor(window_ptr, _gpointer(monitor))
        getattr(self._lib, self._keyboard_mode_name)(
            window_ptr, KEYBOARD_MODE_NONE
        )
        if self._has_auto_zone:
            self._lib.gtk_layer_auto_exclusive_zone_enable(window_ptr)
        elif hasattr(self._lib, "gtk_layer_set_exclusive_zone"):
            self._lib.gtk_layer_set_exclusive_zone(
                window_ptr, max(1, int(height))
            )
        if hasattr(self._lib, "gtk_layer_set_margin"):
            for margin_edge in (EDGE_LEFT, EDGE_RIGHT, EDGE_TOP, EDGE_BOTTOM):
                self._lib.gtk_layer_set_margin(window_ptr, margin_edge, 0)
        return True

    def set_monitor(self, window, monitor):
        if not self._available or self._lib is None or monitor is None:
            return False
        self._lib.gtk_layer_set_monitor(_gpointer(window), _gpointer(monitor))
        return True

    def set_height(self, window, height):
        if not self._available or self._lib is None:
            return False
        if self._has_auto_zone:
            # The auto zone follows the window size request on its own.
            return False
        if hasattr(self._lib, "gtk_layer_set_exclusive_zone"):
            self._lib.gtk_layer_set_exclusive_zone(
                _gpointer(window), max(1, int(height))
            )
            return True
        return False

    def create_resize_guide(self, monitor=None, edge="bottom"):
        if not self.available or self._lib is None or not self._has_margin:
            return None
        try:
            return LayerShellResizeGuide(self, monitor, edge)
        except Exception:
            return None

    def show_resize_guide(self, guide, margin_top, monitor=None):
        if guide is None or not self.available or self._lib is None:
            return False
        try:
            guide.show(margin_top, monitor)
            return True
        except Exception:
            return False

    def hide_resize_guide(self, guide):
        if guide is None:
            return False
        try:
            guide.hide()
            return True
        except Exception:
            return False

    def destroy_resize_guide(self, guide):
        if guide is None:
            return False
        try:
            guide.destroy()
            return True
        except Exception:
            return False


class LayerShellResizeGuide:
    """Thin full-width layer-shell surface marking the projected panel edge."""

    def __init__(self, backend, monitor=None, edge="bottom"):
        self.backend = backend
        self._lib = backend._lib
        self.edge = edge if edge in ("top", "bottom") else "bottom"
        self._margin_edge = (
            EDGE_BOTTOM if self.edge == "bottom" else EDGE_TOP
        )
        self.window = Gtk.Window()
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_can_focus(False)
        self.window.set_accept_focus(False)
        self.window.set_focus_on_map(False)
        self.window.set_skip_taskbar_hint(True)
        self.window.set_skip_pager_hint(True)
        self.window.set_size_request(-1, RESIZE_GUIDE_HEIGHT)
        self._area = Gtk.DrawingArea()
        self._area.connect("draw", self.on_draw)
        self.window.add(self._area)
        self.window.connect("realize", self.on_realize)
        self._apply_monitor_size(monitor)
        self._attach(monitor)

    def on_realize(self, widget):
        gdk_window = widget.get_window()
        if gdk_window is None:
            return
        # The guide is purely visual: it must never take pointer focus or
        # block clicks/touches on the resize handle below it.
        try:
            gdk_window.set_pass_through(True)
        except (AttributeError, TypeError):
            pass
        try:
            import cairo

            gdk_window.input_shape_combine_region(cairo.Region(), 0, 0)
        except Exception:
            pass

    def _apply_monitor_size(self, monitor=None):
        width = 0
        try:
            geometry = monitor.get_geometry() if monitor is not None else None
            if geometry is not None and geometry.width > 0:
                width = int(geometry.width)
        except (AttributeError, TypeError, ValueError):
            pass
        if width <= 1:
            try:
                screen = Gdk.Screen.get_default()
                if screen is not None:
                    monitor_index = max(0, screen.get_primary_monitor())
                    geometry = screen.get_monitor_geometry(monitor_index)
                    if geometry is not None and geometry.width > 0:
                        width = int(geometry.width)
            except (AttributeError, TypeError, ValueError):
                pass
        if width > 1:
            # Without an explicit width the first layer-shell map is 1 px
            # wide until the compositor sends its configure event, which
            # makes the guide invisible during the first drag.
            self.window.set_size_request(width, RESIZE_GUIDE_HEIGHT)

    def _attach(self, monitor=None):
        lib = self._lib
        window_ptr = _gpointer(self.window)
        lib.gtk_layer_init_for_window(window_ptr)
        lib.gtk_layer_set_namespace(
            window_ptr, b"viboard-resize-guide"
        )
        lib.gtk_layer_set_layer(window_ptr, LAYER_OVERLAY)
        # Anchor the guide to the same edge as the panel.  It has exclusive
        # zone 0, so the compositor places it relative to the current panel
        # edge (after other panels' exclusive zones), which keeps the line in
        # sync with the actual keyboard top/bottom edge on every desktop.
        for anchor_edge in (
            EDGE_LEFT,
            EDGE_RIGHT,
            EDGE_BOTTOM if self.edge == "bottom" else EDGE_TOP,
        ):
            lib.gtk_layer_set_anchor(window_ptr, anchor_edge, 1)
        if monitor is not None:
            lib.gtk_layer_set_monitor(window_ptr, _gpointer(monitor))
        getattr(self._lib, self.backend._keyboard_mode_name)(
            window_ptr, KEYBOARD_MODE_NONE
        )
        if hasattr(lib, "gtk_layer_set_exclusive_zone"):
            lib.gtk_layer_set_exclusive_zone(window_ptr, 0)
        for margin_edge in (EDGE_LEFT, EDGE_RIGHT, EDGE_TOP, EDGE_BOTTOM):
            lib.gtk_layer_set_margin(window_ptr, margin_edge, 0)

    def show(self, margin_top, monitor=None):
        lib = self._lib
        window_ptr = _gpointer(self.window)
        if monitor is not None:
            lib.gtk_layer_set_monitor(window_ptr, _gpointer(monitor))
            self._apply_monitor_size(monitor)
        lib.gtk_layer_set_margin(
            window_ptr, self._margin_edge, int(round(margin_top))
        )
        self.window.show_all()
        self.window.queue_draw()

    def hide(self):
        self.window.hide()

    def destroy(self):
        self.window.destroy()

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


class KdeOutputMap:
    """Map Plasma connector names to GDK monitors using KWin D-Bus data."""

    _SCREEN_HEADER_RE = re.compile(r"\nScreen \d+:\n-+\n")
    _NAME_RE = re.compile(r"^Name:\s*(.+)$", re.MULTILINE)
    _ENABLED_RE = re.compile(r"^Enabled:\s*(\d+)$", re.MULTILINE)
    _GEOMETRY_RE = re.compile(
        r"^Geometry:\s*(-?\d+),(-?\d+),(\d+)x(\d+)$", re.MULTILINE
    )

    def __init__(self):
        self._outputs = {}
        self._connection = None
        self._loaded = False

    def invalidate(self):
        self._loaded = False

    def _get_connection(self):
        if self._connection is None:
            self._connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return self._connection

    def _fetch_support_information(self):
        try:
            connection = self._get_connection()
            result = connection.call_sync(
                "org.kde.KWin",
                "/KWin",
                "org.kde.KWin",
                "supportInformation",
                None,
                GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return result.unpack()[0]
        except (GLib.Error, AttributeError, TypeError, IndexError, ValueError):
            return None

    @classmethod
    def parse_support_information(cls, text):
        if not text:
            return {}
        blocks = cls._SCREEN_HEADER_RE.split(text)
        outputs = {}
        for block in blocks[1:]:
            name_match = cls._NAME_RE.search(block)
            geometry_match = cls._GEOMETRY_RE.search(block)
            if not name_match or not geometry_match:
                continue
            enabled_match = cls._ENABLED_RE.search(block)
            enabled = True
            if enabled_match is not None:
                enabled = enabled_match.group(1) != "0"
            name = name_match.group(1).strip()
            x, y, width, height = (
                int(geometry_match.group(1)),
                int(geometry_match.group(2)),
                int(geometry_match.group(3)),
                int(geometry_match.group(4)),
            )
            outputs[name] = (x, y, width, height, enabled)
        return outputs

    def refresh(self):
        text = self._fetch_support_information()
        if text is None:
            return False
        outputs = self.parse_support_information(text)
        if not outputs:
            return False
        self._outputs = outputs
        self._loaded = True
        return True

    def ensure_loaded(self):
        if not self._loaded:
            self.refresh()

    def connector_for_monitor(self, monitor):
        if monitor is None:
            return None
        self.ensure_loaded()
        x, y, width, height = _monitor_rect(monitor)
        for name, (ox, oy, ow, oh, enabled) in self._outputs.items():
            if not enabled:
                continue
            if abs(ox - x) <= 2 and abs(oy - y) <= 2:
                return name
        return None

    def monitor_for_connector(self, name):
        if not name:
            return None
        self.ensure_loaded()
        entry = self._outputs.get(name)
        if entry is None or not entry[4]:
            return None
        return _find_monitor_for_rect(_display(), entry[:4])

    def internal_connector(self):
        self.ensure_loaded()
        for name, entry in self._outputs.items():
            if entry[4] and _is_internal_connector(name):
                return name
        return None

    def first_connector(self):
        self.ensure_loaded()
        for name, entry in self._outputs.items():
            if entry[4]:
                return name
        return None

    def query_active_output(self):
        try:
            connection = self._get_connection()
            result = connection.call_sync(
                "org.kde.KWin",
                "/KWin",
                "org.kde.KWin",
                "activeOutputName",
                None,
                GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return result.unpack()[0]
        except (GLib.Error, AttributeError, TypeError, IndexError, ValueError):
            return None

    def resolve(self, policy, last_output=None):
        display = _display()
        self.ensure_loaded()
        candidates = []
        if policy == DOCK_MONITOR_BUILT_IN:
            candidates.append(self.internal_connector())
            candidates.append(last_output)
            candidates.append(self.query_active_output())
        elif policy == DOCK_MONITOR_LAST_USED:
            candidates.append(last_output)
            candidates.append(self.internal_connector())
            candidates.append(self.query_active_output())
        else:  # active
            candidates.append(self.query_active_output())
            candidates.append(self.internal_connector())
            candidates.append(last_output)
        candidates.append(self.first_connector())

        for name in candidates:
            monitor = self.monitor_for_connector(name)
            if monitor is not None:
                return monitor, name

        monitor = _screen_primary_monitor(display) or _first_monitor(display)
        if monitor is not None:
            connector = self.connector_for_monitor(monitor)
            return monitor, connector
        return None, None


class ActiveOutputTracker:
    """Poll KWin's active output without a subprocess.

    ``org.kde.KWin.activeOutputName`` has no change signal, so a light
    one-second poll is used. The window also triggers an immediate query
    when KWin reports that the virtual keyboard became active.
    """

    def __init__(self, callback):
        self._callback = callback
        self._connection = None
        self._source_id = None
        self._pending = False
        self._running = False
        self._last_name = None

    def _get_connection(self):
        if self._connection is None:
            self._connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return self._connection

    def start(self):
        if self._source_id is not None:
            return
        self._running = True
        self._source_id = GLib.timeout_add(1000, self._tick)
        self._tick()

    def stop(self):
        self._running = False
        if self._source_id is not None:
            GLib.source_remove(self._source_id)
            self._source_id = None
        self._pending = False

    def _tick(self):
        if not self._running:
            return False
        if not self._pending:
            self._query()
        return True

    def _query(self):
        try:
            connection = self._get_connection()
        except GLib.Error:
            return
        self._pending = True
        try:
            connection.call(
                "org.kde.KWin",
                "/KWin",
                "org.kde.KWin",
                "activeOutputName",
                None,
                GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
                self._on_result,
                None,
            )
        except GLib.Error:
            self._pending = False

    def _on_result(self, connection, result, user_data):
        self._pending = False
        if not self._running:
            return
        try:
            name = connection.call_finish(result).unpack()[0]
        except (GLib.Error, AttributeError, TypeError, IndexError, ValueError):
            return
        if name and name != self._last_name:
            self._last_name = name
            self._callback(name)


class KdeLayerShellPanelBackend(LayerShellPanelBackend):
    """KDE Plasma Wayland implementation of the panel backend."""

    name = "kde-layer-shell"

    def __init__(self):
        super().__init__()
        self.output_map = KdeOutputMap()
        self.active_tracker = ActiveOutputTracker(self._on_active_output)
        self._active_callback = None

    @property
    def available(self):
        return (
            self._available
            and is_kde_environment()
            and is_wayland_session()
        )

    def resolve_monitor(self, policy, last_output=None):
        if not self.available:
            return NoopPanelBackend().resolve_monitor(policy, last_output)
        return self.output_map.resolve(policy, last_output)

    def refresh_outputs(self):
        self.output_map.invalidate()
        return self.output_map.refresh()

    def start_active_tracking(self, callback):
        self._active_callback = callback
        self.active_tracker.start()

    def stop_active_tracking(self):
        self.active_tracker.stop()
        self._active_callback = None

    def query_active_output(self):
        return self.output_map.query_active_output()

    def _on_active_output(self, name):
        monitor = self.output_map.monitor_for_connector(name)
        if monitor is None or self._active_callback is None:
            return
        self._active_callback(monitor, name)


def create_panel_backend():
    """Return the best panel backend available for the current session."""
    if is_kde_environment() and is_wayland_session():
        backend = KdeLayerShellPanelBackend()
        if backend.available:
            return backend
        return NoopPanelBackend(backend.reason)
    if not is_wayland_session():
        return NoopPanelBackend("the session is not Wayland")
    return NoopPanelBackend(
        "no layer-shell backend is implemented for this desktop"
    )
