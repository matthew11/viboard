"""Settings shared by every keyboard window in the same process.

The normal window and the lock-screen overlay used to be two independent
``VirtualKeyboard`` instances that each read ``settings.json`` once during
construction.  A later change in the normal window therefore never reached the
already-created lock-screen window.

``KeyboardSettings`` is the single live attribute bag both windows point at.
The window still owns parsing and validation (it needs the discovered layouts
and language metadata), but values are read and written through the shared
object, so a change made in one window is immediately visible in the other.

A few lock-screen-specific overrides deliberately stay on the individual
window: opacity is forced to 1.0, and text prediction and swipe typing are
forced off.  Those must not modify the user's normal-window preference.
"""

from __future__ import annotations

from typing import Any

from .appearance import default_appearance


class KeyboardSettings:
    """Live settings shared by all keyboard windows."""

    def __init__(self) -> None:
        self.config: dict[str, Any] = {}
        self.layout_preferences: dict[str, Any] = {}
        self.layout_states: dict[str, Any] = {}
        self.dictionary_settings: dict[str, Any] = {}
        self.appearance: dict[str, Any] = default_appearance()
        self.theme_id: str = "onboard"
        self.theme_library: Any = None


def shared_setting(name: str) -> property:
    """Return a property that proxies one setting to ``keyboard_settings``."""

    def getter(instance: Any) -> Any:
        return getattr(instance.keyboard_settings, name)

    def setter(instance: Any, value: Any) -> None:
        setattr(instance.keyboard_settings, name, value)

    return property(getter, setter)
