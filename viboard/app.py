import logging
import signal
import sys
from typing import Any

from .app_lifecycle import ApplicationLifecycle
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

    def __init__(self, desktop: Any = None, lifecycle: Any = None) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.desktop: Any  =  desktop or create_desktop_backend()
        self._viboard_held: bool = False
        self._control_server: Any  =  None
        if lifecycle is None:
            lifecycle = ApplicationLifecycle(
                desktop=self.desktop,
                window_factory=lambda **kwargs: VirtualKeyboard(
                    application=self, **kwargs
                ),
                dictionaries=DictionaryService(),
                quit_app=self.quit,
            )
        self.lifecycle = lifecycle

    @property
    def window(self) -> Any:
        return self.lifecycle.window

    @window.setter
    def window(self, value: Any) -> None:
        self.lifecycle.window = value

    @property
    def lockscreen_window(self) -> Any:
        return self.lifecycle.lockscreen_window

    @lockscreen_window.setter
    def lockscreen_window(self, value: Any) -> None:
        self.lifecycle.lockscreen_window = value

    @property
    def settings_ui(self) -> Any:
        return self.lifecycle.settings_ui

    @settings_ui.setter
    def settings_ui(self, value: Any) -> None:
        self.lifecycle.settings_ui = value

    @property
    def panel_backend(self) -> Any:
        return self.lifecycle.panel_backend

    @panel_backend.setter
    def panel_backend(self, value: Any) -> None:
        self.lifecycle.panel_backend = value

    @property
    def auto_show(self) -> Any:
        return self.lifecycle.auto_show

    @property
    def screen_locked(self) -> Any:
        return self.lifecycle.screen_locked

    def _hold_for_lifetime(self) -> None:
        """Keep the GApplication main loop alive until an explicit quit.

        Unlike Gtk.Application, Gio.Application does not hold itself for
        top-level windows, and Viboard intentionally stays resident while its
        window is hidden (tray/autostart lifecycle).
        """
        if self._viboard_held:
            return
        self.hold()
        self._viboard_held = True

    def do_startup(self) -> None:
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
        lifecycle = self.lifecycle
        self.desktop.start(
            DesktopCallbacks(
                on_focus_changed=lifecycle.on_focus_changed,
                on_screen_locked_changed=lifecycle.set_screen_locked,
                on_layout_changed=lifecycle.on_layout_changed,
                on_capabilities_changed=lifecycle.on_capabilities_changed,
                on_screen_keyboard_changed=lifecycle.on_screen_keyboard_changed,
            )
        )
        if self.desktop.name == "gnome":
            try:
                from .platform.gnome_control import GnomeControlServer

                self._control_server = GnomeControlServer(self)
                self._control_server.start()
            except Exception:
                logger.debug(
                    "Recovered from error in ViboardApplication.do_startup",
                    exc_info=True,
                )
                self._control_server = None
        lifecycle.arm_startup_active_guard()
        if not self.desktop.supports_layout_signals():
            # No reliable change signal was available: fall back to a periodic
            # (non-blocking) check instead of missing language switches.
            lifecycle.start_language_poll()

    def _install_unix_signal_handlers(self) -> None:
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

    def _on_unix_signal(self, _user_data: Any = None) -> Any:
        # Turn termination signals into a regular quit so do_shutdown() can
        # clear the desktop keyboard state before the process exits.
        self.quit()
        return GLib.SOURCE_REMOVE

    def do_shutdown(self) -> None:
        self.lifecycle.shutdown(extra_cleanup=self._shutdown_control_server)
        Gio.Application.do_shutdown(self)

    def _shutdown_control_server(self) -> None:
        control_server = self._control_server
        self._control_server = None
        if control_server is not None:
            try:
                control_server.shutdown()
            except Exception:
                logger.debug(
                    "GNOME control server shutdown failed", exc_info=True
                )

    def rebuild_normal_window(
        self,
        profile_override: Any = None,
        preview_original_mode: Any = None,
        force_show: Any = False,
    ) -> None:
        self.lifecycle.rebuild_normal_window(
            profile_override=profile_override,
            preview_original_mode=preview_original_mode,
            force_show=force_show,
        )

    def show_normal_window(self, force: Any = False) -> None:
        self.lifecycle.show_normal_window(force=force)

    def refresh_auto_show(self) -> None:
        self.lifecycle.refresh_auto_show()

    def hide_normal_window_for_focus(self) -> None:
        self.lifecycle.hide_normal_window_for_focus()

    def _control_show(self) -> Any:
        return self.lifecycle.control_show()

    def _control_hide(self) -> Any:
        return self.lifecycle.control_hide()

    def _control_toggle(self) -> Any:
        return self.lifecycle.control_toggle()

    def _control_open_settings(self) -> Any:
        return self.lifecycle.control_open_settings()

    def _control_quit(self) -> Any:
        return self.lifecycle.control_quit()

    def _control_visible(self) -> Any:
        return self.lifecycle.control_visible()

    def do_activate(self) -> None:
        # The first activation honors "Start Minimized"; activating an
        # already-running instance is an explicit request to show the window.
        self._hold_for_lifetime()
        self.lifecycle.activate()

    def do_command_line(self, command_line: Any) -> Any:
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
            self.lifecycle.enable_tray()
            return 0

        if not args:
            self.activate()
            return 0

        command_line.printerr_literal(USAGE)
        return 1

    def on_window_destroy(self, window: Any) -> None:
        self.lifecycle.on_window_destroy(window)


def main(argv: Any = None) -> Any:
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
