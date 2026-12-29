"""Display and monitor geometry helpers shared by panel backends."""

from __future__ import annotations

import logging
from typing import Any

from ..gtk import Gdk

logger = logging.getLogger(__name__)


def draw_resize_guide(cr: Any, width: int, height: int) -> bool:
    """Draw the translucent panel-edge resize guide strip."""
    if width <= 0 or height <= 0:
        return False
    cr.set_source_rgba(0.04, 0.06, 0.09, 1.0)
    cr.rectangle(0, 0, width, height)
    cr.fill()
    if height > 2:
        cr.set_source_rgba(0.24, 0.82, 1.0, 1.0)
        cr.rectangle(0, 1, width, height - 2)
        cr.fill()
    return True


def get_display() -> Any:
    try:
        return Gdk.Display.get_default()
    except Exception:
        logger.debug("Recovered from error in get_display", exc_info=True)
        return None


def screen_primary_monitor(display: Any) -> Any:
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


def first_monitor(display: Any) -> Any:
    if display is None or display.get_n_monitors() < 1:
        return None
    return display.get_monitor(0)


def monitor_rect(monitor: Any) -> tuple[int, int, int, int]:
    geometry = monitor.get_geometry()
    return (geometry.x, geometry.y, geometry.width, geometry.height)


def find_monitor_for_rect(display: Any, rect: Any) -> Any:
    if display is None or rect is None:
        return None
    x, y, width, height = rect
    best = None
    best_score = None
    for index in range(display.get_n_monitors()):
        monitor = display.get_monitor(index)
        mx, my, mw, mh = monitor_rect(monitor)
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
