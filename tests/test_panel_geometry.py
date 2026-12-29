"""Pure tests for shared panel geometry helpers."""

from types import SimpleNamespace

from viboard.platform import panel_geometry


class FakeMonitor:
    def __init__(self, x, y, width, height):
        self._geometry = SimpleNamespace(
            x=x, y=y, width=width, height=height
        )

    def get_geometry(self):
        return self._geometry


class FakeDisplay:
    def __init__(self, monitors):
        self.monitors = monitors

    def get_n_monitors(self):
        return len(self.monitors)

    def get_monitor(self, index):
        return self.monitors[index]


def test_monitor_rect_returns_geometry_tuple():
    monitor = FakeMonitor(10, 20, 800, 600)

    assert panel_geometry.monitor_rect(monitor) == (10, 20, 800, 600)


def test_first_monitor_handles_missing_display():
    assert panel_geometry.first_monitor(None) is None
    display = FakeDisplay([FakeMonitor(0, 0, 100, 100)])
    assert panel_geometry.first_monitor(display) is display.monitors[0]


def test_find_monitor_for_rect_tolerates_small_rounding_delta():
    first = FakeMonitor(0, 0, 800, 600)
    second = FakeMonitor(800, 0, 800, 600)
    display = FakeDisplay([first, second])

    assert (
        panel_geometry.find_monitor_for_rect(display, (801, 1, 798, 599))
        is second
    )
    assert panel_geometry.find_monitor_for_rect(display, (0, 0, 100, 100)) is None


def test_screen_primary_monitor_falls_back_to_first(monkeypatch):
    monitor = FakeMonitor(0, 0, 100, 100)
    display = FakeDisplay([monitor])
    monkeypatch.setattr(panel_geometry.Gdk.Screen, "get_default", lambda: None)

    assert panel_geometry.screen_primary_monitor(display) is monitor
