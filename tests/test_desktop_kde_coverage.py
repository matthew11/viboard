"""Coverage for KDE window-rule, output-map and D-Bus lifecycle helpers."""

from dataclasses import replace
from types import SimpleNamespace

from viboard.gtk import GLib
from viboard.platform import desktop_kde
from viboard.platform.desktop import DesktopCallbacks
from viboard.platform.desktop_kde import (
    ActiveOutputTracker,
    KdeDesktopBackend,
    KdeOutputMap,
    KdePanelOutputProvider,
)
from viboard.platform.display_server import WaylandDisplayServerBackend


class FakeReply:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return (self.value,)


class FakeResult:
    def __init__(self, value=None, error=None):
        self.value = value
        self.error = error


class FakeConnection:
    def __init__(self, sync=None, call_results=None, call_error=None):
        self.sync = dict(sync or {})
        self.call_results = dict(call_results or {})
        self.call_error = call_error
        self.calls = []
        self.messages = []
        self.flushed = 0
        self.subscriptions = []
        self.unsubscribed = []

    def call_sync(self, bus_name, path, interface, method, parameters, *args):
        self.calls.append((bus_name, method))
        value = self.sync.get(method)
        if isinstance(value, Exception):
            raise value
        return FakeReply(value if value is not None else (False,))

    def call(
        self, bus_name, path, interface, method, parameters, reply_type,
        flags, timeout, cancellable, callback, user_data,
    ):
        self.calls.append((bus_name, method))
        if self.call_error is not None:
            raise self.call_error
        if callback is not None:
            value = self.call_results.get(method)
            error = value if isinstance(value, BaseException) else None
            callback(
                self,
                FakeResult(None if error is not None else value, error),
                user_data,
            )

    def call_finish(self, result):
        if getattr(result, "error", None) is not None:
            raise result.error
        return FakeReply(result.value)

    def signal_subscribe(self, *args):
        subscription_id = len(self.subscriptions) + 1
        self.subscriptions.append((subscription_id, args))
        return subscription_id

    def signal_unsubscribe(self, subscription_id):
        self.unsubscribed.append(subscription_id)

    def send_message(self, message, flags):
        self.messages.append((message, flags))
        if self.call_error is not None:
            raise self.call_error

    def flush_sync(self, cancellable=None):
        self.flushed += 1


def test_kwin_rule_env_overrides_and_config_path_branches(desktop_env, tmp_path):
    environment = desktop_env
    environment.clear()
    home = tmp_path / "home"
    home.mkdir()
    environment["HOME"] = str(home)
    environment["XDG_CONFIG_HOME"] = str(tmp_path / "config")

    assert desktop_kde.get_kwin_rule_name() == (
        "viboard-dev"
        if desktop_kde.APP_ID != desktop_kde.BASE_APP_ID
        else "viboard"
    )
    assert desktop_kde.get_kwin_rules_config_file() == str(
        tmp_path / "config" / "kwinrulesrc"
    )

    environment["VIBOARD_RULE_NAME"] = "custom-rule"
    environment["VIBOARD_RULE_DESCRIPTION"] = "custom description"
    assert desktop_kde.get_kwin_rule_name() == "custom-rule"
    assert desktop_kde.get_kwin_rule_description() == "custom description"
    environment["VIBOARD_PREFIX"] = str(home / "prefix")
    assert desktop_kde.get_kwin_rules_config_file() == str(
        tmp_path / "config" / "kwinrulesrc"
    )
    environment.pop("VIBOARD_RULE_DESCRIPTION")
    assert desktop_kde.get_kwin_rule_description() == (
        "viboard always on top, no focus"
        if desktop_kde.APP_ID == desktop_kde.BASE_APP_ID
        else f"{desktop_kde.APP_DISPLAY_NAME} development build, "
        "always on top, no focus"
    )


def test_kwin_rule_failure_and_reload_paths(desktop_env, tmp_path):
    environment = desktop_env
    environment.clear()
    environment["HOME"] = str(tmp_path)
    environment["XDG_CONFIG_HOME"] = str(tmp_path / "config")

    assert desktop_kde.write_kwin_rule(str(tmp_path)) is False
    assert desktop_kde.export_kwin_rule(str(tmp_path)) is False
    assert desktop_kde.kwin_rule_installed(str(tmp_path)) is False

    connection = FakeConnection(call_error=GLib.Error("no bus"))
    desktop_kde.reload_kwin_rules(connection)
    desktop_kde._kwin_reconfigure_done(
        FakeConnection(), FakeResult(error=GLib.Error("late")), None
    )

    good = FakeConnection()
    desktop_kde.reload_kwin_rules(good)
    desktop_kde._kwin_reconfigure_done(good, FakeResult(None), None)
    assert ("org.kde.KWin", "reconfigure") in good.calls

    assert desktop_kde.install_kwin_rule(connection=good) is True
    assert desktop_kde.install_kwin_rule(connection=good) is False
    assert desktop_kde.install_kwin_rule(force=True, connection=good) is True


