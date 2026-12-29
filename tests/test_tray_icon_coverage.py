"""Behavioral coverage for the StatusNotifier tray icon client."""

from types import SimpleNamespace

import pytest

from viboard.gtk import GLib
from viboard.ui.tray_icon import StatusNotifierTrayIcon


class FakeReply:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return (self.value,)


class FakeConnection:
    def __init__(self, name_reply=1, release_error=None):
        self.name_reply = name_reply
        self.release_error = release_error
        self.calls = []
        self.registered = {}
        self.unregistered = []
        self.signals = []
        self.next_id = 1

    def call_sync(
        self, bus_name, path, interface, method, parameters, reply_type,
        flags, timeout, cancellable,
    ):
        self.calls.append((bus_name, method))
        if method == "ReleaseName" and self.release_error is not None:
            raise self.release_error
        if method == "RequestName":
            return FakeReply(self.name_reply)
        if method == "ReleaseName":
            return FakeReply(1)
        return None

    def register_object(self, path, interface, method_callback, get_callback, data):
        registration_id = self.next_id
        self.next_id += 1
        self.registered[registration_id] = (path, interface, method_callback, get_callback)
        return registration_id

    def unregister_object(self, registration_id):
        self.unregistered.append(registration_id)

    def emit_signal(self, *args):
        self.signals.append(args)


class FakeParams:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return self.value


class FakeInvocation:
    def __init__(self):
        self.values = []
        self.errors = []

    def return_value(self, value):
        self.values.append(value)

    def return_dbus_error(self, name, message):
        self.errors.append((name, message))


class FakeTray:
    def __init__(self):
        self.events = []

    def on_tray_activate(self, widget):
        self.events.append(("activate", widget))

    def on_tray_about(self, widget):
        self.events.append(("about", widget))

    def on_tray_quit(self, widget):
        self.events.append(("quit", widget))

    def popup_tray_menu_at_coordinates(self, x, y):
        self.events.append(("popup", x, y))

    def get_tray_icon_pixbuf(self):
        return FakePixbuf()

    def get_tray_layout_choices(self):
        return [("en", "English"), ("hu", "Hungarian")]


class FakePixbuf:
    def __init__(self, n_channels=4):
        self.n_channels = n_channels

    def get_width(self):
        return 2

    def get_height(self):
        return 1

    def get_rowstride(self):
        return 8

    def get_n_channels(self):
        return self.n_channels

    def get_pixels(self):
        if self.n_channels == 4:
            return bytes((10, 20, 30, 40, 50, 60, 70, 80))
        return bytes((10, 20, 30, 50, 60, 70))


def make_window():
    return SimpleNamespace(
        tray=FakeTray(),
        layouts=SimpleNamespace(keyboard_layout="en"),
        settings_ui=SimpleNamespace(open_settings_dialog=lambda widget: None),
        get_visible=lambda: True,
    )


def test_notifier_registration_and_unregister_paths():
    window = make_window()
    connection = FakeConnection()
    notifier = StatusNotifierTrayIcon(window, "test-icon", connection=connection)

    assert notifier.name_acquired is True
    assert notifier.registration_id is not None
    assert notifier.menu_registration_id is not None
    assert ("org.kde.StatusNotifierWatcher", "RegisterStatusNotifierItem") in connection.calls
    assert set(connection.registered) == {
        notifier.menu_registration_id,
        notifier.registration_id,
    }

    notifier.unregister()
    assert notifier.name_acquired is False
    assert notifier.registration_id is None
    assert notifier.menu_registration_id is None
    assert set(connection.unregistered) == {1, 2}
    assert ("org.freedesktop.DBus", "ReleaseName") in connection.calls
    notifier.unregister()

    with pytest.raises(RuntimeError):
        StatusNotifierTrayIcon(
            make_window(), "test-icon", connection=FakeConnection(name_reply=2)
        )

    release_error = StatusNotifierTrayIcon(
        make_window(),
        "test-icon",
        connection=FakeConnection(release_error=RuntimeError("release failed")),
    )
    release_error.unregister()


