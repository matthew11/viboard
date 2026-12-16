"""Desktop environment abstraction.

The rest of the application talks to the current desktop through a
:class:`DesktopBackend`.  Backends encapsulate desktop-specific D-Bus
interfaces, configuration files, window rules and compositor protocols so
controllers and UI code only deal with capabilities and semantic operations.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import os
from typing import Callable, Optional


FLATPAK_INFO_FILE = "/.flatpak-info"


@dataclass(frozen=True)
class DesktopCapabilities:
    """Features the active desktop backend can provide."""

    focus_reporting: bool = False
    window_rule_install: bool = False
    window_rule_export: bool = False
    lockscreen_overlay: bool = False
    docked_panel: bool = False
    keyboard_visibility_sync: bool = False


def get_sandbox_kind():
    """Return the active application sandbox kind, or an empty string."""
    if os.path.exists(FLATPAK_INFO_FILE) or os.environ.get("FLATPAK_ID"):
        return "flatpak"
    if os.environ.get("SNAP") or os.environ.get("SNAP_NAME"):
        return "snap"
    return ""


def is_sandboxed():
    """Return True when running inside a known sandbox (Flatpak or Snap)."""
    return bool(get_sandbox_kind())


@dataclass
class DesktopCallbacks:
    """Callbacks installed by the application while the backend is running."""

    on_focus_changed: Optional[Callable[[bool], None]] = None
    on_screen_locked_changed: Optional[Callable[[bool], None]] = None
    on_layout_changed: Optional[Callable[[], None]] = None


def get_desktop_environment():
    desktop_env = os.environ.get("XDG_CURRENT_DESKTOP", "")
    if desktop_env:
        return desktop_env.upper()
    return ""


def _desktop_tokens():
    return {
        token
        for token in get_desktop_environment().split(":")
        if token
    }


def is_gnome_environment():
    desktop_tokens = _desktop_tokens()
    session_hint = " ".join(
        filter(
            None,
            [
                get_desktop_environment(),
                os.environ.get("DESKTOP_SESSION", ""),
                os.environ.get("GNOME_DESKTOP_SESSION_ID", ""),
            ],
        )
    ).upper()
    return "GNOME" in desktop_tokens or "GNOME" in session_hint


def is_kde_environment():
    session_hint = " ".join(
        filter(
            None,
            [
                get_desktop_environment(),
                os.environ.get("DESKTOP_SESSION", ""),
                os.environ.get("KDE_FULL_SESSION", ""),
            ],
        )
    ).upper()
    return "KDE" in session_hint or "PLASMA" in session_hint


def is_wayland_session():
    session_type = os.environ.get("XDG_SESSION_TYPE", "").upper()
    if session_type == "WAYLAND":
        return True
    return bool(os.environ.get("WAYLAND_DISPLAY"))


class DesktopBackend(ABC):
    """Interface between Viboard and the desktop environment."""

    name = "generic"
    capabilities = DesktopCapabilities()

    def prepare_process_environment(self):
        """Apply environment settings that must happen before GTK is imported."""

    @abstractmethod
    def start(self, callbacks: DesktopCallbacks):
        """Connect to desktop services and install callbacks."""

    @abstractmethod
    def shutdown(self):
        """Release desktop connections and subscriptions."""

    def supports_layout_signals(self):
        return False

    def refresh_focus_state(self, callback):
        """Query the current text-focus state asynchronously.

        ``callback`` receives ``True``/``False`` when a reliable answer is
        available.  Backends without focus reporting do nothing.
        """

    def detect_layout(self):
        """Return ``(xkb_layout, xkb_variant)`` or ``None`` synchronously."""

    def detect_layout_async(self, callback):
        """Detect the active layout and call ``callback((layout, variant))``."""
        callback(None)

    def read_xkb_config(self):
        """Return ``(xkb_options, xkb_model)`` from the desktop configuration."""
        return (), "pc105"

    def install_window_rule(self, force=False):
        """Install or repair the desktop window rule when supported."""
        return False

    def export_window_rule(self, path):
        """Write an importable window rule file when supported."""
        return False

    def theme_css_fixups(self):
        """Return CSS declarations needed by the current desktop toolkit."""
        return ""

    def create_panel_backend(self):
        """Return the docked-panel backend for the current session."""
        from .panel import NoopPanelBackend

        return NoopPanelBackend(
            "no layer-shell panel backend is implemented for this desktop"
        )

    def attach_lockscreen_window(self, window):
        """Attach a lock-screen overlay surface to ``window`` when supported."""
        return False

    def set_keyboard_visible(self, visible):
        """Synchronize desktop keyboard state with window visibility."""

    def deactivate_keyboard(self, ignore=True):
        """Mark the on-screen keyboard inactive."""

    def force_activate_keyboard(self):
        """Ask the desktop to activate the on-screen keyboard."""

    def clear_keyboard_state_sync(self):
        """Clear desktop keyboard state during shutdown without waiting."""


class GenericDesktopBackend(DesktopBackend):
    """Fallback backend for desktops without dedicated integration."""

    name = "generic"

    def start(self, callbacks: DesktopCallbacks):
        self.callbacks = callbacks

    def shutdown(self):
        self.callbacks = None


def create_desktop_backend():
    """Return the backend matching the current desktop session."""
    if is_kde_environment():
        from .desktop_kde import KdeDesktopBackend

        return KdeDesktopBackend()
    if is_gnome_environment():
        from .desktop_gnome import GnomeDesktopBackend

        return GnomeDesktopBackend()
    return GenericDesktopBackend()


def prepare_process_environment():
    """Apply pre-GTK environment setup for the detected desktop."""
    if is_gnome_environment():
        from .desktop_gnome import GnomeDesktopBackend

        GnomeDesktopBackend().prepare_process_environment()
