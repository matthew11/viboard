"""Tests for the D-Bus GNOME Shell extension bridge client."""

import json

import pytest

from viboard.gtk import GLib
from viboard.platform.gnome_bridge import API_VERSION, BUS_NAME, INTERFACE, OBJECT_PATH, GnomeBridge


class FakeResult:
    def __init__(self, text):
        self.text = text


class FakeReply:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        if isinstance(self.value, tuple):
            return self.value
        return (self.value,)


class FakeConnection:
    def __init__(self, reply_text=None, sync_replies=None):
        self.reply_text = reply_text
        self.sync_replies = dict(sync_replies or {})
        self.calls = []
        self.subscriptions = []
        self.unsubscribed = []
        self._next_id = 1

    def signal_subscribe(
        self,
        sender,
        interface,
        member,
        path,
        arg0,
        flags,
        callback,
        user_data,
    ):
        subscription_id = self._next_id
        self._next_id += 1
        self.subscriptions.append(
            {
                "id": subscription_id,
                "sender": sender,
                "interface": interface,
                "member": member,
                "path": path,
                "arg0": arg0,
                "callback": callback,
            }
        )
        return subscription_id

    def signal_unsubscribe(self, subscription_id):
        self.unsubscribed.append(subscription_id)

    def _subscription(self, member):
        for subscription in self.subscriptions:
            if subscription["member"] == member:
                return subscription
        raise AssertionError(f"no subscription for {member}")

    def emit_name_owner(self, old_owner, new_owner):
        subscription = self._subscription("NameOwnerChanged")
        subscription["callback"](
            self,
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus",
            "NameOwnerChanged",
            GLib.Variant("(sss)", [BUS_NAME, old_owner, new_owner]),
        )

    def emit_focus(self, active):
        subscription = self._subscription("FocusChanged")
        subscription["callback"](
            self,
            BUS_NAME,
            OBJECT_PATH,
            INTERFACE,
            "FocusChanged",
            GLib.Variant("(b)", [bool(active)]),
        )

    def emit_active_monitor(self, connector):
        subscription = self._subscription("ActiveMonitorChanged")
        subscription["callback"](
            self,
            BUS_NAME,
            OBJECT_PATH,
            INTERFACE,
            "ActiveMonitorChanged",
            GLib.Variant("(s)", [connector]),
        )

    def emit_monitors_changed(self):
        subscription = self._subscription("MonitorsChanged")
        subscription["callback"](
            self,
            BUS_NAME,
            OBJECT_PATH,
            INTERFACE,
            "MonitorsChanged",
            None,
        )

    def emit_screen_keyboard(self, visible):
        subscription = self._subscription("ScreenKeyboardChanged")
        subscription["callback"](
            self,
            BUS_NAME,
            OBJECT_PATH,
            INTERFACE,
            "ScreenKeyboardChanged",
            GLib.Variant("(b)", [bool(visible)]),
        )

    def call(
        self,
        bus_name,
        object_path,
        interface,
        method,
        parameters,
        reply_type,
        flags,
        timeout,
        cancellable,
        callback,
        user_data,
    ):
        self.calls.append((bus_name, object_path, interface, method))
        if self.reply_text is not None:
            callback(self, FakeResult(self.reply_text), user_data)

    def call_sync(
        self,
        bus_name,
        object_path,
        interface,
        method,
        parameters,
        reply_type,
        flags,
        timeout,
        cancellable,
    ):
        self.calls.append((bus_name, object_path, interface, method))
        if method in self.sync_replies:
            return FakeReply(self.sync_replies[method])
        if method == "GetState":
            return FakeReply(
                self.reply_text if self.reply_text is not None else ""
            )
        return FakeReply(("", ""))

    def call_finish(self, result):
        return FakeReply(result.text)


def state_json(**overrides):
    state = {
        "apiVersion": API_VERSION,
        "extensionVersion": 1,
        "shellVersion": "50.1",
        "capabilities": [],
        "focus": {"active": False, "locked": False},
    }
    state.update(overrides)
    return json.dumps(state)


def test_bridge_loads_state_and_reports_capabilities():
    changes = []
    connection = FakeConnection(
        state_json(
            capabilities=["focus_reporting"],
            focus={"active": True, "locked": False},
        )
    )
    bridge = GnomeBridge(on_changed=changes.append, connection=connection)

    assert bridge.start() is True
    assert bridge.connected is True
    assert bridge.available is True
    assert bridge.extension_version == "1"
    assert bridge.capabilities == ("focus_reporting",)
    assert bridge.focus_active is True
    assert len(changes) == 1
    assert connection.calls == [
        (
            BUS_NAME,
            OBJECT_PATH,
            INTERFACE,
            "GetState",
        )
    ]
    name_sub = connection._subscription("NameOwnerChanged")
    assert name_sub["sender"] == "org.freedesktop.DBus"
    assert name_sub["arg0"] == BUS_NAME
    focus_sub = connection._subscription("FocusChanged")
    assert focus_sub["sender"] == BUS_NAME
    assert focus_sub["interface"] == INTERFACE
    assert focus_sub["path"] == OBJECT_PATH


