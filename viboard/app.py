import signal
import sys

from .auto_show import AutoShowController
from .constants import APP_DISPLAY_NAME, APP_ID
from .dictionaries import DictionaryService
from .environment import (
    install_kwin_rule_if_needed,
    is_gnome_environment,
    is_kde_environment,
)
from .gtk import Gio, GLib, Gtk
from .plasma_input_panel import PlasmaInputPanel
from .plasma_overlay import PlasmaLockscreenOverlay
from .window import VirtualKeyboard


USAGE = f"""Usage: viboard [OPTION]

Options:
  --toggle        Toggle the {APP_DISPLAY_NAME} window show/hide status
  --enable-tray   Enable the system tray icon (failsafe)
  --help          Show this help message

Bug reporting is not available yet: Viboard has no public issue tracker.
"""

SCREENSAVER_NAME = "org.freedesktop.ScreenSaver"
SCREENSAVER_PATH = "/ScreenSaver"
KWIN_NAME = "org.kde.KWin"
KWIN_VIRTUAL_KEYBOARD_PATH = "/VirtualKeyboard"
KWIN_VIRTUAL_KEYBOARD_INTERFACE = "org.kde.kwin.VirtualKeyboard"


class ViboardApplication(Gtk.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.window = None
        self.lockscreen_window = None
        self.plasma_overlay = None
        self.plasma_input_panel = None
        self.panel_backend = None
        self._recreating_window = False
        self._screen_locked = False
        self._normal_visibility_before_lock = False
        self._dbus_connection = None
        self._screensaver_signal_id = None
        self._kwin_signal_id = None
        self._kde_layout_signal_id = None
        self._ignore_kwin_active_until = 0
        self._language_poll_id = None
        self._language_signals_active = False
        self._gnome_settings = None
        self._gnome_settings_signal_id = None
        self._osk_state_cleared = False
        self._startup_active_guard_until = 0
        self.auto_show = AutoShowController(self)
        self.dictionaries = DictionaryService()

    @property
    def screen_locked(self):
        return self._screen_locked

    def do_startup(self):
        Gtk.Application.do_startup(self)
        GLib.set_prgname(APP_ID)
        GLib.set_application_name(APP_DISPLAY_NAME)
        self._install_unix_signal_handlers()
        self.plasma_overlay = PlasmaLockscreenOverlay.detect()
        self.plasma_input_panel = PlasmaInputPanel.detect()
        close_action = Gio.SimpleAction.new("close-lockscreen", None)
        close_action.connect("activate", lambda *_: self.on_lockscreen_close())
        self.add_action(close_action)
        self.setup_lock_monitoring()
        if not self._language_signals_active:
            # No reliable change signal was available: fall back to a periodic
            # (non-blocking) check instead of missing language switches.
            self._language_poll_id = GLib.timeout_add(
                2000, self._poll_language, None
            )

    def _install_unix_signal_handlers(self):
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            try:
                GLib.unix_signal_add(
                    GLib.PRIORITY_DEFAULT,
                    signum,
                    self._on_unix_signal,
                    None,
                )
            except (AttributeError, TypeError, GLib.Error):
                continue

    def _on_unix_signal(self, _user_data=None):
        # Turn termination signals into a regular quit so do_shutdown() can
        # clear the KWin virtual-keyboard state before the process exits.
        self.quit()
        return GLib.SOURCE_REMOVE

    def _poll_language(self, _user_data=None):
        if self.window is None:
            return True
        if getattr(self.window, "auto_layout", False):
            self.window.language_detector._detect_and_apply_language()
        return True

    def do_shutdown(self):
        self.auto_show.cancel()
        self.auto_show.set_window_visible(False)
        self.dictionaries.dispose()
        if self.plasma_input_panel is not None:
            self.plasma_input_panel.destroy()
            self.plasma_input_panel = None
        # Send the state update before the connection is torn down with the
        # process. It is flushed, but deliberately not awaited: KWin replies
        # only after it has terminated this very process when disabling the
        # input method.
        self.clear_osk_state_sync()
        connection = self._dbus_connection
        if connection is not None:
            if self._screensaver_signal_id is not None:
                connection.signal_unsubscribe(self._screensaver_signal_id)
            if self._kwin_signal_id is not None:
                connection.signal_unsubscribe(self._kwin_signal_id)
            if self._kde_layout_signal_id is not None:
                connection.signal_unsubscribe(self._kde_layout_signal_id)
        if self._language_poll_id is not None:
            GLib.source_remove(self._language_poll_id)
        if (
            self._gnome_settings is not None
            and self._gnome_settings_signal_id is not None
        ):
            try:
                self._gnome_settings.disconnect(self._gnome_settings_signal_id)
            except (TypeError, ValueError):
                pass
        if self.panel_backend is not None:
            try:
                self.panel_backend.stop_active_tracking()
            except Exception:
                pass
        Gtk.Application.do_shutdown(self)

    def setup_lock_monitoring(self):
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return
        self._dbus_connection = connection

        try:
            result = connection.call_sync(
                SCREENSAVER_NAME,
                SCREENSAVER_PATH,
                SCREENSAVER_NAME,
                "GetActive",
                None,
                GLib.VariantType.new("(b)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            locked = bool(result.unpack()[0])
            self.set_screen_locked(locked)
            if not locked:
                # Do not arm the ignore window here: a focus signal that
                # arrives right after startup should still be able to show
                # the keyboard automatically.
                self._startup_active_guard_until = (
                    GLib.get_monotonic_time() + 1_000_000
                )
                self.deactivate_osk(ignore=False)
        except GLib.Error:
            self.set_screen_locked(False)
            self._startup_active_guard_until = (
                GLib.get_monotonic_time() + 1_000_000
            )
            self.deactivate_osk(ignore=False)

        try:
            self._screensaver_signal_id = connection.signal_subscribe(
                SCREENSAVER_NAME,
                SCREENSAVER_NAME,
                "ActiveChanged",
                SCREENSAVER_PATH,
                None,
                Gio.DBusSignalFlags.NONE,
                self.on_screensaver_active_changed,
                None,
            )
        except GLib.Error:
            self._screensaver_signal_id = None

        try:
            self._kwin_signal_id = connection.signal_subscribe(
                KWIN_NAME,
                KWIN_VIRTUAL_KEYBOARD_INTERFACE,
                "activeChanged",
                KWIN_VIRTUAL_KEYBOARD_PATH,
                None,
                Gio.DBusSignalFlags.NONE,
                self.on_kwin_virtual_keyboard_active_changed,
                None,
            )
        except GLib.Error:
            self._kwin_signal_id = None

        try:
            self._kde_layout_signal_id = connection.signal_subscribe(
                "org.kde.keyboard",
                "org.kde.KeyboardLayouts",
                "layoutChanged",
                "/Layouts",
                None,
                Gio.DBusSignalFlags.NONE,
                self.on_kde_layout_changed,
                None,
            )
        except GLib.Error:
            self._kde_layout_signal_id = None

        try:
            self._gnome_settings = Gio.Settings.new(
                "org.gnome.desktop.input-sources"
            )
            self._gnome_settings_signal_id = self._gnome_settings.connect(
                "changed::mru-sources", self.on_gnome_input_sources_changed
            )
        except Exception:
            self._gnome_settings = None
            self._gnome_settings_signal_id = None

        # A subscription is only trustworthy if the service it comes from
        # actually owns its bus name: signal_subscribe succeeds even when the
        # sender is absent, which would silently miss every language change.
        kde_signals = (
            self._kde_layout_signal_id is not None
            and self._dbus_name_has_owner(connection, "org.kde.keyboard")
        )
        gnome_signals = (
            self._gnome_settings_signal_id is not None
            and is_gnome_environment()
        )

        # Only skip the periodic poll when a change signal is known to work.
        self._language_signals_active = kde_signals or gnome_signals

    def _dbus_name_has_owner(self, connection, name):
        try:
            result = connection.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "NameHasOwner",
                GLib.Variant("(s)", (name,)),
                GLib.VariantType.new("(b)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return bool(result.unpack()[0])
        except GLib.Error:
            return False

    def on_gnome_input_sources_changed(self, settings, key):
        if self.window is None or not getattr(self.window, "auto_layout", False):
            return
        self.window.language_detector._detect_and_apply_language()

    def on_kde_layout_changed(
        self, connection, sender, path, interface, signal, parameters, user_data
    ):
        if self.window is None or not getattr(self.window, "auto_layout", False):
            return
        self.window.language_detector._detect_and_apply_language()

    def on_screensaver_active_changed(
        self, connection, sender, path, interface, signal, parameters, user_data
    ):
        self.set_screen_locked(bool(parameters.unpack()[0]))

    def on_kwin_virtual_keyboard_active_changed(
        self, connection, sender, path, interface, signal, parameters, user_data
    ):
        if self._ignoring_kwin_active():
            return
        if not self._screen_locked and not self._focus_following_enabled():
            return
        values = parameters.unpack()
        if values:
            self._apply_kwin_active(bool(values[0]))
            return
        # KWin 6.6 emits activeChanged without a payload.
        self._query_kwin_active(self.on_kwin_active_property)

    def _focus_following_enabled(self):
        window = getattr(self, "window", None)
        return bool(getattr(window, "auto_visibility_enabled", True))

    def _query_kwin_active(self, callback):
        connection = self._dbus_connection
        if connection is None:
            return
        connection.call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            "org.freedesktop.DBus.Properties",
            "Get",
            GLib.Variant("(ss)", (KWIN_VIRTUAL_KEYBOARD_INTERFACE, "active")),
            GLib.VariantType.new("(v)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            callback,
            None,
        )

    def on_kwin_active_property(self, connection, result, user_data):
        active = self._read_kwin_active_result(connection, result)
        if active is None:
            return
        self._apply_kwin_active(active)

    def _read_kwin_active_result(self, connection, result):
        try:
            value = connection.call_finish(result).unpack()[0]
        except (GLib.Error, ValueError, IndexError, AttributeError):
            return None
        # PyGObject unwraps a nested variant to its plain value when the
        # reply is unpacked, but older bindings may hand back a GLib.Variant.
        if isinstance(value, GLib.Variant):
            return bool(value.unpack())
        return bool(value)

    def _apply_kwin_active(self, active):
        if self._ignoring_kwin_active():
            return
        if self._screen_locked:
            if active:
                self.show_lockscreen_overlay()
            return
        if not self._focus_following_enabled():
            return
        if (
            not active
            and GLib.get_monotonic_time() < self._startup_active_guard_until
        ):
            return
        self.auto_show.handle_active(active)

    def refresh_auto_show(self):
        """Re-check KWin's focus state after startup or a setting change."""
        self.auto_show.cancel()
        if self._screen_locked or not self._focus_following_enabled():
            return
        self._query_kwin_active(self.on_refresh_auto_show_property)

    def on_refresh_auto_show_property(self, connection, result, user_data):
        if self._ignoring_kwin_active():
            return
        if not self._focus_following_enabled():
            return
        active = self._read_kwin_active_result(connection, result)
        if active:
            self.auto_show.handle_active(True)

    def _on_normal_window_shown(self, window):
        if not self.auto_show.applying:
            self.auto_show.cancel_hide()

    def _on_normal_window_hidden(self, window):
        if not self.auto_show.applying:
            self.auto_show.cancel_show()

    def _on_normal_window_mapped(self, window, event):
        self.auto_show.set_window_visible(True)
        if self.plasma_input_panel is not None:
            self.plasma_input_panel.show()
            self._sync_osk_active_for_visibility(True)
        return False

    def _on_normal_window_unmapped(self, window, event):
        self.auto_show.set_window_visible(False)
        if self.plasma_input_panel is not None:
            self.plasma_input_panel.hide()
            self._sync_osk_active_for_visibility(False)
        return False

    def _sync_osk_active_for_visibility(self, visible):
        """Keep KWin's active state in sync with the visible keyboard.

        The Plasma applet hides the keyboard by setting ``active=false``.  If
        the keyboard was visible while no text field was focused, active was
        already false and the click would otherwise be a no-op.
        """
        if self.plasma_input_panel is None:
            return
        self.set_osk_property("active", bool(visible), ignore=False)

    def _ignoring_kwin_active(self):
        return GLib.get_monotonic_time() < self._ignore_kwin_active_until

    def _ignore_kwin_active_for(self, microseconds):
        self._ignore_kwin_active_until = (
            GLib.get_monotonic_time() + microseconds
        )

    def set_screen_locked(self, locked):
        locked = bool(locked)
        if locked == self._screen_locked:
            if locked:
                self.show_lockscreen_overlay()
            return

        self._screen_locked = locked
        if locked:
            self.auto_show.cancel()
            if self.plasma_input_panel is not None:
                self.plasma_input_panel.hide()
            if self.window is not None:
                self._normal_visibility_before_lock = self.window.get_visible()
            else:
                self._normal_visibility_before_lock = False
            self.show_lockscreen_overlay()
            return

        self.hide_lockscreen_overlay()
        self.deactivate_osk()
        if self.window is not None:
            if self._normal_visibility_before_lock and not self.window.get_visible():
                self.show_normal_window(force=True)
            elif not self._normal_visibility_before_lock and self.window.get_visible():
                self.window.hide()
            if self.plasma_input_panel is not None and self.window.get_visible():
                self.plasma_input_panel.show()
                self._sync_osk_active_for_visibility(True)
        self.refresh_auto_show()

    def build_normal_window(self, backend=None, keyboard_settings=None):
        window = VirtualKeyboard(
            application=self,
            role="normal",
            backend=backend,
            keyboard_settings=keyboard_settings,
            panel_backend=self.panel_backend,
            dictionaries=self.dictionaries,
        )
        window.connect(
            "destroy", lambda w: w.settings_io.save_settings()
        )
        window.connect("destroy", self.on_window_destroy)
        window.connect("configure-event", window.on_resize)
        window.connect("show", self._on_normal_window_shown)
        window.connect("hide", self._on_normal_window_hidden)
        window.connect("map-event", self._on_normal_window_mapped)
        window.connect("unmap-event", self._on_normal_window_unmapped)
        if self.panel_backend is None:
            self.panel_backend = window.panel_mode.panel_backend
        return window

    def get_or_create_normal_window(self, backend=None, keyboard_settings=None):
        if self.window is None:
            self.window = self.build_normal_window(
                backend=backend,
                keyboard_settings=keyboard_settings,
            )
        return self.window

    def ensure_window(self):
        window = self.get_or_create_normal_window()
        if not window.panel_mode.is_docked:
            if window.width > 0 and window.height > 0:
                window.resize(window.width, window.height)
            if window.config_pos_x or window.config_pos_y:
                window.move(window.config_pos_x, window.config_pos_y)
        self.show_normal_window()
        return window

    def show_normal_window(self, force=False):
        if self._screen_locked:
            return
        window = self.get_or_create_normal_window()
        if window.panel_mode.is_docked:
            window.panel_mode.apply_dock_monitor_policy()
        window.show_all()
        if not window.panel_mode.is_docked:
            window.present()
        window.panel_mode.request_keep_above()
        if not force and window.start_minimized:
            window.hide()
            window.panel_mode.update_active_tracking(False)
        window.tray.update_tray_menu()

    def hide_normal_window_for_focus(self):
        window = self.window
        if window is None:
            return
        window.hide()
        window.panel_mode.update_active_tracking(False)
        window.tray.update_tray_menu()

    def rebuild_normal_window(self):
        """Recreate the normal window so a placement change takes effect.

        ``gtk_layer_init_for_window`` can only be called before a window is
        mapped, so switching between floating and docked mode needs a new
        top-level window. The input backend and the shared settings survive.

        The replacement is built *before* the old window is destroyed.
        Otherwise Gtk.Application can quit when the last window disappears,
        even though a new one is scheduled for the next idle iteration.
        """
        old = self.window
        if old is None or old.exiting:
            return
        was_visible = old.get_visible()
        backend = old.input.backend
        keyboard_settings = old.keyboard_settings
        old.settings_io.save_settings()
        old.tray.clear_tray_icon()

        window = self.build_normal_window(
            backend=backend,
            keyboard_settings=keyboard_settings,
        )
        self.window = window
        self._recreating_window = True
        try:
            old.hide()
            old.destroy()
        finally:
            self._recreating_window = False

        # The old window's destroy handler stopped the tracker shared by the
        # backend; the new window must restart it.
        window.panel_mode._active_tracking_started = False
        window.panel_mode.update_active_tracking()
        if was_visible and not self._screen_locked:
            self.show_normal_window(force=True)
        else:
            window.hide()
        window.tray.update_tray_menu()
        self.refresh_auto_show()

    def show_lockscreen_overlay(self):
        if not self._screen_locked:
            return
        state_window = self.get_or_create_normal_window()
        if self.lockscreen_window is None:
            self.lockscreen_window = VirtualKeyboard(
                application=self,
                role="lockscreen",
                backend=state_window.input.backend,
                plasma_overlay=self.plasma_overlay,
                on_lockscreen_close=self.on_lockscreen_close,
                keyboard_settings=state_window.keyboard_settings,
                dictionaries=self.dictionaries,
            )
            self.lockscreen_window.connect(
                "destroy", self.on_lockscreen_window_destroy
            )
        self.lockscreen_window.refresh_settings_ui()
        self.lockscreen_window.panel_mode.place_at_bottom_full_width(
            state_window.lockscreen_height
        )
        self.lockscreen_window.show_all()
        self.force_activate_osk()

    def hide_lockscreen_overlay(self):
        if self.lockscreen_window is not None:
            self.lockscreen_window.hide()
            self.lockscreen_window.theme.remove_css_provider()

    def on_lockscreen_close(self):
        if self.window is not None:
            self.window.settings_io.save_settings()
            self.window.exiting = True
            self.window.tray.clear_tray_icon()
            self.window.hide()
        lockscreen_window = self.lockscreen_window
        if lockscreen_window is not None:
            lockscreen_window.exiting = True
        self.hide_lockscreen_overlay()
        GLib.idle_add(self.finish_lockscreen_close, lockscreen_window)

    def finish_lockscreen_close(self, lockscreen_window):
        if lockscreen_window is not None:
            lockscreen_window.destroy()
        if self.window is not None:
            self.window.destroy()
        self.clear_osk_state_sync()
        self.quit()
        return False

    def on_lockscreen_window_destroy(self, window):
        if self.lockscreen_window is window:
            self.lockscreen_window = None

    def _send_osk_property(self, name, value):
        connection = self._dbus_connection
        if connection is None or not is_kde_environment():
            return False
        message = Gio.DBusMessage.new_method_call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            "org.freedesktop.DBus.Properties",
            "Set",
        )
        message.set_body(
            GLib.Variant(
                "(ssv)",
                (
                    KWIN_VIRTUAL_KEYBOARD_INTERFACE,
                    name,
                    GLib.Variant("b", value),
                ),
            )
        )
        try:
            connection.send_message(message, Gio.DBusSendMessageFlags.NONE)
            return True
        except GLib.Error:
            return False

    def clear_osk_state_sync(self):
        """Tell KWin that the on-screen keyboard is no longer active.

        Both ``active`` and ``enabled`` are cleared: leaving ``enabled`` set
        makes Plasma keep the input method toggled on, so the keyboard cannot
        be summoned again without first disabling it.

        The messages are only sent and flushed to the socket, never awaited.
        A synchronous call would deadlock: KWin handles ``enabled=false`` by
        terminating the viboard input-method process and waits for it to exit
        before it replies, while viboard would be waiting for that reply.
        """
        if self._osk_state_cleared:
            return
        connection = self._dbus_connection
        if connection is None or not is_kde_environment():
            return
        sent = self._send_osk_property("active", False)
        sent = self._send_osk_property("enabled", False) or sent
        if not sent:
            return
        try:
            connection.flush_sync(None)
        except GLib.Error:
            return
        self._osk_state_cleared = True

    def set_osk_property(self, name, value, ignore=True):
        connection = self._dbus_connection
        if connection is None:
            return
        if ignore and name == "active" and not value:
            self._ignore_kwin_active_for(2_000_000)
        connection.call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            "org.freedesktop.DBus.Properties",
            "Set",
            GLib.Variant(
                "(ssv)",
                (
                    KWIN_VIRTUAL_KEYBOARD_INTERFACE,
                    name,
                    GLib.Variant("b", value),
                ),
            ),
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            self.on_osk_property_done,
            None,
        )

    def on_osk_property_done(self, connection, result, user_data):
        try:
            connection.call_finish(result)
        except GLib.Error:
            pass

    def deactivate_osk(self, ignore=True):
        self.set_osk_property("active", False, ignore=ignore)

    def force_activate_osk(self):
        connection = self._dbus_connection
        if connection is None:
            return
        self._ignore_kwin_active_for(2_000_000)
        connection.call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            KWIN_VIRTUAL_KEYBOARD_INTERFACE,
            "forceActivate",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            self.on_force_activate_done,
            None,
        )

    def on_force_activate_done(self, connection, result, user_data):
        try:
            connection.call_finish(result)
        except GLib.Error:
            pass

    def do_activate(self):
        # The first activation honors "Start Minimized"; activating an
        # already-running instance is an explicit request to show the window.
        if self.window is None:
            self.ensure_window()
        else:
            self.show_normal_window(force=True)
        self.refresh_auto_show()

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        if args in (["--help"], ["-h"]):
            command_line.print_literal(USAGE)
            return 0

        if args == ["--toggle"]:
            if self.window is None:
                self.activate()
            else:
                self.window.tray.toggle_visibility()
            return 0

        if args == ["--enable-tray"]:
            window = self.get_or_create_normal_window()
            if not window.tray_icon_enabled:
                window.tray.set_tray_icon_enabled(True)
            elif window.tray.tray_icon is None:
                window.tray.create_tray_icon()
            window.tray.update_tray_menu()
            return 0

        if not args:
            self.activate()
            return 0

        command_line.printerr_literal(USAGE)
        return 1

    def on_window_destroy(self, window):
        if self.window is window:
            self.window = None
        if self._recreating_window:
            return
        self.auto_show.cancel()
        self.auto_show.set_window_visible(False)
        self.quit()


def main(argv=None):
    install_kwin_rule_if_needed()
    app = ViboardApplication()
    try:
        return app.run(argv or sys.argv)
    finally:
        # Safety net for exits that bypass Gtk.Application's shutdown (for
        # example an unhandled exception or KeyboardInterrupt in the loop).
        app.clear_osk_state_sync()
