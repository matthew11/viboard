"""Tests for the application lifecycle and activation behavior."""

from types import SimpleNamespace

from viboard.app import ViboardApplication
from viboard.app_lifecycle import ApplicationLifecycle


def make_lifecycle(desktop=None, auto_show=None, **kwargs):
    if desktop is None:
        desktop = SimpleNamespace(
            capabilities=SimpleNamespace(focus_reporting=False)
        )
    if auto_show is None:
        auto_show = SimpleNamespace(
            applying=False,
            cancel=lambda: None,
            cancel_hide=lambda: None,
            cancel_show=lambda: None,
            set_window_visible=lambda visible: None,
        )
    kwargs.setdefault("window_factory", lambda **kwargs: None)
    return ApplicationLifecycle(
        desktop=desktop,
        auto_show=auto_show,
        **kwargs,
    )


def test_first_activation_creates_the_window():
    lifecycle = make_lifecycle()
    calls = []
    lifecycle.ensure_window = lambda: calls.append("ensure")
    lifecycle.refresh_auto_show = lambda: calls.append("refresh")

    lifecycle.activate()

    assert calls == ["ensure", "refresh"]


def test_reactivating_an_existing_window_forces_it_visible():
    lifecycle = make_lifecycle()
    lifecycle.window = object()
    calls = []
    lifecycle.show_normal_window = lambda force=False: calls.append(
        ("show", force)
    )
    lifecycle.refresh_auto_show = lambda: calls.append("refresh")

    lifecycle.activate()

    assert calls == [("show", True), "refresh"]


def test_start_minimized_hides_even_without_a_tray_icon(keyboard):
    lifecycle = make_lifecycle(desktop=keyboard.desktop)
    lifecycle.window = keyboard
    lifecycle.get_or_create_normal_window = lambda: keyboard
    keyboard.start_minimized = True
    keyboard.tray.tray_icon = None

    lifecycle.show_normal_window()

    assert keyboard.get_visible() is False

    lifecycle.show_normal_window(force=True)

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


def test_enable_tray_enables_or_recreates_the_icon():
    scenarios = [
        (False, [("enable", True), "menu"]),
        (True, ["create", "menu"]),
    ]
    for enabled, expected in scenarios:
        calls = []

        class FakeTray:
            tray_icon = None

            def set_tray_icon_enabled(self, value, calls=calls):
                calls.append(("enable", value))

            def create_tray_icon(self, calls=calls):
                calls.append("create")

            def update_tray_menu(self, calls=calls):
                calls.append("menu")

        class FakeWindow:
            tray = FakeTray()

        window = FakeWindow()
        window.tray_icon_enabled = enabled
        lifecycle = make_lifecycle()
        lifecycle.get_or_create_normal_window = lambda window=window: window

        lifecycle.enable_tray()
        assert calls == expected


def test_enable_tray_command_delegates_to_lifecycle():
    calls = []
    lifecycle = SimpleNamespace(enable_tray=lambda: calls.append("enable"))
    app = ViboardApplication(
        desktop=SimpleNamespace(),
        lifecycle=lifecycle,
    )
    app._viboard_held = True
    command_line = FakeCommandLine(["--enable-tray"])

    assert ViboardApplication.do_command_line(app, command_line) == 0
    assert calls == ["enable"]


def test_application_avoids_gtk_application_portal_startup():
    from viboard.gtk import Gio, Gtk

    assert issubclass(ViboardApplication, Gio.Application)
    assert not issubclass(ViboardApplication, Gtk.Application)


def test_window_keeps_non_gtk_application_reference(make_keyboard):
    application = object()
    keyboard = make_keyboard(application=application)

    assert keyboard.get_application() is application


def test_activation_holds_gio_application_for_lifetime(monkeypatch):
    calls = []

    class FakeLifecycle:
        def activate(self):
            calls.append("activate")

    app = ViboardApplication(
        desktop=SimpleNamespace(),
        lifecycle=FakeLifecycle(),
    )
    app._viboard_held = False
    monkeypatch.setattr(app, "hold", lambda: calls.append("hold"))

    ViboardApplication.do_activate(app)
    ViboardApplication.do_activate(app)

    assert calls == ["hold", "activate", "activate"]


def test_window_move_notifies_auto_show():
    class FakeAutoShow:
        def __init__(self):
            self.calls = 0

        def notify_own_activity(self):
            self.calls += 1

    class FakeWindow:
        def __init__(self):
            self.visible = True
            self.mapped = True
            self.pos_x = 120
            self.pos_y = 140
            self.width = 520
            self.height = 360

        def get_visible(self):
            return self.visible

        def get_mapped(self):
            return self.mapped

    lifecycle = make_lifecycle(auto_show=FakeAutoShow())
    window = FakeWindow()
    lifecycle.window = window

    assert lifecycle.on_normal_window_configure(window, None) is False
    assert lifecycle.auto_show.calls == 0

    window.pos_x = 160
    assert lifecycle.on_normal_window_configure(window, None) is False
    assert lifecycle.auto_show.calls == 1

    # A size change (docked/undocked resize) is also own window activity.
    window.height = 420
    assert lifecycle.on_normal_window_configure(window, None) is False
    assert lifecycle.auto_show.calls == 2

    # Configure events for an unmapped window do not count as interaction.
    window.visible = False
    window.pos_x = 200
    assert lifecycle.on_normal_window_configure(window, None) is False
    assert lifecycle.auto_show.calls == 2


def test_shown_and_unmapped_reset_configure_baseline():
    lifecycle = make_lifecycle(
        desktop=SimpleNamespace(
            set_keyboard_visible=lambda visible: None
        )
    )
    lifecycle.window = object()
    lifecycle._last_configure_signature = (1, 2, 3, 4)

    lifecycle.on_normal_window_unmapped(lifecycle.window, None)
    assert lifecycle._last_configure_signature is None

    lifecycle._last_configure_signature = (1, 2, 3, 4)
    lifecycle.on_normal_window_shown(lifecycle.window)
    assert lifecycle._last_configure_signature is None
