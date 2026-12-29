"""Tests for the docked-panel backend helpers."""

from types import SimpleNamespace

import pytest

from viboard.platform import desktop_kde, panel

SUPPORT_INFORMATION = """
KWin tamogatasi informacio:
==========================

Screens
=====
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
    outputs = desktop_kde.KdeOutputMap.parse_support_information(SUPPORT_INFORMATION)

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
    outputs = desktop_kde.KdeOutputMap.parse_support_information(text)

    assert outputs["eDP-1"] == (0, 0, 1920, 1080, True)
    assert outputs["HDMI-A-1"] == (1920, 0, 1920, 1080, False)


def test_internal_connector_detection():
    assert desktop_kde._is_internal_connector("eDP-1")
    assert desktop_kde._is_internal_connector("LVDS-1")
    assert desktop_kde._is_internal_connector("DSI-1")
    assert not desktop_kde._is_internal_connector("DP-1")
    assert not desktop_kde._is_internal_connector("HDMI-A-1")
    assert not desktop_kde._is_internal_connector(None)


def make_output_map(monkeypatch, outputs):
    display = FakeDisplay(
        [
            FakeMonitor(1920, 13, 1600, 1067),
            FakeMonitor(0, 0, 1920, 1080),
        ]
    )
    monkeypatch.setattr(desktop_kde, "get_display", lambda: display)
    output_map = desktop_kde.KdeOutputMap()
    output_map._outputs = outputs
    output_map._loaded = True
    return output_map, display


BOTH_OUTPUTS = {
    "eDP-1": (1920, 13, 1600, 1067, True),
    "DP-1": (0, 0, 1920, 1080, True),
}
RESOLVE_CASES = [
    pytest.param(
        panel.DOCK_MONITOR_BUILT_IN,
        "DP-1",
        BOTH_OUTPUTS,
        "DP-1",
        "eDP-1",
        0,
        id="built-in-prefers-internal",
    ),
    pytest.param(
        panel.DOCK_MONITOR_ACTIVE,
        "eDP-1",
        BOTH_OUTPUTS,
        "DP-1",
        "DP-1",
        1,
        id="active-uses-kwin-output",
    ),
    pytest.param(
        panel.DOCK_MONITOR_LAST_USED,
        "DP-1",
        BOTH_OUTPUTS,
        "eDP-1",
        "DP-1",
        1,
        id="last-used-uses-saved-connector",
    ),
    pytest.param(
        panel.DOCK_MONITOR_BUILT_IN,
        "DP-1",
        {"DP-1": (0, 0, 1920, 1080, True)},
        "DP-1",
        "DP-1",
        1,
        id="built-in-falls-back",
    ),
    pytest.param(
        panel.DOCK_MONITOR_ACTIVE,
        "DP-1",
        BOTH_OUTPUTS,
        None,
        "eDP-1",
        0,
        id="active-falls-back",
    ),
    pytest.param(
        panel.DOCK_MONITOR_BUILT_IN,
        "eDP-1",
        {
            "eDP-1": (1920, 13, 1600, 1067, False),
            "DP-1": (0, 0, 1920, 1080, True),
        },
        None,
        "DP-1",
        1,
        id="ignores-disabled-output",
    ),
]


@pytest.mark.parametrize(
    "policy,last_output,outputs,active,expected,expected_index",
    RESOLVE_CASES,
)
def test_resolve_selects_the_expected_output(
    monkeypatch,
    policy,
    last_output,
    outputs,
    active,
    expected,
    expected_index,
):
    output_map, display = make_output_map(monkeypatch, outputs)
    monkeypatch.setattr(output_map, "query_active_output", lambda: active)

    monitor, connector = output_map.resolve(policy, last_output)

    assert connector == expected
    assert monitor is display.monitors[expected_index]


def test_monitor_geometry_mismatch_does_not_select_a_random_monitor(monkeypatch):
    output_map, _display = make_output_map(
        monkeypatch,
        {"DP-1": (5000, 5000, 1920, 1080, True)},
    )

    assert output_map.monitor_for_connector("DP-1") is None

def test_layer_shell_backend_delegates_to_output_provider():
    from viboard.platform.panel_layer_shell import LayerShellPanelBackend

    class Provider:
        def resolve(self, policy, last_output=None):
            return ("monitor", policy, last_output)

        def refresh(self):
            return "refreshed"

        def query_active_output(self):
            return "DP-1"

        def start_active_tracking(self, callback):
            callback("DP-1")
            return "started"

        def stop_active_tracking(self):
            return "stopped"

    backend = LayerShellPanelBackend.__new__(LayerShellPanelBackend)
    backend._output_provider = Provider()
    tracked = []

    assert backend.resolve_monitor("active", "HDMI-A-1") == (
        "monitor",
        "active",
        "HDMI-A-1",
    )
    assert backend.refresh_outputs() == "refreshed"
    assert backend.query_active_output() == "DP-1"
    assert backend.start_active_tracking(tracked.append) == "started"
    assert tracked == ["DP-1"]
    assert backend.stop_active_tracking() == "stopped"