def test_read_kde_options_variants(desktop_env, tmp_path):
    environment = desktop_env
    environment.clear()
    environment["HOME"] = str(tmp_path)
    assert desktop_kde.read_kde_options() == ((), "pc105")

    config_dir = tmp_path / ".config"
    config_dir.mkdir()
    (config_dir / "kxkbrc").write_text(
        "[Layout]\nOptionsList=ctrl:nocaps, compose:ralt\nModel=pc104\n"
    )
    assert desktop_kde.read_kde_options() == (
        ("ctrl:nocaps", "compose:ralt"),
        "pc104",
    )
    (config_dir / "kxkbrc").write_text("[Other]\nKey=value\n")
    assert desktop_kde.read_kde_options() == ((), "pc105")


class FakeGeometry:
    def __init__(self, x, y, width, height):
        self.x = x
        self.y = y
        self.width = width
        self.height = height


class FakeMonitor:
    def __init__(self, x, y, width, height):
        self.geometry = FakeGeometry(x, y, width, height)

    def get_geometry(self):
        return self.geometry


class FakeDisplay:
    def __init__(self, monitors):
        self.monitors = monitors

    def get_n_monitors(self):
        return len(self.monitors)

    def get_monitor(self, index):
        return self.monitors[index]


SUPPORT_INFO = """
Screen 0:
---------
Name: eDP-1
Enabled: 1
Geometry: 0,0,1920x1080

Screen 1:
---------
Name: DP-1
Enabled: 1
Geometry: 1920,0,1920x1080

Screen 2:
---------
Name: Disabled-1
Enabled: 0
Geometry: 3840,0,1920x1080

Screen 3:
---------
Name: Broken
"""


def test_kde_output_map_policies_and_failures():
    monitor0 = FakeMonitor(0, 0, 1920, 1080)
    monitor1 = FakeMonitor(1920, 0, 1920, 1080)
    display = FakeDisplay([monitor0, monitor1])
    connection = FakeConnection(
        sync={
            "supportInformation": SUPPORT_INFO,
            "activeOutputName": "DP-1",
        }
    )
    output_map = KdeOutputMap(
        connection=connection, display_getter=lambda: display
    )

    assert KdeOutputMap.parse_support_information("") == {}
    assert output_map.refresh() is True
    assert output_map.connector_for_monitor(None) is None
    assert output_map.connector_for_monitor(monitor0) == "eDP-1"
    assert output_map.connector_for_monitor(monitor1) == "DP-1"
    assert output_map.monitor_for_connector("DP-1") is monitor1
    assert output_map.monitor_for_connector("Disabled-1") is None
    assert output_map.monitor_for_connector("") is None
    assert output_map.internal_connector() == "eDP-1"
    assert output_map.first_connector() == "eDP-1"
    assert output_map.query_active_output() == "DP-1"

    for policy in (
        desktop_kde.DOCK_MONITOR_BUILT_IN,
        desktop_kde.DOCK_MONITOR_LAST_USED,
        "active",
    ):
        monitor, connector = output_map.resolve(policy, "eDP-1")
        assert monitor is not None
        assert connector in ("eDP-1", "DP-1")

    output_map.invalidate()
    connection.sync = {
        "supportInformation": GLib.Error("no kwin"),
        "activeOutputName": "DP-1",
    }
    assert output_map.refresh() is False
    assert output_map.query_active_output() == "DP-1"

    connection.sync = {"supportInformation": "no screens", "activeOutputName": GLib.Error("x")}
    output_map.invalidate()
    assert output_map.refresh() is False
    assert output_map.query_active_output() is None
    assert KdeOutputMap(
        connection=FakeConnection(
            sync={"supportInformation": GLib.Error("no bus")}
        ),
        display_getter=lambda: None,
    ).resolve("active") == (None, None)


def test_active_output_tracker_and_provider():
    monitor = FakeMonitor(0, 0, 1920, 1080)
    monitor1 = FakeMonitor(1920, 0, 1920, 1080)
    display = FakeDisplay([monitor, monitor1])
    connection = FakeConnection(
        sync={
            "supportInformation": SUPPORT_INFO,
            "activeOutputName": "DP-1",
        },
        call_results={"activeOutputName": "DP-1"},
    )
    changes = []
    tracker = ActiveOutputTracker(changes.append, connection=connection)
    tracker.start()
    tracker.start()
    assert changes == ["DP-1"]
    tracker._on_result(
        connection, FakeResult(error=GLib.Error("failed")), None
    )
    tracker.stop()
    tracker.stop()

    failing = ActiveOutputTracker(changes.append, connection=FakeConnection(call_error=GLib.Error("bus")))
    failing.start()
    failing.stop()

    output_map = KdeOutputMap(
        connection=connection, display_getter=lambda: display
    )
    provider = KdePanelOutputProvider(
        output_map=output_map, active_tracker=tracker
    )
    assert provider.resolve("active") == (monitor1, "DP-1")
    assert provider.refresh() is True
    assert provider.query_active_output() == "DP-1"
    assert provider.monitor_for_connector("DP-1") is monitor1
    active = []
    assert provider.start_active_tracking(
        lambda m, n: active.append((m, n))
    ) is True
    provider._on_active_output("DP-1")
    assert active == [(monitor1, "DP-1")]
    provider._on_active_output("missing")
    assert provider.stop_active_tracking() is True


