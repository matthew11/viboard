"""Tests for focus state handling by the KDE backend and application."""

from viboard.app import ViboardApplication
from viboard.desktop import DesktopCallbacks, DesktopCapabilities
from viboard.desktop_kde import KdeDesktopBackend
from viboard.gtk import GLib


class FakeResult:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return (self.value,)


class FakeConnection:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def call_finish(self, result):
        if self.error is not None:
            raise self.error
        return result

    def call(self, *args, **kwargs):
        self.calls.append((args, kwargs))


class FakeParameters:
    def __init__(self, values):
        self.values = values

    def unpack(self):
        return self.values


def make_backend():
    backend = KdeDesktopBackend()
    backend._ignore_focus_until = 0
    backend._connection = None
    backend._input_panel = None
    backend._osk_state_cleared = False
    return backend


def make_app(desktop=None):
    instance = ViboardApplication.__new__(ViboardApplication)
    instance._screen_locked = False
    instance._startup_active_guard_until = 0
    instance.desktop = desktop or type(
        "FakeDesktop",
        (),
        {
            "capabilities": DesktopCapabilities(focus_reporting=True),
            "refresh_focus_state": lambda self, callback: None,
        },
    )()
    instance.auto_show = type(
        "FakeAutoShow",
        (),
        {"set_window_visible": lambda self, visible: None},
    )()
    return instance


def test_reads_plain_boolean_reply():
    backend = make_backend()
    connection = FakeConnection()

    assert backend._read_active_result(connection, FakeResult(True)) is True
    assert backend._read_active_result(connection, FakeResult(False)) is False


def test_reads_nested_variant_reply():
    backend = make_backend()
    connection = FakeConnection()

    assert (
        backend._read_active_result(
            connection, FakeResult(GLib.Variant("b", True))
        )
        is True
    )


def test_dbus_errors_return_none():
    backend = make_backend()
    connection = FakeConnection(GLib.Error("KWin is not available"))

    assert backend._read_active_result(connection, None) is None


def test_kwin_signal_forwards_focus_to_callbacks():
    backend = make_backend()
    calls = []
    backend.callbacks = DesktopCallbacks(
        on_focus_changed=lambda active: calls.append(active)
    )

    backend._on_kwin_active_changed(
        None, None, None, None, None, FakeParameters([True]), None
    )
    backend._on_kwin_active_changed(
        None, None, None, None, None, FakeParameters([False]), None
    )

    assert calls == [True, False]


def test_kwin_signal_is_ignored_while_self_induced():
    backend = make_backend()
    backend._ignore_focus_until = GLib.get_monotonic_time() + 1_000_000
    calls = []
    backend.callbacks = DesktopCallbacks(
        on_focus_changed=lambda active: calls.append(active)
    )

    backend._on_kwin_active_changed(
        None, None, None, None, None, FakeParameters([True]), None
    )

    assert calls == []


def test_apply_routes_focus_to_auto_show_when_unlocked():
    app = make_app()
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    app._apply_focus_active(True)
    app._apply_focus_active(False)

    assert calls == [True, False]


def test_apply_ignores_startup_deactivation_signal():
    app = make_app()
    app._startup_active_guard_until = GLib.get_monotonic_time() + 1_000_000
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    app._apply_focus_active(False)

    assert calls == []


def test_window_map_shows_keyboard_to_backend():
    app = make_app()
    calls = []
    app.desktop = type(
        "FakeDesktop",
        (),
        {
            "capabilities": DesktopCapabilities(focus_reporting=True),
            "set_keyboard_visible": lambda self, visible: calls.append(
                visible
            ),
        },
    )()

    app._on_normal_window_mapped(None, None)

    assert calls == [True]


