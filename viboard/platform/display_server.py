"""Display-server abstraction for X11 and Wayland mechanisms.

Desktop integrations handle environment-specific configuration and APIs
(KDE, GNOME, generic).  Display-server backends handle the surface and input
mechanisms tied to X11 or Wayland, such as docked-panel surface protocols and
the X11 XKB layout fallback.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

from . import session

logger = logging.getLogger(__name__)


def _noop_panel(reason: Any) -> Any:
    # Import lazily: panel imports GTK, while desktop/display-server modules
    # are imported before GTK and before desktop-specific GDK_BACKEND setup.
    from .panel import NoopPanelBackend

    return NoopPanelBackend(reason)


@dataclass(frozen=True)
class DisplayServerCapabilities:
    """Display-server-level features independent of the desktop environment."""

    docked_panel: bool = False


class DisplayServerBackend:
    """Base display-server backend for headless or unsupported sessions."""

    name = "none"
    capabilities = DisplayServerCapabilities()

    def start(self) -> None:
        pass

    def shutdown(self) -> None:
        pass

    def create_panel_backend(self) -> Any:
        return _noop_panel(
            "no docked-panel backend is implemented for this display server"
        )

    def detect_layout(self) -> Any:
        """Return an XKB layout fallback or ``None`` synchronously."""
        return None

    def detect_layout_async(self, callback: Any) -> None:
        callback(None)

    def read_xkb_config(self) -> Any:
        """Return ``(xkb_options, xkb_model)`` from the display server."""
        return (), "pc105"


class WaylandDisplayServerBackend(DisplayServerBackend):
    """Wayland display-server mechanisms."""

    name = "wayland"

    def create_panel_backend(self) -> Any:
        return _noop_panel(
            "no docked-panel backend is configured for this Wayland session"
        )


class X11DisplayServerBackend(DisplayServerBackend):
    """X11 display-server mechanisms."""

    name = "x11"
    capabilities = DisplayServerCapabilities(docked_panel=True)

    def __init__(
        self, layout_detector_factory=None, xkb_config_reader=None
    ) -> None:
        self._layout_detector: Any  =  None
        self._layout_detector_factory = layout_detector_factory
        self._xkb_config_reader = xkb_config_reader

    def _get_layout_detector(self) -> Any:
        if not os.environ.get("DISPLAY"):
            return None
        detector = self._layout_detector
        if detector is None:
            if self._layout_detector_factory is not None:
                detector = self._layout_detector_factory()
            else:
                from .x11_layout import X11LayoutDetector

                detector = X11LayoutDetector()
            self._layout_detector = detector
        return detector

    def shutdown(self) -> None:
        detector = getattr(self, "_layout_detector", None)
        if detector is not None:
            detector.close()
            self._layout_detector = None

    def create_panel_backend(self) -> Any:
        from .panel_x11 import X11PanelBackend

        backend = X11PanelBackend()
        if backend.available:
            return backend
        return _noop_panel(backend.reason)

    def detect_layout(self) -> Any:
        detector = self._get_layout_detector()
        if detector is None:
            return None
        try:
            return detector.detect()
        except Exception:
            logger.debug("Recovered from error in X11DisplayServerBackend.detect_layout", exc_info=True)
            return None

    def detect_layout_async(self, callback: Any) -> None:
        try:
            detected = self.detect_layout()
        except Exception:
            logger.debug("Recovered from error in X11DisplayServerBackend.detect_layout_async", exc_info=True)
            detected = None
        callback(detected)

    def read_xkb_config(self) -> Any:
        try:
            if self._xkb_config_reader is not None:
                return self._xkb_config_reader()
            from .x11_layout import read_xkb_config

            return read_xkb_config()
        except Exception:
            logger.debug("Recovered from error in X11DisplayServerBackend.read_xkb_config", exc_info=True)
            return (), "pc105"


def create_display_server_backend() -> Any:
    """Return the display-server backend for the current session."""
    if session.is_wayland_session():
        return WaylandDisplayServerBackend()
    if session.is_x11_session():
        return X11DisplayServerBackend()
    return DisplayServerBackend()