def test_bridge_reconnects_on_name_owner_change():
    connection = FakeConnection(state_json())
    bridge = GnomeBridge(connection=connection)
    bridge.start()
    assert bridge.available is True

    connection.reply_text = state_json(extensionVersion=2)
    connection.emit_name_owner("", ":1.42")
    assert bridge.available is True
    assert bridge.extension_version == "2"

    connection.emit_name_owner(":1.42", "")
    assert bridge.connected is False
    assert bridge.available is False
    assert bridge.state is None
    assert bridge.focus_active is None


def test_bridge_forwards_focus_signal_and_updates_state():
    changed = []
    focus_changes = []
    connection = FakeConnection(state_json())
    bridge = GnomeBridge(
        on_changed=changed.append,
        on_focus_changed=focus_changes.append,
        connection=connection,
    )
    bridge.start()

    connection.emit_focus(True)
    assert bridge.focus_active is True
    assert bridge.state["focus"]["active"] is True
    assert focus_changes == [True]
    assert len(changed) == 1

    connection.emit_focus(False)
    assert bridge.focus_active is False
    assert bridge.state["focus"]["active"] is False
    assert focus_changes == [True, False]
    assert len(changed) == 1


def test_bridge_marks_incompatible_api_unavailable():
    connection = FakeConnection(state_json(apiVersion=API_VERSION + 1))
    bridge = GnomeBridge(connection=connection)

    bridge.start()

    assert bridge.connected is True
    assert bridge.available is False
    assert "Unsupported extension API version" in bridge.last_error


def test_bridge_handles_invalid_state_json():
    connection = FakeConnection("{not json")
    bridge = GnomeBridge(connection=connection)

    bridge.start()

    assert bridge.connected is False
    assert bridge.available is False
    assert bridge.state is None
    assert bridge.last_error


def test_bridge_shutdown_closes_owned_connection(monkeypatch):
    from viboard.platform import gnome_bridge as bridge_module

    closed = []
    connection = FakeConnection(state_json())
    connection.close_sync = lambda cancellable: closed.append(cancellable)
    monkeypatch.setattr(
        bridge_module.Gio, "bus_get_sync", lambda *args: connection
    )
    bridge = GnomeBridge()

    assert bridge.start() is True
    bridge.shutdown()

    assert closed == [None]
    assert bridge._connection is None


def test_bridge_refresh_sync_invalidates_pending_async_refresh():
    connection = FakeConnection(state_json(extensionVersion=1))
    bridge = GnomeBridge(connection=connection)
    bridge.start()

    connection.reply_text = None
    assert bridge.refresh() is True
    old_generation = bridge._generation
    old_cancellable = bridge._cancellable
    assert old_cancellable is not None

    connection.reply_text = state_json(extensionVersion=7)
    assert bridge.refresh_sync() is True

    assert old_cancellable.is_cancelled() is True
    assert bridge.extension_version == "7"

    # A late reply from the cancelled refresh must be ignored.
    connection.reply_text = state_json(extensionVersion=2)
    bridge._on_get_state(connection, FakeResult(connection.reply_text), old_generation)
    assert bridge.extension_version == "7"


def test_bridge_shutdown_unsubscribes_and_clears_state():
    connection = FakeConnection(state_json())
    bridge = GnomeBridge(connection=connection)
    bridge.start()

    bridge.shutdown()

    assert set(connection.unsubscribed) == {1, 2, 3, 4, 5}
    assert bridge.state is None
    assert bridge.available is False
    assert bridge.focus_active is None
    assert bridge.screen_keyboard_visible is None


def test_bridge_start_handles_bus_connection_error(monkeypatch):
    from viboard.platform import gnome_bridge as bridge_module

    def fail_bus(*args):
        raise GLib.Error("session bus unavailable")

    monkeypatch.setattr(bridge_module.Gio, "bus_get_sync", fail_bus)
    bridge = GnomeBridge()

    assert bridge.start() is False
    assert bridge.connected is False
    assert bridge.available is False
    assert "session bus unavailable" in bridge.last_error


