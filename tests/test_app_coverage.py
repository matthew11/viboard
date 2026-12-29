"""Coverage for application facade properties, startup and CLI dispatch."""

from types import SimpleNamespace

from viboard.app import USAGE, ViboardApplication, main
from viboard.gtk import GLib


class FakeLifecycle:
    def __init__(self):
        self.window = None
        self.lockscreen_window = None
        self.settings_ui = None
        self.panel_backend = None
        self.auto_show = "auto"
        self.screen_locked = False
        self.calls = []

    def on_focus_changed(self, active):
        self.calls.append(("focus", active))

    def set_screen_locked(self, locked):
        self.calls.append(("locked", locked))

    def on_layout_changed(self):
        self.calls.append("layout")

    def on_capabilities_changed(self):
        self.calls.append("capabilities")

    def on_screen_keyboard_changed(self, visible):
        self.calls.append(("osk", visible))

    def arm_startup_active_guard(self):
        self.calls.append("guard")

    def start_language_poll(self):
        self.calls.append("poll")

    def rebuild_normal_window(self, **kwargs):
        self.calls.append(("rebuild", kwargs))

    def show_normal_window(self, force=False):
        self.calls.append(("show", force))

    def refresh_auto_show(self):
        self.calls.append("refresh")

    def hide_normal_window_for_focus(self):
        self.calls.append("hide_focus")

    def on_window_destroy(self, window):
        self.calls.append(("window_destroy", window))

    def shutdown(self, extra_cleanup=None):
        self.calls.append("shutdown")
        if extra_cleanup is not None:
            extra_cleanup()


class FakeDesktop:
    name = "generic"

    def __init__(self):
        self.calls = []

    def start(self, callbacks):
        self.calls.append(callbacks)

    def supports_layout_signals(self):
        return False

    def install_support_script(self, force=False):
        self.calls.append(("install", force))

    def clear_keyboard_state_sync(self):
        self.calls.append("clear_state")

    def shutdown(self):
        self.calls.append("desktop_shutdown")


def make_app():
    desktop = FakeDesktop()
    lifecycle = FakeLifecycle()
    return ViboardApplication(desktop=desktop, lifecycle=lifecycle), desktop, lifecycle


def test_application_facade_properties_and_delegates():
    app, _desktop, lifecycle = make_app()
    window = object()
    lockscreen = object()
    settings = object()
    panel = object()
    app.window = window
    app.lockscreen_window = lockscreen
    app.settings_ui = settings
    app.panel_backend = panel
    assert app.window is window
    assert app.lockscreen_window is lockscreen
    assert app.settings_ui is settings
    assert app.panel_backend is panel
    assert app.auto_show == "auto"
    assert app.screen_locked is False

    app.rebuild_normal_window(
        profile_override="p", preview_original_mode="m", force_show=True
    )
    app.show_normal_window(force=True)
    app.refresh_auto_show()
    app.hide_normal_window_for_focus()
    app.on_window_destroy(window)
    assert ("rebuild", {"profile_override": "p", "preview_original_mode": "m", "force_show": True}) in lifecycle.calls
    assert ("show", True) in lifecycle.calls
    assert "refresh" in lifecycle.calls
    assert "hide_focus" in lifecycle.calls
    assert ("window_destroy", window) in lifecycle.calls

    held = []
    app.hold = lambda: held.append(True)
    app._hold_for_lifetime()
    app._hold_for_lifetime()
    assert held == [True]


def test_application_startup_configures_desktop_and_handlers():
    app, desktop, lifecycle = make_app()
    app.do_startup()

    assert lifecycle.calls[:2] == ["guard", "poll"]
    assert len(desktop.calls) == 1
    callbacks = desktop.calls[0]
    callbacks.on_focus_changed(True)
    callbacks.on_screen_locked_changed(False)
    callbacks.on_layout_changed()
    callbacks.on_capabilities_changed()
    callbacks.on_screen_keyboard_changed(True)
    assert ("focus", True) in lifecycle.calls
    assert ("locked", False) in lifecycle.calls
    assert "layout" in lifecycle.calls
    assert "capabilities" in lifecycle.calls
    assert ("osk", True) in lifecycle.calls


def test_shutdown_control_server_and_signal_errors(monkeypatch):
    app, _desktop, _lifecycle = make_app()
    events = []

    class Server:
        def shutdown(self):
            events.append("shutdown")

    app._control_server = Server()
    app._shutdown_control_server()
    assert events == ["shutdown"]
    assert app._control_server is None
    app._shutdown_control_server()

    class FailingServer:
        def shutdown(self):
            raise RuntimeError("control failed")

    app._control_server = FailingServer()
    app._shutdown_control_server()

    monkeypatch.setattr(
        GLib,
        "unix_signal_add",
        lambda *args: (_ for _ in ()).throw(AttributeError("missing")),
    )
    app._install_unix_signal_handlers()


def test_command_line_dispatch_branches():
    app, _desktop, _lifecycle = make_app()

    class CommandLine:
        def __init__(self, args):
            self.args = args
            self.printed = []
            self.errors = []

        def get_arguments(self):
            return ["viboard", *self.args]

        def print_literal(self, text):
            self.printed.append(text)

        def printerr_literal(self, text):
            self.errors.append(text)

    help_cmd = CommandLine(["--help"])
    assert app.do_command_line(help_cmd) == 0
    assert help_cmd.printed == [USAGE]

    activated = []
    app.activate = lambda: activated.append(True)
    assert app.do_command_line(CommandLine(["--toggle"])) == 0
    assert activated == [True]

    toggles = []
    app.window = SimpleNamespace(
        tray=SimpleNamespace(toggle_visibility=lambda: toggles.append(True))
    )
    assert app.do_command_line(CommandLine(["--toggle"])) == 0
    assert toggles == [True]

    assert app.do_command_line(CommandLine([])) == 0
    bad = CommandLine(["--unknown"])
    assert app.do_command_line(bad) == 1
    assert bad.errors == [USAGE]

    enabled = []
    app._hold_for_lifetime = lambda: None
    app.lifecycle.enable_tray = lambda: enabled.append(True)
    assert app.do_command_line(CommandLine(["--enable-tray"])) == 0
    assert enabled == [True]


def test_main_runs_app_and_clears_keyboard_state(monkeypatch):
    import viboard.app as app_module

    desktop = FakeDesktop()
    events = []

    class FakeApp:
        def __init__(self, desktop=None):
            events.append(("init", desktop))

        def run(self, argv):
            events.append(("run", argv))
            return 7

    monkeypatch.setattr(app_module, "configure_logging", lambda: events.append("log"))
    monkeypatch.setattr(app_module, "create_desktop_backend", lambda: desktop)
    monkeypatch.setattr(app_module, "ViboardApplication", FakeApp)

    assert main(["viboard", "--help"]) == 7
    assert ("install", False) in desktop.calls
    assert desktop.calls[-1] == "clear_state"
    assert ("run", ["viboard", "--help"]) in events
