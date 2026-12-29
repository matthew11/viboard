"""Session environment detection helpers."""

from __future__ import annotations

import os


def get_desktop_environment() -> str:
    desktop_env = os.environ.get("XDG_CURRENT_DESKTOP", "")
    if desktop_env:
        return desktop_env.upper()
    return ""


def _desktop_tokens() -> set[str]:
    return {
        token
        for token in get_desktop_environment().split(":")
        if token
    }


def is_gnome_environment() -> bool:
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


def is_kde_environment() -> bool:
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


def is_wayland_session() -> bool:
    session_type = os.environ.get("XDG_SESSION_TYPE", "").upper()
    if session_type == "WAYLAND":
        return True
    return bool(os.environ.get("WAYLAND_DISPLAY"))


def is_x11_session() -> bool:
    return not is_wayland_session() and bool(os.environ.get("DISPLAY"))