def test_notifier_method_call_handlers():
    notifier = StatusNotifierTrayIcon(make_window(), "test-icon", register=False)

    invocation = FakeInvocation()
    notifier.on_method_call(
        None, None, None, None, "Activate", FakeParams(()), invocation
    )
    notifier.on_method_call(
        None, None, None, None, "ContextMenu", FakeParams((12, 34)), invocation
    )
    notifier.on_method_call(
        None, None, None, None, "SecondaryActivate", FakeParams(()), invocation
    )
    notifier.on_method_call(
        None, None, None, None, "Scroll", FakeParams((1, "vertical")), invocation
    )
    notifier.on_method_call(
        None, None, None, None, "Unknown", FakeParams(()), invocation
    )

    assert len(invocation.values) == 4
    assert invocation.errors == [
        (
            "org.kde.StatusNotifierItem.Error.NotSupported",
            "Unsupported tray method: Unknown",
        )
    ]
    GLib.MainContext.default().iteration(False)


def test_icon_pixmap_and_property_rendering():
    window = make_window()
    notifier = StatusNotifierTrayIcon(window, "test-icon", register=False)

    assert notifier.get_icon_pixmap() == [
        (2, 1, bytes((40, 10, 20, 30, 80, 50, 60, 70)))
    ]
    assert notifier.get_icon_pixmap() is notifier.get_icon_pixmap()

    window.tray.get_tray_icon_pixbuf = lambda: FakePixbuf(n_channels=3)
    rgb_notifier = StatusNotifierTrayIcon(window, "test-icon", register=False)
    assert rgb_notifier.get_icon_pixmap() == [
        (2, 1, bytes((255, 10, 20, 30, 255, 50, 60, 70)))
    ]
    window.tray.get_tray_icon_pixbuf = lambda: None
    assert StatusNotifierTrayIcon(
        window, "test-icon", register=False
    ).get_icon_pixmap() == []

    values = notifier.get_property_values()
    assert values["Id"].unpack() == "viboard"
    assert notifier.get_property_values() is values
    assert notifier.on_get_property(None, None, None, None, "IconName") is values["IconName"]
    assert notifier.on_get_property(None, None, None, None, "Missing") is None


def test_menu_methods_and_signal_emission():
    notifier = StatusNotifierTrayIcon(make_window(), "test-icon", register=False)
    connection = FakeConnection()
    notifier.connection = connection
    notifier.menu_registration_id = 1

    invocation = FakeInvocation()
    notifier.on_menu_method_call(
        None, None, None, None, "GetProperty",
        FakeParams((13, "label")), invocation,
    )
    notifier.on_menu_method_call(
        None, None, None, None, "Event",
        FakeParams((9999, "clicked", None, 0)), invocation,
    )
    notifier.on_menu_method_call(
        None, None, None, None, "EventGroup",
        FakeParams(([(9999, "opened", None, 0)],)), invocation,
    )
    notifier.on_menu_method_call(
        None, None, None, None, "AboutToShow", FakeParams((0,)), invocation
    )
    notifier.on_menu_method_call(
        None, None, None, None, "AboutToShowGroup",
        FakeParams(([1],)), invocation,
    )
    notifier.on_menu_method_call(
        None, None, None, None, "Unsupported", FakeParams(()), invocation
    )
    assert invocation.errors == [
        (
            "com.canonical.dbusmenu.Error.NotSupported",
            "Unsupported menu method: Unsupported",
        )
    ]
    assert notifier.on_menu_get_property(
        None, None, None, None, "Version"
    ).unpack() == 3
    assert notifier.on_menu_get_property(
        None, None, None, None, "Unknown"
    ) is None

    connection.signals.clear()
    notifier.emit_menu_updated()
    assert len(connection.signals) == 2
    assert connection.signals[0][3] == "LayoutUpdated"

    connection.signals.clear()
    notifier.get_toggle_state_updates = lambda: []
    notifier.emit_menu_updated()
    assert len(connection.signals) == 1

    notifier.menu_registration_id = None
    connection.signals.clear()
    notifier.emit_menu_updated()
    assert connection.signals == []
