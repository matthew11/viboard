"""KDE desktop integration smoke tests with a fake session bus."""

from types import SimpleNamespace

from viboard.gtk import GLib
from viboard.platform import desktop, desktop_kde
from viboard.platform.desktop import DesktopCallbacks
from viboard.platform.desktop_kde import KdeDesktopBackend
from viboard.platform.display_server import (
    DisplayServerCapabilities,
    WaylandDisplayServerBackend,
)


class FakeReply:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return self.value


class FakeParameters:
    def __init__(self, values):
        self.values = values

    def unpack(self):
        return self.values


class FakeCallResult:
    def __init__(self, value):
        self.value = value


class FakeConnection:
    """Minimal Gio.DBusConnection test double."""

    def __init__(self, sync_replies=None, async_replies=None, fail_sync=None):
        self.sync_replies = dict(sync_replies or {})
        self.async_replies = dict(async_replies or {})
        self.fail_sync = dict(fail_sync or {})
        self.calls = []
        self.messages = []
        self.flushed = 0
        self.subscriptions = {}
        self.unsubscribed = []
        self._next_id = 1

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
        if method in self.fail_sync:
            raise self.fail_sync[method]
        return FakeReply(self.sync_replies.get(method, (False,)))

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
        value = self.async_replies.get(method, ())
        if callback is not None:
            callback(self, FakeCallResult(value), user_data)

    def call_finish(self, result):
        if isinstance(result.value, Exception):
            raise result.value
        return FakeReply(result.value)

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
        self.subscriptions[subscription_id] = {
            "sender": sender,
            "interface": interface,
            "member": member,
            "path": path,
            "callback": callback,
        }
        return subscription_id

    def signal_unsubscribe(self, subscription_id):
        self.unsubscribed.append(subscription_id)

    def emit(self, member, values=()):
        for subscription in self.subscriptions.values():
            if subscription["member"] == member:
                subscription["callback"](
                    self,
                    subscription["sender"],
                    subscription["path"],
                    subscription["interface"],
                    member,
                    FakeParameters(values),
                    None,
                )
                return
        raise AssertionError(f"no subscription for {member}")

    def send_message(self, message, flags):
        self.messages.append((message, flags))

    def flush_sync(self, cancellable=None):
        self.flushed += 1


def clean_sandbox_env(monkeypatch, desktop_env, tmp_path):
    desktop_env.clear()
    monkeypatch.setattr(
        desktop, "FLATPAK_INFO_FILE", str(tmp_path / "missing-flatpak")
    )


def make_backend(
    display_server=None,
    *,
    connection=None,
    connection_factory=None,
    panel_backend_factory=None,
):
    return KdeDesktopBackend(
        display_server=display_server or WaylandDisplayServerBackend(),
        connection=connection,
        connection_factory=connection_factory,
        lockscreen_overlay_detector=lambda: None,
        input_panel_detector=lambda: None,
        panel_backend_factory=panel_backend_factory,
    )


def tracking_display_server(events):
    return SimpleNamespace(
        name="wayland",
        capabilities=DisplayServerCapabilities(),
        start=lambda: events.append("display_start"),
        shutdown=lambda: events.append("display_shutdown"),
        create_panel_backend=lambda: None,
    )


def test_kde_backend_start_and_shutdown_smoke(
    monkeypatch, desktop_env, tmp_path
):
    clean_sandbox_env(monkeypatch, desktop_env, tmp_path)
    connection = FakeConnection(
        sync_replies={
            "GetActive": (False,),
            "NameHasOwner": (True,),
        }
    )
    events = []
    callbacks = DesktopCallbacks(
        on_focus_changed=lambda active: events.append(("focus", active)),
        on_screen_locked_changed=lambda locked: events.append(
            ("locked", locked)
        ),
        on_layout_changed=lambda: events.append("layout"),
    )
    backend = make_backend(
        display_server=tracking_display_server(events),
        connection=connection,
    )

    backend.start(callbacks)

    assert events[0] == "display_start"
    assert ("locked", False) in events
    assert backend.supports_layout_signals() is True
    assert {
        subscription["member"]
        for subscription in connection.subscriptions.values()
    } == {"ActiveChanged", "activeChanged", "layoutChanged"}
    assert any(
        call[2] == "org.freedesktop.DBus.Properties"
        and call[3] == "Set"
        for call in connection.calls
    )

    connection.emit("ActiveChanged", [True])
    connection.emit("activeChanged", [True])
    connection.emit("layoutChanged")
    assert ("locked", True) in events
    assert ("focus", True) in events
    assert events.count("layout") == 1

    backend.shutdown()

    assert set(connection.unsubscribed) == {
        subscription_id for subscription_id in connection.subscriptions
    }
    assert len(connection.messages) == 2
    assert connection.flushed == 1
    assert events[-1] == "display_shutdown"
    assert backend.supports_layout_signals() is False


