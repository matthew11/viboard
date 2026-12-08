import configparser
import os

from .constants import (
    APP_DISPLAY_NAME,
    COLOR_CHOICES,
    DEFAULT_KEYBOARD_LAYOUT,
    HOLD_ACTION_ALTERNATIVES,
    HOLD_ACTION_REPEAT,
    HOLD_PRIORITY_ALTERNATIVES,
    MODIFIER_ACTION_LABELS,
    MODIFIER_ACTION_LOCKED,
    MODIFIER_ACTION_OFF,
    MODIFIER_ACTION_ONESHOT,
    MODIFIER_ACTION_PANEL,
    MODIFIER_ACTIONS,
    MODIFIER_DIRECT,
    MODIFIER_DIRECT_LOCKED,
    MODIFIER_DOUBLE_CLICK_FALLBACK_MS,
    MODIFIER_GESTURE_DEFAULTS,
    MODIFIER_KEYS,
    MODIFIER_LOCKED,
    MODIFIER_OFF,
    MODIFIER_ONESHOT,
    MODIFIER_STATES,
    ORIENTATION_PORTRAIT,
    SHIFTED_VALUES_ALL,
    SHIFTED_VALUES_NON_LETTERS,
    SHIFTED_VALUES_OFF,
)
from .gtk import Gdk, GLib, Gtk, Pango
from .input_backends import (
    InputBackendUnavailable,
    NullInputBackend,
    UInputBackend,
)
from .header_bar import HeaderMixin
from .header_layout import parse_header_layout
from .keyboard_grid import KeyboardGridMixin
from .keyboard_input import KeyboardInputMixin
from .language_detection import LanguageDetectionMixin
from .layout_controller import LayoutControllerMixin
from .layouts import (
    discover_language_metadata,
    discover_layouts,
    get_layout_choices,
)
from .panel import (
    DOCK_HEIGHT_DEFAULT,
    DOCK_MONITOR_BUILT_IN,
    WINDOW_MODE_FLOATING,
)
from .panel_mode import PanelModeMixin
from .settings import KeyboardSettings, shared_setting
from .settings_dialog import SettingsDialogMixin
from .settings_io import SettingsMixin
from .suggestion_bar import SuggestionMixin
from .suggestions import HunspellSuggestionEngine
from .theme import ThemeMixin
from .tray import TrayMixin
from .tray_icon import StatusNotifierTrayIcon
from .warning_banner import WarningBanner
from .widgets import ShrinkableLabel






