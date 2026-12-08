"""Tests for the docked-panel backend helpers."""

from types import SimpleNamespace

from viboard import panel


SUPPORT_INFORMATION = """
KWin tamogatasi informacio:
==========================

Screens
=======
Number of Screens: 2

Screen 0:
---------
Name: eDP-1
Enabled: 1
Geometry: 1920,13,1600x1067
Physical size: 274x183mm
Scale: 1.8

Screen 1:
---------
Name: DP-1
Enabled: 1
Geometry: 0,0,1920x1080
Physical size: 509x286mm
Scale: 1

Compositing
===========
Compositing is active
"""


class FakeMonitor:
    def __init__(self, x, y, width, height):
        self._rect = SimpleNamespace(x=x, y=y, width=width, height=height)

    def get_geometry(self):
        return self._rect


class FakeDisplay:
    def __init__(self, monitors):
        self.monitors = monitors

    def get_n_monitors(self):
        return len(self.monitors)

    def get_monitor(self, index):
        return self.monitors[index]


def test_parse_support_information_reads_connectors_and_geometry():
    outputs = panel.KdeOutputMap.parse_support_information(SUPPORT_INFORMATION)

    assert outputs == {
        "eDP-1": (1920, 13, 1600, 1067, True),
        "DP-1": (0, 0, 1920, 1080, True),
    }


def test_parse_support_information_handles_missing_enabled_and_garbage():
    text = """
Screen 0:
---------
Name: eDP-1
Geometry: 0,0,1920x1080

Screen 1:
---------
Name: HDMI-A-1
Enabled: 0
Geometry: 1920,0,1920x1080
"""
    outputs = panel.KdeOutputMap.parse_support_information(text)

    assert outputs["eDP-1"] == (0, 0, 1920, 1080, True)
    assert outputs["HDMI-A-1"] == (1920, 0, 1920, 1080, False)


def test_internal_connector_detection():
    assert panel._is_internal_connector("eDP-1")
    assert panel._is_internal_connector("LVDS-1")
    assert panel._is_internal_connector("DSI-1")
    assert not panel._is_internal_connector("DP-1")
    assert not panel._is_internal_connector("HDMI-A-1")
    assert not panel._is_internal_connector(None)


def make_output_map(monkeypatch, outputs):
    display = FakeDisplay(
        [
            FakeMonitor(1920, 13, 1600, 1067),
            FakeMonitor(0, 0, 1920, 1080),
        ]
    )
    monkeypatch.setattr(panel, "_display", lambda: display)
    output_map = panel.KdeOutputMap()
    output_map._outputs = outputs
    output_map._loaded = True
    return output_map, display


def test_resolve_built_in_prefers_internal_output(monkeypatch):
    output_map, display = make_output_map(
        monkeypatch,
        {
            "eDP-1": (1920, 13, 1600, 1067, True),
            "DP-1": (0, 0, 1920, 1080, True),
        },
    )
    monkeypatch.setattr(
        output_map, "query_active_output", lambda: "DP-1"
    )

    monitor, connector = output_map.resolve(
        panel.DOCK_MONITOR_BUILT_IN, "DP-1"
    )

    assert connector == "eDP-1"
    assert monitor is display.monitors[0]


def test_resolve_active_uses_kwin_active_output(monkeypatch):
    output_map, display = make_output_map(
        monkeypatch,
        {
            "eDP-1": (1920, 13, 1600, 1067, True),
            "DP-1": (0, 0, 1920, 1080, True),
        },
    )
    monkeypatch.setattr(
        output_map, "query_active_output", lambda: "DP-1"
    )

    monitor, connector = output_map.resolve(
        panel.DOCK_MONITOR_ACTIVE, "eDP-1"
    )

    assert connector == "DP-1"
    assert monitor is display.monitors[1]


def test_resolve_last_used_uses_saved_connector(monkeypatch):
    output_map, display = make_output_map(
        monkeypatch,
        {
            "eDP-1": (1920, 13, 1600, 1067, True),
            "DP-1": (0, 0, 1920, 1080, True),
        },
    )
    monkeypatch.setattr(
        output_map, "query_active_output", lambda: "eDP-1"
    )

    monitor, connector = output_map.resolve(
        panel.DOCK_MONITOR_LAST_USED, "DP-1"
    )

    assert connector == "DP-1"
    assert monitor is display.monitors[1]


def test_resolve_built_in_falls_back_when_no_internal_output(monkeypatch):
    output_map, display = make_output_map(
        monkeypatch,
        {"DP-1": (0, 0, 1920, 1080, True)},
    )
    monkeypatch.setattr(
        output_map, "query_active_output", lambda: "DP-1"
    )

    monitor, connector = output_map.resolve(
        panel.DOCK_MONITOR_BUILT_IN, "DP-1"
    )

    assert connector == "DP-1"
    assert monitor is display.monitors[1]


def test_resolve_active_falls_back_when_kwin_returns_nothing(monkeypatch):
    output_map, display = make_output_map(
        monkeypatch,
        {
            "eDP-1": (1920, 13, 1600, 1067, True),
            "DP-1": (0, 0, 1920, 1080, True),
        },
    )
    monkeypatch.setattr(output_map, "query_active_output", lambda: None)

    monitor, connector = output_map.resolve(
        panel.DOCK_MONITOR_ACTIVE, "DP-1"
    )

    assert connector == "eDP-1"
    assert monitor is display.monitors[0]


def test_resolve_ignores_disabled_outputs(monkeypatch):
    output_map, display = make_output_map(
        monkeypatch,
        {
            "eDP-1": (1920, 13, 1600, 1067, False),
            "DP-1": (0, 0, 1920, 1080, True),
        },
    )
    monkeypatch.setattr(output_map, "query_active_output", lambda: None)

    monitor, connector = output_map.resolve(
        panel.DOCK_MONITOR_BUILT_IN, "eDP-1"
    )

    assert connector == "DP-1"
    assert monitor is display.monitors[1]


def test_monitor_geometry_mismatch_does_not_select_a_random_monitor(monkeypatch):
    output_map, _display = make_output_map(
        monkeypatch,
        {"DP-1": (5000, 5000, 1920, 1080, True)},
    )

    assert output_map.monitor_for_connector("DP-1") is None
