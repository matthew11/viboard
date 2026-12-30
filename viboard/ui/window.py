from __future__ import annotations

import logging
import os
from typing import Any

from ..constants import APP_DISPLAY_NAME, HOLD_PRIORITY_ALTERNATIVES, MODIFIER_GESTURE_DEFAULTS
from ..dictionary.dictionaries import DictionaryService
from ..gtk import Gdk, GLib, Gtk, Pango
from ..input_backends import InputBackendUnavailable, NullInputBackend, UInputBackend
from ..keyboard_grid import KeyboardGridController
from ..keyboard_input import KeyboardInputController
from ..language_detection import LanguageDetectionController
from ..layout_controller import LayoutController
from ..panel_mode import PanelModeController
from ..platform.backdrop import BackdropController
from ..platform.desktop import create_desktop_backend
from ..platform.panel import (
    DOCK_HEIGHT_DEFAULT,
    DOCK_MONITOR_BUILT_IN,
    DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT,
    WINDOW_MODE_FLOATING,
)
from ..settings import KeyboardSettings, shared_setting
from ..settings_io import SettingsIOController
from .appearance import AppearanceController
from .dock_resize import DockResizeHandle
from .header_bar import HeaderController
from .settings_dialog import SettingsDialogController
from .suggestion_bar import SuggestionBarController
from .theme import ThemeController
from .tray import TrayController
from .warning_banner import WarningBanner

logger = logging.getLogger(__name__)


