"""Settings dialog general page builder."""

from __future__ import annotations

from ...gtk import Gtk
from ..ui_availability import (
    AUTO_HIDE_TOOLTIP,
    AUTO_SHOW_TOOLTIP,
    AUTO_VISIBILITY_TOOLTIP,
)


class GeneralPageMixin:
    """Page-building methods for the settings dialog."""

    def _build_general_page(self):
        general_page = self.create_settings_page()

        tray_icon_check = Gtk.CheckButton(label="Show Tray Icon")
        tray_icon_check.set_active(self.host.tray_icon_enabled)
        tray_icon_check.set_tooltip_text(
            "Keep the tray icon visible. Closing the window always hides "
            "Viboard; without a tray icon, launch Viboard again or run "
            "`viboard --toggle` to show it."
        )
        tray_icon_check.connect(
            "toggled", self.on_settings_tray_icon_toggled
        )
        general_page.attach(tray_icon_check, 0, 0, 2, 1)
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
        general_page.attach(start_minimized_check, 0, 1, 2, 1)
        self.settings_start_minimized_check = start_minimized_check

        auto_visibility_group = Gtk.Frame(label="Automatic visibility")
        self.settings_auto_visibility_group = auto_visibility_group
        auto_visibility_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        auto_visibility_box.set_border_width(6)

        auto_visibility_check = Gtk.CheckButton(
            label="Follow text input focus"
        )
        capabilities = self.host.desktop.capabilities
        auto_visibility_check.set_active(self.host.auto_visibility_enabled)
        auto_visibility_check.set_sensitive(capabilities.focus_reporting)
        auto_visibility_check.set_tooltip_text(AUTO_VISIBILITY_TOOLTIP)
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
        auto_show_check.set_tooltip_text(AUTO_SHOW_TOOLTIP)
        auto_show_check.connect(
            "toggled", self.on_settings_auto_show_toggled
        )
        auto_visibility_box.pack_start(auto_show_check, False, False, 0)
        self.settings_auto_show_check = auto_show_check

        auto_hide_check = Gtk.CheckButton(label="Hide automatically")
        auto_hide_check.set_active(self.host.auto_hide_enabled)
        auto_hide_check.set_margin_start(18)
        auto_hide_check.set_tooltip_text(AUTO_HIDE_TOOLTIP)
        auto_hide_check.connect(
            "toggled", self.on_settings_auto_hide_toggled
        )
        auto_visibility_box.pack_start(auto_hide_check, False, False, 0)
        self.settings_auto_hide_check = auto_hide_check

        auto_visibility_group.add(auto_visibility_box)
        general_page.attach(auto_visibility_group, 0, 2, 2, 1)
        self.update_auto_visibility_sensitivity()
        return general_page
