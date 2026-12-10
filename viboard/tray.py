"""System tray integration for the keyboard window."""

import os

from .constants import (
    APP_DISPLAY_NAME,
    APP_ICON_FILE,
    APP_ICON_NAME,
    APP_ID,
    VERSION,
)
from .environment import is_kde_environment
from .gtk import (
    APPINDICATOR_AVAILABLE,
    APPINDICATOR_BACKEND,
    AppIndicator3,
    Gdk,
    GdkPixbuf,
    GLib,
    Gtk,
)
from .tray_icon import StatusNotifierTrayIcon


from .context import ControllerBase


class TrayController(ControllerBase):
    """Tray icon, menu and visibility behavior."""

    def __init__(self, host):
        super().__init__(host)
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
        self._syncing_tray_items = False
        self._syncing_tray_icon_controls = False

    def get_app_icon_name(self):
        icon_theme = Gtk.IconTheme.get_default()
        preferred_icon = APP_ICON_NAME
        fallback_icon = "preferences-desktop-keyboard"
        if icon_theme and icon_theme.has_icon(preferred_icon):
            return preferred_icon
        return fallback_icon

    def get_app_icon_pixbuf(self, size=32):
        icon_theme = Gtk.IconTheme.get_default()
        icon_name = self.get_app_icon_name()
        if icon_theme is not None:
            try:
                pixbuf = icon_theme.load_icon(icon_name, size, 0)
                if pixbuf is not None:
                    return pixbuf
            except Exception:
                pass

        local_icon = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            APP_ICON_FILE,
        )
        try:
            return GdkPixbuf.Pixbuf.new_from_file_at_scale(local_icon, size, size, True)
        except Exception:
            return None

    def create_tray_icon(self):
        if not self.host.tray_icon_enabled:
            return
        icon_name = self.get_app_icon_name()
        if self.create_status_notifier_tray_icon(icon_name):
            return

        if APPINDICATOR_AVAILABLE:
            if APPINDICATOR_BACKEND == "ayatana":
                GLib.log_set_handler(
                    "libayatana-appindicator",
                    GLib.LogLevelFlags.LEVEL_WARNING,
                    lambda domain, level, message, user_data: None,
                    None,
                )

            self.tray_icon = AppIndicator3.Indicator.new(
                APP_ID,
                icon_name,
                AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
            )
            self.tray_icon.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
            self.tray_menu = self.build_tray_menu()
            self.tray_icon.set_menu(self.tray_menu)
            return

        if self.create_status_tray_icon(icon_name):
            return

        self.clear_tray_icon(
            "Warning: Could not create tray icon. Tray disabled."
        )

    def create_status_notifier_tray_icon(self, icon_name):
        try:
            self.tray_icon = StatusNotifierTrayIcon(self.host, icon_name)
            self.tray_menu = self.build_tray_menu()
            print("Using native StatusNotifierItem for system tray.")
            return True

        except Exception as exc:
            self.clear_tray_icon(
                f"Warning: Could not create native StatusNotifierItem tray icon ({exc})."
            )
            return False

    def create_status_tray_icon(self, icon_name):
        try:
            self.tray_icon = Gtk.StatusIcon()
            self.tray_icon.set_from_icon_name(icon_name)
            self.tray_icon.set_tooltip_text(f"{APP_DISPLAY_NAME} - Virtual Keyboard")
            self.tray_icon.connect("activate", self.on_statusicon_activate)
            self.tray_icon.connect("popup-menu", self.on_statusicon_popup_menu)
            self.tray_menu = self.build_tray_menu()
            print("Using Gtk.StatusIcon for system tray.")
            return True

        except Exception as exc:
            self.clear_tray_icon(
                f"Warning: Could not create Gtk.StatusIcon tray icon ({exc})."
            )
            return False

    def clear_tray_icon(self, warning=None):
        icon = self.tray_icon
        if icon is not None:
            if hasattr(icon, "unregister"):
                icon.unregister()
            if hasattr(icon, "set_visible"):
                icon.set_visible(False)
            if APPINDICATOR_AVAILABLE and hasattr(icon, "set_status"):
                icon.set_status(AppIndicator3.IndicatorStatus.PASSIVE)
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
        if warning:
            print(warning)

    def build_tray_menu(self):
        tray_menu = Gtk.Menu()
        self.tray_toggle_item = Gtk.MenuItem(label="Hide")
        self.tray_toggle_item.connect("activate", self.on_tray_toggle)
        tray_menu.append(self.tray_toggle_item)

        self.tray_prediction_item = Gtk.CheckMenuItem(label="Text Prediction")
        self.tray_prediction_item.connect("toggled", self.on_tray_prediction_toggled)
        tray_menu.append(self.tray_prediction_item)

        settings_item = Gtk.MenuItem(label="Settings")
        settings_item.connect("activate", self.host.settings_ui.open_settings_dialog)
        tray_menu.append(settings_item)

        self.tray_start_minimized_item = Gtk.CheckMenuItem(label="Start Minimized")
        self.tray_start_minimized_item.connect(
            "toggled", self.on_tray_start_minimized_toggled
        )
        tray_menu.append(self.tray_start_minimized_item)

        self.tray_lock_item = Gtk.CheckMenuItem(label="Lock Layout")
        self.tray_lock_item.connect("toggled", self.on_tray_lock_toggled)
        tray_menu.append(self.tray_lock_item)

        self.tray_key_repeat_item = Gtk.CheckMenuItem(label="Key Repeat")
        self.tray_key_repeat_item.connect(
            "toggled", self.on_tray_key_repeat_toggled
        )
        tray_menu.append(self.tray_key_repeat_item)

        tray_menu.append(Gtk.SeparatorMenuItem())

        layout_item = Gtk.MenuItem(label="Keyboard Layout")
        layout_menu = Gtk.Menu()
        layout_item.set_submenu(layout_menu)
        self.tray_layout_item = layout_item
        self.tray_layout_menu = layout_menu
        self.populate_tray_layout_menu()
        tray_menu.append(layout_item)

        tray_menu.append(Gtk.SeparatorMenuItem())

        about_item = Gtk.MenuItem(label="About")
        about_item.connect("activate", self.on_tray_about)
        tray_menu.append(about_item)

        homepage_item = Gtk.MenuItem(label="Homepage")
        homepage_item.connect("activate", self.on_tray_homepage)
        tray_menu.append(homepage_item)

        report_bugs_item = Gtk.MenuItem(label="Report bugs")
        report_bugs_item.connect("activate", self.on_report_bugs)
        tray_menu.append(report_bugs_item)

        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self.on_tray_quit)
        tray_menu.append(quit_item)

        tray_menu.show_all()
        self.sync_tray_items()
        return tray_menu

    def update_tray_menu(self):
        if self.tray_toggle_item is None:
            if hasattr(self.tray_icon, "emit_menu_updated"):
                self.tray_icon.emit_menu_updated()
            return

        self.tray_toggle_item.set_label("Hide" if self.host.get_visible() else "Show")
        if hasattr(self.tray_icon, "emit_menu_updated"):
            self.tray_icon.emit_menu_updated()

    def toggle_visibility(self):
        if self.host.get_visible():
            self.host.hide()
            self.host.panel_mode.update_active_tracking(False)
        elif self.host.panel_mode.is_docked:
            self.host.panel_mode.apply_dock_monitor_policy()
            self.host.show_all()
            self.host.panel_mode.update_active_tracking()
        else:
            self.host.show_all()
            self.host.present()
            self.host.panel_mode.request_keep_above()
        self.update_tray_menu()

    def on_tray_activate(self, icon):
        self.toggle_visibility()

    def on_statusicon_activate(self, widget):
        self.on_tray_activate(widget)

    def on_statusicon_popup_menu(self, widget, button, activate_time):
        self.popup_tray_menu(widget, button, activate_time)

    def popup_tray_menu_at_coordinates(self, x, y):
        if self.tray_menu:
            root_window = Gdk.get_default_root_window()
            if root_window is not None:
                rect = Gdk.Rectangle()
                rect.x = x
                rect.y = y
                rect.width = 1
                rect.height = 1
                self.tray_menu.popup_at_rect(
                    root_window,
                    rect,
                    Gdk.Gravity.SOUTH_EAST,
                    Gdk.Gravity.NORTH_WEST,
                    None,
                )
            else:
                self.tray_menu.popup_at_pointer(None)
        return False

    def popup_tray_menu(self, widget, button, activate_time):
        if self.tray_menu:
            self.tray_menu.popup(None, None, widget.position_menu, button, activate_time)

    def on_tray_toggle(self, widget):
        self.on_tray_activate(None)

    def on_tray_prediction_toggled(self, widget):
        if not self._syncing_tray_items:
            self.host.suggestions_ui.set_text_prediction_enabled(widget.get_active())

    def on_tray_start_minimized_toggled(self, widget):
        if not self._syncing_tray_items:
            self.host.set_start_minimized(widget.get_active())

    def on_tray_lock_toggled(self, widget):
        if not self._syncing_tray_items:
            self.host.header_ui.set_layout_lock(widget.get_active())

    def on_tray_key_repeat_toggled(self, widget):
        if not self._syncing_tray_items:
            self.host.header_ui.set_key_repeat_enabled(widget.get_active())

    def on_tray_layout_toggled(self, widget, layout_key):
        if not self._syncing_tray_items and widget.get_active():
            self.host.layouts.set_keyboard_layout(layout_key)

    def populate_tray_layout_menu(self):
        menu = getattr(self, "tray_layout_menu", None)
        if menu is None:
            return
        choices = self.get_tray_layout_choices()
        if [layout_key for layout_key, _label in choices] == list(
            self.tray_layout_items
        ):
            self.sync_tray_layout_active()
            return
        self._syncing_tray_items = True
        try:
            for child in menu.get_children():
                menu.remove(child)
            self.tray_layout_items = {}
            first_item = None
            for layout_key, layout_label in choices:
                if first_item is None:
                    item = Gtk.RadioMenuItem.new_with_label(None, layout_label)
                    first_item = item
                else:
                    item = Gtk.RadioMenuItem.new_with_label_from_widget(
                        first_item,
                        layout_label,
                    )
                item.connect("toggled", self.on_tray_layout_toggled, layout_key)
                menu.append(item)
                self.tray_layout_items[layout_key] = item
                item.set_active(layout_key == self.host.layouts.keyboard_layout)
            menu.show_all()
        finally:
            self._syncing_tray_items = False

    def sync_tray_layout_active(self):
        self._syncing_tray_items = True
        try:
            for layout_key, item in self.tray_layout_items.items():
                item.set_active(layout_key == self.host.layouts.keyboard_layout)
        finally:
            self._syncing_tray_items = False

    def sync_tray_items(self):
        self._syncing_tray_items = True
        try:
            if self.tray_prediction_item is not None:
                self.tray_prediction_item.set_active(self.host.suggestions_ui.text_prediction_enabled)
            if self.tray_start_minimized_item is not None:
                self.tray_start_minimized_item.set_active(self.host.start_minimized)
            if self.tray_lock_item is not None:
                self.tray_lock_item.set_active(self.host.layout_lock)
            if self.tray_key_repeat_item is not None:
                self.tray_key_repeat_item.set_active(self.host.key_repeat_enabled)
            for layout_key, item in self.tray_layout_items.items():
                item.set_active(layout_key == self.host.layouts.keyboard_layout)
        finally:
            self._syncing_tray_items = False
        if hasattr(self.tray_icon, "emit_menu_updated"):
            self.tray_icon.emit_menu_updated()

    def get_tray_layout_choices(self):
        """Layout choices shown in the tray, filtered to the active language."""
        return self.host.layouts.get_layout_choices_for_language(self.host.language) or list(
            self.host.layouts.keyboard_layout_choices
        )

    def on_tray_about(self, widget):
        about_dialog = Gtk.AboutDialog()
        about_dialog.set_modal(True)
        about_dialog.set_program_name(APP_DISPLAY_NAME)
        about_dialog.set_version(VERSION)
        about_dialog.set_comments(
            "A lightweight virtual keyboard for GNU/Linux with Wayland support.\n\n"
            "Viboard is an independent fork of the vboard project. It keeps the "
            "spirit of the original while following its own design decisions, "
            "and it is not affiliated with or maintained by the original vboard "
            "maintainers.\n\n"
            "Originally created by mdev588. The original vboard project was "
            "archived and later maintained by Archisman Panigrahi.\n\n"
            "Special thanks to honjow for the icon and patches.\n"
            "Thanks to Yavuz Kagan Yadigar for the enhanced theme inspiration.\n"
            "Thanks to onboard developers for the droid theme inspiration.\n"
            "Thanks to the Hunspell project for the suggestion engine.\n"
            "This project is licensed under GPLv3."
        )
        about_dialog.set_copyright(
            "Copyright © 2025 mdev588\n"
            "Copyright © 2026 Archisman Panigrahi\n"
            "Copyright © 2026 Viboard contributors"
        )
        about_dialog.set_license_type(Gtk.License.GPL_3_0)
        about_dialog.set_wrap_license(True)
        about_dialog.set_logo_icon_name(self.get_app_icon_name())
        about_dialog.run()
        about_dialog.destroy()

    def show_todo_dialog(self, title, message):
        dialog = Gtk.MessageDialog(
            transient_for=self.host.settings_ui.dialog_parent(),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=title,
        )
        dialog.format_secondary_text(message)
        dialog.run()
        dialog.destroy()

    def on_tray_homepage(self, widget=None):
        self.show_todo_dialog(
            "Homepage is not available yet",
            "Viboard does not have a public repository or homepage yet. "
            "This will be added once the project is published.",
        )

    def on_report_bugs(self, widget=None):
        self.show_todo_dialog(
            "Bug reporting is not available yet",
            "Viboard does not have a public issue tracker yet. "
            "This will be added once the project is published.",
        )

    def on_tray_quit(self, widget):
        self.host.exiting = True
        self.host.settings_io.save_settings()
        self.clear_tray_icon()
        self.host.destroy()

    def sync_tray_icon_controls(self):
        self._syncing_tray_icon_controls = True
        try:
            if self.host.settings_ui.settings_tray_icon_check is not None:
                if (
                    self.host.settings_ui.settings_tray_icon_check.get_active()
                    != self.host.tray_icon_enabled
                ):
                    self.host.settings_ui.settings_tray_icon_check.set_active(
                        self.host.tray_icon_enabled
                    )
        finally:
            self._syncing_tray_icon_controls = False

    def show_tray_disabled_hint(self):
        parent = self.host.settings_ui.settings_dialog
        dialog = Gtk.MessageDialog(
            transient_for=parent,
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text="Tray icon disabled",
        )
        dialog.format_secondary_text(
            "Viboard keeps running when you close its window. To show it "
            "again, launch Viboard or run `viboard --toggle`. You can also "
            "enable \"Show automatically when a text field is focused\" to "
            "bring it back by tapping a text field."
        )
        dialog.run()
        dialog.destroy()

    def set_tray_icon_enabled(self, enabled, sync_controls=True):
        if self.host.lockscreen_mode:
            return
        enabled = bool(enabled)
        if enabled == self.host.tray_icon_enabled:
            return

        self.host.tray_icon_enabled = enabled
        if enabled:
            self.create_tray_icon()
        else:
            self.clear_tray_icon()
        if sync_controls:
            self.sync_tray_icon_controls()
        self.host.settings_io.save_settings()
        if (
            not enabled
            and not self.host.get_visible()
            and (
                not self.host.auto_show_on_focus
                or not is_kde_environment()
            )
        ):
            self.show_tray_disabled_hint()

    def on_settings_tray_icon_toggled(self, widget):
        if self._syncing_tray_icon_controls:
            return
        self.set_tray_icon_enabled(widget.get_active())
