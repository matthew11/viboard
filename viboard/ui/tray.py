"""System tray integration for the keyboard window."""
import logging
import os

from ..constants import (
    APP_DISPLAY_NAME,
    APP_HOMEPAGE_URL,
    APP_ICON_FILE,
    APP_ICON_NAME,
    APP_ID,
    APP_ISSUE_TRACKER_URL,
    APP_TRAY_ICON_FILE,
    APP_TRAY_ICON_NAME,
    MENU_ICON_ABOUT_FALLBACKS,
    MENU_ICON_HIDE_FALLBACKS,
    MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS,
    MENU_ICON_QUIT_FALLBACKS,
    MENU_ICON_SETTINGS_FALLBACKS,
    MENU_ICON_SHOW_FALLBACKS,
    VERSION,
)
from ..context import ControllerBase, TrayHost
from ..gtk import APPINDICATOR_AVAILABLE, APPINDICATOR_BACKEND, AppIndicator3, Gdk, GdkPixbuf, Gio, GLib, Gtk
from .tray_icon import StatusNotifierTrayIcon
from .widgets import create_image_menu_item, set_menu_item_icon

logger = logging.getLogger(__name__)


class TrayController(ControllerBase[TrayHost]):
    """Tray icon, menu and visibility behavior."""

    ABOUT_HOMEPAGE_RESPONSE = 100
    ABOUT_REPORT_BUGS_RESPONSE = 101

    def __init__(
        self, host, *, url_opener=None, disabled_hint_handler=None
    ):
        super().__init__(host)
        self.url_opener = url_opener
        self.disabled_hint_handler = disabled_hint_handler
        self.tray_icon = None
        self.tray_menu = None
        self.tray_toggle_item = None
        self.tray_start_minimized_item = None
        self.tray_layout_item = None
        self.tray_layout_menu = None
        self.tray_layout_items = {}
        self.about_dialog = None
        self._syncing_tray_items = False
        self._syncing_tray_icon_controls = False

    def get_app_icon_name(self):
        icon_theme = Gtk.IconTheme.get_default()
        preferred_icon = APP_ICON_NAME
        fallback_icon = "preferences-desktop-keyboard"
        if icon_theme and icon_theme.has_icon(preferred_icon):
            return preferred_icon
        return fallback_icon

    def get_tray_icon_name(self):
        icon_theme = Gtk.IconTheme.get_default()
        for icon_name in (APP_TRAY_ICON_NAME, APP_ICON_NAME):
            if icon_theme and icon_theme.has_icon(icon_name):
                return icon_name
        return self.get_app_icon_name()

    def _load_icon_pixbuf(self, icon_name, icon_file, size):
        icon_theme = Gtk.IconTheme.get_default()
        if icon_theme is not None:
            try:
                pixbuf = icon_theme.load_icon(icon_name, size, 0)
                if pixbuf is not None:
                    return pixbuf
            except Exception:
                logger.debug(
                    "Could not load tray icon from theme", exc_info=True
                )

        local_icon = os.path.join(
            os.path.dirname(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            ),
            icon_file,
        )
        try:
            return GdkPixbuf.Pixbuf.new_from_file_at_scale(local_icon, size, size, True)
        except Exception:
            logger.debug("Recovered from error in TrayController._load_icon_pixbuf", exc_info=True)
            return None

    def get_app_icon_pixbuf(self, size=32):
        return self._load_icon_pixbuf(
            self.get_app_icon_name(),
            APP_ICON_FILE,
            size,
        )

    def get_tray_icon_pixbuf(self, size=32):
        pixbuf = self._load_icon_pixbuf(
            self.get_tray_icon_name(),
            APP_TRAY_ICON_FILE,
            size,
        )
        if pixbuf is not None:
            return pixbuf
        return self.get_app_icon_pixbuf(size)

    def create_tray_icon(self):
        if not self.host.tray_icon_enabled:
            return
        icon_name = self.get_tray_icon_name()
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
            "Could not create tray icon. Tray disabled."
        )

    def create_status_notifier_tray_icon(self, icon_name):
        try:
            self.tray_icon = StatusNotifierTrayIcon(self.host, icon_name)
            self.tray_menu = self.build_tray_menu()
            logger.info("Using native StatusNotifierItem for system tray.")
            return True

        except Exception as exc:
            self.clear_tray_icon(
                "Could not create native StatusNotifierItem tray "
                f"icon ({exc})."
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
            logger.info("Using Gtk.StatusIcon for system tray.")
            return True

        except Exception as exc:
            self.clear_tray_icon(
                f"Could not create Gtk.StatusIcon tray icon ({exc})."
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
        self.tray_start_minimized_item = None
        self.tray_layout_item = None
        self.tray_layout_menu = None
        self.tray_layout_items = {}
        if warning:
            logger.warning("%s", warning)

    def build_tray_menu(self):
        tray_menu = Gtk.Menu()
        self.tray_toggle_item = create_image_menu_item(
            "Hide", MENU_ICON_HIDE_FALLBACKS, self.on_tray_toggle
        )
        tray_menu.append(self.tray_toggle_item)

        settings_item = create_image_menu_item(
            "Settings",
            MENU_ICON_SETTINGS_FALLBACKS,
            self.host.settings_ui.open_settings_dialog,
        )
        tray_menu.append(settings_item)

        self.tray_start_minimized_item = Gtk.CheckMenuItem(label="Start Minimized")
        self.tray_start_minimized_item.connect(
            "toggled", self.on_tray_start_minimized_toggled
        )
        tray_menu.append(self.tray_start_minimized_item)

        tray_menu.append(Gtk.SeparatorMenuItem())

        layout_item = create_image_menu_item(
            "Keyboard Layout", MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS
        )
        layout_menu = Gtk.Menu()
        layout_item.set_submenu(layout_menu)
        self.tray_layout_item = layout_item
        self.tray_layout_menu = layout_menu
        self.populate_tray_layout_menu()
        tray_menu.append(layout_item)

        tray_menu.append(Gtk.SeparatorMenuItem())

        about_item = create_image_menu_item(
            "About", MENU_ICON_ABOUT_FALLBACKS, self.on_tray_about
        )
        tray_menu.append(about_item)

        quit_item = create_image_menu_item(
            "Quit", MENU_ICON_QUIT_FALLBACKS, self.on_tray_quit
        )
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
        set_menu_item_icon(
            self.tray_toggle_item,
            (
                MENU_ICON_HIDE_FALLBACKS
                if self.host.get_visible()
                else MENU_ICON_SHOW_FALLBACKS
            ),
        )
        if hasattr(self.tray_icon, "emit_menu_updated"):
            self.tray_icon.emit_menu_updated()

    def toggle_visibility(self):
        if self.host.get_visible():
            self.host.hide()
            self.host.panel_mode.update_active_tracking(False)
        else:
            application = self.host.get_application()
            if application is not None and hasattr(
                application, "show_normal_window"
            ):
                application.show_normal_window(force=True)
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
            self.tray_menu.popup(
                None, None, widget.position_menu, button, activate_time
            )

    def on_tray_toggle(self, widget):
        self.on_tray_activate(None)

    def on_tray_start_minimized_toggled(self, widget):
        if not self._syncing_tray_items:
            self.host.set_start_minimized(widget.get_active())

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
            if self.tray_start_minimized_item is not None:
                self.tray_start_minimized_item.set_active(self.host.start_minimized)
            for layout_key, item in self.tray_layout_items.items():
                item.set_active(layout_key == self.host.layouts.keyboard_layout)
        finally:
            self._syncing_tray_items = False
        if hasattr(self.tray_icon, "emit_menu_updated"):
            self.tray_icon.emit_menu_updated()

    def get_tray_layout_choices(self):
        """Layout choices shown in the tray, filtered to the active language."""
        choices = self.host.layouts.get_layout_choices_for_language(
            self.host.language
        )
        return choices or list(self.host.layouts.keyboard_layout_choices)

    def create_about_dialog(self):
        about_dialog = Gtk.AboutDialog()
        about_dialog.set_modal(False)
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
        about_dialog.add_button(
            "Homepage", self.ABOUT_HOMEPAGE_RESPONSE
        )
        about_dialog.add_button(
            "Report bugs", self.ABOUT_REPORT_BUGS_RESPONSE
        )
        return about_dialog

    def on_tray_about(self, widget=None):
        if self.about_dialog is not None:
            self.about_dialog.present()
            return
        about_dialog = self.create_about_dialog()
        self.about_dialog = about_dialog
        about_dialog.connect(
            "response", self.on_about_dialog_response
        )
        about_dialog.connect(
            "destroy", self.on_about_dialog_destroy
        )
        about_dialog.show_all()
        about_dialog.present()

    def on_about_dialog_response(self, dialog, response):
        if response == self.ABOUT_HOMEPAGE_RESPONSE:
            self.on_tray_homepage(parent=dialog)
            return
        if response == self.ABOUT_REPORT_BUGS_RESPONSE:
            self.on_report_bugs(parent=dialog)
            return
        dialog.destroy()

    def on_about_dialog_destroy(self, dialog):
        if self.about_dialog is dialog:
            self.about_dialog = None

    def open_url(self, url):
        try:
            if self.url_opener is not None:
                return self.url_opener(url)
            return Gio.AppInfo.launch_default_for_uri(url, None)
        except Exception:
            logger.debug("Recovered from error in TrayController.open_url", exc_info=True)
            return False

    def on_tray_homepage(self, widget=None, parent=None):
        self.open_url(APP_HOMEPAGE_URL)

    def on_report_bugs(self, widget=None, parent=None):
        self.open_url(APP_ISSUE_TRACKER_URL)

    def on_tray_quit(self, widget):
        self.host.exiting = True
        self.host.settings_io.save_settings()
        self.clear_tray_icon()
        self.host.destroy()

    def sync_tray_icon_controls(self):
        self._syncing_tray_icon_controls = True
        try:
            self.host.settings_ui.sync_tray_icon_check()
        finally:
            self._syncing_tray_icon_controls = False

    def get_tray_disabled_hint_detail(self):
        detail = (
            "Viboard keeps running when you close its window. To show it "
            "again, launch Viboard or run `viboard --toggle`."
        )
        if self.host.desktop.capabilities.focus_reporting:
            detail += (
                " You can also enable \"Show automatically when a text "
                "field is focused\" to bring it back by tapping a text field."
            )
        return detail

    def show_tray_disabled_hint(self):
        if self.disabled_hint_handler is not None:
            self.disabled_hint_handler()
            return
        parent = self.host.settings_ui.get_dialog_parent()
        dialog = Gtk.MessageDialog(
            transient_for=parent,
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text="Tray icon disabled",
        )
        dialog.format_secondary_text(self.get_tray_disabled_hint_detail())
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
                or not self.host.desktop.capabilities.focus_reporting
            )
        ):
            self.show_tray_disabled_hint()

    def on_settings_tray_icon_toggled(self, widget):
        if self._syncing_tray_icon_controls:
            return
        self.set_tray_icon_enabled(widget.get_active())