class VirtualKeyboard(
    TrayMixin,
    ThemeMixin,
    SettingsMixin,
    PanelModeMixin,
    HeaderMixin,
    SettingsDialogMixin,
    SuggestionMixin,
    LanguageDetectionMixin,
    LayoutControllerMixin,
    KeyboardGridMixin,
    KeyboardInputMixin,
    Gtk.Window,
):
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
    bg_color = shared_setting("bg_color")
    text_color = shared_setting("text_color")
    style_variant = shared_setting("style_variant")
    start_minimized = shared_setting("start_minimized")
    tray_icon_enabled = shared_setting("tray_icon_enabled")
    layout_lock = shared_setting("layout_lock")
    key_repeat_enabled = shared_setting("key_repeat_enabled")
    key_repeat_interval_ms = shared_setting("key_repeat_interval_ms")
    lockscreen_height = shared_setting("lockscreen_height")
    window_mode = shared_setting("window_mode")
    dock_height = shared_setting("dock_height")
    dock_monitor = shared_setting("dock_monitor")
    dock_last_output = shared_setting("dock_last_output")
    header_layout = shared_setting("header_layout")
    hold_priority = shared_setting("hold_priority")
    alternatives_enabled = shared_setting("alternatives_enabled")
    show_altgr_values = shared_setting("show_altgr_values")
    show_shifted_values = shared_setting("show_shifted_values")
    modifier_single_action = shared_setting("modifier_single_action")
    modifier_double_action = shared_setting("modifier_double_action")
    modifier_long_action = shared_setting("modifier_long_action")
    modifier_long_press_delay_ms = shared_setting("modifier_long_press_delay_ms")
    language = shared_setting("language")
    auto_layout = shared_setting("auto_layout")
    layout_preferences = shared_setting("layout_preferences")

    def __init__(
        self,
        application=None,
        role="normal",
        backend=None,
        plasma_overlay=None,
        on_lockscreen_close=None,
        keyboard_settings=None,
        panel_backend=None,
    ):
        super().__init__(title=APP_DISPLAY_NAME, name="toplevel")
        if application is not None:
            self.set_application(application)

        self.role = role
        self.lockscreen_mode = role == "lockscreen"
        self.on_lockscreen_close_callback = on_lockscreen_close
        self.exiting = False
        self.panel_backend = panel_backend
        self.is_docked = False
        self.dock_edge = None
        self.current_output_name = None
        self._content_header = False
        self._active_tracking_started = False
        self._monitors_signal_id = None
        self._placement_snapshot = None
        self._dock_warning_shown = False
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

        self.plasma_overlay = None
        if self.lockscreen_mode and plasma_overlay is not None:
            self.plasma_overlay = plasma_overlay
            self.plasma_overlay.attach(self)

        self.connect("delete-event", self.on_delete_event)
        self.connect("destroy", self.on_destroy)
        self.connect("map-event", self.on_map_keep_above)
        self.connect("window-state-event", self.on_window_state_changed)
        self.connect("configure-event", self.on_configure_event_orientation)
        self._keep_above_retries = 0
        self._keep_above_timer_id = None
        self.width = 0
        self.height = 0
        self.pos_x = 0
        self.pos_y = 0
        self.config_pos_x = 0
        self.config_pos_y = 0
        self.set_position(Gtk.WindowPosition.NONE)

        self.CONFIG_DIR = os.path.expanduser("~/.config/viboard")
        self.CONFIG_FILE = os.path.join(self.CONFIG_DIR, "settings.conf")
        self.keyboard_settings = keyboard_settings or KeyboardSettings()
        self.config = self.keyboard_settings.config
        self.keyboard_layouts = discover_layouts(
            os.path.join(self.CONFIG_DIR, "languages")
        )
        self.language_metadata = discover_language_metadata(
            os.path.join(self.CONFIG_DIR, "languages")
        )
        self.keyboard_layout_choices = get_layout_choices(self.keyboard_layouts)

        # Window-local state.  The lock-screen overrides (opacity, text
        # prediction and swipe typing) live here so they never modify the
        # shared user preference.
        self.opacity = "0.90"
        self.text_prediction_enabled = True
        self.gesture_enabled = True
        self.gesture_visual_feedback_enabled = True
        self.key_alternatives = {}
        self.keyboard_layout = DEFAULT_KEYBOARD_LAYOUT
        self.layout_variant = "default"
        self.current_orientation = ORIENTATION_PORTRAIT
        self._syncing_layout_items = False
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None
        self.lock_button = None
        self._lock_press_active = False
        self.key_repeat_button = None
        self._key_repeat_press_active = False
        self._repeat_key_event = None
        self._press_widget = None
        self._press_key_event = None
        self._press_anchor = None
        self._press_state = None
        self._press_hold_action = None
        self._press_can_gesture = False
        self._press_primary_emitted = False
        self._press_modifier_reset_pending = False
        self._modifier_press_key = None
        self._modifier_press_widget = None
        self._modifier_delay_source = None
        self._modifier_long_press_triggered = False
        self._modifier_double_press = False
        self._modifier_double_key = None
        self.alternatives_popup = None
        # The attribute name predates the move from Gtk.Popover to an in-window
        # panel. It is set lazily on first use; the panel widget itself is
        # created before the window is mapped.
        self.modifier_options_popover = None
        self._modifier_options_panel = None
        self.warning_banner = None
        self.layout_selector = None
        self._active_layout_config = None
        self.current_layout_error = None
        if keyboard_settings is None:
            self.bg_color = "0,0,0"
            self.text_color = "white"
            self.style_variant = "onboard"
            self.start_minimized = False
            self.layout_lock = False
            self.tray_icon_enabled = True
            self.key_repeat_enabled = True
            self.key_repeat_interval_ms = self.KEY_REPEAT_DEFAULT_INTERVAL_MS
            self.lockscreen_height = self.LOCKSCREEN_HEIGHT_DEFAULT
            self.window_mode = WINDOW_MODE_FLOATING
            self.dock_height = DOCK_HEIGHT_DEFAULT
            self.dock_monitor = DOCK_MONITOR_BUILT_IN
            self.dock_last_output = ""
            self.header_layout = ""
            self.hold_priority = HOLD_PRIORITY_ALTERNATIVES
            self.alternatives_enabled = True
            self.show_altgr_values = False
            self.show_shifted_values = SHIFTED_VALUES_OFF
            self.language = "en"
            self.auto_layout = True
            self.layout_preferences = {}
            self.modifier_single_action = MODIFIER_GESTURE_DEFAULTS["single"]
            self.modifier_double_action = MODIFIER_GESTURE_DEFAULTS["double"]
            self.modifier_long_action = MODIFIER_GESTURE_DEFAULTS["long"]
            self.modifier_long_press_delay_ms = (
                self.MODIFIER_LONG_PRESS_DEFAULT_MS
            )
            self.read_settings()
        else:
            # A rebuilt or lock-screen window shares the live settings bag but
            # still needs its own local state (opacity, gesture flags, size and
            # position) from the already loaded configuration.
            try:
                self.read_window_local_settings()
            except (configparser.Error, ValueError) as exc:
                print(
                    "Warning: Could not read local window settings "
                    f"({exc}). Using default values."
                )
        self._header_layouts = parse_header_layout(
            getattr(self, "header_layout", "")
        )
        self.current_orientation = self.get_screen_orientation()
        self.keyboard_layout = self.resolve_layout_for_orientation(
            self.language, self.current_orientation
        )
        self.layout_variant = self.keyboard_layouts[self.keyboard_layout].get(
            "variant", "default"
        )
        if self.lockscreen_mode:
            self.opacity = "1.00"
            self.text_prediction_enabled = False
            self.gesture_enabled = False
            self.gesture_visual_feedback_enabled = False

        self.modifiers = {mod_key: False for mod_key in MODIFIER_KEYS}
        self.modifier_states = {
            mod_key: MODIFIER_OFF for mod_key in MODIFIER_KEYS
        }
        self._modifier_last_single = {}
        self.color_map = dict(COLOR_CHOICES)
        if self.width != 0:
            self.set_default_size(self.width, self.height)

        if self.lockscreen_mode:
            self.header = None
        else:
            self.header = Gtk.HeaderBar()
            self.header.set_title(APP_DISPLAY_NAME)
            self.header.set_show_close_button(True)
        self.key_buttons = {}
        self.key_parts = {}
        self.key_label_cache = {}
        self.modifier_buttons = {}
        self.current_word = ""
        self.suggestion_engine = HunspellSuggestionEngine()
        self.suggestion_buttons = []
        self.suggestion_override = None
        self.color_combobox = None
        self.tray_icon = None
        self.tray_menu = None
        self.tray_toggle_item = None
        self.tray_prediction_item = None
        self.tray_start_minimized_item = None
        self.tray_lock_item = None
        self.tray_key_repeat_item = None
        self.tray_layout_item = None
        self.tray_layout_menu = None
        self.tray_layout_items = {}
        self.settings_dialog = None
        self.settings_gesture_check = None
        self.settings_visual_feedback_check = None
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_hold_priority_buttons = {}
        self.settings_key_repeat_check = None
        self.settings_alternatives_check = None
        self.settings_altgr_values_check = None
        self.settings_shifted_values_combo = None
        self.settings_key_repeat_interval = None
        self.settings_lockscreen_height = None
        self.settings_window_mode_combo = None
        self.settings_dock_height = None
        self.settings_dock_monitor_combo = None
        self.settings_modifier_action_combos = {}
        self.settings_modifier_long_press_delay = None
        self.settings_notebook = None
        self.settings_layout_lock_check = None
        self.settings_opacity_scale = None
        self.kwin_rule_button = None
        self.css_provider = Gtk.CssProvider()
        self.css_screen = None
        self._css_provider_registered = False
        self._last_suggestion_scale = None
        self.caps_lock_active = False
        self._syncing_tray_items = False
        self._syncing_tray_icon_controls = False
        self._syncing_hold_controls = False
        self._syncing_display_controls = False
        self.layout_character_lookup = {}
        self.altgr_map = {}
        self.altgr_shift_map = {}
        self.discovered_shifted_map = {}
        self.key_font_size = self.BASE_KEY_FONT_SIZE
        self._key_font_update_pending = False
        self._opacity_css_pending = False
        self._fit_update_pending = False
        self._fit_retry_count = 0
        self._sync_label_fit_pending = False
        self._suggestion_refresh_pending = False
        self.suggestion_font_size = self.BASE_SUGGESTION_FONT_SIZE
        self.suggestion_bar_height = 0
        self.gesture_controller = None
        if self.header is not None:
            self.set_titlebar(self.header)
        self.set_name("viboard-main")
        self.set_default_icon_name(self.get_app_icon_name())

        if not self.lockscreen_mode:
            self.create_settings()
            self.create_tray_icon()
        if backend is not None:
            self.backend = backend
        else:
            try:
                self.backend = UInputBackend()
            except InputBackendUnavailable as exc:
                self.backend = NullInputBackend(exc.reason, hint=exc.hint)
            except Exception as exc:
                self.backend = NullInputBackend(
                    f"Could not initialize uinput backend ({exc})"
                )

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(content)

        self.warning_banner = WarningBanner()
        content.pack_start(self.warning_banner, False, False, 0)

        self.suggestion_revealer = Gtk.Revealer()
        self.suggestion_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.suggestion_revealer.set_no_show_all(True)
        self.suggestion_revealer.set_reveal_child(self.text_prediction_enabled)

        self.suggestion_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.suggestion_bar.set_name("suggestion-bar")
        self.suggestion_bar.set_margin_start(3)
        self.suggestion_bar.set_margin_end(3)
        self.suggestion_bar.set_margin_top(3)
        self.suggestion_bar.set_margin_bottom(1)
        self.suggestion_revealer.add(self.suggestion_bar)
        self.create_suggestion_buttons()

        grid_overlay = Gtk.Overlay()
        self.grid_overlay = grid_overlay
        content.pack_start(self.suggestion_revealer, False, False, 0)
        self.update_suggestion_bar_visibility()
        if self.lockscreen_mode:
            self.lockscreen_bar = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=4
            )
            self.lockscreen_bar.set_name("lockscreen-bar")
            self.lockscreen_bar.set_margin_start(3)
            self.lockscreen_bar.set_margin_end(3)
            self.lockscreen_bar.set_margin_top(3)
            self.lockscreen_bar.set_margin_bottom(1)
            close_button = Gtk.Button(label="✕")
            close_button.set_name("lockscreen-close-button")
            close_button.set_tooltip_text("Close keyboard")
            close_button.set_hexpand(False)
            close_button.set_valign(Gtk.Align.CENTER)
            close_button.set_size_request(28, 24)
            close_button.connect("clicked", self.on_lockscreen_close_clicked)
            self.lockscreen_bar.pack_end(close_button, False, False, 0)
            self.lockscreen_close_button = close_button
            content.pack_start(self.lockscreen_bar, False, False, 0)
        content.pack_start(grid_overlay, True, True, 0)

        grid = Gtk.Grid()
        grid.set_row_homogeneous(True)
        grid.set_column_homogeneous(True)
        grid.set_margin_start(3)
        grid.set_margin_end(3)
        grid.set_name("grid")
        grid.connect("size-allocate", self.on_grid_size_allocate)
        self.grid = grid
        grid_overlay.add(grid)
        self.apply_css()
        if self.text_prediction_enabled:
            GLib.idle_add(self.preload_suggestions)
            GLib.idle_add(self.update_suggestion_bar_scale)

        self.keyboard_layout = self.normalize_keyboard_layout(self.keyboard_layout)
        self.refresh_layout_character_lookup()
        self.apply_backend_key_map()

        # Create the overlay popup layers before the window is mapped so
        # GtkOverlay allocates them the full keyboard area. Overlay children
        # added after mapping only receive their (empty) preferred size.
        self.ensure_alternatives_popup()
        self.ensure_modifier_options_panel()

        self.rebuild_keyboard_grid()

        if self.gesture_enabled:
            self.enable_gesture_typing(sync_controls=False, save=False)

        self.sync_caps_lock_from_system(connect=True)
        self.connect_orientation_monitoring()
        self.setup_panel_mode()

        if self.auto_layout and not self.lockscreen_mode:
            GLib.idle_add(self._detect_and_apply_language)
















































































    def on_delete_event(self, widget, event):
        if self.exiting:
            return False
        if self.lockscreen_mode:
            self.on_lockscreen_close_clicked()
            return True

        if self.tray_icon is None:
            return False
        self.save_settings()
        self.hide()
        self.update_active_tracking(False)
        self.update_tray_menu()
        return True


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



















































    def set_start_minimized(self, enabled):
        enabled = bool(enabled)
        if enabled == self.start_minimized:
            return

        self.start_minimized = enabled
        self.sync_tray_items()
        self.save_settings()
























    def set_lockscreen_height(self, height, sync_controls=True):
        height = self.clamp_lockscreen_height(height)
        if height == self.lockscreen_height:
            return

        self.lockscreen_height = height
        application = self.get_application()
        lockscreen_window = getattr(application, "lockscreen_window", None)
        if lockscreen_window is not None:
            lockscreen_window.place_at_bottom_full_width(height)
        if sync_controls:
            self.sync_display_controls()
        self.save_settings()

    def refresh_settings_ui(self):
        """Re-render widgets that depend on settings changed in another window.

        Both windows share the live values, but this window may have been
        hidden while the user changed the language, layout or which secondary
        key labels are shown.  This is not a data copy: it re-applies the
        already-shared values to this window's own widgets.
        """
        target = self.resolve_layout_for_orientation(
            self.language, self.current_orientation
        )
        if target != self.keyboard_layout:
            self._apply_layout(target)
        else:
            self.update_key_labels()
        for key_event in self.modifier_buttons:
            self._update_modifier_button(key_event)
        self.apply_css()













    def on_resize(self, widget, event):
        if not self.is_docked:
            self.width, self.height = self.get_size()
            x, y = self.get_position()
            if x > 0 and y > 0:
                self.pos_x, self.pos_y = x, y
        if self.gesture_controller is not None:
            self.gesture_controller.refresh_layout_cache()
        self.update_key_font_scale()
        self.update_suggestion_bar_scale()
        self.schedule_fit_labels()




























    def on_destroy(self, widget):
        if self._keep_above_timer_id is not None:
            GLib.source_remove(self._keep_above_timer_id)
            self._keep_above_timer_id = None
        self.update_active_tracking(False)
        if self._monitors_signal_id is not None:
            try:
                screen = self.get_screen()
                if screen is not None:
                    screen.disconnect(self._monitors_signal_id)
            except (AttributeError, TypeError):
                pass
            self._monitors_signal_id = None
        self.cancel_press_session()
        panel = self.modifier_options_popover or self._modifier_options_panel
        if panel is not None:
            panel.destroy()
        self.modifier_options_popover = None
        self._modifier_options_panel = None
        if self.alternatives_popup is not None:
            self.alternatives_popup.destroy()
            self.alternatives_popup = None
        self.remove_css_provider()

    def remove_css_provider(self):
        if self._css_provider_registered and self.css_screen is not None:
            Gtk.StyleContext.remove_provider_for_screen(
                self.css_screen, self.css_provider
            )
        self._css_provider_registered = False
