"""Settings shared by every keyboard window in the same process.

The normal window and the lock-screen overlay used to be two independent
``VirtualKeyboard`` instances that each read ``settings.json`` once during
construction.  A later change in the normal window therefore never reached the
already-created lock-screen window.

``KeyboardSettings`` is the single live settings bag both windows point at.
The window still owns parsing and validation (it needs the discovered layouts
and language metadata), but values are read and written through the shared
object, so a change made in one window is immediately visible in the other.

A few lock-screen-specific overrides deliberately stay on the individual
window: opacity is forced to 1.0, and text prediction and swipe typing are
forced off.  Those must not modify the user's normal-window preference.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .constants import (
    DEFAULT_KEYBOARD_LAYOUT,
    HOLD_PRIORITY_ALTERNATIVES,
    MODIFIER_GESTURE_DEFAULTS,
    SHIFTED_VALUES_OFF,
)
from .platform.panel import (
    DOCK_HEIGHT_DEFAULT,
    DOCK_MONITOR_BUILT_IN,
    DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT,
    WINDOW_MODE_FLOATING,
)
from .ui.appearance import DEFAULT_KEY_FONT_FAMILY, default_appearance


@dataclass
class KeyboardSettings:
    """Live settings shared by all keyboard windows."""

    config: dict[str, Any] = field(default_factory=dict)
    layout_preferences: dict[str, Any] = field(default_factory=dict)
    layout_states: dict[str, Any] = field(default_factory=dict)
    dictionary_settings: dict[str, Any] = field(default_factory=dict)
    appearance: dict[str, Any] = field(default_factory=default_appearance)
    theme_id: str = "onboard"
    theme_library: Any = None

    start_minimized: bool = False
    tray_icon_enabled: bool = True
    gnome_indicator_enabled: bool = True
    layout_lock: bool = False
    sandbox_kwin_rule_notice_seen: bool = False

    key_repeat_enabled: bool = True
    key_repeat_interval_ms: int = 100
    lockscreen_height: int = 370
    window_mode: str = WINDOW_MODE_FLOATING
    dock_height: int = DOCK_HEIGHT_DEFAULT
    dock_resize_handle_height: int = DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT
    dock_monitor: str = DOCK_MONITOR_BUILT_IN
    dock_last_output: str = ""

    hold_priority: str = HOLD_PRIORITY_ALTERNATIVES
    alternatives_enabled: bool = True
    show_altgr_values: bool = False
    show_shifted_values: str = SHIFTED_VALUES_OFF
    key_font_family: str = DEFAULT_KEY_FONT_FAMILY

    modifier_single_action: str = MODIFIER_GESTURE_DEFAULTS["single"]
    modifier_double_action: str = MODIFIER_GESTURE_DEFAULTS["double"]
    modifier_long_action: str = MODIFIER_GESTURE_DEFAULTS["long"]
    modifier_long_press_delay_ms: int = 400

    language: str = DEFAULT_KEYBOARD_LAYOUT
    auto_layout: bool = True
    xkb_arrangement: str = "iso105"
    auto_show_on_focus: bool = True
    auto_hide_enabled: bool = True
    auto_visibility_enabled: bool = True


def shared_setting(name: str) -> property:
    """Return a property that proxies one setting to ``keyboard_settings``."""

    def getter(instance: Any) -> Any:
        return getattr(instance.keyboard_settings, name)

    def setter(instance: Any, value: Any) -> None:
        setattr(instance.keyboard_settings, name, value)

    return property(getter, setter)
