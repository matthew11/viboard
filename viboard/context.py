"""Shared context and base class for keyboard feature controllers.

The window owns the GTK lifecycle and the shared session state.  Feature
controllers receive the window as a focused host protocol and use composition
instead of inheriting more behavior into the window class.

Controllers own their feature-specific state and access shared preferences or
window-level state explicitly through ``self.host``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Generic, Protocol, TypeVar

if TYPE_CHECKING:
    from .settings import KeyboardSettings


class WindowHost(Protocol):
    """GTK window methods and lifecycle state exposed to controllers."""

    lockscreen_mode: bool
    exiting: bool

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
    def connect(self, signal: str, callback: Any, *args: Any) -> Any: ...
    def destroy(self) -> None: ...
    def close(self) -> None: ...
    def get_allocated_width(self) -> int: ...
    def get_allocated_height(self) -> int: ...
    def get_mapped(self) -> bool: ...
    def get_display(self) -> Any: ...
    def get_scale_factor(self) -> int: ...
    def queue_draw(self) -> None: ...
    def move(self, x: int, y: int) -> None: ...
    def resize(self, width: int, height: int) -> None: ...
    def set_keep_above(self, setting: bool) -> None: ...
    def set_resizable(self, resizable: bool) -> None: ...
    def set_size_request(self, width: int, height: int) -> None: ...
    def stick(self) -> None: ...
    def set_title(self, title: str) -> None: ...
    def set_titlebar(self, titlebar: Any) -> None: ...
    def get_titlebar(self) -> Any: ...
    def make_shrinkable(self, widget: Any) -> Any: ...
    def set_start_minimized(self, enabled: bool) -> None: ...


class SettingsHost(WindowHost, Protocol):
    """Typed shared settings and persistence-related services."""

    keyboard_settings: KeyboardSettings
    config: dict[str, Any]
    desktop: Any
    language: str
    dictionary_settings: dict[str, Any]
    theme_id: str
    theme_library: Any
    theme_warning: Any
    appearance: dict[str, Any]
    layout_preferences: dict[str, Any]
    layout_states: dict[str, Any]

    language_detector: Any
    suggestions_ui: Any
    input: Any
    layouts: Any

    # Configuration paths and settings fields read/written by
    # SettingsIOController.
    CONFIG_DIR: str
    CONFIG_FILE: str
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


class ThemeHost(WindowHost, Protocol):
    """Host surface used by theme controllers."""

    theme_id: str
    theme_library: Any
    backdrop_ui: Any
    theme: Any


class AppearanceHost(SettingsHost, Protocol):
    """Host surface used by the appearance controller."""

    appearance_ui: Any
    theme: Any
    header_ui: Any
    grid_ui: Any
    panel_mode: Any
    settings_io: Any
    settings_ui: Any
    appearance_profile_override: Any
    appearance_preview_original_mode: Any


class HeaderHost(SettingsHost, Protocol):
    """Host surface used by the header-bar controller."""

    appearance_ui: Any
    theme: Any
    tray: Any
    panel_mode: Any
    settings_io: Any
    settings_ui: Any


class LayoutHost(SettingsHost, Protocol):
    """Host surface used by layout selection and orientation handling."""

    header_ui: Any
    grid_ui: Any
    settings_ui: Any
    tray: Any
    settings_io: Any


class InputHost(SettingsHost, Protocol):
    """Host surface used by keyboard input and modifier handling."""

    grid_ui: Any
    header_ui: Any
    settings_io: Any
    settings_ui: Any

    BASE_KEY_HEIGHT: int
    KEY_REPEAT_DELAY_MS: int
    KEY_REPEAT_MIN_INTERVAL_MS: int
    KEY_REPEAT_MAX_INTERVAL_MS: int
    MODIFIER_LONG_PRESS_MIN_MS: int
    MODIFIER_LONG_PRESS_MAX_MS: int
    GESTURE_START_MIN_DISTANCE: float
    GESTURE_START_DISTANCE_FACTOR: float


class PanelHost(SettingsHost, Protocol):
    """Host surface used by docked-panel mode."""

    backdrop_ui: Any
    grid_ui: Any
    header_ui: Any
    warning_banner: Any
    dock_resize_handle: Any
    panel_mode: Any
    settings_io: Any
    settings_ui: Any


class KeyboardGridHost(SettingsHost, Protocol):
    """Host surface used by keyboard grid rendering."""

    appearance_ui: Any
    panel_mode: Any


class SuggestionHost(SettingsHost, Protocol):
    """Host surface used by the suggestion strip."""

    dictionaries: Any
    dictionary_warning: Any
    grid_ui: Any
    theme: Any
    tray: Any
    settings_ui: Any


class LanguageDetectionHost(SettingsHost, Protocol):
    """Host surface used by system language detection."""

    settings_ui: Any


class TrayHost(SettingsHost, Protocol):
    """Host surface used by the system tray controller."""

    panel_mode: Any
    settings_io: Any
    settings_ui: Any


class SettingsDialogHost(SettingsHost, Protocol):
    """Host surface used by the settings dialog controller."""

    appearance_ui: Any
    dictionaries: Any
    header_ui: Any
    panel_mode: Any
    grid_ui: Any
    theme: Any
    tray: Any
    settings_io: Any
    settings_ui: Any
    warning_banner: Any
    dictionary_warning: Any
    generated_layout_warning: Any
    theme_warning_banner: Any
    backdrop_ui: Any
    dock_resize_handle: Any

    def set_dock_resize_handle_height(self, height: int) -> None: ...
    def set_gnome_indicator_enabled(self, enabled: bool) -> None: ...
    def set_lockscreen_height(self, height: int) -> None: ...
    def set_start_minimized(self, enabled: bool) -> None: ...


class KeyboardHost(SettingsHost, Protocol):
    """Composite host surface exposed by :class:`VirtualKeyboard`."""

    tray: Any
    theme: Any
    appearance_ui: Any
    settings_io: Any
    panel_mode: Any
    header_ui: Any
    settings_ui: Any
    grid_ui: Any
    dictionaries: Any
    warning_banner: Any
    dictionary_warning: Any
    generated_layout_warning: Any
    theme_warning_banner: Any
    backdrop_ui: Any
    dock_resize_handle: Any


HostT = TypeVar("HostT")


class ControllerBase(Generic[HostT]):
    """Base class for feature controllers."""

    host: HostT

    def __init__(self, host: HostT) -> None:
        self.host = host
