"""Settings dialog system page builder."""

from __future__ import annotations

from ...gtk import Gtk
from ...platform.panel import (
    DOCK_HEIGHT_MAX,
    DOCK_HEIGHT_MIN,
    DOCK_HEIGHT_STEP,
    DOCK_MONITOR_LABELS,
    DOCK_MONITOR_POLICIES,
    DOCK_RESIZE_HANDLE_HEIGHT_MAX,
    DOCK_RESIZE_HANDLE_HEIGHT_MIN,
    DOCK_RESIZE_HANDLE_HEIGHT_STEP,
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
)
from ..ui_availability import (
    DOCKING_TOOLTIP,
    DOCKING_UNAVAILABLE_TOOLTIP,
    LOCKSCREEN_HEIGHT_TOOLTIP,
    LOCKSCREEN_HEIGHT_UNAVAILABLE_TOOLTIP,
    SUPPORT_EXPORT_TOOLTIP,
    SUPPORT_INSTALL_TOOLTIP,
    SUPPORT_UNAVAILABLE_TOOLTIP,
    docking_available,
)


class SystemPageMixin:
    """Page-building methods for the settings dialog."""

    def _build_system_page(self):
        system_page = self.create_settings_page()
        capabilities = self.host.desktop.capabilities

        support_label = Gtk.Label(label="Desktop support", xalign=0)
        if capabilities.support_install:
            support_button_text = "Install / Repair Desktop Support"
            support_tooltip = SUPPORT_INSTALL_TOOLTIP
        elif capabilities.support_export:
            support_button_text = "Export Desktop Support…"
            support_tooltip = SUPPORT_EXPORT_TOOLTIP
        else:
            support_button_text = "Install / Repair Desktop Support"
            support_tooltip = SUPPORT_UNAVAILABLE_TOOLTIP
        support_label.set_tooltip_text(support_tooltip)
        support_button = Gtk.Button(label=support_button_text)
        support_button.set_tooltip_text(support_tooltip)
        support_button.set_sensitive(
            capabilities.support_install
            or capabilities.support_export
        )
        support_button.connect(
            "clicked", self.on_settings_install_support_clicked
        )
        self.support_button = support_button
        self.window_rule_button = support_button
        system_page.attach(support_label, 0, 0, 1, 1)
        system_page.attach(support_button, 1, 0, 1, 1)

        support_status_label = Gtk.Label(xalign=0)
        support_status_label.set_line_wrap(True)
        support_status_label.set_sensitive(False)
        support_status_label.set_no_show_all(True)
        self.support_status_label = support_status_label
        system_page.attach(support_status_label, 0, 1, 2, 1)
        self.sync_support_status()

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
        lockscreen_available = capabilities.lockscreen_overlay
        lockscreen_tooltip = (
            LOCKSCREEN_HEIGHT_TOOLTIP
            if lockscreen_available
            else LOCKSCREEN_HEIGHT_UNAVAILABLE_TOOLTIP
        )
        lockscreen_height.set_sensitive(lockscreen_available)
        lockscreen_height.set_tooltip_text(lockscreen_tooltip)
        lockscreen_height_label.set_tooltip_text(lockscreen_tooltip)
        lockscreen_height.connect(
            "value-changed", self.on_settings_lockscreen_height_changed
        )
        self.settings_lockscreen_height = lockscreen_height
        lockscreen_height_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        lockscreen_height_box.set_tooltip_text(lockscreen_tooltip)
        lockscreen_height_box.pack_start(lockscreen_height, False, False, 0)
        lockscreen_height_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(lockscreen_height_label, 0, 2, 1, 1)
        system_page.attach(lockscreen_height_box, 1, 2, 1, 1)

        placement_label = Gtk.Label(label="Window placement", xalign=0)
        placement_combo = Gtk.ComboBoxText()
        placement_combo.append(WINDOW_MODE_FLOATING, "Floating window")
        placement_combo.append(WINDOW_MODE_DOCK_TOP, "Docked at top")
        placement_combo.append(WINDOW_MODE_DOCK_BOTTOM, "Docked at bottom")
        placement_combo.set_active_id(self.host.window_mode)
        dock_available = docking_available(self.host)
        placement_combo.set_tooltip_text(
            DOCKING_TOOLTIP if dock_available else DOCKING_UNAVAILABLE_TOOLTIP
        )
        placement_combo.connect(
            "changed", self.on_settings_window_mode_changed
        )
        self.settings_window_mode_combo = placement_combo
        system_page.attach(placement_label, 0, 3, 1, 1)
        system_page.attach(placement_combo, 1, 3, 1, 1)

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
        system_page.attach(dock_height_label, 0, 4, 1, 1)
        system_page.attach(dock_height_box, 1, 4, 1, 1)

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
        system_page.attach(dock_monitor_label, 0, 6, 1, 1)
        system_page.attach(dock_monitor_combo, 1, 6, 1, 1)

        handle_size_label = Gtk.Label(
            label="Resize handle height", xalign=0
        )
        handle_size = Gtk.SpinButton.new_with_range(
            DOCK_RESIZE_HANDLE_HEIGHT_MIN,
            DOCK_RESIZE_HANDLE_HEIGHT_MAX,
            DOCK_RESIZE_HANDLE_HEIGHT_STEP,
        )
        handle_size.set_numeric(True)
        handle_size.set_value(self.host.dock_resize_handle_height)
        handle_size.set_tooltip_text(
            "Height of the docked resize handle in pixels. A larger value "
            "makes the handle easier to grab with a finger and applies "
            "immediately."
        )
        handle_size.connect(
            "value-changed",
            self.on_settings_dock_resize_handle_height_changed,
        )
        self.settings_dock_resize_handle_height = handle_size
        handle_size_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        handle_size_box.pack_start(handle_size, False, False, 0)
        handle_size_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(handle_size_label, 0, 5, 1, 1)
        system_page.attach(handle_size_box, 1, 5, 1, 1)

        if not dock_available:
            dock_hint = Gtk.Label(
                label=DOCKING_UNAVAILABLE_TOOLTIP,
                xalign=0,
            )
            dock_hint.set_line_wrap(True)
            dock_hint.set_sensitive(False)
            system_page.attach(dock_hint, 0, 7, 2, 1)

        gnome_indicator_check = Gtk.CheckButton(
            label="Show GNOME Quick Settings indicator"
        )
        gnome_indicator_check.set_active(
            bool(self.host.gnome_indicator_enabled)
        )
        self.settings_gnome_indicator_check = gnome_indicator_check
        gnome_indicator_check.connect(
            "toggled", self.on_settings_gnome_indicator_toggled
        )
        self.update_gnome_indicator_sensitivity()
        system_page.attach(gnome_indicator_check, 0, 8, 2, 1)
        return system_page
