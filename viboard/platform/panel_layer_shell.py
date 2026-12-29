"""Wayland wlr-layer-shell panel surface backend."""
import ctypes
import ctypes.util
import logging
import os

from ..gtk import Gdk, Gtk
from .panel import (
    EDGE_BOTTOM,
    EDGE_LEFT,
    EDGE_RIGHT,
    EDGE_TOP,
    KEYBOARD_MODE_NONE,
    LAYER_OVERLAY,
    LAYER_TOP,
    RESIZE_GUIDE_HEIGHT,
    PanelBackend,
    PanelOutputProvider,
)
from .panel_geometry import draw_resize_guide, get_display

logger = logging.getLogger(__name__)


def _gpointer(obj):
    """Return the underlying C pointer of a PyGObject instance."""
    python_api = ctypes.pythonapi
    python_api.PyCapsule_GetPointer.restype = ctypes.c_void_p
    python_api.PyCapsule_GetPointer.argtypes = [
        ctypes.py_object,
        ctypes.c_char_p,
    ]
    return python_api.PyCapsule_GetPointer(obj.__gpointer__, None)


class LayerShellPanelBackend(PanelBackend):
    """Thin ctypes wrapper around the parts of gtk-layer-shell we need."""

    name = "gtk-layer-shell"

    def __init__(
        self,
        output_provider=None,
        *,
        load=True,
        library_loader=None,
        display_getter=None,
        pointer_getter=None,
        gtk=None,
        gdk=None,
    ):
        self._output_provider = output_provider or PanelOutputProvider()
        self._library_loader = library_loader or ctypes.CDLL
        self._display_getter = display_getter or get_display
        self._pointer_getter = pointer_getter or _gpointer
        self._gtk = gtk or Gtk
        self._gdk = gdk or Gdk
        self._lib = None
        self._available = False
        self._has_auto_zone = False
        self._has_margin = False
        self._keyboard_mode_name = "gtk_layer_set_keyboard_mode"
        self.reason = None
        if load:
            self._load()

    def _load(self):
        try:
            library_path = (
                os.environ.get("VIBOARD_GTK_LAYER_SHELL_LIBRARY")
                or ctypes.util.find_library("gtk-layer-shell")
                or "libgtk-layer-shell.so.0"
            )
            lib = self._library_loader(library_path)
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
            if self._display_getter() is None:
                self.reason = "no GDK display"
                return
            self._available = bool(lib.gtk_layer_is_supported())
            if not self._available:
                self.reason = "the compositor does not support wlr-layer-shell"
        except OSError as exc:
            self.reason = f"libgtk-layer-shell could not be loaded: {exc}"
        except Exception as exc:  # pragma: no cover - defensive
            logger.debug("Recovered from error in LayerShellPanelBackend._load", exc_info=True)
            self.reason = f"gtk-layer-shell initialisation failed: {exc}"

    @property
    def available(self):
        return self._available

    def resolve_monitor(self, policy, last_output=None):
        return self._output_provider.resolve(policy, last_output)

    def refresh_outputs(self):
        return self._output_provider.refresh()

    def query_active_output(self):
        return self._output_provider.query_active_output()

    def start_active_tracking(self, callback):
        return self._output_provider.start_active_tracking(callback)

    def stop_active_tracking(self):
        return self._output_provider.stop_active_tracking()

    def attach(self, window, edge, height, monitor=None):
        if not self._available or self._lib is None:
            return False
        window_ptr = self._pointer_getter(window)
        self._lib.gtk_layer_init_for_window(window_ptr)
        self._lib.gtk_layer_set_namespace(window_ptr, b"viboard-panel")
        self._lib.gtk_layer_set_layer(window_ptr, LAYER_TOP)
        vertical_edge = EDGE_TOP if edge == "top" else EDGE_BOTTOM
        for anchor_edge in (EDGE_LEFT, EDGE_RIGHT, vertical_edge):
            self._lib.gtk_layer_set_anchor(window_ptr, anchor_edge, 1)
        if monitor is not None:
            self._lib.gtk_layer_set_monitor(
                window_ptr, self._pointer_getter(monitor)
            )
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
        self._lib.gtk_layer_set_monitor(
            self._pointer_getter(window), self._pointer_getter(monitor)
        )
        return True

    def set_height(self, window, height):
        if not self._available or self._lib is None:
            return False
        if self._has_auto_zone:
            # The auto zone follows the window size request on its own.
            return False
        if hasattr(self._lib, "gtk_layer_set_exclusive_zone"):
            self._lib.gtk_layer_set_exclusive_zone(
                self._pointer_getter(window), max(1, int(height))
            )
            return True
        return False

    def create_resize_guide(self, monitor=None, edge="bottom"):
        if not self.available or self._lib is None or not self._has_margin:
            return None
        try:
            return LayerShellResizeGuide(self, monitor, edge)
        except Exception:
            logger.debug("Recovered from error in LayerShellPanelBackend.create_resize_guide", exc_info=True)
            return None

    def show_resize_guide(self, guide, margin_top, monitor=None):
        if guide is None or not self.available or self._lib is None:
            return False
        try:
            guide.show(margin_top, monitor)
            return True
        except Exception:
            logger.debug("Recovered from error in LayerShellPanelBackend.show_resize_guide", exc_info=True)
            return False

    def hide_resize_guide(self, guide):
        if guide is None:
            return False
        try:
            guide.hide()
            return True
        except Exception:
            logger.debug("Recovered from error in LayerShellPanelBackend.hide_resize_guide", exc_info=True)
            return False

    def destroy_resize_guide(self, guide):
        if guide is None:
            return False
        try:
            guide.destroy()
            return True
        except Exception:
            logger.debug("Recovered from error in LayerShellPanelBackend.destroy_resize_guide", exc_info=True)
            return False


