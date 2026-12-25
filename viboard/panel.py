"""Backend-agnostic screen-edge panel interfaces and monitor helpers.

Concrete protocol implementations live in dedicated modules (for example
``panel_layer_shell`` for Wayland layer-shell).  The UI layer only talks to
:class:`PanelBackend`, while monitor selection and active-output tracking can
be supplied through a composable :class:`PanelOutputProvider`.
"""

from .gtk import Gdk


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



class PanelOutputProvider:
    """Resolve and track outputs for a panel backend."""

    def resolve(self, policy, last_output=None):
        return _screen_primary_monitor(_display()), None

    def refresh(self):
        return False

    def query_active_output(self):
        return None

    def monitor_for_connector(self, name):
        return None

    def start_active_tracking(self, callback):
        return False

    def stop_active_tracking(self):
        return False


class PanelBackend:
    """Interface every docked-panel backend implements."""

    name = "none"
    available = False
    reason = None
    manages_window_geometry = False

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

    def close(self):
        pass


class NoopPanelBackend(PanelBackend):
    """Fallback used when no docked-panel backend is available."""

    name = "none"
    available = False

    def __init__(self, reason=None):
        self.reason = reason

    def resolve_monitor(self, policy, last_output=None):
        return _screen_primary_monitor(_display()), None