class VirtualKeyboard(Gtk.Window):
    BASE_KEY_HEIGHT = 52
    BASE_KEY_FONT_SIZE = 30
    SECONDARY_KEY_FONT_SCALE = 0.7
    BASE_WINDOW_WIDTH = 480
    BASE_WINDOW_HEIGHT = 370
    LOCKSCREEN_HEIGHT_DEFAULT = BASE_WINDOW_HEIGHT
    LOCKSCREEN_HEIGHT_MIN = 120
    LOCKSCREEN_HEIGHT_MAX = 2000
    LOCKSCREEN_HEIGHT_STEP = 10
    BASE_SUGGESTION_HEIGHT = 34
    BASE_SUGGESTION_FONT_SIZE = 20
    BASE_SUGGESTION_SPACING = 4
    BASE_SUGGESTION_MARGIN = 3
    BASE_SUGGESTION_MARGIN_BOTTOM = 1
    MIN_SUGGESTION_FONT_SIZE = 10
    MIN_SUGGESTION_FONT_SCALE = 0.5
    # The suggestion strip is kept slightly shorter than a key row.
    SUGGESTION_KEY_HEIGHT_GAP = 4
    MAX_LAYOUT_SCALE = 2.0
    KEY_REPEAT_DELAY_MS = 400
    KEY_REPEAT_DEFAULT_INTERVAL_MS = 100
    KEY_REPEAT_MIN_INTERVAL_MS = 20
    KEY_REPEAT_MAX_INTERVAL_MS = 500
    KEY_REPEAT_INTERVAL_STEP_MS = 10
    # Modifier long-press has its own configurable threshold so it can be
    # tuned independently of the character alternatives/repeat delay.
    MODIFIER_LONG_PRESS_DEFAULT_MS = 400
    MODIFIER_LONG_PRESS_MIN_MS = 100
    MODIFIER_LONG_PRESS_MAX_MS = 2000
    MODIFIER_LONG_PRESS_STEP_MS = 50
    GESTURE_START_MIN_DISTANCE = 8.0
    GESTURE_START_DISTANCE_FACTOR = 0.2

    # These settings are shared with every other keyboard window.  Reading or
    # writing them goes through ``self.keyboard_settings``; the lock-screen
    # overrides (opacity, prediction and gestures) stay window-local below.
    theme_id = shared_setting("theme_id")
    start_minimized = shared_setting("start_minimized")
    tray_icon_enabled = shared_setting("tray_icon_enabled")
    gnome_indicator_enabled = shared_setting("gnome_indicator_enabled")
    layout_lock = shared_setting("layout_lock")
    sandbox_kwin_rule_notice_seen = shared_setting(
        "sandbox_kwin_rule_notice_seen"
    )
    key_repeat_enabled = shared_setting("key_repeat_enabled")
    key_repeat_interval_ms = shared_setting("key_repeat_interval_ms")
    lockscreen_height = shared_setting("lockscreen_height")
    window_mode = shared_setting("window_mode")
    dock_height = shared_setting("dock_height")
    dock_resize_handle_height = shared_setting("dock_resize_handle_height")
    dock_monitor = shared_setting("dock_monitor")
    dock_last_output = shared_setting("dock_last_output")
    appearance = shared_setting("appearance")
    hold_priority = shared_setting("hold_priority")
    alternatives_enabled = shared_setting("alternatives_enabled")
    show_altgr_values = shared_setting("show_altgr_values")
    show_shifted_values = shared_setting("show_shifted_values")
    key_font_family = shared_setting("key_font_family")
    modifier_single_action = shared_setting("modifier_single_action")
    modifier_double_action = shared_setting("modifier_double_action")
    modifier_long_action = shared_setting("modifier_long_action")
    modifier_long_press_delay_ms = shared_setting("modifier_long_press_delay_ms")
    language = shared_setting("language")
    auto_layout = shared_setting("auto_layout")
    xkb_arrangement = shared_setting("xkb_arrangement")
    layout_preferences = shared_setting("layout_preferences")
    layout_states = shared_setting("layout_states")
    dictionary_settings = shared_setting("dictionary_settings")
    auto_show_on_focus = shared_setting("auto_show_on_focus")
    auto_hide_enabled = shared_setting("auto_hide_enabled")
    auto_visibility_enabled = shared_setting("auto_visibility_enabled")

    def __init__(
        self,
        application: Any = None,
        role: str = "normal",
        backend: Any = None,
        on_lockscreen_close: Any = None,
        keyboard_settings: KeyboardSettings | None = None,
        panel_backend: Any = None,
        dictionaries: Any = None,
        desktop_backend: Any = None,
        settings_ui: Any = None,
    ) -> None:
        super().__init__(title=APP_DISPLAY_NAME, name="toplevel")
        self._initialize_role(
            application, role, desktop_backend, on_lockscreen_close
        )
        self._create_controllers(dictionaries, panel_backend, settings_ui)
        self._configure_window()
        self._load_settings(keyboard_settings)
        self._resolve_initial_state()
        self._create_header_and_backend(backend)
        content = self._create_content()
        self._create_warning_banners(content)
        self._create_suggestion_area(content)
        self._create_grid_area(content)
        self._finalize_layout()

    def _initialize_role(
        self, application, role, desktop_backend, on_lockscreen_close
    ) -> None:
        # ViboardApplication is a Gio.Application (not Gtk.Application) to
        # avoid GtkApplication's blocking portal probe during startup. Keep
        # the reference for the controller callbacks instead of attaching a
        # Gtk.Application to the window.
        self._viboard_application = application
        if isinstance(application, Gtk.Application):
            self.set_application(application)

        self.role = role
        self.desktop = desktop_backend or create_desktop_backend()
        self.lockscreen_mode = role == "lockscreen"
        self.set_role(
            "viboard-lockscreen"
            if self.lockscreen_mode
            else "viboard-keyboard"
        )
        self.on_lockscreen_close_callback = on_lockscreen_close
        self.exiting = False
        self.theme_warning = None
        self.CONFIG_DIR = os.path.expanduser("~/.config/viboard")
        self.CONFIG_FILE = os.path.join(self.CONFIG_DIR, "settings.json")
        self.THEMES_FILE = os.path.join(self.CONFIG_DIR, "themes.json")

    def _create_controllers(
        self, dictionaries, panel_backend, settings_ui
    ) -> None:
        # The dictionary cache is application-wide so window rebuilds and the
        # lock-screen window share the loaded word lists. Standalone windows
        # (tests, direct use without an application) own their service.
        self.dictionaries = (
            dictionaries if dictionaries is not None else DictionaryService()
        )
        self._owns_dictionaries = dictionaries is None

        # Feature controllers. They own their feature state and use this window
        # only for shared preferences, geometry and GTK lifecycle access.
        self.theme = ThemeController(self)
        self.appearance_ui = AppearanceController(self)
        self.settings_io = SettingsIOController(self)
        self.tray = TrayController(self)
        self.panel_mode = PanelModeController(
            self, panel_backend=panel_backend
        )
        self.header_ui = HeaderController(self)
        self.settings_ui = (
            settings_ui
            if settings_ui is not None
            else SettingsDialogController(self)
        )
        self.suggestions_ui = SuggestionBarController(self)
        self.language_detector = LanguageDetectionController(self)
        self.layouts = LayoutController(self)
        self.grid_ui = KeyboardGridController(self)
        self.input = KeyboardInputController(self)
        self.backdrop_ui = BackdropController(self)

    def _configure_window(self) -> None:
        self.set_border_width(0)
        self.set_resizable(True)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.stick()
        self.set_modal(False)
        self.set_focus_on_map(False)
        self.set_can_focus(False)
        self.set_accept_focus(False)
        self.set_deletable(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.setup_composited_transparency()

        self.connect("delete-event", self.on_delete_event)
        self.connect("destroy", self.on_destroy)
        self.connect("hide", self.on_window_hide)
        self.connect("button-press-event", self.on_background_button_press)
        self.connect("focus-in-event", self.on_window_focus_in)
        self.connect("focus-out-event", self.on_window_focus_out)
        self.connect("map-event", self.panel_mode.on_map_keep_above)
        self.connect("map-event", self.on_map_preload_suggestions)
        self.connect("window-state-event", self.panel_mode.on_window_state_changed)
        self.connect("configure-event", self.layouts.on_configure_event_orientation)
        self.width = 0
        self.height = 0
        self.pos_x = 0
        self.pos_y = 0
        self.config_pos_x = 0
        self.config_pos_y = 0
        self.position_saved = False
        self._position_save_id = None
        self._preview_cleanup_id = None
        self._window_destroyed = False
        self.appearance_profile_override = None
        self.appearance_preview_original_mode = None
        self._suppress_hide_preview_cleanup = False
        self.set_position(Gtk.WindowPosition.NONE)

    def _load_settings(self, keyboard_settings) -> None:
        self.keyboard_settings = keyboard_settings or KeyboardSettings()
        self.config = self.keyboard_settings.config

        self.warning_banner = None
        if keyboard_settings is None:
            self.theme_id = "onboard"
            self.start_minimized = False
            self.tray_icon_enabled = True
            self.gnome_indicator_enabled = True
            self.sandbox_kwin_rule_notice_seen = False
            self.key_repeat_enabled = True
            self.key_repeat_interval_ms = self.KEY_REPEAT_DEFAULT_INTERVAL_MS
            self.lockscreen_height = self.LOCKSCREEN_HEIGHT_DEFAULT
            self.window_mode = WINDOW_MODE_FLOATING
            self.dock_height = DOCK_HEIGHT_DEFAULT
            self.dock_resize_handle_height = (
                DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT
            )
            self.dock_monitor = DOCK_MONITOR_BUILT_IN
            self.dock_last_output = ""
            self.hold_priority = HOLD_PRIORITY_ALTERNATIVES
            self.alternatives_enabled = True
            self.auto_show_on_focus = True
            self.auto_hide_enabled = True
            self.auto_visibility_enabled = True
            self.xkb_arrangement = "iso105"
            self.modifier_single_action = MODIFIER_GESTURE_DEFAULTS["single"]
            self.modifier_double_action = MODIFIER_GESTURE_DEFAULTS["double"]
            self.modifier_long_action = MODIFIER_GESTURE_DEFAULTS["long"]
            self.modifier_long_press_delay_ms = (
                self.MODIFIER_LONG_PRESS_DEFAULT_MS
            )
            self.settings_io.read_settings()
        else:
            # A rebuilt or lock-screen window shares the live settings bag but
            # still needs its own local state (opacity, gesture flags, size and
            # position) from the already loaded configuration.
            try:
                self.settings_io.read_window_local_settings()
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning(
                    "Could not read local window settings (%s). "
                    "Using default values.",
                    exc,
                )

    def _resolve_initial_state(self) -> None:
        self.layouts.current_orientation = self.layouts.get_screen_orientation()
        self.appearance_ui.sync_live_from_store()
        self.layouts.keyboard_layout = self.layouts.resolve_layout_for_orientation(
            self.language, self.layouts.current_orientation
        )
        active_layout = self.layouts.keyboard_layouts[
            self.layouts.keyboard_layout
        ]
        self.layouts.layout_variant = active_layout.get("variant", "default")
        if self.lockscreen_mode:
            self.suggestions_ui.text_prediction_enabled = False
            self.input.gesture_enabled = False
            self.input.gesture_visual_feedback_enabled = False

        if self.width != 0:
            self.set_default_size(self.width, self.height)

    def _create_header_and_backend(self, backend) -> None:
        if self.header_ui.header is not None and not self.lockscreen_mode:
            self.set_titlebar(self.header_ui.header)
        self.set_name("viboard-main")
        self.set_default_icon_name(self.tray.get_app_icon_name())

        if not self.lockscreen_mode:
            self.header_ui.create_settings()
            self.tray.create_tray_icon()
        if backend is not None:
            self.input.backend = backend
        else:
            try:
                self.input.backend = UInputBackend()
            except InputBackendUnavailable as exc:
                self.input.backend = NullInputBackend(exc.reason, hint=exc.hint)
            except Exception as exc:
                logger.debug("Recovered from error in VirtualKeyboard.__init__", exc_info=True)
                self.input.backend = NullInputBackend(
                    f"Could not initialize uinput backend ({exc})"
                )

    def _create_content(self):
        """Create the content box and its fixed chrome."""
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(content)
        if self.lockscreen_mode:
            # The shared header is used on the lock screen too.  Like docked
            # layer-shell surfaces it lives inside the content box because a
            # Gtk.HeaderBar installed via set_titlebar() is not guaranteed to
            # be drawn on the overlay surface.
            self.header_ui.create_settings()
            self.header_ui.use_content_header(True)
        # Only packed into the content box by PanelModeController when the
        # window is actually docked.
        self.dock_resize_handle = DockResizeHandle(
            self, self.dock_resize_handle_height
        )
        return content

    def _create_warning_banners(self, content) -> None:
        self.focus_warning_banner = WarningBanner()
        content.pack_start(self.focus_warning_banner, False, False, 0)
        self.warning_banner = WarningBanner()
        content.pack_start(self.warning_banner, False, False, 0)
        self.theme_warning_banner = WarningBanner()
        content.pack_start(self.theme_warning_banner, False, False, 0)
        self.dictionary_warning = WarningBanner()
        content.pack_start(self.dictionary_warning, False, False, 0)
        self.generated_layout_warning = WarningBanner()
        content.pack_start(self.generated_layout_warning, False, False, 0)
        self.sandbox_window_rule_warning = WarningBanner()
        content.pack_start(self.sandbox_window_rule_warning, False, False, 0)
        if self.theme_warning:
            GLib.idle_add(self.show_theme_warning)
        if self.should_show_sandbox_window_rule_warning():
            GLib.idle_add(self.show_sandbox_window_rule_warning)

    def _create_suggestion_area(self, content) -> None:
        self.suggestions_ui.suggestion_revealer = Gtk.Revealer()
        self.suggestions_ui.suggestion_revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_DOWN
        )
        self.suggestions_ui.suggestion_revealer.set_no_show_all(True)
        self.suggestions_ui.suggestion_revealer.set_hexpand(True)
        self.suggestions_ui.suggestion_revealer.set_halign(Gtk.Align.FILL)
        self.suggestions_ui.suggestion_revealer.set_reveal_child(
            self.suggestions_ui.text_prediction_enabled
        )

        self.suggestions_ui.suggestion_bar = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        self.suggestions_ui.suggestion_bar.set_name("suggestion-bar")
        self.suggestions_ui.suggestion_bar.set_hexpand(True)
        self.suggestions_ui.suggestion_bar.set_margin_start(3)
        self.suggestions_ui.suggestion_bar.set_margin_end(0)
        self.suggestions_ui.suggestion_bar.set_margin_top(3)
        self.suggestions_ui.suggestion_bar.set_margin_bottom(1)
        self.suggestions_ui.suggestion_revealer.add(
            self.suggestions_ui.suggestion_bar
        )
        self.suggestions_ui.create_suggestion_buttons()

    def _create_grid_area(self, content) -> None:
        grid_overlay = Gtk.Overlay()
        self.grid_ui.grid_overlay = grid_overlay
        content.pack_start(
            self.suggestions_ui.suggestion_revealer, False, True, 0
        )
        self.suggestions_ui.update_suggestion_bar_visibility()
        content.pack_start(grid_overlay, True, True, 0)

        grid = Gtk.Grid()
        grid.set_row_homogeneous(True)
        grid.set_column_homogeneous(True)
        grid.set_margin_start(3)
        grid.set_margin_end(3)
        grid.set_name("grid")
        grid.connect("size-allocate", self.grid_ui.on_grid_size_allocate)
        self.grid_ui.grid = grid
        grid_overlay.add(grid)
        # Transparent layer that fills the small CSS-margin gap between
        # vertically joined shape parts.  It shares the "grid" CSS name so
        # its filler buttons inherit the normal key button colors and states.
        join_layer = Gtk.Fixed()
        join_layer.set_name("grid")
        join_layer.get_style_context().add_class("grid-join-layer")
        join_layer.set_can_focus(False)
        join_layer.set_halign(Gtk.Align.FILL)
        join_layer.set_valign(Gtk.Align.FILL)
        join_layer.show()
        self.grid_ui.join_layer = join_layer
        grid_overlay.add_overlay(join_layer)
        if hasattr(grid_overlay, "set_overlay_pass_through"):
            grid_overlay.set_overlay_pass_through(join_layer, True)
        self.dock_resize_preview = Gtk.Label()
        self.dock_resize_preview.set_name("dock-resize-preview")
        self.dock_resize_preview.set_no_show_all(True)
        self.dock_resize_preview.set_halign(Gtk.Align.CENTER)
        self.dock_resize_preview.set_valign(Gtk.Align.CENTER)
        self.dock_resize_preview.set_can_focus(False)
        grid_overlay.add_overlay(self.dock_resize_preview)
        self.theme.apply_css()
        if self.suggestions_ui.text_prediction_enabled:
            self.suggestions_ui.schedule_suggestion_bar_scale_update()

    def _finalize_layout(self) -> None:
        self.layouts.keyboard_layout = self.layouts.normalize_keyboard_layout(
            self.layouts.keyboard_layout
        )
        self.layouts.sync_hidden_rows_from_state()
        self.layouts.refresh_layout_character_lookup()
        self.layouts.apply_backend_key_map()
        self.suggestions_ui.set_language(self.language, preload=False)

        # Create the overlay popup layers before the window is mapped so
        # GtkOverlay allocates them the full keyboard area. Overlay children
        # added after mapping only receive their (empty) preferred size.
        self.input.ensure_alternatives_popup()
        self.input.ensure_modifier_options_panel()

        self.grid_ui.rebuild_keyboard_grid()

        if (
            self.input.gesture_enabled
            and self.suggestions_ui.text_prediction_enabled
        ):
            self.input.enable_gesture_typing(sync_controls=False, save=False)

        self.input.sync_caps_lock_from_system(connect=True)
        self.layouts.connect_orientation_monitoring()
        self.panel_mode.setup_panel_mode()

        if self.auto_layout and not self.lockscreen_mode:
            GLib.idle_add(self.language_detector._detect_and_apply_language)

    def get_application(self):
        return self._viboard_application

    def setup_composited_transparency(self):
        """Use an RGBA visual on composited X11 sessions.

        Wayland compositors always blend window alpha. On X11, GTK needs a
        32-bit RGBA visual for CSS alpha to reveal the desktop behind it;
        without a compositing manager X11 cannot show partially transparent
        windows at all.

        When the window manager does not advertise _GTK_FRAME_EXTENTS (for
        example icewm), GTK gives the window the ``solid-csd`` style class
        and themes paint an opaque background on its ``decoration`` node.
        The theme CSS clears that decoration background when this flag is set.
        """
        self.composited_x11_transparency = False
        display = self.get_display()
        if display is None or display.__class__.__name__ != "X11Display":
            return
        screen = self.get_screen()
        if screen is None:
            return
        try:
            if not screen.is_composited():
                return
            visual = screen.get_rgba_visual()
        except (AttributeError, TypeError):
            return
        if visual is None:
            return
        # Keep GTK's CSS background drawing enabled; setting app-paintable here
        # would bypass the #viboard-main CSS background and leave the window
        # body fully transparent instead of applying the configured opacity.
        self.set_visual(visual)
        self.composited_x11_transparency = True

    def on_window_focus_in(self, widget, event):
        banner = getattr(self, "focus_warning_banner", None)
        if banner is None:
            return False
        banner.show_warning(
            "Viboard received keyboard focus",
            detail=(
                "An on-screen keyboard must never take focus from the text "
                "field, or keystrokes may go to Viboard instead of your "
                "application. The only expected case is that desktop support "
                "(KDE window rule / GNOME Shell extension) is not working "
                "yet. Repair it in Settings → System → Desktop support, then "
                "restart Viboard if needed."
            ),
            dismissible=False,
        )
        return False

    def on_window_focus_out(self, widget, event):
        banner = getattr(self, "focus_warning_banner", None)
        if banner is not None and banner.is_showing():
            banner.hide_warning()
        return False

    WINDOW_DRAG_BLOCKING_TYPES = (
        Gtk.Button,
        Gtk.Entry,
        Gtk.Range,
        Gtk.ComboBox,
        Gtk.TextView,
    )

    # Keep the outer band of the client-side decorated window free for the
    # toolkit/compositor resize borders instead of starting an interior move.
    # GTK uses 12 px edge handles and 24 px corner handles.
    WINDOW_RESIZE_EDGE_MARGIN = 12
    WINDOW_RESIZE_CORNER_SIZE = 24

    def _event_target_widget(self, event):
        return Gtk.get_event_widget(event)

    def _widget_blocks_window_drag(self, widget):
        current = widget
        while current is not None and current is not self:
            if isinstance(current, self.WINDOW_DRAG_BLOCKING_TYPES):
                return True
            current = current.get_parent()
        return False

    def _event_near_window_edge(self, event):
        x = getattr(event, "x", None)
        y = getattr(event, "y", None)
        if x is None or y is None:
            return False
        width = self.get_allocated_width()
        height = self.get_allocated_height()
        if width <= 0 or height <= 0:
            return False
        margin = self.WINDOW_RESIZE_EDGE_MARGIN
        corner = self.WINDOW_RESIZE_CORNER_SIZE
        if (
            x < margin
            or y < margin
            or x >= width - margin
            or y >= height - margin
        ):
            return True
        near_left = x < corner
        near_right = x >= width - corner
        near_top = y < corner
        near_bottom = y >= height - corner
        return (
            (near_left or near_right) and (near_top or near_bottom)
        )

    def on_background_button_press(self, widget, event):
        if getattr(event, "type", None) != Gdk.EventType.BUTTON_PRESS:
            return False
        if getattr(event, "button", None) != 1:
            return False
        if self.lockscreen_mode or self.panel_mode.is_docked:
            return False
        target = self._event_target_widget(event)
        if target is None or self._widget_blocks_window_drag(target):
            return False
        if self._event_near_window_edge(event):
            return False
        self.begin_move_drag(
            1,
            int(round(event.x_root)),
            int(round(event.y_root)),
            int(event.time),
        )
        return True

    def on_delete_event(self, widget, event):
        if self.exiting:
            return False
        if self.lockscreen_mode:
            self.on_lockscreen_close_clicked()
            return True

        # Closing the normal window only hides it. The application exits only
        # through an explicit Quit action or a termination signal.
        self.settings_io.save_settings()
        self.hide()
        self.panel_mode.update_active_tracking(False)
        self.tray.update_tray_menu()
        return True

    def on_window_hide(self, widget):
        if (
            self.lockscreen_mode
            or self.exiting
            or self._window_destroyed
            or self._suppress_hide_preview_cleanup
        ):
            return
        if not self.appearance_ui.preview_active():
            return
        if self._preview_cleanup_id is None:
            self._preview_cleanup_id = GLib.idle_add(
                self._discard_preview_after_hide
            )

    def _discard_preview_after_hide(self):
        self._preview_cleanup_id = None
        if (
            not self._window_destroyed
            and not self.exiting
            and self.appearance_ui.preview_active()
        ):
            self.appearance_ui.end_preview(
                restore_mode=True,
                show=False,
            )
        return False

    def on_lockscreen_close_clicked(self, widget=None):
        if self.on_lockscreen_close_callback is not None:
            self.on_lockscreen_close_callback()
            return
        application = self.get_application()
        if application is not None and hasattr(application, "quit"):
            application.quit()
        else:
            self.hide()

    def make_shrinkable(self, widget):
        if isinstance(widget, Gtk.Label):
            widget.set_ellipsize(Pango.EllipsizeMode.END)
            widget.set_hexpand(True)
        if isinstance(widget, Gtk.Widget):
            widget.set_size_request(1, 1)
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                self.make_shrinkable(child)
        return widget

    def set_gnome_indicator_enabled(self, enabled, sync_controls=True):
        if self.lockscreen_mode:
            return
        enabled = bool(enabled)
        if enabled == self.gnome_indicator_enabled:
            return
        self.gnome_indicator_enabled = enabled
        self.settings_io.save_settings()
        try:
            self.desktop.set_shell_indicator_visible(enabled)
        except Exception:
            logger.debug(
                "Could not sync shell indicator visibility", exc_info=True
            )
        if sync_controls:
            self.settings_ui.sync_display_controls()

    def set_start_minimized(self, enabled):
        enabled = bool(enabled)
        if enabled == self.start_minimized:
            return

        self.start_minimized = enabled
        self.tray.sync_tray_items()
        self.settings_io.save_settings()

    def set_lockscreen_height(self, height, sync_controls=True):
        height = self.settings_io.clamp_lockscreen_height(height)
        if height == self.lockscreen_height:
            return

        self.lockscreen_height = height
        application = self.get_application()
        lockscreen_window = getattr(application, "lockscreen_window", None)
        if lockscreen_window is not None:
            lockscreen_window.place_at_bottom_full_width(height)
        if sync_controls:
            self.settings_ui.sync_display_controls()
        self.settings_io.save_settings()

    def set_dock_resize_handle_height(self, height, sync_controls=True):
        height = self.settings_io.clamp_dock_resize_handle_height(height)
        if height == self.dock_resize_handle_height:
            return
        self.dock_resize_handle_height = height
        self.dock_resize_handle.set_handle_size(height)
        if sync_controls:
            self.settings_ui.sync_display_controls()
        self.settings_io.save_settings()

    def refresh_settings_ui(self):
        """Re-render widgets that depend on settings changed in another window.

        Both windows share the live values, but this window may have been
        hidden while the user changed the language, layout or which secondary
        key labels are shown.  This is not a data copy: it re-applies the
        already-shared values to this window's own widgets.
        """
        orientation = self.layouts.get_screen_orientation()
        if orientation != self.layouts.current_orientation:
            self.layouts.refresh_orientation()
        target = self.layouts.resolve_layout_for_orientation(
            self.language, self.layouts.current_orientation
        )
        if target != self.layouts.keyboard_layout:
            self.layouts.apply_layout(target)
        for key_event in self.grid_ui.modifier_buttons:
            self.input._update_modifier_button(key_event)
        self.appearance_ui.apply_active_profile(sync_controls=False)

    def show_theme_warning(self):
        message = self.theme_warning
        if not message:
            return False
        self.theme_warning = None
        self.theme_warning_banner.show_warning(
            message,
            dismissible=True,
        )
        return False

    def should_show_sandbox_window_rule_warning(self):
        capabilities = self.desktop.capabilities
        return (
            not self.lockscreen_mode
            and capabilities.support_export
            and not capabilities.support_install
            and not self.sandbox_kwin_rule_notice_seen
        )

    def show_sandbox_window_rule_warning(self):
        self.sandbox_kwin_rule_notice_seen = True
        self.settings_io.save_settings()
        message, detail = self.desktop.get_sandbox_support_warning()
        self.sandbox_window_rule_warning.show_warning(
            message,
            detail,
            dismissible=True,
        )
        return False

    def on_map_preload_suggestions(self, widget, event):
        # Loading the Hunspell dictionary competes with the main thread for
        # the GIL, so start it only after the window is on screen.
        self.suggestions_ui.schedule_preload()
        return False

    def _save_floating_geometry_soon(self):
        if self.lockscreen_mode or not self.get_visible():
            return
        if self._position_save_id is not None:
            return
        self._position_save_id = GLib.timeout_add(
            400, self._flush_floating_geometry
        )

    def _flush_floating_geometry(self):
        self._position_save_id = None
        if not self.exiting and not self.panel_mode.is_docked:
            self.settings_io.save_settings()
        return False

    def on_resize(self, widget, event):
        if not self.panel_mode.is_docked:
            self.width, self.height = self.get_size()
            # Skip pre-map/hidden configure events: GTK and the window manager
            # can report (0, 0) before the window is placed or while it is
            # being hidden, which must not overwrite the saved position.
            if self.get_visible() and self.get_mapped():
                x, y = self.get_position()
                self.pos_x, self.pos_y = x, y
                self.config_pos_x, self.config_pos_y = x, y
                self.position_saved = True
                self._save_floating_geometry_soon()
        if self.input.gesture_controller is not None:
            self.input.gesture_controller.refresh_layout_cache()
        self.grid_ui.update_key_font_scale()
        self.suggestions_ui.schedule_suggestion_bar_scale_update()
        self.grid_ui.schedule_fit_labels()

    def on_destroy(self, widget):
        self._window_destroyed = True
        if self._preview_cleanup_id is not None:
            GLib.source_remove(self._preview_cleanup_id)
            self._preview_cleanup_id = None
        if self._position_save_id is not None:
            GLib.source_remove(self._position_save_id)
            self._position_save_id = None
        if self.panel_mode._keep_above_timer_id is not None:
            GLib.source_remove(self.panel_mode._keep_above_timer_id)
            self.panel_mode._keep_above_timer_id = None
        self.panel_mode.update_active_tracking(False)
        self.panel_mode.destroy_resize_guide()
        if self.panel_mode._monitors_signal_id is not None:
            try:
                screen = self.get_screen()
                if screen is not None:
                    screen.disconnect(
                        self.panel_mode._monitors_signal_id
                    )
            except (AttributeError, TypeError):
                pass
            self.panel_mode._monitors_signal_id = None
        self.input.cancel_press_session()
        panel = (
            self.input.modifier_options_popover
            or self.input._modifier_options_panel
        )
        if panel is not None:
            panel.destroy()
        self.input.modifier_options_popover = None
        self.input._modifier_options_panel = None
        if self.input.alternatives_popup is not None:
            self.input.alternatives_popup.destroy()
            self.input.alternatives_popup = None
        self.suggestions_ui.dispose()
        self.theme.remove_css_provider()
        if self._owns_dictionaries:
            self.dictionaries.dispose()
