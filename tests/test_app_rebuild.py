"""Tests for the normal-window rebuild ordering."""

from viboard.app import ViboardApplication


class FakeOldWindow:
    exiting = False
    backend = None
    keyboard_settings = None

    def __init__(self, events, app):
        self.events = events
        self.app = app
        self.settings_io = self
        self.tray = self
        self.input = self

    def get_visible(self):
        return False

    def save_settings(self):
        self.events.append("save")

    def clear_tray_icon(self):
        self.events.append("clear_tray")

    def hide(self):
        self.events.append("old_hide")

    def destroy(self):
        self.events.append("old_destroy")
        self.app.on_window_destroy(self)


class FakeNewWindow:
    def __init__(self, events):
        self.events = events
        self._active_tracking_started = True
        self.panel_mode = self
        self.tray = self

    def update_active_tracking(self):
        self.events.append("track")

    def hide(self):
        self.events.append("new_hide")

    def update_tray_menu(self):
        self.events.append("menu")


def test_rebuild_builds_replacement_before_destroying_old_window():
    # Build the replacement before destroying the old window so window-
    # dependent state never observes a temporary no-window period.
    events = []
    app = ViboardApplication.__new__(ViboardApplication)
    old = FakeOldWindow(events, app)
    new = FakeNewWindow(events)
    app.window = old
    app._recreating_window = False
    app._screen_locked = False
    app.panel_backend = None
    app.build_normal_window = lambda **kwargs: (
        events.append("build") or new
    )
    app.refresh_auto_show = lambda: events.append("refresh_auto_show")

    ViboardApplication.rebuild_normal_window(app)

    assert events.index("build") < events.index("old_destroy")
    assert app.window is new
    assert "new_hide" in events
    assert "menu" in events
