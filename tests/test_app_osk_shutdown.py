"""Tests for clearing KWin's on-screen keyboard state on shutdown."""

import signal

from viboard import app as app_module
from viboard.app import ViboardApplication
from viboard.gtk import GLib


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


def make_app(connection):
    instance = ViboardApplication.__new__(ViboardApplication)
    instance._dbus_connection = connection
    instance._osk_state_cleared = False
    return instance


def sent_properties(connection):
    properties = []
    for message, flags in connection.messages:
        assert flags == app_module.Gio.DBusSendMessageFlags.NONE
        assert message.get_destination() == app_module.KWIN_NAME
        assert message.get_path() == app_module.KWIN_VIRTUAL_KEYBOARD_PATH
        assert message.get_interface() == "org.freedesktop.DBus.Properties"
        assert message.get_member() == "Set"
        interface_name, property_name, value = message.get_body().unpack()
        assert interface_name == app_module.KWIN_VIRTUAL_KEYBOARD_INTERFACE
        assert value is False
        properties.append(property_name)
    return properties


def test_clear_osk_state_sync_sends_active_and_enabled(monkeypatch):
    monkeypatch.setattr(app_module, "is_kde_environment", lambda: True)
    connection = RecordingConnection()
    instance = make_app(connection)

    instance.clear_osk_state_sync()

    assert sent_properties(connection) == ["active", "enabled"]
    assert connection.flush_count == 1
    assert instance._osk_state_cleared is True


def test_clear_osk_state_sync_never_waits_for_a_reply(monkeypatch):
    monkeypatch.setattr(app_module, "is_kde_environment", lambda: True)
    connection = RecordingConnection()
    instance = make_app(connection)

    # RecordingConnection.call_sync raises: this fails if shutdown ever
    # switches back to a blocking D-Bus round-trip.
    instance.clear_osk_state_sync()

    assert connection.flush_count == 1


def test_clear_osk_state_sync_is_idempotent(monkeypatch):
    monkeypatch.setattr(app_module, "is_kde_environment", lambda: True)
    connection = RecordingConnection()
    instance = make_app(connection)

    instance.clear_osk_state_sync()
    instance.clear_osk_state_sync()

    assert sent_properties(connection) == ["active", "enabled"]
    assert connection.flush_count == 1


def test_clear_osk_state_sync_swallows_dbus_errors(monkeypatch):
    monkeypatch.setattr(app_module, "is_kde_environment", lambda: True)
    instance = make_app(FailingConnection())

    instance.clear_osk_state_sync()

    assert instance._osk_state_cleared is False


def test_clear_osk_state_sync_marks_cleared_when_only_enabled_fails(monkeypatch):
    monkeypatch.setattr(app_module, "is_kde_environment", lambda: True)

    class EnabledFailingConnection(RecordingConnection):
        def send_message(self, message, flags):
            if message.get_body().unpack()[1] == "enabled":
                raise GLib.Error("failed to disable")
            super().send_message(message, flags)

    connection = EnabledFailingConnection()
    instance = make_app(connection)

    instance.clear_osk_state_sync()

    assert sent_properties(connection) == ["active"]
    assert connection.flush_count == 1
    assert instance._osk_state_cleared is True


def test_clear_osk_state_sync_skips_non_kde_sessions(monkeypatch):
    monkeypatch.setattr(app_module, "is_kde_environment", lambda: False)
    connection = RecordingConnection()
    instance = make_app(connection)

    instance.clear_osk_state_sync()

    assert connection.messages == []
    assert connection.flush_count == 0
    assert instance._osk_state_cleared is False


def test_do_shutdown_clears_osk_state_first(monkeypatch):
    events = []
    instance = ViboardApplication.__new__(ViboardApplication)
    instance._dbus_connection = None
    instance._screensaver_signal_id = None
    instance._kwin_signal_id = None
    instance._kde_layout_signal_id = None
    instance._language_poll_id = None
    instance._gnome_settings = None
    instance._gnome_settings_signal_id = None
    instance.panel_backend = None
    instance.plasma_input_panel = None
    instance.auto_show = type(
        "FakeAutoShow",
        (),
        {
            "cancel": lambda self: events.append("auto_cancel"),
            "set_window_visible": lambda self, visible: events.append(
                ("watcher", visible)
            ),
        },
    )()
    instance.dictionaries = type(
        "FakeDictionaries",
        (),
        {"dispose": lambda self: events.append("dictionaries_dispose")},
    )()
    instance.clear_osk_state_sync = lambda: events.append("clear")
    monkeypatch.setattr(
        app_module.Gtk.Application,
        "do_shutdown",
        lambda self: events.append("gtk_shutdown"),
    )

    ViboardApplication.do_shutdown(instance)

    assert events == [
        "auto_cancel",
        ("watcher", False),
        "dictionaries_dispose",
        "clear",
        "gtk_shutdown",
    ]


def test_installs_handlers_for_termination_signals(monkeypatch):
    recorded = []
    monkeypatch.setattr(
        app_module.GLib,
        "unix_signal_add",
        lambda priority, signum, callback, data: recorded.append(signum) or 1,
    )
    instance = ViboardApplication.__new__(ViboardApplication)

    instance._install_unix_signal_handlers()

    assert set(recorded) == {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}


def test_signal_handler_quits_and_removes_source(monkeypatch):
    instance = ViboardApplication.__new__(ViboardApplication)
    quit_called = []
    monkeypatch.setattr(
        ViboardApplication, "quit", lambda self: quit_called.append(True)
    )

    result = instance._on_unix_signal(None)

    assert quit_called == [True]
    assert result == GLib.SOURCE_REMOVE
