"""Shared context and base class for keyboard feature controllers.

The window owns the GTK lifecycle and the shared session state.  Feature
controllers receive the window as a ``KeyboardHost`` and use composition
instead of inheriting more behavior into the window class.

Controllers own their feature-specific state and access shared preferences or
window-level state explicitly through ``self.host``.
"""

from typing import Any, Protocol


class KeyboardHost(Protocol):
    """Shared surface exposed by :class:`VirtualKeyboard` to its controllers."""

    keyboard_settings: Any
    config: Any
    desktop: Any
    language: str
    dictionary_settings: dict[str, Any]
    theme_id: str
    lockscreen_mode: bool
    exiting: bool

    tray: Any
    theme: Any
    appearance_ui: Any
    settings_io: Any
    panel_mode: Any
    header_ui: Any
    settings_ui: Any
    suggestions_ui: Any
    language_detector: Any
    layouts: Any
    grid_ui: Any
    input: Any
    dictionaries: Any
    warning_banner: Any
    dictionary_warning: Any
    generated_layout_warning: Any
    theme_warning_banner: Any
    backdrop_ui: Any
    dock_resize_handle: Any

    # Configuration paths and settings fields read/written by
    # SettingsIOController.
    CONFIG_DIR: str
    CONFIG_FILE: str
    theme_warning: Any
    theme_library: Any
    appearance: dict[str, Any]
    layout_preferences: dict[str, Any]
    layout_states: dict[str, Any]
    start_minimized: bool
    tray_icon_enabled: bool
    gnome_indicator_enabled: bool
    layout_lock: bool
    sandbox_kwin_rule_notice_seen: bool
    key_repeat_enabled: bool
    key_repeat_interval_ms: int
    KEY_REPEAT_MIN_INTERVAL_MS: int
    KEY_REPEAT_MAX_INTERVAL_MS: int
    KEY_REPEAT_DEFAULT_INTERVAL_MS: int
    lockscreen_height: int
    LOCKSCREEN_HEIGHT_DEFAULT: int
    LOCKSCREEN_HEIGHT_MIN: int
    LOCKSCREEN_HEIGHT_MAX: int
    window_mode: str
    dock_height: int
    dock_resize_handle_height: int
    dock_monitor: str
    dock_last_output: str | None
    hold_priority: str
    alternatives_enabled: bool
    modifier_single_action: str
    modifier_double_action: str
    modifier_long_action: str
    modifier_long_press_delay_ms: int
    MODIFIER_LONG_PRESS_DEFAULT_MS: int
    auto_layout: bool
    xkb_arrangement: str
    auto_show_on_focus: bool
    auto_hide_enabled: bool
    auto_visibility_enabled: bool
    width: int
    height: int
    pos_x: int
    pos_y: int
    position_saved: bool
    config_pos_x: int
    config_pos_y: int

    # GTK window / lifecycle methods used by controllers.
    def get_application(self) -> Any: ...
    def get_screen(self) -> Any: ...
    def get_window(self) -> Any: ...
    def get_size(self) -> Any: ...
    def get_visible(self) -> bool: ...
    def show_all(self) -> None: ...
    def hide(self) -> None: ...
    def present(self) -> None: ...
    def queue_resize(self) -> None: ...
    def add(self, widget: Any) -> None: ...
    def get_child(self) -> Any: ...


class ControllerBase:
    """Base class for feature controllers."""

    host: KeyboardHost

    def __init__(self, host: KeyboardHost) -> None:
        self.host = host