def test_window_unmap_hides_keyboard_on_backend():
    app = make_app()
    calls = []
    app.desktop = type(
        "FakeDesktop",
        (),
        {
            "capabilities": DesktopCapabilities(focus_reporting=True),
            "set_keyboard_visible": lambda self, visible: calls.append(
                visible
            ),
        },
    )()

    app._on_normal_window_unmapped(None, None)

    assert calls == [False]


def test_window_visibility_tracks_auto_show_watcher():
    app = make_app()
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "set_window_visible": lambda self, visible: calls.append(visible)
        },
    )()
    app.desktop = type(
        "FakeDesktop",
        (),
        {
            "capabilities": DesktopCapabilities(focus_reporting=True),
            "set_keyboard_visible": lambda self, visible: None,
        },
    )()

    app._on_normal_window_mapped(None, None)
    app._on_normal_window_unmapped(None, None)

    assert calls == [True, False]


def test_focus_routes_to_lockscreen_overlay_when_locked():
    app = make_app()
    app._screen_locked = True
    calls = []
    app.show_lockscreen_overlay = lambda: calls.append("overlay")

    app._apply_focus_active(True)
    app._apply_focus_active(False)

    assert calls == ["overlay"]


def test_window_visibility_handlers_cancel_pending_timers():
    app = make_app()
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "applying": False,
            "cancel_hide": lambda self: calls.append("hide"),
            "cancel_show": lambda self: calls.append("show"),
        },
    )()

    app._on_normal_window_shown(None)
    app._on_normal_window_hidden(None)

    assert calls == ["hide", "show"]


def test_window_visibility_handlers_ignore_auto_changes():
    app = make_app()
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "applying": True,
            "cancel_hide": lambda self: calls.append("hide"),
            "cancel_show": lambda self: calls.append("show"),
        },
    )()

    app._on_normal_window_shown(None)
    app._on_normal_window_hidden(None)

    assert calls == []


def test_apply_ignores_focus_when_master_is_disabled():
    app = make_app()
    app.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": False}
    )()
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    app._apply_focus_active(True)
    app._apply_focus_active(False)

    assert calls == []


def test_lockscreen_still_reacts_when_master_is_disabled():
    app = make_app()
    app._screen_locked = True
    app.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": False}
    )()
    calls = []
    app.show_lockscreen_overlay = lambda: calls.append("overlay")

    app._apply_focus_active(True)

    assert calls == ["overlay"]


def test_refresh_auto_show_does_not_query_when_master_is_disabled():
    app = make_app()
    app.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": False}
    )()
    calls = []
    app.desktop.refresh_focus_state = lambda callback: calls.append(callback)
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {"cancel": lambda self: calls.append("cancel")},
    )()

    app.refresh_auto_show()

    assert calls == ["cancel"]


def test_refresh_auto_show_queries_desktop_when_enabled():
    app = make_app()
    app.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": True}
    )()
    calls = []
    callbacks = []

    class FakeDesktop:
        capabilities = DesktopCapabilities(focus_reporting=True)

        def refresh_focus_state(self, callback):
            callbacks.append(callback)

    app.desktop = FakeDesktop()
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "cancel": lambda self: calls.append("cancel"),
            "handle_active": lambda self, active: calls.append(active),
        },
    )()

    app.refresh_auto_show()
    callbacks[0](True)
    callbacks[0](False)

    assert calls == ["cancel", True]


def test_kde_keyboard_visibility_syncs_proxy_and_osk_property():
    backend = make_backend()
    backend._connection = FakeConnection()
    calls = []

    class FakePanel:
        def show(self):
            calls.append("show")

        def hide(self):
            calls.append("hide")

    backend._input_panel = FakePanel()

    backend.set_keyboard_visible(True)
    backend.set_keyboard_visible(False)

    assert calls == ["show", "hide"]
    assert len(backend._connection.calls) == 2
    for args, kwargs in backend._connection.calls:
        assert args[:4] == (
            "org.kde.KWin",
            "/VirtualKeyboard",
            "org.freedesktop.DBus.Properties",
            "Set",
        )