def test_bridge_start_handles_subscription_error(monkeypatch):
    from viboard.platform import gnome_bridge as bridge_module

    class FailingConnection(FakeConnection):
        def signal_subscribe(self, *args, **kwargs):
            raise GLib.Error("subscribe failed")

    closed = []
    connection = FailingConnection(state_json())
    connection.close_sync = lambda cancellable: closed.append(cancellable)
    monkeypatch.setattr(
        bridge_module.Gio, "bus_get_sync", lambda *args: connection
    )
    bridge = GnomeBridge()

    assert bridge.start() is False
    assert bridge.connected is False
    assert bridge.last_error == "subscribe failed"
    assert closed == [None]


def test_bridge_async_refresh_error_reports_unavailable():
    class FailingConnection(FakeConnection):
        def call(
            self,
            bus_name,
            object_path,
            interface,
            method,
            parameters,
            reply_type,
            flags,
            timeout,
            cancellable,
            callback,
            user_data,
        ):
            self.calls.append((bus_name, object_path, interface, method))
            callback(self, "error", user_data)

        def call_finish(self, result):
            raise GLib.Error("extension state failed")

    changes = []
    connection = FailingConnection(state_json())
    bridge = GnomeBridge(on_changed=changes.append, connection=connection)
    bridge.start()

    assert bridge.refresh() is True

    assert bridge.connected is False
    assert bridge.available is False
    assert "extension state failed" in bridge.last_error
    assert len(changes) == 2


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{}",
        '{"apiVersion": "1"}',
        '{"apiVersion": 1, "capabilities": "focus"}',
        '{"apiVersion": 1, "focus": "bad"}',
        '{"apiVersion": 1, "focus": {"active": "yes"}}',
        '{"apiVersion": 1, "screenKeyboard": "bad"}',
        '{"apiVersion": 1, "screenKeyboard": {"visible": "yes"}}',
    ],
)
def test_parse_state_rejects_invalid_payloads(text):
    with pytest.raises(ValueError):
        GnomeBridge.parse_state(text)


def test_bridge_panel_methods_and_signals():
    monitors = [
        {
            "index": 0,
            "connector": "DP-1",
            "label": "DisplayPort",
            "x": 0,
            "y": 0,
            "width": 1920,
            "height": 1080,
            "primary": True,
            "builtin": False,
            "workarea": {
                "x": 55,
                "y": 29,
                "width": 1865,
                "height": 1051,
            },
        }
    ]
    connection = FakeConnection(
        state_json(capabilities=["panel_docking"]),
        sync_replies={
            "GetMonitors": json.dumps(monitors),
            "GetActiveMonitor": "DP-1",
            "SetDocked": (True, "ok"),
            "ClearDocked": (True, "ok"),
            "SetKeyboardVisible": (True, "ok"),
            "SetIndicatorVisible": (True, "ok"),
            "ShowResizeGuide": (True, "ok"),
            "HideResizeGuide": (True, "ok"),
        },
    )
    bridge = GnomeBridge(connection=connection)
    bridge.start()
    active = []
    changed = []

    def on_active(connector):
        active.append(connector)

    def on_changed():
        changed.append(True)

    bridge.add_active_monitor_listener(on_active)
    bridge.add_monitors_changed_listener(on_changed)

    assert bridge.get_monitors() == monitors
    assert bridge.get_active_monitor() == "DP-1"
    assert bridge.set_docked("bottom", 300, "DP-1") is True
    assert bridge.set_keyboard_visible(True) is True
    assert bridge.set_indicator_visible(False) is True
    assert bridge.show_resize_guide("bottom", 340, "DP-1") is True
    assert bridge.hide_resize_guide() is True
    assert bridge.clear_docked() is True

    connection.emit_active_monitor("eDP-1")
    connection.emit_monitors_changed()
    assert active == ["eDP-1"]
    assert changed == [True]

    bridge.remove_active_monitor_listener(on_active)
    bridge.remove_monitors_changed_listener(on_changed)
    connection.emit_active_monitor("DP-1")
    connection.emit_monitors_changed()
    assert active == ["eDP-1"]
    assert changed == [True]


def test_bridge_tracks_and_forwards_screen_keyboard_state():
    changes = []
    connection = FakeConnection(
        state_json(
            screenKeyboard={"visible": True, "enabled": True},
        )
    )
    bridge = GnomeBridge(
        on_screen_keyboard_changed=changes.append,
        connection=connection,
    )
    bridge.start()

    assert bridge.screen_keyboard_visible is True
    assert bridge.state["screenKeyboard"]["visible"] is True

    connection.emit_screen_keyboard(False)
    assert bridge.screen_keyboard_visible is False
    assert bridge.state["screenKeyboard"]["visible"] is False
    assert changes == [False]

    connection.emit_screen_keyboard(True)
    assert changes == [False, True]
