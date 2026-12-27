"""Desktop environment abstraction.

The rest of the application talks to the current desktop through a
:class:`DesktopBackend`.  Backends encapsulate desktop-specific D-Bus
interfaces, configuration files, window rules and compositor protocols so
controllers and UI code only deal with capabilities and semantic operations.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass, replace
import os
from typing import Callable, Optional

from .display_server import create_display_server_backend as _create_display_server
from .session import (
    get_desktop_environment,
    is_gnome_environment,
    is_kde_environment,
    is_wayland_session,
    is_x11_session,
)


FLATPAK_INFO_FILE = "/.flatpak-info"


@dataclass(frozen=True)
class DesktopCapabilities:
    """Features the active desktop backend can provide."""

    focus_reporting: bool = False
    support_install: bool = False
    support_export: bool = False
    lockscreen_overlay: bool = False
    # Capabilities offered on the lock screen.  Surface-opening widgets are
    # disabled unless the lock-screen backend explicitly advertises them.
    lockscreen_features: frozenset = frozenset()
    docked_panel: bool = False
    keyboard_visibility_sync: bool = False
    shell_indicator: bool = False
    backdrop_blur: bool = False

    # Backwards-compatible read-only aliases for the old KWin-specific names.
    @property
    def window_rule_install(self):
        return self.support_install

    @property
    def window_rule_export(self):
        return self.support_export


@dataclass(frozen=True)
class DesktopSupportStatus:
    """Human-readable state of the desktop integration support files."""

    state: str = "unavailable"
    label: str = ""
    detail: str = ""


@dataclass(frozen=True)
class SupportExportInfo:
    """Backend-specific export dialog and help information."""

    dialog_title: str = "Export Desktop Support"
    default_filename: str = "viboard-support"
    filter_name: str = "Desktop support files"
    pattern: str = "*"
    help_title: str = "Desktop support exported"
    help_text: str = ""
    suffix: str = ""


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
    on_capabilities_changed: Optional[Callable[[], None]] = None
    on_screen_keyboard_changed: Optional[Callable[[bool], None]] = None


class DesktopBackend(ABC):
    """Desktop-environment integration composed with a display-server backend."""

    name = "generic"
    capabilities = DesktopCapabilities()

    def __init__(self, display_server=None):
        self.display_server = display_server or _create_display_server()
        self.callbacks = None
        self.capabilities = self._compose_capabilities(self.capabilities)

    def _compose_capabilities(self, integration_capabilities):
        if self.display_server.capabilities.docked_panel:
            return replace(integration_capabilities, docked_panel=True)
        return integration_capabilities

    def prepare_process_environment(self):
        """Apply environment settings that must happen before GTK is imported."""

    def start(self, callbacks: DesktopCallbacks):
        """Connect to desktop services and install callbacks."""
        self.callbacks = callbacks
        self.display_server.start()

    def shutdown(self):
        """Release desktop connections and subscriptions."""
        self.display_server.shutdown()
        self.callbacks = None

    def supports_layout_signals(self):
        return False

    def refresh_focus_state(self, callback):
        """Query the current text-focus state asynchronously.

        ``callback`` receives ``True``/``False`` when a reliable answer is
        available.  Backends without focus reporting do nothing.
        """

    def detect_layout(self):
        """Return ``(xkb_layout, xkb_variant)`` or ``None`` synchronously."""
        return self.display_server.detect_layout()

    def detect_layout_async(self, callback):
        """Detect the active layout and call ``callback((layout, variant))``."""
        self.display_server.detect_layout_async(callback)

    def read_xkb_config(self):
        """Return ``(xkb_options, xkb_model)`` from the desktop configuration."""
        return self.display_server.read_xkb_config()

    def install_support_script(self, force=False):
        """Install or repair the desktop support integration (window rule,
        GNOME Shell extension, ...) when supported.

        Returns True when something was installed/changed or the integration
        was ensured, False when no change was made or unsupported.
        """
        return False

    def export_support_script(self, path):
        """Write an importable desktop support bundle (for example a
        ``.kwinrule`` or a GNOME extension zip) when supported."""
        return False

    def install_window_rule(self, force=False):
        """Deprecated KWin-named alias for :meth:`install_support_script`."""
        return self.install_support_script(force=force)

    def export_window_rule(self, path):
        """Deprecated KWin-named alias for :meth:`export_support_script`."""
        return self.export_support_script(path)

    def get_support_status(self):
        """Return a :class:`DesktopSupportStatus` or ``None``."""
        return None

    def get_support_export_info(self):
        """Return backend-specific export dialog/help texts."""
        return SupportExportInfo()

    def get_sandbox_support_warning(self):
        """Return ``(message, detail)`` for the sandbox support warning."""
        return (
            "Desktop support is not installed",
            "Viboard is running in a sandbox and cannot install its desktop "
            "integration automatically. Export it in Settings → System → "
            "Desktop support and install it on the host.",
        )

    def theme_css_fixups(self):
        """Return CSS declarations needed by the current desktop toolkit."""
        return ""

    def create_backdrop_blur(self, window):
        """Return a compositor backdrop-blur backend for *window*, if any."""
        return None

    def create_panel_backend(self):
        """Return the docked-panel backend for the current session."""
        return self.display_server.create_panel_backend()

    def attach_lockscreen_window(self, window):
        """Attach a lock-screen overlay surface to ``window`` when supported."""
        return False

    def set_keyboard_visible(self, visible):
        """Synchronize desktop keyboard state with window visibility."""

    def set_shell_indicator_visible(self, visible):
        """Enable/disable the desktop shell's optional Viboard indicator."""

    def deactivate_keyboard(self, ignore=True):
        """Mark the on-screen keyboard inactive."""

    def force_activate_keyboard(self):
        """Ask the desktop to activate the on-screen keyboard."""

    def clear_keyboard_state_sync(self):
        """Clear desktop keyboard state during shutdown without waiting."""


class GenericDesktopBackend(DesktopBackend):
    """Fallback desktop integration for desktops without dedicated support."""

    name = "generic"


def create_desktop_backend(display_server=None):
    """Return the composite backend matching the current session."""
    if is_kde_environment():
        from .desktop_kde import KdeDesktopBackend

        return KdeDesktopBackend(display_server=display_server)
    if is_gnome_environment():
        from .desktop_gnome import GnomeDesktopBackend

        return GnomeDesktopBackend(display_server=display_server)
    return GenericDesktopBackend(display_server=display_server)


def prepare_process_environment():
    """Apply pre-GTK environment setup for the detected desktop."""
    if is_gnome_environment():
        from .desktop_gnome import GnomeDesktopBackend

        GnomeDesktopBackend().prepare_process_environment()
