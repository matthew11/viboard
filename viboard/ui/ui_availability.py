"""Shared capability-based UI availability checks and explanatory tooltips."""

from __future__ import annotations

from typing import Any

AUTO_VISIBILITY_TOOLTIP = (
    "Show and hide the keyboard automatically when the text input focus "
    "changes. Turning this off ignores focus reports until the option is "
    "enabled again; manual show/hide still works."
)
AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP = (
    "Automatic visibility is unavailable because this desktop session does "
    "not report text input focus changes. It requires KDE Plasma (KWin "
    "focus integration) or the Viboard GNOME Shell extension; manual "
    "show/hide still works."
)
AUTO_SHOW_TOOLTIP = (
    "Show the keyboard when text input focus is reported. Requires a "
    "desktop that reports focus changes."
)
AUTO_HIDE_TOOLTIP = (
    "Hide the keyboard when text input focus is lost: clicking outside a "
    "text field, switching to another window, or using an on-screen keyboard "
    "applet's hide button. Dropdowns, menus and dialogs opened from Viboard "
    "itself are ignored."
)
VISUAL_FEEDBACK_TOOLTIP = (
    "Show visual feedback while gesture typing. Requires Touch Typing."
)
VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP = (
    "Visual feedback is unavailable because Touch Typing is disabled. "
    "Enable Touch Typing to use it."
)
LOCKSCREEN_HEIGHT_TOOLTIP = (
    "Height of the keyboard shown above the lock screen (pixels). The normal "
    "window stays freely resizable."
)
LOCKSCREEN_HEIGHT_UNAVAILABLE_TOOLTIP = (
    "Lock screen height is unavailable because this desktop session does not "
    "support the lock-screen overlay. The overlay currently requires KDE "
    "Plasma Wayland."
)
SUPPORT_INSTALL_TOOLTIP = (
    "Install or repair the desktop integration that keeps Viboard working "
    "correctly in this session (KWin window rules on KDE Plasma, the Viboard "
    "GNOME Shell extension on GNOME)."
)
SUPPORT_EXPORT_TOOLTIP = (
    "Export the desktop integration bundle for manual installation (a "
    ".kwinrule on KDE Plasma or a GNOME Shell extension zip on GNOME)."
)
SUPPORT_UNAVAILABLE_TOOLTIP = (
    "Desktop support actions are unavailable on this desktop session. They "
    "require KDE Plasma (KWin window rules) or GNOME (GNOME Shell extension)."
)
# Backwards-compatible alias for code using the old KWin-specific name.
WINDOW_RULE_UNAVAILABLE_TOOLTIP = SUPPORT_UNAVAILABLE_TOOLTIP
DOCKING_TOOLTIP = (
    "Docked mode reserves screen space at the top or bottom like a panel. "
    "On X11 this depends on the window manager honoring EWMH dock/strut hints."
)
DOCKING_UNAVAILABLE_TOOLTIP = (
    "Docked mode is unavailable on this session. It requires a Wayland "
    "compositor with layer-shell support or an X11 window manager with EWMH "
    "dock/strut support; the window will stay floating."
)
GNOME_INDICATOR_TOOLTIP = (
    "Show a Viboard toggle in GNOME Quick Settings to show or hide the "
    "keyboard, open Settings, or quit Viboard. Requires the Viboard GNOME "
    "Shell Integration extension."
)
GNOME_INDICATOR_UNAVAILABLE_TOOLTIP = (
    "The GNOME Quick Settings indicator is unavailable because the Viboard "
    "GNOME Shell Integration extension is not active. Install/update it under "
    "Desktop support and log out and back in."
)


def auto_visibility_available(host: Any) -> bool:
    capabilities = getattr(getattr(host, "desktop", None), "capabilities", None)
    return bool(getattr(capabilities, "focus_reporting", False))


def docking_available(host: Any) -> bool:
    panel_mode = getattr(host, "panel_mode", None)
    backend = getattr(panel_mode, "panel_backend", None)
    return bool(backend is not None and backend.available)
