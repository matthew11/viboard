import logging
import signal
import sys

from .auto_show import AutoShowController
from .constants import APP_DISPLAY_NAME, APP_ID
from .dictionary.dictionaries import DictionaryService
from .gtk import Gio, GLib, Gtk
from .logging_setup import configure_logging
from .platform.desktop import DesktopCallbacks, create_desktop_backend
from .ui.window import VirtualKeyboard

logger = logging.getLogger(__name__)

USAGE = f"""Usage: viboard [OPTION]

Options:
  --toggle        Toggle the {APP_DISPLAY_NAME} window show/hide status
  --enable-tray   Enable the system tray icon (failsafe)
  --help          Show this help message
"""


class ViboardApplication(Gio.Application):
    """Application lifecycle with GApplication's single-instance D-Bus support.

    Deliberately not a Gtk.Application: GTK3's GtkApplication startup
    synchronously probes the org.freedesktop.portal.Desktop Inhibit portal when
    no GNOME/Xfce session manager owns its bus name, which blocks startup until
    portal D-Bus activation times out. Viboard only needs Gio.Application's
    unique-name and command-line forwarding behavior.
    """

    # Defaults for uninitialized instances (for example lightweight test
    # doubles built via __new__). __init__ assigns the same values.
    window = None
    lockscreen_window = None
    settings_ui = None
    panel_backend = None
    _viboard_held = False
    _control_server = None
    _screen_keyboard_visible = False
    _last_configure_signature = None
    _screen_locked = False

    def __init__(self, desktop=None):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.desktop = desktop or create_desktop_backend()
        self.window = None
        self.lockscreen_window = None
        self.settings_ui = None
        self.panel_backend = None
        self._recreating_window = False
        self._screen_locked = False
        self._normal_visibility_before_lock = False
        self._language_poll_id = None
        self._startup_active_guard_until = 0
        self._last_configure_signature = None
        self._viboard_held = False
        self._control_server = None
        self._screen_keyboard_visible = False
        self.auto_show = AutoShowController(self)
        self.dictionaries = DictionaryService()

    def _hold_for_lifetime(self):
        """Keep the GApplication main loop alive until an explicit quit.

        Unlike Gtk.Application, Gio.Application does not hold itself for
        top-level windows, and Viboard intentionally stays resident while its
        window is hidden (tray/autostart lifecycle).
        """
        if self._viboard_held:
            return
        self.hold()
        self._viboard_held = True

    @property
    def screen_locked(self):
        return self._screen_locked

    def do_startup(self):
        GLib.set_prgname(APP_ID)
        GLib.set_application_name(APP_DISPLAY_NAME)
        initialized, _argv = Gtk.init_check([])
        if not initialized:
            raise RuntimeError(
                f"{APP_DISPLAY_NAME} could not initialize GTK; "
                "is a graphical display available?"
            )
        Gio.Application.do_startup(self)
        self._install_unix_signal_handlers()
        self.desktop.start(
            DesktopCallbacks(
                on_focus_changed=self._on_focus_changed,
                on_screen_locked_changed=self.set_screen_locked,
                on_layout_changed=self._on_layout_changed,
                on_capabilities_changed=self._on_capabilities_changed,
                on_screen_keyboard_changed=self._on_screen_keyboard_changed,
            )
        )
        if self.desktop.name == "gnome":
            try:
                from .platform.gnome_control import GnomeControlServer

                self._control_server = GnomeControlServer(self)
                self._control_server.start()
            except Exception:
                logger.debug("Recovered from error in ViboardApplication.do_startup", exc_info=True)
                self._control_server = None
        if not self._screen_locked:
            self._startup_active_guard_until = (
                GLib.get_monotonic_time() + 1_000_000
            )
        if not self.desktop.supports_layout_signals():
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
        # clear the desktop keyboard state before the process exits.
        self.quit()
        return GLib.SOURCE_REMOVE

    def _poll_language(self, _user_data=None):
        if self.window is None:
            return True
        if self.window.auto_layout:
            self.window.language_detector._detect_and_apply_language()
        return True

    def do_shutdown(self):
        self.auto_show.cancel()
        self.auto_show.set_window_visible(False)
        window = self.window
        if window is not None:
            try:
                window.settings_io.save_settings()
            except Exception:
                logger.warning(
                    "Could not save settings during shutdown",
                    exc_info=True,
                )
        settings_ui = self.settings_ui
        if settings_ui is not None:
            settings_ui.dispose()
        self.dictionaries.dispose()
        control_server = self._control_server
        self._control_server = None
        if control_server is not None:
            try:
                control_server.shutdown()
            except Exception:
                logger.debug(
                    "GNOME control server shutdown failed", exc_info=True
                )
        if self._language_poll_id is not None:
            GLib.source_remove(self._language_poll_id)
            self._language_poll_id = None
        if self.panel_backend is not None:
            try:
                self.panel_backend.stop_active_tracking()
            except Exception:
                logger.debug(
                    "Could not stop panel active tracking", exc_info=True
                )
            try:
                self.panel_backend.close()
            except Exception:
                logger.debug("Could not close panel backend", exc_info=True)
        self.desktop.shutdown()
        Gio.Application.do_shutdown(self)

    def _on_layout_changed(self):
        if self.window is None or not self.window.auto_layout:
            return
        self.window.language_detector._detect_and_apply_language()

    def _refresh_panel_backend(self, window):
        """Swap the panel backend when extension capabilities change."""
        panel_mode = window.panel_mode
        new_backend = self.desktop.create_panel_backend()
        old_backend = panel_mode.panel_backend
        if old_backend is not None and type(old_backend) is type(new_backend):
            self.panel_backend = old_backend
            return
        if panel_mode.is_docked:
            panel_mode.release_dock()
        self.panel_backend = new_backend
        panel_mode.panel_backend = new_backend
        panel_mode.setup_panel_mode()

    def _on_capabilities_changed(self):
        self.auto_show.cancel()
        window = self.window
        if window is None:
            return
        window.header_ui.sync_capability_controls()
        window.settings_ui.sync_capability_controls()
        self._refresh_panel_backend(window)
        self._sync_shell_indicator(window)
        self.desktop.set_keyboard_visible(window.get_visible())
        self.refresh_auto_show()

    def _on_focus_changed(self, active):
        self._apply_focus_active(active)

    def _on_screen_keyboard_changed(self, visible):
        visible = bool(visible)
        if visible == self._screen_keyboard_visible:
            return
        self._screen_keyboard_visible = visible
        if visible:
            self.auto_show.cancel()
            if not self._screen_locked:
                window = self.window
                if window is not None and window.get_visible():
                    self.hide_normal_window_for_focus()
            return
        if not self._screen_locked:
            self.refresh_auto_show()

    def _sync_shell_indicator(self, window=None):
        window = window if window is not None else self.window
        if window is None:
            return
        if not self.desktop.capabilities.shell_indicator:
            return
        try:
            self.desktop.set_shell_indicator_visible(
                bool(window.gnome_indicator_enabled)
            )
        except Exception:
            logger.debug(
                "Could not sync shell indicator visibility", exc_info=True
            )

    def _focus_following_enabled(self):
        if self._screen_keyboard_visible:
            return False
        if self.window is None:
            return True
        return bool(self.window.auto_visibility_enabled)

    def _apply_focus_active(self, active):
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
        """Re-check the desktop focus state after startup or a setting change."""
        self.auto_show.cancel()
        if self._screen_locked or not self._focus_following_enabled():
            return
        if not self.desktop.capabilities.focus_reporting:
            return
        self.desktop.refresh_focus_state(self._on_refreshed_focus)

    def _on_refreshed_focus(self, active):
        if self._screen_locked or not self._focus_following_enabled():
            return
        if active:
            self.auto_show.handle_active(True)

    def _is_current_normal_window(self, window):
        return self.window is None or window is self.window

    def _on_normal_window_shown(self, window):
        if not self._is_current_normal_window(window):
            return
        self._last_configure_signature = None
        if not self.auto_show.applying:
            self.auto_show.cancel_hide()

    def _on_normal_window_hidden(self, window):
        if not self._is_current_normal_window(window):
            return
        self._last_configure_signature = None
        if not self.auto_show.applying:
            self.auto_show.cancel_show()

    def _on_normal_window_mapped(self, window, event):
        if not self._is_current_normal_window(window):
            return False
        self._last_configure_signature = None
        self.auto_show.set_window_visible(True)
        self.desktop.set_keyboard_visible(True)
        return False

    def _on_normal_window_unmapped(self, window, event):
        if not self._is_current_normal_window(window):
            return False
        self._last_configure_signature = None
        self.auto_show.set_window_visible(False)
        self.desktop.set_keyboard_visible(False)
        return False

    def _on_normal_window_configure(self, window, event):
        if not self._is_current_normal_window(window):
            return False
        if not window.get_visible() or not window.get_mapped():
            self._last_configure_signature = None
            return False
        signature = (
            window.pos_x,
            window.pos_y,
            window.width,
            window.height,
        )
        previous = self._last_configure_signature
        self._last_configure_signature = signature
        if previous is not None and signature != previous:
            # Moving/resizing our own window is direct user interaction and
            # can transiently clear text focus on some compositors.
            self.auto_show.notify_own_activity()
        return False

    def set_screen_locked(self, locked):
        locked = bool(locked)
        if self.window is not None:
            self.window.appearance_ui.clear_profile_override()
        if locked == self._screen_locked:
            if locked:
                self.show_lockscreen_overlay()
            return

        self._screen_locked = locked
        if locked:
            self.auto_show.cancel()
            self.desktop.set_keyboard_visible(False)
            if self.window is not None:
                self._normal_visibility_before_lock = self.window.get_visible()
            else:
                self._normal_visibility_before_lock = False
            self.show_lockscreen_overlay()
            return

        self.hide_lockscreen_overlay()
        self.desktop.deactivate_keyboard()
        if self.window is not None:
            if self._normal_visibility_before_lock and not self.window.get_visible():
                self.show_normal_window(force=True)
            elif not self._normal_visibility_before_lock and self.window.get_visible():
                self.window.hide()
            if self.window.get_visible():
                self.desktop.set_keyboard_visible(True)
        self.refresh_auto_show()

    def build_normal_window(self, backend=None, keyboard_settings=None):
        if self.panel_backend is None:
            self.panel_backend = self.desktop.create_panel_backend()
        shared_settings_ui = getattr(self, "settings_ui", None)
        window = VirtualKeyboard(
            application=self,
            role="normal",
            backend=backend,
            keyboard_settings=keyboard_settings,
            panel_backend=self.panel_backend,
            dictionaries=self.dictionaries,
            desktop_backend=self.desktop,
            settings_ui=shared_settings_ui,
        )
        if shared_settings_ui is None:
            self.settings_ui = window.settings_ui
        window.connect(
            "destroy", lambda w: w.settings_io.save_settings()
        )
        window.connect("destroy", self.on_window_destroy)
        window.connect("configure-event", window.on_resize)
        window.connect(
            "configure-event", self._on_normal_window_configure
        )
        window.connect("show", self._on_normal_window_shown)
        window.connect("hide", self._on_normal_window_hidden)
        window.connect("map-event", self._on_normal_window_mapped)
        window.connect("unmap-event", self._on_normal_window_unmapped)
        self._sync_shell_indicator(window)
        return window

    def get_or_create_normal_window(self, backend=None, keyboard_settings=None):
        if self.window is None:
            self.window = self.build_normal_window(
                backend=backend,
                keyboard_settings=keyboard_settings,
            )
        return self.window

    def restore_floating_window_geometry(self, window):
        """Restore saved floating size and position on a mapped/rebuilt window."""
        if window is None or window.panel_mode.is_docked:
            return False
        changed = False
        if window.width > 0 and window.height > 0:
            window.resize(window.width, window.height)
            changed = True
        position_saved = bool(
            window.position_saved
            or window.config_pos_x
            or window.config_pos_y
        )
        if position_saved:
            window.move(window.config_pos_x, window.config_pos_y)
            changed = True
        return changed

    def ensure_window(self):
        window = self.get_or_create_normal_window()
        self.restore_floating_window_geometry(window)
        self.show_normal_window()
        return window

    def show_normal_window(self, force=False):
        if self._screen_locked:
            return
        window = self.get_or_create_normal_window()
        if window.panel_mode.is_docked:
            window.panel_mode.apply_dock_monitor_policy()
        else:
            # Mapping a hidden top-level window again may let the window
            # manager fall back to stale placement hints (often 0, 0 on
            # GNOME/XWayland). Re-apply the saved floating geometry on every
            # show, not only after a rebuild.
            self.restore_floating_window_geometry(window)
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

    def _control_show(self):
        if self._screen_locked:
            return False
        window = self.get_or_create_normal_window()
        if not window.get_visible():
            self.show_normal_window(force=True)
        else:
            window.present()
        return bool(window.get_visible())

    def _control_hide(self):
        window = self.window
        if window is None or not window.get_visible():
            return True
        self.hide_normal_window_for_focus()
        return True

    def _control_toggle(self):
        window = self.window
        if window is not None and window.get_visible():
            return self._control_hide()
        return self._control_show()

    def _control_open_settings(self):
        window = self.window
        if window is None:
            window = self.ensure_window()
        window.settings_ui.open_settings_dialog()
        return True

    def _control_quit(self):
        GLib.idle_add(self._quit_from_control)
        return True

    def _quit_from_control(self):
        window = self.window
        if window is not None:
            try:
                window.tray.on_tray_quit(None)
                return False
            except Exception:
                logger.debug("Tray quit failed", exc_info=True)
        self.quit()
        return False

    def _control_visible(self):
        window = self.window
        return bool(window is not None and window.get_visible())

    def rebuild_normal_window(
        self,
        profile_override=None,
        preview_original_mode=None,
        force_show=False,
    ):
        """Recreate the normal window so a placement change takes effect.

        ``gtk_layer_init_for_window`` can only be called before a window is
        mapped, so switching between floating and docked mode needs a new
        top-level window. The input backend and the shared settings survive.

        The replacement is built *before* the old window is destroyed so
        window-dependent state never observes a transient moment with no
        normal window.
        """
        old = self.window
        if old is None or old.exiting:
            return
        was_visible = old.get_visible()
        backend = old.input.backend
        keyboard_settings = old.keyboard_settings
        old.settings_io.save_settings()
        old.tray.clear_tray_icon()
        try:
            old.panel_mode.release_dock()
        except Exception:
            logger.debug(
                "Could not release dock on window rebuild", exc_info=True
            )

        window = self.build_normal_window(
            backend=backend,
            keyboard_settings=keyboard_settings,
        )
        if profile_override is not None:
            window.appearance_profile_override = profile_override
            window.appearance_preview_original_mode = preview_original_mode
            window.appearance_ui.apply_active_profile(sync_controls=False)
        self.window = window
        self._recreating_window = True
        try:
            old._suppress_hide_preview_cleanup = True
            old.hide()
            old.destroy()
        finally:
            self._recreating_window = False

        # The old window's destroy handler stopped the tracker shared by the
        # backend; the new window must restart it.
        window.panel_mode._active_tracking_started = False
        window.panel_mode.update_active_tracking()
        self.restore_floating_window_geometry(window)
        settings_ui = getattr(self, "settings_ui", None)
        if settings_ui is not None and hasattr(settings_ui, "rebind_host"):
            settings_ui.rebind_host(window)
        if (force_show or was_visible) and not self._screen_locked:
            self.show_normal_window(force=True)
        else:
            window.hide()
        window.tray.update_tray_menu()
        self.refresh_auto_show()

    def show_lockscreen_overlay(self):
        if not self._screen_locked:
            return
        if not self.desktop.capabilities.lockscreen_overlay:
            return
        state_window = self.get_or_create_normal_window()
        if self.lockscreen_window is None:
            self.lockscreen_window = VirtualKeyboard(
                application=self,
                role="lockscreen",
                backend=state_window.input.backend,
                on_lockscreen_close=self.on_lockscreen_close,
                keyboard_settings=state_window.keyboard_settings,
                dictionaries=self.dictionaries,
                desktop_backend=self.desktop,
                settings_ui=getattr(self, "settings_ui", None),
            )
            self.lockscreen_window.connect(
                "destroy", self.on_lockscreen_window_destroy
            )
            self.desktop.attach_lockscreen_window(self.lockscreen_window)
        self.lockscreen_window.refresh_settings_ui()
        self.lockscreen_window.panel_mode.place_at_bottom_full_width(
            state_window.lockscreen_height
        )
        self.lockscreen_window.show_all()
        self.desktop.force_activate_keyboard()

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
        self.desktop.clear_keyboard_state_sync()
        self.quit()
        return False

    def on_lockscreen_window_destroy(self, window):
        if self.lockscreen_window is window:
            self.lockscreen_window = None

    def do_activate(self):
        # The first activation honors "Start Minimized"; activating an
        # already-running instance is an explicit request to show the window.
        self._hold_for_lifetime()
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
            self._hold_for_lifetime()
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
    configure_logging()
    desktop = create_desktop_backend()
    desktop.install_support_script(force=False)
    app = ViboardApplication(desktop=desktop)
    try:
        return app.run(argv or sys.argv)
    finally:
        # Safety net for exits that bypass GApplication's shutdown (for
        # example an unhandled exception or KeyboardInterrupt in the loop).
        desktop.clear_keyboard_state_sync()