def test_kde_backend_start_survives_missing_session_bus(
    monkeypatch, desktop_env, tmp_path
):
    clean_sandbox_env(monkeypatch, desktop_env, tmp_path)

    def fail_bus(*args):
        raise GLib.Error("session bus unavailable")

    backend = make_backend(connection_factory=fail_bus)

    backend.start(DesktopCallbacks())

    assert backend.supports_layout_signals() is False


def test_kde_layout_detection_sync_and_fallback(
    monkeypatch, desktop_env, tmp_path
):
    clean_sandbox_env(monkeypatch, desktop_env, tmp_path)
    connection = FakeConnection(
        sync_replies={
            "getLayoutsList": (
                [("us", ""), ("de", "nodeadkeys")],
            ),
            "getLayout": (1,),
        }
    )
    backend = make_backend(connection=connection)

    assert backend.detect_layout() == ("de", "nodeadkeys")

    fallback_connection = FakeConnection(
        sync_replies={"getCurrentLayout": ("hu",)},
        fail_sync={"getLayoutsList": GLib.Error("layout script failed")},
    )
    fallback_backend = make_backend(connection=fallback_connection)
    assert fallback_backend.detect_layout() == ("hu", "")


def test_kde_layout_detection_async(monkeypatch, desktop_env, tmp_path):
    clean_sandbox_env(monkeypatch, desktop_env, tmp_path)
    connection = FakeConnection(
        async_replies={
            "getLayoutsList": ([("us", ""), ("de", "nodeadkeys")],),
            "getLayout": (1,),
        }
    )
    backend = make_backend(connection=connection)
    detected = []

    backend.detect_layout_async(detected.append)

    assert detected == [("de", "nodeadkeys")]


def test_kde_support_install_and_export_smoke(
    monkeypatch, desktop_env, tmp_path
):
    clean_sandbox_env(monkeypatch, desktop_env, tmp_path)
    monkeypatch.setattr(
        desktop_kde,
        "KWIN_RULES_SYSTEM_FILE",
        str(tmp_path / "system" / "kwinrulesrc"),
    )
    config_home = tmp_path / "config"
    desktop_env["XDG_CONFIG_HOME"] = str(config_home)
    connection = FakeConnection()
    backend = make_backend(connection=connection)

    assert backend.get_support_status().state == "not-installed"
    assert backend.install_support_script(force=True) is True
    assert (config_home / "kwinrulesrc").is_file()
    assert any(
        call[2] == desktop_kde.KWIN_NAME and call[3] == "reconfigure"
        for call in connection.calls
    )
    assert backend.get_support_status().state == "active"

    export_path = tmp_path / "viboard.kwinrule"
    assert backend.export_support_script(str(export_path)) is True
    assert export_path.is_file()


def test_kde_panel_backend_selection(monkeypatch, desktop_env, tmp_path):
    clean_sandbox_env(monkeypatch, desktop_env, tmp_path)
    sentinel = object()
    x11_display = SimpleNamespace(
        name="x11",
        capabilities=DisplayServerCapabilities(docked_panel=True),
        create_panel_backend=lambda: sentinel,
    )
    x11_backend = KdeDesktopBackend(display_server=x11_display)

    assert x11_backend.create_panel_backend() is sentinel

    layer_shell = SimpleNamespace(available=True, reason=None)
    wayland_backend = make_backend(
        panel_backend_factory=lambda: layer_shell
    )
    assert wayland_backend.create_panel_backend() is layer_shell

    unavailable = SimpleNamespace(
        available=False, reason="layer-shell unavailable"
    )
    fallback_backend = make_backend(
        panel_backend_factory=lambda: unavailable
    )
    fallback = fallback_backend.create_panel_backend()
    assert fallback.available is False
    assert fallback.reason == "layer-shell unavailable"
