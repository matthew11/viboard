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
