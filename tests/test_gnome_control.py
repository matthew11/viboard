"""Tests for the session-bus control endpoint used by the GNOME indicator."""

from viboard.gtk import GLib
from viboard.platform import gnome_control
from viboard.platform.gnome_control import GnomeControlServer


class FakeInvocation:
    def __init__(self):
        self.value = None
        self.error = None

    def return_value(self, value):
        self.value = value

    def return_dbus_error(self, name, message):
        self.error = (name, message)


class FakeHost:
    def __init__(self):
        self.events = []
        self.visible = True

    def _control_show(self):
        self.events.append("show")
        self.visible = True
        return True

    def _control_hide(self):
        self.events.append("hide")
        self.visible = False
        return True

    def _control_toggle(self):
        self.events.append("toggle")
        self.visible = not self.visible
        return True

    def _control_open_settings(self):
        self.events.append("settings")
        return True

    def _control_quit(self):
        self.events.append("quit")
        return True

    def _control_visible(self):
        return self.visible


def call(server, method):
    invocation = FakeInvocation()
    server._on_method_call(
        None, None, None, None, method, None, invocation
    )
    return invocation


def test_control_server_dispatches_methods():
    host = FakeHost()
    server = GnomeControlServer(host)

    for method, expected in (
        ("Show", ["show"]),
        ("Hide", ["hide"]),
        ("Toggle", ["toggle"]),
        ("OpenSettings", ["settings"]),
        ("Quit", ["quit"]),
    ):
        invocation = call(server, method)
        assert invocation.error is None
        assert invocation.value.unpack() == (True,)
        assert host.events[-1] == expected[0]

    visible = call(server, "GetVisible")
    assert visible.value.unpack() == (host.visible,)


def test_control_server_reports_unknown_method():
    server = GnomeControlServer(FakeHost())

    invocation = call(server, "Missing")

    assert invocation.value is None
    assert invocation.error[0].endswith("UnknownMethod")


def test_control_server_start_and_shutdown(monkeypatch):
    events = []

    class FakeConnection:
        def register_object(self, path, node, callback, *_args):
            events.append(("register", path))
            return 7

        def unregister_object(self, registration_id):
            events.append(("unregister", registration_id))

        def close_sync(self, _cancellable):
            events.append("close")

    connection = FakeConnection()
    monkeypatch.setattr(
        gnome_control.Gio,
        "bus_own_name_on_connection",
        lambda conn, name, flags, acquired, lost: (
            events.append(("own", name)) or 11
        ),
    )
    monkeypatch.setattr(
        gnome_control.Gio, "bus_unown_name",
        lambda owner_id: events.append(("unown", owner_id)),
    )

    server = GnomeControlServer(FakeHost(), connection=connection)
    assert server.start() is True
    assert server.start() is True
    assert events == [
        ("register", gnome_control.CONTROL_OBJECT_PATH),
        ("own", gnome_control.CONTROL_BUS_NAME),
    ]

    server.shutdown()
    assert events[-2:] == [
        ("unregister", 7),
        ("unown", 11),
    ]


def test_control_server_start_failure_closes_owned_connection(
    monkeypatch,
):
    events = []

    class FailingConnection:
        def register_object(self, *args):
            raise GLib.Error("register failed")

        def close_sync(self, _cancellable):
            events.append("close")

    monkeypatch.setattr(
        gnome_control.Gio,
        "bus_get_sync",
        lambda *args: FailingConnection(),
    )
    server = GnomeControlServer(FakeHost())

    assert server.start() is False
    assert "register failed" in server.last_error
    assert events == ["close"]
    assert server._connection is None


def test_control_server_start_reports_bus_failure(monkeypatch):
    def fail(*_args):
        raise GLib.Error("no session bus")

    monkeypatch.setattr(gnome_control.Gio, "bus_get_sync", fail)
    server = GnomeControlServer(FakeHost())

    assert server.start() is False
    assert "no session bus" in server.last_error
