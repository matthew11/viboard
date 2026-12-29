"""Tests for focus state handling by the KDE backend and application."""

from types import SimpleNamespace

import pytest

from viboard.app_lifecycle import ApplicationLifecycle
from viboard.gtk import GLib
from viboard.platform.desktop import DesktopCallbacks, DesktopCapabilities
from viboard.platform.desktop_kde import KdeDesktopBackend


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


def make_lifecycle(desktop=None, auto_show=None):
    if desktop is None:
        desktop = SimpleNamespace(
            capabilities=DesktopCapabilities(focus_reporting=True),
            refresh_focus_state=lambda callback: None,
            set_keyboard_visible=lambda visible: None,
        )
    if auto_show is None:
        auto_show = SimpleNamespace(
            applying=False,
            cancel=lambda: None,
            cancel_hide=lambda: None,
            cancel_show=lambda: None,
            handle_active=lambda active: None,
            set_window_visible=lambda visible: None,
        )
    return ApplicationLifecycle(
        desktop=desktop,
        window_factory=lambda **kwargs: None,
        auto_show=auto_show,
    )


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
    lifecycle = make_lifecycle()
    calls = []
    lifecycle.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    lifecycle.apply_focus_active(True)
    lifecycle.apply_focus_active(False)

    assert calls == [True, False]


def test_apply_ignores_startup_deactivation_signal():
    lifecycle = make_lifecycle()
    lifecycle.arm_startup_active_guard()
    calls = []
    lifecycle.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    lifecycle.apply_focus_active(False)

    assert calls == []


def test_window_map_and_unmap_track_backend_and_auto_show():
    lifecycle = make_lifecycle()
    backend_calls = []
    auto_show_calls = []
    lifecycle.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "set_window_visible": lambda self, visible: auto_show_calls.append(
                visible
            )
        },
    )()
    lifecycle.desktop = type(
        "FakeDesktop",
        (),
        {
            "capabilities": DesktopCapabilities(focus_reporting=True),
            "set_keyboard_visible": lambda self, visible: backend_calls.append(
                visible
            ),
        },
    )()

    lifecycle.on_normal_window_mapped(None, None)
    lifecycle.on_normal_window_unmapped(None, None)

    assert backend_calls == [True, False]
    assert auto_show_calls == [True, False]


def test_focus_routes_to_lockscreen_overlay_when_locked():
    lifecycle = make_lifecycle()
    lifecycle.set_screen_locked(True)
    calls = []
    lifecycle.show_lockscreen_overlay = lambda: calls.append("overlay")

    lifecycle.apply_focus_active(True)
    lifecycle.apply_focus_active(False)

    assert calls == ["overlay"]


@pytest.mark.parametrize(
    "applying,expected",
    [
        pytest.param(False, ["hide", "show"], id="cancels-pending-timers"),
        pytest.param(True, [], id="ignores-auto-changes"),
    ],
)
def test_window_visibility_handlers_respect_auto_changes(
    applying, expected
):
    lifecycle = make_lifecycle()
    calls = []
    lifecycle.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "applying": applying,
            "cancel_hide": lambda self: calls.append("hide"),
            "cancel_show": lambda self: calls.append("show"),
        },
    )()

    lifecycle.on_normal_window_shown(None)
    lifecycle.on_normal_window_hidden(None)

    assert calls == expected


def test_apply_ignores_focus_when_master_is_disabled():
    lifecycle = make_lifecycle()
    lifecycle.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": False}
    )()
    calls = []
    lifecycle.auto_show = type(
        "FakeAutoShow",
        (),
        {"handle_active": lambda self, active: calls.append(active)},
    )()

    lifecycle.apply_focus_active(True)
    lifecycle.apply_focus_active(False)

    assert calls == []


def test_lockscreen_still_reacts_when_master_is_disabled():
    lifecycle = make_lifecycle()
    lifecycle.window = SimpleNamespace(
        auto_visibility_enabled=False,
        appearance_ui=SimpleNamespace(clear_profile_override=lambda: None),
        get_visible=lambda: False,
    )
    lifecycle.set_screen_locked(True)
    calls = []
    lifecycle.show_lockscreen_overlay = lambda: calls.append("overlay")

    lifecycle.apply_focus_active(True)

    assert calls == ["overlay"]


def test_refresh_auto_show_does_not_query_when_master_is_disabled():
    lifecycle = make_lifecycle()
    lifecycle.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": False}
    )()
    calls = []
    lifecycle.auto_show = type(
        "FakeAutoShow",
        (),
        {"cancel": lambda self: calls.append("cancel")},
    )()

    lifecycle.refresh_auto_show()

    assert calls == ["cancel"]


def test_refresh_auto_show_queries_desktop_when_enabled():
    lifecycle = make_lifecycle()
    lifecycle.window = type(
        "FakeWindow", (), {"auto_visibility_enabled": True}
    )()
    calls = []
    callbacks = []

    class FakeDesktop:
        capabilities = DesktopCapabilities(focus_reporting=True)

        def refresh_focus_state(self, callback):
            callbacks.append(callback)

    lifecycle.desktop = FakeDesktop()
    lifecycle.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "cancel": lambda self: calls.append("cancel"),
            "handle_active": lambda self, active: calls.append(active),
        },
    )()

    lifecycle.refresh_auto_show()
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
    for args, _kwargs in backend._connection.calls:
        assert args[:4] == (
            "org.kde.KWin",
            "/VirtualKeyboard",
            "org.freedesktop.DBus.Properties",
            "Set",
        )
