"""Tests for clearing KWin's on-screen keyboard state on shutdown."""

import signal
from types import SimpleNamespace

from viboard import app as app_module
from viboard.app import ViboardApplication
from viboard.app_lifecycle import ApplicationLifecycle
from viboard.gtk import GLib
from viboard.platform import desktop_kde
from viboard.platform.desktop_kde import KdeDesktopBackend


class RecordingConnection:
    def __init__(self):
        self.messages = []
        self.flush_count = 0

    def send_message(self, message, flags):
        self.messages.append((message, flags))

    def flush_sync(self, cancellable=None):
        self.flush_count += 1

    def call_sync(self, *args):
        # KWin blocks while terminating the viboard input-method process and
        # only replies afterwards, so waiting for a reply would deadlock.
        raise AssertionError("shutdown must not wait for a D-Bus reply")


class FailingConnection:
    def __init__(self):
        self.flush_count = 0

    def send_message(self, message, flags):
        raise GLib.Error("KWin is not available")

    def flush_sync(self, cancellable=None):
        self.flush_count += 1


def make_backend(connection):
    backend = KdeDesktopBackend()
    backend._connection = connection
    backend._osk_state_cleared = False
    backend._input_panel = None
    backend._screensaver_signal_id = None
    backend._kwin_signal_id = None
    backend._layout_signal_id = None
    return backend


def sent_properties(connection):
    properties = []
    for message, flags in connection.messages:
        assert flags == desktop_kde.Gio.DBusSendMessageFlags.NONE
        assert message.get_destination() == desktop_kde.KWIN_NAME
        assert message.get_path() == desktop_kde.KWIN_VIRTUAL_KEYBOARD_PATH
        assert message.get_interface() == "org.freedesktop.DBus.Properties"
        assert message.get_member() == "Set"
        interface_name, property_name, value = message.get_body().unpack()
        assert (
            interface_name
            == desktop_kde.KWIN_VIRTUAL_KEYBOARD_INTERFACE
        )
        assert value is False
        properties.append(property_name)
    return properties


def test_clear_osk_state_sync_sends_active_and_enabled():
    connection = RecordingConnection()
    backend = make_backend(connection)

    backend.clear_keyboard_state_sync()

    assert sent_properties(connection) == ["active", "enabled"]
    assert connection.flush_count == 1
    assert backend._osk_state_cleared is True


def test_clear_osk_state_sync_never_waits_for_a_reply():
    connection = RecordingConnection()
    backend = make_backend(connection)

    # RecordingConnection.call_sync raises: this fails if shutdown ever
    # switches back to a blocking D-Bus round-trip.
    backend.clear_keyboard_state_sync()

    assert connection.flush_count == 1


def test_clear_osk_state_sync_is_idempotent():
    connection = RecordingConnection()
    backend = make_backend(connection)

    backend.clear_keyboard_state_sync()
    backend.clear_keyboard_state_sync()

    assert sent_properties(connection) == ["active", "enabled"]
    assert connection.flush_count == 1


def test_clear_osk_state_sync_swallows_dbus_errors():
    backend = make_backend(FailingConnection())

    backend.clear_keyboard_state_sync()

    assert backend._osk_state_cleared is False


def test_clear_osk_state_sync_marks_cleared_when_only_enabled_fails():
    class EnabledFailingConnection(RecordingConnection):
        def send_message(self, message, flags):
            if message.get_body().unpack()[1] == "enabled":
                raise GLib.Error("failed to disable")
            super().send_message(message, flags)

    connection = EnabledFailingConnection()
    backend = make_backend(connection)

    backend.clear_keyboard_state_sync()

    assert sent_properties(connection) == ["active"]
    assert connection.flush_count == 1
    assert backend._osk_state_cleared is True


def test_clear_osk_state_sync_without_connection_is_noop():
    backend = KdeDesktopBackend()
    backend._connection = None
    backend._osk_state_cleared = False

    backend.clear_keyboard_state_sync()

    assert backend._osk_state_cleared is False


def test_do_shutdown_delegates_to_desktop_backend(monkeypatch):
    events = []
    lifecycle = ApplicationLifecycle(
        desktop=type(
            "FakeDesktop",
            (),
            {"shutdown": lambda self: events.append("desktop_shutdown")},
        )(),
        window_factory=lambda **kwargs: None,
        dictionaries=type(
            "FakeDictionaries",
            (),
            {"dispose": lambda self: events.append("dictionaries_dispose")},
        )(),
        auto_show=type(
            "FakeAutoShow",
            (),
            {
                "cancel": lambda self: events.append("auto_cancel"),
                "set_window_visible": lambda self, visible: events.append(
                    ("watcher", visible)
                ),
            },
        )(),
    )
    lifecycle.panel_backend = type(
        "FakePanelBackend",
        (),
        {"stop_active_tracking": lambda self: events.append("panel_stop")},
    )()
    instance = ViboardApplication(
        desktop=SimpleNamespace(),
        lifecycle=lifecycle,
    )
    monkeypatch.setattr(
        app_module.Gio.Application,
        "do_shutdown",
        lambda self: events.append("gtk_shutdown"),
    )

    ViboardApplication.do_shutdown(instance)

    assert events == [
        "auto_cancel",
        ("watcher", False),
        "dictionaries_dispose",
        "panel_stop",
        "desktop_shutdown",
        "gtk_shutdown",
    ]


def test_kde_shutdown_clears_osk_state_before_disconnecting():
    events = []
    backend = make_backend(None)
    backend.clear_keyboard_state_sync = lambda: events.append("clear")

    backend.shutdown()

    assert events == ["clear"]


def test_installs_handlers_for_termination_signals(monkeypatch):
    recorded = []
    monkeypatch.setattr(
        app_module.GLib,
        "unix_signal_add",
        lambda priority, signum, callback, data: recorded.append(signum) or 1,
    )
    instance = ViboardApplication(
        desktop=SimpleNamespace(),
        lifecycle=SimpleNamespace(),
    )

    instance._install_unix_signal_handlers()

    assert set(recorded) == {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}


def test_signal_handler_quits_and_removes_source(monkeypatch):
    instance = ViboardApplication(
        desktop=SimpleNamespace(),
        lifecycle=SimpleNamespace(),
    )
    quit_called = []
    monkeypatch.setattr(
        ViboardApplication, "quit", lambda self: quit_called.append(True)
    )

    result = instance._on_unix_signal(None)

    assert quit_called == [True]
    assert result == GLib.SOURCE_REMOVE
