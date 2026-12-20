"""Tests for the application lifecycle and activation behavior."""

from viboard.app import ViboardApplication


def make_app():
    app = ViboardApplication.__new__(ViboardApplication)
    # These tests exercise Python lifecycle methods on an uninitialized
    # GObject wrapper; skip the real GApplication hold call.
    app._viboard_held = True
    return app


def test_first_activation_creates_the_window():
    app = make_app()
    app.window = None
    calls = []
    app.ensure_window = lambda: calls.append("ensure")
    app.refresh_auto_show = lambda: calls.append("refresh")

    ViboardApplication.do_activate(app)

    assert calls == ["ensure", "refresh"]


def test_reactivating_an_existing_window_forces_it_visible():
    app = make_app()
    app.window = object()
    calls = []
    app.show_normal_window = lambda force=False: calls.append(("show", force))
    app.refresh_auto_show = lambda: calls.append("refresh")

    ViboardApplication.do_activate(app)

    assert calls == [("show", True), "refresh"]


def test_start_minimized_hides_even_without_a_tray_icon(keyboard):
    app = make_app()
    app.window = keyboard
    app._screen_locked = False
    app.plasma_input_panel = None
    app.panel_backend = None
    app.get_or_create_normal_window = lambda: keyboard
    keyboard.start_minimized = True
    keyboard.tray.tray_icon = None

    ViboardApplication.show_normal_window(app)

    assert keyboard.get_visible() is False

    ViboardApplication.show_normal_window(app, force=True)

    assert keyboard.get_visible() is True


class FakeCommandLine:
    def __init__(self, args):
        self.args = args
        self.printed = []

    def get_arguments(self):
        return ["viboard", *self.args]

    def print_literal(self, text):
        self.printed.append(text)

    def printerr_literal(self, text):
        self.printed.append(text)


def test_enable_tray_command_enables_the_tray_icon():
    app = make_app()
    calls = []

    class FakeTray:
        def set_tray_icon_enabled(self, enabled):
            calls.append(("enable", enabled))

        def update_tray_menu(self):
            calls.append("menu")

    class FakeWindow:
        tray = FakeTray()
        tray_icon_enabled = False

    app.window = None
    app.get_or_create_normal_window = lambda: FakeWindow()
    command_line = FakeCommandLine(["--enable-tray"])

    assert ViboardApplication.do_command_line(app, command_line) == 0
    assert calls == [("enable", True), "menu"]


def test_enable_tray_recreates_a_missing_icon():
    app = make_app()
    calls = []

    class FakeTray:
        tray_icon = None

        def set_tray_icon_enabled(self, enabled):
            calls.append(("enable", enabled))

        def create_tray_icon(self):
            calls.append("create")

        def update_tray_menu(self):
            calls.append("menu")

    class FakeWindow:
        tray = FakeTray()
        tray_icon_enabled = True

    app.window = None
    app.get_or_create_normal_window = lambda: FakeWindow()
    command_line = FakeCommandLine(["--enable-tray"])

    assert ViboardApplication.do_command_line(app, command_line) == 0
    assert calls == ["create", "menu"]

def test_application_avoids_gtk_application_portal_startup():
    from viboard.gtk import Gio, Gtk

    assert issubclass(ViboardApplication, Gio.Application)
    assert not issubclass(ViboardApplication, Gtk.Application)


def test_window_keeps_non_gtk_application_reference(make_keyboard):
    application = object()
    keyboard = make_keyboard(application=application)

    assert keyboard.get_application() is application

def test_activation_holds_gio_application_for_lifetime(monkeypatch):
    app = ViboardApplication.__new__(ViboardApplication)
    app._viboard_held = False
    app.window = None
    holds = []
    app.hold = lambda: holds.append("hold")
    app.ensure_window = lambda: holds.append("ensure")
    app.refresh_auto_show = lambda: holds.append("refresh")

    ViboardApplication.do_activate(app)
    ViboardApplication.do_activate(app)

    assert holds == ["hold", "ensure", "refresh", "ensure", "refresh"]
