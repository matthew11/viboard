"""Settings dialog appearance page builder."""

from __future__ import annotations

from ...constants import SHIFTED_VALUES_LABELS, SHIFTED_VALUES_MODES
from ...gtk import Gtk, Pango
from .common import APPEARANCE_PROFILE_PAGES


class AppearancePageMixin:
    """Page-building methods for the settings dialog."""

    def create_appearance_mode_page(self, mode):
        page = self.create_settings_page()
        active_mode = self.host.appearance_ui.active_mode()
        visual = self.host.appearance_ui.get_visual(mode)

        theme_label = Gtk.Label(label="Theme", xalign=0)
        theme_combo = Gtk.ComboBoxText()
        self._populate_theme_combo(theme_combo, visual["theme"])
        theme_combo.connect(
            "changed", self.on_settings_appearance_theme_changed, mode
        )
        theme_combo.set_name("combobox")
        for cell in theme_combo.get_cells():
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            cell.set_property("width_chars", 3)
        manage_button = Gtk.Button(label="Manage themes…")
        manage_button.set_tooltip_text(
            "Create custom themes or choose which themes appear in the selector."
        )
        manage_button.connect(
            "clicked", self.on_manage_themes_clicked, mode
        )
        theme_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        theme_row.pack_start(theme_combo, True, True, 0)
        theme_row.pack_start(manage_button, False, False, 0)
        page.attach(theme_label, 0, 0, 1, 1)
        page.attach(theme_row, 1, 0, 1, 1)
        self.appearance_theme_combos[mode] = theme_combo
        if mode == active_mode:
            self.color_combobox = theme_combo

        opacity_label = Gtk.Label(label="Opacity", xalign=0)
        adjustment = Gtk.Adjustment.new(
            float(visual["opacity"]), 0.0, 1.0, 0.05, 0.05, 0.0
        )
        opacity_scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL,
            adjustment=adjustment,
        )
        opacity_scale.set_digits(2)
        opacity_scale.set_draw_value(True)
        opacity_scale.set_value_pos(Gtk.PositionType.RIGHT)
        opacity_scale.set_tooltip_text("opacity")
        opacity_scale.set_size_request(120, -1)
        opacity_scale.connect(
            "value-changed",
            self.on_settings_appearance_opacity_changed,
            mode,
        )
        page.attach(opacity_label, 0, 1, 1, 1)
        page.attach(opacity_scale, 1, 1, 1, 1)
        self.appearance_opacity_adjustments[mode] = adjustment
        self.appearance_opacity_scales[mode] = opacity_scale
        if mode == active_mode:
            self.settings_opacity_scale = opacity_scale

        altgr_values_check = Gtk.CheckButton(label="Show Alt Gr values")
        altgr_values_check.set_active(visual["show_altgr_values"])
        altgr_values_check.set_tooltip_text(
            "Show the Alt Gr character in the lower right corner of each key."
        )
        altgr_values_check.connect(
            "toggled", self.on_settings_appearance_altgr_toggled, mode
        )
        page.attach(altgr_values_check, 0, 2, 2, 1)
        self.appearance_altgr_checks[mode] = altgr_values_check
        if mode == active_mode:
            self.settings_altgr_values_check = altgr_values_check

        shifted_values_label = Gtk.Label(label="Shifted values", xalign=0)
        shifted_values_combo = Gtk.ComboBoxText()
        for shifted_mode in SHIFTED_VALUES_MODES:
            shifted_values_combo.append(
                shifted_mode, SHIFTED_VALUES_LABELS[shifted_mode]
            )
        shifted_values_combo.set_active_id(visual["show_shifted_values"])
        shifted_values_combo.set_tooltip_text(
            "Show the Shift character in the upper right corner of each key. "
            "Only non-letters hides shifted alphabetic characters."
        )
        shifted_values_combo.connect(
            "changed",
            self.on_settings_appearance_shifted_changed,
            mode,
        )
        page.attach(shifted_values_label, 0, 3, 1, 1)
        page.attach(shifted_values_combo, 1, 3, 1, 1)
        self.appearance_shifted_combos[mode] = shifted_values_combo
        if mode == active_mode:
            self.settings_shifted_values_combo = shifted_values_combo

        font_label = Gtk.Label(label="Keyboard font", xalign=0)
        font_button = Gtk.FontButton()
        font_button.set_title("Select keyboard font")
        font_button.set_tooltip_text(
            "Font used for key labels and long-press alternatives. "
            "Leave at the system default to follow the GTK theme."
        )
        default_family = self._widget_default_font_family(font_button)
        display_family = visual["key_font_family"] or default_family
        if display_family:
            font_button.set_font(display_family)
        font_button.connect(
            "font-set", self.on_settings_appearance_font_set, mode
        )
        reset_font_button = Gtk.Button(label="Default")
        reset_font_button.set_tooltip_text("Use the system default font.")
        reset_font_button.connect(
            "clicked", self.on_settings_appearance_font_reset_clicked, mode
        )
        font_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        font_row.pack_start(font_button, True, True, 0)
        font_row.pack_start(reset_font_button, False, False, 0)
        page.attach(font_label, 0, 4, 1, 1)
        page.attach(font_row, 1, 4, 1, 1)
        self.appearance_font_buttons[mode] = font_button
        self.appearance_font_reset_buttons[mode] = reset_font_button
        return page

    def _build_appearance_page(self):
        appearance_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=10
        )
        appearance_page.set_border_width(12)

        appearance_mode_stack = Gtk.Stack()
        appearance_mode_stack.set_transition_type(
            Gtk.StackTransitionType.CROSSFADE
        )
        appearance_mode_stack.set_transition_duration(120)
        appearance_mode_stack.set_hexpand(True)
        for mode, mode_label in APPEARANCE_PROFILE_PAGES:
            appearance_mode_stack.add_titled(
                self.create_appearance_mode_page(mode), mode, mode_label
            )
        appearance_mode_switcher = Gtk.StackSwitcher()
        appearance_mode_switcher.set_stack(appearance_mode_stack)
        appearance_mode_switcher.set_halign(Gtk.Align.START)
        self.set_profile_switcher_tooltips(appearance_mode_switcher)
        (
            self.appearance_preview_revealer,
            self.appearance_preview_bar,
            self.appearance_preview_label,
        ) = self.create_preview_banner()
        appearance_page.pack_start(
            appearance_mode_switcher, False, False, 0
        )
        appearance_page.pack_start(
            self.appearance_preview_revealer, False, False, 0
        )
        appearance_page.pack_start(
            appearance_mode_stack, True, True, 0
        )
        self.settings_appearance_mode_stack = appearance_mode_stack
        self.settings_appearance_mode_switcher = appearance_mode_switcher
        (
            appearance_copy_bar,
            self.appearance_copy_combo,
            self.appearance_copy_button,
        ) = self.create_copy_bar(
            "Copy appearance",
            "Source profile for copying the appearance settings. "
            "The header settings are copied separately.",
            "Copy the selected profile's appearance settings here. "
            "Header settings are not changed.",
            self.on_settings_appearance_copy_clicked,
        )
        self.appearance_copy_combo.connect(
            "changed", self.on_appearance_copy_combo_changed
        )
        appearance_mode_stack.connect(
            "notify::visible-child",
            self.on_appearance_mode_stack_changed,
        )
        appearance_page.pack_end(
            appearance_copy_bar, False, False, 0
        )
        return appearance_page
