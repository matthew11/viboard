"""Tests for reading KWin's virtual-keyboard active state."""

from viboard.app import ViboardApplication
from viboard.gtk import GLib


class FakeResult:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return (self.value,)


class FakeConnection:
    def __init__(self, error=None):
        self.error = error

    def call_finish(self, result):
        if self.error is not None:
            raise self.error
        return result


def make_app():
    instance = ViboardApplication.__new__(ViboardApplication)
    instance._ignore_kwin_active_until = 0
    instance._screen_locked = False
    instance._startup_active_guard_until = 0
    instance.plasma_input_panel = None
    instance.auto_show = type(
        "FakeAutoShow",
        (),
        {"set_window_visible": lambda self, visible: None},
    )()
    return instance


def test_reads_plain_boolean_reply():
    app = make_app()
    connection = FakeConnection()

    assert app._read_kwin_active_result(connection, FakeResult(True)) is True
    assert app._read_kwin_active_result(connection, FakeResult(False)) is False


def test_reads_nested_variant_reply():
    app = make_app()
    connection = FakeConnection()

    assert (
        app._read_kwin_active_result(
            connection, FakeResult(GLib.Variant("b", True))
        )
        is True
    )


def test_dbus_errors_return_none():
    app = make_app()
    connection = FakeConnection(GLib.Error("KWin is not available"))

    assert app._read_kwin_active_result(connection, None) is None


def test_apply_routes_focus_to_auto_show_when_unlocked():
    app = make_app()
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    app._apply_kwin_active(True)
    app._apply_kwin_active(False)

    assert calls == [True, False]


def test_apply_routes_focus_even_with_the_input_panel_shadow():
    app = make_app()
    app.plasma_input_panel = object()
    calls = []
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    app._apply_kwin_active(True)
    app._apply_kwin_active(False)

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

    app._apply_kwin_active(False)

    assert calls == []


def test_window_map_shows_shadow_and_marks_osk_active():
    app = make_app()
    calls = []

    class FakePanel:
        def show(self):
            calls.append("show")

        def hide(self):
            calls.append("hide")

    app.plasma_input_panel = FakePanel()
    app.set_osk_property = (
        lambda name, value, ignore=True: calls.append((name, value, ignore))
    )

    app._on_normal_window_mapped(None, None)

    assert calls == ["show", ("active", True, False)]


def test_window_unmap_hides_shadow_and_clears_osk_active():
    app = make_app()
    calls = []

    class FakePanel:
        def show(self):
            calls.append("show")

        def hide(self):
            calls.append("hide")

    app.plasma_input_panel = FakePanel()
    app.set_osk_property = (
        lambda name, value, ignore=True: calls.append((name, value, ignore))
    )

    app._on_normal_window_unmapped(None, None)

    assert calls == ["hide", ("active", False, False)]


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
    app.plasma_input_panel = None

    app._on_normal_window_mapped(None, None)
    app._on_normal_window_unmapped(None, None)

    assert calls == [True, False]


def test_visibility_sync_is_a_noop_without_the_shadow():
    app = make_app()
    calls = []
    app.set_osk_property = (
        lambda name, value, ignore=True: calls.append((name, value, ignore))
    )

    app._sync_osk_active_for_visibility(True)

    assert calls == []


def test_apply_routes_focus_to_lockscreen_overlay_when_locked():
    app = make_app()
    app._screen_locked = True
    calls = []
    app.show_lockscreen_overlay = lambda: calls.append("overlay")

    app._apply_kwin_active(True)
    app._apply_kwin_active(False)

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

    app._apply_kwin_active(True)
    app._apply_kwin_active(False)

    assert calls == []


def test_lockscreen_still_reacts_when_master_is_disabled():
    app = make_app()
    app._screen_locked = True
    app.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": False}
    )()
    calls = []
    app.show_lockscreen_overlay = lambda: calls.append("overlay")

    app._apply_kwin_active(True)

    assert calls == ["overlay"]


def test_refresh_auto_show_does_not_query_when_master_is_disabled():
    app = make_app()
    app.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": False}
    )()
    calls = []
    app._query_kwin_active = lambda callback: calls.append(callback)
    app.auto_show = type(
        "FakeAutoShow",
        (),
        {"cancel": lambda self: calls.append("cancel")},
    )()

    app.refresh_auto_show()

    assert calls == ["cancel"]
