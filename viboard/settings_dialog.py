"""Settings dialog UI, handlers and control synchronization."""

from .constants import (
    APP_DISPLAY_NAME,
    COLOR_CHOICES,
    HOLD_PRIORITY_ALTERNATIVES,
    HOLD_PRIORITY_REPEAT,
    MODIFIER_ACTION_LABELS,
    MODIFIER_ACTIONS,
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
    SHIFTED_VALUES_LABELS,
    SHIFTED_VALUES_MODES,
)
from .environment import (
    install_kwin_rule,
    is_kde_environment,
    supports_focus_reporting,
)
from .gtk import GLib, Gtk, Pango
from .panel import (
    DOCK_HEIGHT_MAX,
    DOCK_HEIGHT_MIN,
    DOCK_HEIGHT_STEP,
    DOCK_MONITOR_LABELS,
    DOCK_MONITOR_POLICIES,
    WINDOW_MODES,
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
)


from .context import ControllerBase
from .xkb_layouts import DEFAULT_STYLE, STYLES


class SettingsDialogController(ControllerBase):
    """Builds and synchronizes the settings dialog."""

    def __init__(self, host):
        super().__init__(host)
        self.settings_dialog = None
        self.settings_gesture_check = None
        self.settings_visual_feedback_check = None
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_auto_visibility_check = None
        self.settings_auto_show_check = None
        self.settings_auto_hide_check = None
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
        self.settings_row_visibility_frame = None
        self.settings_row_visibility_box = None
        self.settings_row_visibility_checks = {}
        self.settings_generated_layout_frame = None
        self.settings_generated_layout_checks = {}
        self.settings_generated_layout_status = None
        self.settings_regenerate_xkb_button = None
        self.settings_opacity_scale = None
        self.kwin_rule_button = None
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None
        self.color_combobox = None
        self._placement_snapshot = None
        self._syncing_hold_controls = False
        self._syncing_display_controls = False
        self._syncing_layout_items = False
        self._syncing_row_visibility = False

    def create_settings_page(self):
        page = Gtk.Grid(column_spacing=12, row_spacing=10)
        page.set_border_width(12)
        return page

    def open_settings_dialog(self, widget=None):
        if self.settings_dialog is not None:
            self.settings_dialog.present()
            return

        dialog = Gtk.Dialog(
            title=f"Options for {APP_DISPLAY_NAME}",
            transient_for=self.dialog_parent(),
            modal=True,
        )
        dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        dialog.connect("response", self.on_settings_dialog_response)
        dialog.connect("destroy", self.on_settings_dialog_destroy)

        content = dialog.get_content_area()
        content.set_border_width(0)
        notebook = Gtk.Notebook()
        notebook.set_tab_pos(Gtk.PositionType.TOP)
        notebook.set_scrollable(False)
        self.settings_notebook = notebook

        general_page = self.create_settings_page()
        typing_page = self.create_settings_page()
        layout_page = self.create_settings_page()
        appearance_page = self.create_settings_page()
        system_page = self.create_settings_page()

        prediction_check = Gtk.CheckButton(label="Text Prediction")
        prediction_check.set_active(self.host.suggestions_ui.text_prediction_enabled)
        prediction_check.connect("toggled", self.on_settings_prediction_toggled)
        general_page.attach(prediction_check, 0, 0, 2, 1)

        gesture_check = Gtk.CheckButton(
            label="Touch Typing (requires app restart)"
        )
        gesture_check.set_active(self.host.input.gesture_enabled)
        gesture_check.connect("toggled", self.on_settings_gesture_toggled)
        general_page.attach(gesture_check, 0, 1, 2, 1)
        self.settings_gesture_check = gesture_check

        visual_feedback_check = Gtk.CheckButton(label="Visual Feedback")
        visual_feedback_check.set_active(self.host.input.gesture_visual_feedback_enabled)
        visual_feedback_check.set_sensitive(self.host.input.gesture_enabled)
        visual_feedback_check.connect(
            "toggled", self.on_settings_visual_feedback_toggled
        )
        general_page.attach(visual_feedback_check, 0, 2, 2, 1)
        self.settings_visual_feedback_check = visual_feedback_check

        tray_icon_check = Gtk.CheckButton(label="Show Tray Icon")
        tray_icon_check.set_active(self.host.tray_icon_enabled)
        tray_icon_check.set_tooltip_text(
            "Keep the tray icon visible. Closing the window always hides "
            "Viboard; without a tray icon, launch Viboard again or run "
            "`viboard --toggle` to show it."
        )
        tray_icon_check.connect("toggled", self.host.tray.on_settings_tray_icon_toggled)
        general_page.attach(tray_icon_check, 0, 3, 2, 1)
        self.settings_tray_icon_check = tray_icon_check

        start_minimized_check = Gtk.CheckButton(label="Start Minimized")
        start_minimized_check.set_active(self.host.start_minimized)
        start_minimized_check.set_tooltip_text(
            "Start with a hidden window. Without a tray icon, launch "
            "Viboard again or run `viboard --toggle` to show it."
        )
        start_minimized_check.connect(
            "toggled", self.on_settings_start_minimized_toggled
        )
        general_page.attach(start_minimized_check, 0, 4, 2, 1)
        self.settings_start_minimized_check = start_minimized_check

        auto_visibility_group = Gtk.Frame(label="Automatic visibility")
        auto_visibility_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        auto_visibility_box.set_border_width(6)

        auto_visibility_check = Gtk.CheckButton(
            label="Follow text input focus"
        )
        auto_visibility_check.set_active(self.host.auto_visibility_enabled)
        auto_visibility_check.set_sensitive(supports_focus_reporting())
        auto_visibility_check.set_tooltip_text(
            "Show and hide the keyboard automatically when the text input "
            "focus changes. Turning this off ignores focus reports until the "
            "option is enabled again; manual show/hide still works."
        )
        auto_visibility_check.connect(
            "toggled", self.on_settings_auto_visibility_toggled
        )
        auto_visibility_box.pack_start(
            auto_visibility_check, False, False, 0
        )
        self.settings_auto_visibility_check = auto_visibility_check

        auto_show_check = Gtk.CheckButton(
            label="Show automatically when a text field is focused"
        )
        auto_show_check.set_active(self.host.auto_show_on_focus)
        auto_show_check.set_margin_start(18)
        auto_show_check.set_tooltip_text(
            "Show the keyboard when text input focus is reported. Requires a "
            "desktop that reports focus changes (currently KDE Plasma)."
        )
        auto_show_check.connect(
            "toggled", self.on_settings_auto_show_toggled
        )
        auto_visibility_box.pack_start(auto_show_check, False, False, 0)
        self.settings_auto_show_check = auto_show_check

        auto_hide_check = Gtk.CheckButton(label="Hide automatically")
        auto_hide_check.set_active(self.host.auto_hide_enabled)
        auto_hide_check.set_margin_start(18)
        auto_hide_check.set_tooltip_text(
            "Hide the keyboard when text input focus is lost: clicking "
            "outside a text field, switching to another window, or using the "
            "Plasma on-screen keyboard applet's hide button. Dropdowns, menus "
            "and dialogs opened from Viboard itself are ignored."
        )
        auto_hide_check.connect(
            "toggled", self.on_settings_auto_hide_toggled
        )
        auto_visibility_box.pack_start(auto_hide_check, False, False, 0)
        self.settings_auto_hide_check = auto_hide_check

        auto_visibility_group.add(auto_visibility_box)
        general_page.attach(auto_visibility_group, 0, 5, 2, 1)
        self.update_auto_visibility_sensitivity()

        key_repeat_check = Gtk.CheckButton(label="Enable Key Repeat")
        key_repeat_check.set_active(self.host.key_repeat_enabled)
        key_repeat_check.set_tooltip_text(
            "Hold a key to repeat it. The repeat interval is set below."
        )
        key_repeat_check.connect(
            "toggled", self.on_settings_key_repeat_toggled
        )
        typing_page.attach(key_repeat_check, 0, 0, 2, 1)
        self.settings_key_repeat_check = key_repeat_check

        hold_priority_label = Gtk.Label(label="Hold priority", xalign=0)
        hold_priority_label.set_tooltip_text(
            "Only applies while key repeat is enabled."
        )
        hold_priority_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        first_priority_button = None
        for priority, priority_label in (
            (HOLD_PRIORITY_ALTERNATIVES, "Alternatives first"),
            (HOLD_PRIORITY_REPEAT, "Repeat first"),
        ):
            if first_priority_button is None:
                priority_button = Gtk.RadioButton.new_with_label(
                    None, priority_label
                )
                first_priority_button = priority_button
            else:
                priority_button = Gtk.RadioButton.new_with_label_from_widget(
                    first_priority_button, priority_label
                )
            priority_button.connect(
                "toggled", self.on_settings_hold_mode_toggled, priority
            )
            hold_priority_box.pack_start(priority_button, False, False, 0)
            self.settings_hold_priority_buttons[priority] = priority_button

        typing_page.attach(hold_priority_label, 0, 1, 1, 1)
        typing_page.attach(hold_priority_box, 1, 1, 1, 1)

        alternatives_check = Gtk.CheckButton(
            label="Show alternatives on long press"
        )
        alternatives_check.set_active(self.host.alternatives_enabled)
        alternatives_check.set_tooltip_text(
            "Open the character alternatives popup for keys that define "
            "them. Repeat first mode takes priority while key repeat is "
            "enabled."
        )
        alternatives_check.connect(
            "toggled", self.on_settings_alternatives_toggled
        )
        typing_page.attach(alternatives_check, 0, 2, 2, 1)
        self.settings_alternatives_check = alternatives_check

        key_repeat_interval_label = Gtk.Label(
            label="Repeat Interval", xalign=0
        )
        key_repeat_interval = Gtk.SpinButton.new_with_range(
            self.host.KEY_REPEAT_MIN_INTERVAL_MS,
            self.host.KEY_REPEAT_MAX_INTERVAL_MS,
            self.host.KEY_REPEAT_INTERVAL_STEP_MS,
        )
        key_repeat_interval.set_numeric(True)
        key_repeat_interval.set_value(self.host.key_repeat_interval_ms)
        key_repeat_interval.set_tooltip_text(
            "Time between repeated key events (milliseconds)"
        )
        key_repeat_interval.connect(
            "value-changed", self.on_settings_key_repeat_interval_changed
        )
        self.settings_key_repeat_interval = key_repeat_interval
        interval_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        interval_box.pack_start(key_repeat_interval, False, False, 0)
        interval_box.pack_start(Gtk.Label(label="ms"), False, False, 0)
        typing_page.attach(key_repeat_interval_label, 0, 3, 1, 1)
        typing_page.attach(interval_box, 1, 3, 1, 1)

        language_label = Gtk.Label(label="Language", xalign=0)
        language_combo = Gtk.ComboBoxText()
        language_combo.connect("changed", self.on_settings_language_changed)
        self.language_combo = language_combo
        self.populate_language_combo(language_combo)
        layout_page.attach(language_label, 0, 0, 1, 1)
        layout_page.attach(language_combo, 1, 0, 1, 1)

        self.detection_label = Gtk.Label(label="", xalign=0)
        self.detection_label.set_tooltip_text("Currently detected system language")
        layout_page.attach(self.detection_label, 0, 1, 2, 1)
        detected = self.host.language_detector.detect_system_layout()
        self.host.language_detector.update_detection_label(detected)

        portrait_label = Gtk.Label(label="Portrait Layout", xalign=0)
        portrait_combo = self.create_orientation_layout_combo(ORIENTATION_PORTRAIT)
        self.portrait_layout_combo = portrait_combo
        layout_page.attach(portrait_label, 0, 2, 1, 1)
        layout_page.attach(portrait_combo, 1, 2, 1, 1)

        landscape_label = Gtk.Label(label="Landscape Layout", xalign=0)
        landscape_combo = self.create_orientation_layout_combo(ORIENTATION_LANDSCAPE)
        self.landscape_layout_combo = landscape_combo
        layout_page.attach(landscape_label, 0, 3, 1, 1)
        layout_page.attach(landscape_combo, 1, 3, 1, 1)

        layout_lock_check = Gtk.CheckButton(label="Lock Layout")
        layout_lock_check.set_active(self.host.layout_lock)
        layout_lock_check.set_tooltip_text(
            "Keep the current layout when the screen orientation changes."
        )
        layout_lock_check.connect(
            "toggled", self.on_settings_layout_lock_toggled
        )
        layout_page.attach(layout_lock_check, 0, 4, 2, 1)
        self.settings_layout_lock_check = layout_lock_check

        row_visibility_frame = Gtk.Frame(label="Hide rows")
        row_visibility_frame.set_tooltip_text(
            "Hide or show rows that the active layout marks as hideable."
        )
        row_visibility_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        row_visibility_box.set_border_width(6)
        row_visibility_frame.add(row_visibility_box)
        layout_page.attach(row_visibility_frame, 0, 5, 2, 1)
        self.settings_row_visibility_frame = row_visibility_frame
        self.settings_row_visibility_box = row_visibility_box

        generated_frame = Gtk.Frame(label="Generated layouts")
        generated_frame.set_tooltip_text(
            "Layouts imported from the system XKB configuration."
        )
        generated_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        generated_box.set_border_width(6)
        generated_hint = Gtk.Label(
            label=(
                "Regenerate the selected XKB-derived layouts for the "
                "current language. Existing generated files are overwritten "
                "after confirmation; built-in layouts are not affected."
            ),
            xalign=0,
        )
        generated_hint.set_line_wrap(True)
        generated_box.pack_start(generated_hint, False, False, 0)
        generated_variants = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12
        )
        for style, style_label in STYLES:
            check = Gtk.CheckButton(label=style_label)
            check.set_active(style == DEFAULT_STYLE)
            generated_variants.pack_start(check, False, False, 0)
            self.settings_generated_layout_checks[style] = check
        generated_box.pack_start(generated_variants, False, False, 0)
        regenerate_button = Gtk.Button(label="Regenerate selected layouts")
        regenerate_button.set_tooltip_text(
            "Rebuild the selected full, compact and/or mini layouts generated "
            "from the system XKB layout for the current language."
        )
        regenerate_button.connect(
            "clicked", self.on_settings_regenerate_xkb_clicked
        )
        generated_box.pack_start(regenerate_button, False, False, 0)
        generated_status = Gtk.Label(label="", xalign=0)
        generated_status.set_line_wrap(True)
        generated_box.pack_start(generated_status, False, False, 0)
        generated_frame.add(generated_box)
        layout_page.attach(generated_frame, 0, 6, 2, 1)
        self.settings_generated_layout_frame = generated_frame
        self.settings_regenerate_xkb_button = regenerate_button
        self.settings_generated_layout_status = generated_status

        theme_label = Gtk.Label(label="Theme", xalign=0)
        color_combo = Gtk.ComboBoxText()
        for label, _color in COLOR_CHOICES:
            color_combo.append_text(label)
        self.color_combobox = color_combo
        color_combo.set_active(self.host.theme.get_color_active_index())
        color_combo.connect("changed", self.host.theme.change_color)
        color_combo.set_name("combobox")
        for cell in color_combo.get_cells():
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            cell.set_property("width_chars", 3)
        appearance_page.attach(theme_label, 0, 0, 1, 1)
        appearance_page.attach(color_combo, 1, 0, 1, 1)

        opacity_label = Gtk.Label(label="Opacity", xalign=0)
        opacity_scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL,
            adjustment=self.host.header_ui.opacity_adjustment,
        )
        opacity_scale.set_digits(2)
        opacity_scale.set_draw_value(True)
        opacity_scale.set_value_pos(Gtk.PositionType.RIGHT)
        opacity_scale.set_tooltip_text("opacity")
        opacity_scale.set_size_request(120, -1)
        opacity_scale.connect("value-changed", self.host.theme.on_opacity_changed)
        appearance_page.attach(opacity_label, 0, 1, 1, 1)
        appearance_page.attach(opacity_scale, 1, 1, 1, 1)
        self.settings_opacity_scale = opacity_scale

        altgr_values_check = Gtk.CheckButton(label="Show Alt Gr values")
        altgr_values_check.set_active(self.host.show_altgr_values)
        altgr_values_check.set_tooltip_text(
            "Show the Alt Gr character in the lower right corner of each key."
        )
        altgr_values_check.connect(
            "toggled", self.on_settings_altgr_values_toggled
        )
        appearance_page.attach(altgr_values_check, 0, 2, 2, 1)
        self.settings_altgr_values_check = altgr_values_check

        shifted_values_label = Gtk.Label(label="Shifted values", xalign=0)
        shifted_values_combo = Gtk.ComboBoxText()
        for mode in SHIFTED_VALUES_MODES:
            shifted_values_combo.append(mode, SHIFTED_VALUES_LABELS[mode])
        shifted_values_combo.set_active_id(self.host.show_shifted_values)
        shifted_values_combo.set_tooltip_text(
            "Show the Shift character in the upper right corner of each key. "
            "Only non-letters hides shifted alphabetic characters."
        )
        shifted_values_combo.connect(
            "changed", self.on_settings_shifted_values_changed
        )
        appearance_page.attach(shifted_values_label, 0, 3, 1, 1)
        appearance_page.attach(shifted_values_combo, 1, 3, 1, 1)
        self.settings_shifted_values_combo = shifted_values_combo

        kwin_label = Gtk.Label(label="Window Rules", xalign=0)
        kwin_button = Gtk.Button(label="Install / Repair KWin Rule")
        kwin_button.set_tooltip_text(
            "Recreate the KDE Plasma window rule that keeps Viboard above "
            "other windows and out of the task bar."
        )
        kwin_button.set_sensitive(is_kde_environment())
        kwin_button.connect("clicked", self.on_settings_install_kwin_rule_clicked)
        self.kwin_rule_button = kwin_button
        system_page.attach(kwin_label, 0, 0, 1, 1)
        system_page.attach(kwin_button, 1, 0, 1, 1)

        lockscreen_height_label = Gtk.Label(
            label="Lock screen height", xalign=0
        )
        lockscreen_height = Gtk.SpinButton.new_with_range(
            self.host.LOCKSCREEN_HEIGHT_MIN,
            self.host.LOCKSCREEN_HEIGHT_MAX,
            self.host.LOCKSCREEN_HEIGHT_STEP,
        )
        lockscreen_height.set_numeric(True)
        lockscreen_height.set_value(self.host.lockscreen_height)
        lockscreen_height.set_tooltip_text(
            "Height of the keyboard shown above the KDE lock screen "
            "(pixels). The normal window stays freely resizable."
        )
        lockscreen_height.connect(
            "value-changed", self.on_settings_lockscreen_height_changed
        )
        self.settings_lockscreen_height = lockscreen_height
        lockscreen_height_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        lockscreen_height_box.pack_start(lockscreen_height, False, False, 0)
        lockscreen_height_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(lockscreen_height_label, 0, 1, 1, 1)
        system_page.attach(lockscreen_height_box, 1, 1, 1, 1)

        placement_label = Gtk.Label(label="Window placement", xalign=0)
        placement_combo = Gtk.ComboBoxText()
        placement_combo.append(WINDOW_MODE_FLOATING, "Floating window")
        placement_combo.append(WINDOW_MODE_DOCK_TOP, "Docked at top")
        placement_combo.append(WINDOW_MODE_DOCK_BOTTOM, "Docked at bottom")
        placement_combo.set_active_id(self.host.window_mode)
        placement_combo.set_tooltip_text(
            "Docked mode reserves screen space at the top or bottom like a "
            "panel. It requires a Wayland layer-shell compositor (KDE Plasma)."
        )
        placement_combo.connect(
            "changed", self.on_settings_window_mode_changed
        )
        self.settings_window_mode_combo = placement_combo
        system_page.attach(placement_label, 0, 2, 1, 1)
        system_page.attach(placement_combo, 1, 2, 1, 1)

        dock_height_label = Gtk.Label(label="Docked height", xalign=0)
        dock_height = Gtk.SpinButton.new_with_range(
            DOCK_HEIGHT_MIN,
            DOCK_HEIGHT_MAX,
            DOCK_HEIGHT_STEP,
        )
        dock_height.set_numeric(True)
        dock_height.set_value(self.host.dock_height)
        dock_height.set_tooltip_text(
            "Height of the docked keyboard panel in pixels. This value is "
            "always editable; it applies when the window is docked."
        )
        dock_height.connect(
            "value-changed", self.on_settings_dock_height_changed
        )
        self.settings_dock_height = dock_height
        dock_height_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        dock_height_box.pack_start(dock_height, False, False, 0)
        dock_height_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(dock_height_label, 0, 3, 1, 1)
        system_page.attach(dock_height_box, 1, 3, 1, 1)

        dock_monitor_label = Gtk.Label(label="Docked monitor", xalign=0)
        dock_monitor_combo = Gtk.ComboBoxText()
        for policy in DOCK_MONITOR_POLICIES:
            dock_monitor_combo.append(policy, DOCK_MONITOR_LABELS[policy])
        dock_monitor_combo.set_active_id(self.host.dock_monitor)
        dock_monitor_combo.set_tooltip_text(
            "Built-in keeps the keyboard on the internal panel. Active "
            "follows the focused window (useful on touch screens). Last used "
            "restores the monitor where the panel was last placed."
        )
        dock_monitor_combo.connect(
            "changed", self.on_settings_dock_monitor_changed
        )
        self.settings_dock_monitor_combo = dock_monitor_combo
        system_page.attach(dock_monitor_label, 0, 4, 1, 1)
        system_page.attach(dock_monitor_combo, 1, 4, 1, 1)

        if not (
            self.host.panel_mode.panel_backend is not None
            and getattr(self.host.panel_mode.panel_backend, "available", False)
        ):
            dock_hint = Gtk.Label(
                label=(
                    "Docked mode is not available on this session. "
                    "It requires KDE Plasma Wayland with layer-shell support; "
                    "the window will stay floating."
                ),
                xalign=0,
            )
            dock_hint.set_line_wrap(True)
            dock_hint.set_sensitive(False)
            system_page.attach(dock_hint, 0, 5, 2, 1)

        modifier_section = Gtk.Label(label="Modifier keys", xalign=0)
        typing_page.attach(modifier_section, 0, 4, 2, 1)
        for row, (gesture, label) in enumerate(
            (
                ("single", "Single click"),
                ("double", "Double click"),
                ("long", "Long press"),
            ),
            start=5,
        ):
            combo = self.create_modifier_action_combo(gesture)
            typing_page.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            typing_page.attach(combo, 1, row, 1, 1)
            self.settings_modifier_action_combos[gesture] = combo

        modifier_delay_label = Gtk.Label(label="Long-press delay", xalign=0)
        modifier_delay = Gtk.SpinButton.new_with_range(
            self.host.MODIFIER_LONG_PRESS_MIN_MS,
            self.host.MODIFIER_LONG_PRESS_MAX_MS,
            self.host.MODIFIER_LONG_PRESS_STEP_MS,
        )
        modifier_delay.set_numeric(True)
        modifier_delay.set_value(self.host.modifier_long_press_delay_ms)
        modifier_delay.set_tooltip_text(
            "How long a modifier key must be held before its long-press "
            "action is triggered (milliseconds)"
        )
        modifier_delay.connect(
            "value-changed", self.on_settings_modifier_long_press_delay_changed
        )
        self.settings_modifier_long_press_delay = modifier_delay
        modifier_delay_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        modifier_delay_box.pack_start(modifier_delay, False, False, 0)
        modifier_delay_box.pack_start(Gtk.Label(label="ms"), False, False, 0)
        typing_page.attach(modifier_delay_label, 0, 8, 1, 1)
        typing_page.attach(modifier_delay_box, 1, 8, 1, 1)

        notebook.append_page(general_page, Gtk.Label(label="General"))
        notebook.append_page(typing_page, Gtk.Label(label="Typing"))
        notebook.append_page(layout_page, Gtk.Label(label="Layout"))
        notebook.append_page(
            appearance_page, Gtk.Label(label="Appearance")
        )
        notebook.append_page(system_page, Gtk.Label(label="System"))
        content.add(notebook)
        dialog.set_default_size(440, 480)

        self.settings_dialog = dialog
        self._placement_snapshot = (
            self.host.window_mode,
            self.host.dock_height,
            self.host.dock_monitor,
        )
        self.host.tray.sync_tray_icon_controls()
        self.sync_hold_controls()
        self.sync_modifier_action_controls()
        self.host.header_ui.sync_layout_lock_controls()
        self.sync_display_controls()
        self.refresh_row_visibility_controls()
        dialog.show_all()

    def on_settings_dialog_response(self, dialog, response_id):
        dialog.destroy()

    def on_settings_dialog_destroy(self, dialog):
        snapshot = self._placement_snapshot
        self._placement_snapshot = None
        self.settings_dialog = None
        self.settings_gesture_check = None
        self.settings_visual_feedback_check = None
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_auto_visibility_check = None
        self.settings_auto_show_check = None
        self.settings_auto_hide_check = None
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
        self.settings_row_visibility_frame = None
        self.settings_row_visibility_box = None
        self.settings_row_visibility_checks = {}
        self.settings_generated_layout_frame = None
        self.settings_generated_layout_checks = {}
        self.settings_generated_layout_status = None
        self.settings_regenerate_xkb_button = None
        self._syncing_row_visibility = False
        self.settings_opacity_scale = None
        self.kwin_rule_button = None
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None
        self.color_combobox = None
        if snapshot is not None:
            GLib.idle_add(self.host.panel_mode.apply_placement_changes, snapshot)

    def on_settings_install_kwin_rule_clicked(self, widget):
        written = install_kwin_rule(force=True)
        dialog = Gtk.MessageDialog(
            transient_for=(
                None
                if self.host.panel_mode.is_docked
                else (self.settings_dialog or self.host)
            ),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text="KWin rule installed" if written else "KWin rule not changed",
        )
        dialog.format_secondary_text(
            "The window rule was written and KWin was asked to reload it."
            if written
            else "Viboard could not write the KWin rule for this session."
        )
        dialog.run()
        dialog.destroy()

    def on_settings_prediction_toggled(self, widget):
        self.host.suggestions_ui.set_text_prediction_enabled(widget.get_active())

    def on_settings_gesture_toggled(self, widget):
        if widget.get_active():
            self.host.input.enable_gesture_typing()
        else:
            self.host.input.disable_gesture_typing()
        if self.settings_visual_feedback_check is not None:
            self.settings_visual_feedback_check.set_sensitive(self.host.input.gesture_enabled)

    def on_settings_visual_feedback_toggled(self, widget):
        self.host.input.set_gesture_visual_feedback_enabled(widget.get_active())

    def on_settings_start_minimized_toggled(self, widget):
        self.host.set_start_minimized(widget.get_active())

    def on_settings_auto_visibility_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.header_ui.set_auto_visibility_enabled(widget.get_active())
        self.update_auto_visibility_sensitivity()

    def update_auto_visibility_sensitivity(self):
        available = supports_focus_reporting()
        master = self.settings_auto_visibility_check
        if master is not None:
            master.set_sensitive(available)
        enabled = available and bool(
            master is not None and master.get_active()
        )
        for check in (
            self.settings_auto_show_check,
            self.settings_auto_hide_check,
        ):
            if check is not None:
                check.set_sensitive(enabled)

    def on_settings_auto_show_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.auto_show_on_focus = widget.get_active()
        self.host.settings_io.save_settings()
        app = self.host.get_application()
        if hasattr(app, "refresh_auto_show"):
            app.refresh_auto_show()

    def on_settings_auto_hide_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.auto_hide_enabled = widget.get_active()
        self.host.settings_io.save_settings()

    def on_settings_layout_lock_toggled(self, widget):
        self.host.header_ui.set_layout_lock(widget.get_active())

    def on_settings_row_visibility_toggled(self, widget, row_id):
        if self._syncing_row_visibility:
            return
        self.host.layouts.set_row_hidden(row_id, widget.get_active())

    def on_settings_hold_mode_toggled(self, widget, mode):
        if self._syncing_hold_controls or not widget.get_active():
            return
        self.host.header_ui.set_hold_mode(mode)

    def on_settings_key_repeat_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.host.header_ui.set_key_repeat_enabled(widget.get_active())

    def on_settings_alternatives_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.host.input.set_alternatives_enabled(widget.get_active())

    def on_settings_altgr_values_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.grid_ui.set_show_altgr_values(widget.get_active())

    def on_settings_shifted_values_changed(self, widget):
        if self._syncing_display_controls:
            return
        mode = widget.get_active_id()
        if mode is not None:
            self.host.grid_ui.set_show_shifted_values(mode)

    def on_settings_key_repeat_interval_changed(self, widget):
        self.host.input.set_key_repeat_interval(widget.get_value())

    def on_settings_modifier_long_press_delay_changed(self, widget):
        self.host.input.set_modifier_long_press_delay(widget.get_value())

    def on_settings_lockscreen_height_changed(self, widget):
        self.host.set_lockscreen_height(widget.get_value())

    def on_settings_window_mode_changed(self, widget):
        mode = widget.get_active_id()
        if mode in WINDOW_MODES and mode != self.host.window_mode:
            self.host.window_mode = mode
            self.host.settings_io.save_settings()

    def on_settings_dock_height_changed(self, widget):
        height = self.host.settings_io.clamp_dock_height(widget.get_value())
        if height != self.host.dock_height:
            self.host.dock_height = height
            self.host.settings_io.save_settings()

    def on_settings_dock_monitor_changed(self, widget):
        policy = widget.get_active_id()
        if policy in DOCK_MONITOR_POLICIES and policy != self.host.dock_monitor:
            self.host.dock_monitor = policy
            self.host.settings_io.save_settings()

    def create_modifier_action_combo(self, gesture):
        combo = Gtk.ComboBoxText()
        for action in MODIFIER_ACTIONS:
            combo.append(action, MODIFIER_ACTION_LABELS[action])
        combo.set_active_id(self.host.input.get_modifier_action(gesture))
        combo.connect("changed", self.on_modifier_action_changed, gesture)
        return combo

    def on_modifier_action_changed(self, combo, gesture):
        action = combo.get_active_id()
        if action is not None:
            self.host.input.set_modifier_action(gesture, action)

    def sync_modifier_action_controls(self):
        for gesture, combo in self.settings_modifier_action_combos.items():
            action = self.host.input.get_modifier_action(gesture)
            if combo.get_active_id() != action:
                combo.set_active_id(action)
        if self.settings_modifier_long_press_delay is not None:
            if int(self.settings_modifier_long_press_delay.get_value()) != (
                self.host.modifier_long_press_delay_ms
            ):
                self.settings_modifier_long_press_delay.set_value(
                    self.host.modifier_long_press_delay_ms
                )

    def create_orientation_layout_combo(self, orientation):
        combo = Gtk.ComboBoxText()
        combo.connect(
            "changed", self.on_settings_orientation_layout_changed, orientation
        )
        self.populate_orientation_layout_combo(combo, orientation)
        return combo

    def populate_orientation_layout_combo(self, combo, orientation):
        if combo is None:
            return
        self._syncing_layout_items = True
        try:
            combo.remove_all()
            choices = self.host.layouts.get_layout_choices_for_language(self.host.language)
            if not choices:
                choices = self.host.layouts.keyboard_layout_choices
            for layout_key, layout_name in choices:
                combo.append(layout_key, layout_name)

            target = self.host.layout_preferences.get(self.host.language, {}).get(orientation)
            if target not in self.host.layouts.keyboard_layouts:
                target = self.host.layouts.resolve_layout_for_orientation(
                    self.host.language, orientation
                )
            combo.set_active_id(target)
        finally:
            self._syncing_layout_items = False

    def on_settings_orientation_layout_changed(self, widget, orientation):
        if self._syncing_layout_items:
            return
        layout_key = widget.get_active_id()
        if layout_key is None:
            return

        metadata = self.host.layouts.keyboard_layouts[layout_key]
        language = metadata.get("language", self.host.language)
        self.host.language = language
        self.host.layout_preferences.setdefault(language, {})[orientation] = layout_key
        if orientation == self.host.layouts.current_orientation:
            self.host.layouts._apply_layout(layout_key)
        else:
            self.host.settings_io.save_settings()
        self.refresh_settings_comboboxes()
        self.host.layouts.refresh_header_layout_selector()

    def on_settings_language_changed(self, widget):
        if self._syncing_layout_items:
            return
        lang_id = widget.get_active_id()
        if lang_id is None:
            return
        if lang_id == "auto":
            self.host.auto_layout = True
            self.host.language_detector._detect_and_apply_language()
            self.host.settings_io.save_settings()
        else:
            self.host.auto_layout = False
            self.host.layouts.apply_language(lang_id)
        self.refresh_settings_comboboxes()

    def refresh_settings_comboboxes(self):
        if self.language_combo is None:
            return
        self.populate_language_combo(self.language_combo)
        self.populate_orientation_layout_combo(
            self.portrait_layout_combo, ORIENTATION_PORTRAIT
        )
        self.populate_orientation_layout_combo(
            self.landscape_layout_combo, ORIENTATION_LANDSCAPE
        )
        self.refresh_row_visibility_controls()

    def populate_language_combo(self, combo):
        self._syncing_layout_items = True
        try:
            combo.remove_all()
            combo.append("auto", "Automatic (Follow System)")
            language_ids = {}
            for layout_id, layout in self.host.layouts.keyboard_layouts.items():
                language_id = layout.get("language", layout_id)
                metadata = self.host.layouts.language_metadata.get(
                    language_id, {}
                )
                language_ids.setdefault(
                    language_id,
                    metadata.get("label")
                    or layout.get("label", language_id),
                )
            for language_id in (
                self.host.language_detector.get_available_languages()
            ):
                metadata = self.host.layouts.language_metadata.get(
                    language_id, {}
                )
                language_ids.setdefault(
                    language_id, metadata.get("label", language_id)
                )
            for language_id, language_name in sorted(
                language_ids.items(), key=lambda item: item[1].lower()
            ):
                combo.append(language_id, language_name)
            combo.set_active_id(
                "auto" if self.host.auto_layout else self.host.language
            )
        finally:
            self._syncing_layout_items = False

    def on_settings_regenerate_xkb_clicked(self, widget):
        status = self.settings_generated_layout_status
        styles = tuple(
            style
            for style, check in self.settings_generated_layout_checks.items()
            if check.get_active()
        )
        if not styles:
            if status is not None:
                status.set_text(
                    "Select at least one layout variant to regenerate."
                )
            return
        if not self.confirm_regenerate_xkb_layouts(styles):
            if status is not None:
                status.set_text("Layout regeneration cancelled.")
            return
        try:
            options, model = self.host.language_detector.read_xkb_config()
            message = self.host.layouts.regenerate_current_language(
                styles=styles, options=options, model=model
            )
        except Exception as exc:
            message = f"Could not regenerate layouts: {exc}"
        if status is not None:
            status.set_text(message)
        self.refresh_settings_comboboxes()

    def confirm_regenerate_xkb_layouts(self, styles):
        labels = dict(STYLES)
        selected = ", ".join(labels.get(style, style) for style in styles)
        language = self.host.layouts.language_label()
        dialog = Gtk.MessageDialog(
            transient_for=(
                None
                if self.host.panel_mode.is_docked
                else (self.settings_dialog or self.host)
            ),
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text="Overwrite generated layouts?",
        )
        dialog.add_buttons(
            "Cancel",
            Gtk.ResponseType.CANCEL,
            "Regenerate",
            Gtk.ResponseType.OK,
        )
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.format_secondary_text(
            f"The selected generated layouts for {language} will be "
            f"overwritten: {selected}. Any manual changes made to those "
            "files will be lost. Built-in layouts are not affected."
        )
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.OK

    def refresh_row_visibility_controls(self):
        if self.settings_row_visibility_box is None:
            return

        self._syncing_row_visibility = True
        try:
            for child in self.settings_row_visibility_box.get_children():
                self.settings_row_visibility_box.remove(child)
            self.settings_row_visibility_checks = {}

            options = self.host.layouts.get_row_visibility_options()
            if not options:
                hint = Gtk.Label(
                    label="No rows in the active layout can be hidden."
                )
                hint.set_xalign(0)
                hint.set_line_wrap(True)
                hint.set_sensitive(False)
                self.settings_row_visibility_box.pack_start(
                    hint, False, False, 0
                )
            else:
                for option in options:
                    check = Gtk.CheckButton(label=option["label"])
                    check.set_active(option["hidden"])
                    check.connect(
                        "toggled",
                        self.on_settings_row_visibility_toggled,
                        option["id"],
                    )
                    self.settings_row_visibility_box.pack_start(
                        check, False, False, 0
                    )
                    self.settings_row_visibility_checks[option["id"]] = check

            self.settings_row_visibility_box.show_all()
        finally:
            self._syncing_row_visibility = False

    def on_settings_about_clicked(self, widget):
        self.host.tray.on_tray_about(widget)

    def on_settings_report_bugs_clicked(self, widget):
        self.host.tray.on_report_bugs()

    def on_settings_quit_clicked(self, widget):
        self.host.tray.on_tray_quit(widget)

    def sync_gesture_controls(self):
        if (
            self.settings_gesture_check is not None
            and self.settings_gesture_check.get_active() != self.host.input.gesture_enabled
        ):
            self.settings_gesture_check.set_active(self.host.input.gesture_enabled)
        self.host.tray.sync_tray_items()

    def sync_visual_feedback_controls(self):
        if self.settings_visual_feedback_check is not None:
            self.settings_visual_feedback_check.set_sensitive(self.host.input.gesture_enabled)
            if (
                self.settings_visual_feedback_check.get_active()
                != self.host.input.gesture_visual_feedback_enabled
            ):
                self.settings_visual_feedback_check.set_active(
                    self.host.input.gesture_visual_feedback_enabled
                )
        self.host.tray.sync_tray_items()

    def sync_display_controls(self):
        self._syncing_display_controls = True
        try:
            if self.settings_altgr_values_check is not None:
                if (
                    self.settings_altgr_values_check.get_active()
                    != self.host.show_altgr_values
                ):
                    self.settings_altgr_values_check.set_active(
                        self.host.show_altgr_values
                    )
            if self.settings_shifted_values_combo is not None:
                if (
                    self.settings_shifted_values_combo.get_active_id()
                    != self.host.show_shifted_values
                ):
                    self.settings_shifted_values_combo.set_active_id(
                        self.host.show_shifted_values
                    )
            if self.settings_auto_visibility_check is not None:
                if (
                    self.settings_auto_visibility_check.get_active()
                    != self.host.auto_visibility_enabled
                ):
                    self.settings_auto_visibility_check.set_active(
                        self.host.auto_visibility_enabled
                    )
            if self.settings_auto_show_check is not None:
                if (
                    self.settings_auto_show_check.get_active()
                    != self.host.auto_show_on_focus
                ):
                    self.settings_auto_show_check.set_active(
                        self.host.auto_show_on_focus
                    )
            if self.settings_auto_hide_check is not None:
                if (
                    self.settings_auto_hide_check.get_active()
                    != self.host.auto_hide_enabled
                ):
                    self.settings_auto_hide_check.set_active(
                        self.host.auto_hide_enabled
                    )
            self.update_auto_visibility_sensitivity()
            if self.settings_lockscreen_height is not None:
                if int(self.settings_lockscreen_height.get_value()) != (
                    self.host.lockscreen_height
                ):
                    self.settings_lockscreen_height.set_value(
                        self.host.lockscreen_height
                    )
            if self.settings_window_mode_combo is not None:
                if (
                    self.settings_window_mode_combo.get_active_id()
                    != self.host.window_mode
                ):
                    self.settings_window_mode_combo.set_active_id(
                        self.host.window_mode
                    )
            if self.settings_dock_height is not None:
                if int(self.settings_dock_height.get_value()) != (
                    self.host.dock_height
                ):
                    self.settings_dock_height.set_value(self.host.dock_height)
            if self.settings_dock_monitor_combo is not None:
                if (
                    self.settings_dock_monitor_combo.get_active_id()
                    != self.host.dock_monitor
                ):
                    self.settings_dock_monitor_combo.set_active_id(
                        self.host.dock_monitor
                    )
        finally:
            self._syncing_display_controls = False

    def sync_hold_controls(self):
        self._syncing_hold_controls = True
        try:
            self.host.header_ui.update_key_repeat_button_appearance()
            if self.settings_key_repeat_check is not None:
                if (
                    self.settings_key_repeat_check.get_active()
                    != self.host.key_repeat_enabled
                ):
                    self.settings_key_repeat_check.set_active(
                        self.host.key_repeat_enabled
                    )
            target = self.settings_hold_priority_buttons.get(
                self.host.hold_priority
            )
            if target is not None and not target.get_active():
                target.set_active(True)
            if self.settings_alternatives_check is not None:
                if (
                    self.settings_alternatives_check.get_active()
                    != self.host.alternatives_enabled
                ):
                    self.settings_alternatives_check.set_active(
                        self.host.alternatives_enabled
                    )
            if self.settings_key_repeat_interval is not None:
                if int(self.settings_key_repeat_interval.get_value()) != (
                    self.host.key_repeat_interval_ms
                ):
                    self.settings_key_repeat_interval.set_value(
                        self.host.key_repeat_interval_ms
                    )
        finally:
            self._syncing_hold_controls = False
        self.host.tray.sync_tray_items()

    def dialog_parent(self):
        """Return a transient parent for child dialogs.

        GTK3 on Wayland derives popup placement from the transient-for chain.
        Making a dialog transient for a layer-shell surface therefore makes
        its combo-box menus appear relative to the panel instead of the
        dialog. Docked windows use an unparented dialog so the menus anchor to
        the dialog itself.
        """
        return None if self.host.panel_mode.is_docked else self.host
