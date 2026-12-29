"""Backend-agnostic screen-edge panel interfaces and monitor helpers.

Concrete protocol implementations live in dedicated modules (for example
``panel_layer_shell`` for Wayland layer-shell).  The UI layer only talks to
:class:`PanelBackend`, while monitor selection and active-output tracking can
be supplied through a composable :class:`PanelOutputProvider`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .panel_geometry import (
    get_display,
    screen_primary_monitor,
)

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



class PanelOutputProvider:
    """Resolve and track outputs for a panel backend."""

    def resolve(self, policy, last_output=None):
        return screen_primary_monitor(get_display()), None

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


class PanelBackend(ABC):
    """Interface every docked-panel backend implements."""

    name: str = "none"
    available: bool = False
    reason: str | None = None
    manages_window_geometry: bool = False

    def attach(
        self,
        window: Any,
        edge: str,
        height: int,
        monitor: Any = None,
    ) -> bool:
        return False

    def set_monitor(self, window: Any, monitor: Any) -> bool:
        return False

    def set_height(self, window: Any, height: int) -> bool:
        return False

    def create_resize_guide(
        self, monitor: Any = None, edge: str = "bottom"
    ) -> Any:
        return None

    def show_resize_guide(
        self, guide: Any, margin_top: int, monitor: Any = None
    ) -> bool:
        return False

    def hide_resize_guide(self, guide: Any) -> bool:
        return False

    def destroy_resize_guide(self, guide: Any) -> bool:
        return False

    @abstractmethod
    def resolve_monitor(
        self, policy: str, last_output: str | None = None
    ) -> tuple[Any | None, str | None]:
        """Resolve the requested monitor policy to a monitor and connector."""

    def refresh_outputs(self) -> bool:
        return False

    def start_active_tracking(self, callback: Any) -> bool:
        return False

    def stop_active_tracking(self) -> bool:
        return False

    def close(self) -> None:
        pass


class NoopPanelBackend(PanelBackend):
    """Fallback used when no docked-panel backend is available."""

    name = "none"
    available = False

    def __init__(self, reason: str | None = None) -> None:
        self.reason = reason

    def resolve_monitor(
        self, policy: str, last_output: str | None = None
    ) -> tuple[Any | None, str | None]:
        return screen_primary_monitor(get_display()), None
