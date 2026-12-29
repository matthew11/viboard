"""Tests for the keyboard window's resizing behaviour."""

from types import SimpleNamespace


class FakeScreen:
    """Minimal stand-in for Gdk.Screen used by place_at_bottom_full_width."""

    def __init__(self, geometry, workarea):
        self.geometry = geometry
        self.workarea = workarea

    def get_n_monitors(self):
        return 1

    def get_primary_monitor(self):
        return 0

    def get_monitor_geometry(self, monitor):
        return self.geometry

    def get_monitor_workarea(self, monitor):
        return self.workarea


def install_fake_screen(keyboard, monkeypatch, workarea_height=1040):
    screen = FakeScreen(
        SimpleNamespace(x=0, y=0, width=1920, height=1080),
        SimpleNamespace(x=0, y=20, width=1920, height=workarea_height),
    )
    monkeypatch.setattr(keyboard, "get_screen", lambda: screen)
    return screen


def test_window_has_no_fixed_minimum_size(keyboard):
    # The window should let GTK derive its minimum from the child widgets so
    # that the user can shrink it below the default 480x370 size.
    assert keyboard.get_size_request() == (-1, -1)
    assert keyboard.get_resizable()


def test_lockscreen_uses_configured_height(make_keyboard, monkeypatch):
    keyboard = make_keyboard(role="lockscreen")
    install_fake_screen(keyboard, monkeypatch)
    keyboard.lockscreen_height = 400

    keyboard.panel_mode.place_at_bottom_full_width()

    # The lock screen surface must request its height explicitly; otherwise
    # layer-shell collapses it to the GTK-computed minimum.
    assert keyboard.get_size_request() == (-1, 400)
    assert keyboard.width == 1920
    assert keyboard.height == 400


def test_lockscreen_accepts_explicit_height(make_keyboard, monkeypatch):
    keyboard = make_keyboard(role="lockscreen")
    install_fake_screen(keyboard, monkeypatch)

    keyboard.panel_mode.place_at_bottom_full_width(300)

    assert keyboard.get_size_request() == (-1, 300)


def test_lockscreen_height_is_clamped_to_workarea(make_keyboard, monkeypatch):
    keyboard = make_keyboard(role="lockscreen")
    install_fake_screen(keyboard, monkeypatch, workarea_height=200)

    keyboard.panel_mode.place_at_bottom_full_width(400)

    assert keyboard.get_size_request() == (-1, 200)


def test_normal_window_does_not_set_a_height_request(keyboard, monkeypatch):
    install_fake_screen(keyboard, monkeypatch)

    keyboard.panel_mode.place_at_bottom_full_width(400)

    assert keyboard.get_size_request() == (-1, -1)


class FakeAllocation:
    def __init__(self, height):
        self.height = height

    def get_allocated_height(self):
        return self.height


def suggestion_height_for_split(keyboard, monkeypatch, grid_height, strip_height):
    monkeypatch.setattr(keyboard.grid_ui, "grid", FakeAllocation(grid_height))
    monkeypatch.setattr(
        keyboard.suggestions_ui,
        "suggestion_revealer",
        FakeAllocation(strip_height),
    )
    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.suggestions_ui._last_suggestion_scale = None
    keyboard.suggestions_ui.suggestion_bar_height = 0
    keyboard.suggestions_ui.update_suggestion_bar_scale()
    return keyboard.suggestions_ui.suggestion_height_spacer._target_height


def test_suggestion_height_depends_only_on_the_shared_space(
    keyboard, monkeypatch
):
    # The strip height must be derived from the total space shared by the grid
    # and the strip, never from the current grid allocation. Otherwise changing
    # the strip resizes the grid, which feeds back into the next strip height.
    target_a = suggestion_height_for_split(keyboard, monkeypatch, 421, 79)
    target_b = suggestion_height_for_split(keyboard, monkeypatch, 400, 100)
    target_c = suggestion_height_for_split(keyboard, monkeypatch, 450, 50)

    assert target_a == target_b == target_c


def test_suggestion_height_is_monotonic(keyboard):
    heights = [
        keyboard.suggestions_ui.compute_suggestion_bar_height(available, 5, 3, 1)
        for available in range(50, 900)
    ]

    for previous, current in zip(heights, heights[1:], strict=False):
        assert 0 <= current - previous <= 1


def test_suggestion_strip_refresh_is_coalesced(keyboard, monkeypatch):
    scheduled = []
    monkeypatch.setattr(
        "viboard.ui.window.GLib.idle_add",
        lambda callback, *args, **kwargs: scheduled.append(callback),
    )
    keyboard.suggestions_ui._suggestion_refresh_pending = False

    keyboard.suggestions_ui.schedule_suggestion_strip_refresh()
    keyboard.suggestions_ui.schedule_suggestion_strip_refresh()

    assert len(scheduled) == 1
    assert keyboard.suggestions_ui._suggestion_refresh_pending

    keyboard.suggestions_ui.refresh_suggestion_strip_layout()
    assert not keyboard.suggestions_ui._suggestion_refresh_pending

def test_suggestion_scale_updates_are_coalesced_until_after_allocation(
    keyboard, monkeypatch
):
    scheduled = []
    monkeypatch.setattr(
        "viboard.ui.window.GLib.idle_add",
        lambda callback, *args, **kwargs: scheduled.append(callback),
    )
    suggestions = keyboard.suggestions_ui
    suggestions._suggestion_scale_update_pending = False
    calls = []
    monkeypatch.setattr(
        suggestions,
        "update_suggestion_bar_scale",
        lambda: calls.append(True) or False,
    )

    assert suggestions.schedule_suggestion_bar_scale_update() is True
    assert suggestions.schedule_suggestion_bar_scale_update() is False
    assert len(scheduled) == 1
    assert calls == []

    scheduled[0]()

    assert calls == [True]
    assert suggestions._suggestion_scale_update_pending is False