def test_kde_backend_support_status_and_osk_branches(desktop_env, tmp_path):

    environment = desktop_env
    environment.clear()
    environment["HOME"] = str(tmp_path)
    environment["XDG_CONFIG_HOME"] = str(tmp_path / "config")
    connection = FakeConnection()
    overlay = SimpleNamespace(attached=[], attach=lambda window: overlay.attached.append(window))
    panel = SimpleNamespace(
        visible=[],
        show=lambda: panel.visible.append(True),
        hide=lambda: panel.visible.append(False),
    )
    backend = KdeDesktopBackend(
        display_server=WaylandDisplayServerBackend(),
        connection=connection,
        lockscreen_overlay_detector=lambda: overlay,
        input_panel_detector=lambda: panel,
    )

    assert backend.get_support_status().state == "not-installed"
    assert desktop_kde.write_kwin_rule() is True
    assert backend.get_support_status().state == "active"
    backend.capabilities = replace(backend.capabilities, support_install=False)
    assert backend.get_support_status().state == "export-only"
    backend.capabilities = replace(
        backend.capabilities, support_install=False, support_export=False
    )
    assert backend.get_support_status() is None
    assert backend.export_support_script(str(tmp_path / "x.kwinrule")) is False
    assert backend.get_support_export_info().suffix == ".kwinrule"
    assert "sandbox" in backend.get_sandbox_support_warning()[1]

    backend.capabilities = replace(
        backend.capabilities, support_install=True, support_export=True
    )
    backend.start(DesktopCallbacks())
    backend.set_keyboard_visible(True)
    backend.set_keyboard_visible(False)
    assert panel.visible == [True, False]
    backend.force_activate_keyboard()
    backend.deactivate_keyboard()
    backend._on_osk_property_done(
        connection, FakeResult(error=GLib.Error("done")), None
    )
    backend._on_force_activate_done(
        connection, FakeResult(error=GLib.Error("done")), None
    )
    assert backend.attach_lockscreen_window(object()) is True
    backend._lockscreen_overlay = None
    assert backend.attach_lockscreen_window(object()) is False

    assert backend._dbus_name_has_owner(
        FakeConnection(sync={"NameHasOwner": True}), "name"
    ) is True
    assert backend._dbus_name_has_owner(
        FakeConnection(sync={"NameHasOwner": GLib.Error("bus")}), "name"
    ) is False

    focus = []
    backend._connection = None
    backend.refresh_focus_state(focus.append)
    backend._connection = connection
    backend._ignore_focus_until = 0
    connection.call_results["Get"] = True
    backend.refresh_focus_state(focus.append)
    assert focus == [True]


def test_kde_layout_async_error_fallbacks(desktop_env, tmp_path):
    desktop_env.clear()
    desktop_env["HOME"] = str(tmp_path)
    backend = KdeDesktopBackend(
        display_server=WaylandDisplayServerBackend()
    )
    connection = FakeConnection(
        call_results={
            "getLayoutsList": GLib.Error("failed"),
            "getCurrentLayout": "hu",
        }
    )
    backend._connection = connection
    detected = []
    backend.detect_layout_async(detected.append)
    assert detected == [("hu", "")]

    connection.call_results = {
        "getLayoutsList": [("us", "")],
        "getLayout": 99,
        "getCurrentLayout": "de",
    }
    detected.clear()
    backend.detect_layout_async(detected.append)
    assert detected == [("de", "")]

    connection.call_results = {
        "getLayoutsList": [("us",)],
        "getLayout": GLib.Error("index failed"),
        "getCurrentLayout": GLib.Error("failed"),
    }
    detected.clear()
    backend.detect_layout_async(detected.append)
    assert detected == [None]

    failing_backend = KdeDesktopBackend(
        display_server=WaylandDisplayServerBackend(),
        connection_factory=lambda: (_ for _ in ()).throw(GLib.Error("no bus")),
    )
    detected.clear()
    failing_backend.detect_layout_async(detected.append)
    assert detected == [None]

    class X11Display:
        pass

    assert backend.read_xkb_config() == ((), "pc105")
    assert backend.create_backdrop_blur(
        SimpleNamespace(get_display=lambda: X11Display())
    ) is not None
    backend.capabilities = replace(backend.capabilities, backdrop_blur=False)
    assert backend.create_backdrop_blur(
        SimpleNamespace(get_display=lambda: None)
    ) is None