class LayerShellResizeGuide:
    """Thin full-width layer-shell surface marking the projected panel edge."""

    def __init__(self, backend, monitor=None, edge="bottom"):
        self.backend = backend
        self._lib = backend._lib
        gtk = getattr(backend, "_gtk", Gtk)
        self._gtk = gtk
        self._gdk = getattr(backend, "_gdk", Gdk)
        self._pointer_getter = getattr(
            backend, "_pointer_getter", _gpointer
        )
        self.edge = edge if edge in ("top", "bottom") else "bottom"
        self._margin_edge = (
            EDGE_BOTTOM if self.edge == "bottom" else EDGE_TOP
        )
        self.window = gtk.Window()
        self.window.set_decorated(False)
        self.window.set_resizable(False)
        self.window.set_can_focus(False)
        self.window.set_accept_focus(False)
        self.window.set_focus_on_map(False)
        self.window.set_skip_taskbar_hint(True)
        self.window.set_skip_pager_hint(True)
        self.window.set_size_request(-1, RESIZE_GUIDE_HEIGHT)
        self._area = gtk.DrawingArea()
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
            logger.debug(
                "Could not clear layer-shell input shape", exc_info=True
            )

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
                screen = self._gdk.Screen.get_default()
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
        window_ptr = self._pointer_getter(self.window)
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
            lib.gtk_layer_set_monitor(
                window_ptr, self._pointer_getter(monitor)
            )
        getattr(self._lib, self.backend._keyboard_mode_name)(
            window_ptr, KEYBOARD_MODE_NONE
        )
        if hasattr(lib, "gtk_layer_set_exclusive_zone"):
            lib.gtk_layer_set_exclusive_zone(window_ptr, 0)
        for margin_edge in (EDGE_LEFT, EDGE_RIGHT, EDGE_TOP, EDGE_BOTTOM):
            lib.gtk_layer_set_margin(window_ptr, margin_edge, 0)

    def show(self, margin_top, monitor=None):
        lib = self._lib
        window_ptr = self._pointer_getter(self.window)
        if monitor is not None:
            lib.gtk_layer_set_monitor(
                window_ptr, self._pointer_getter(monitor)
            )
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
        draw_resize_guide(
            cr, widget.get_allocated_width(), widget.get_allocated_height()
        )
        return False
