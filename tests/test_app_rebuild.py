"""Tests for the normal-window rebuild ordering."""

from types import SimpleNamespace

from viboard.app import ViboardApplication
from viboard.platform.desktop import DesktopCapabilities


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
        self.panel_mode = SimpleNamespace(
            release_dock=lambda: events.append("release_dock")
        )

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
        self.is_docked = False
        self.width = 520
        self.height = 360
        self.config_pos_x = 120
        self.config_pos_y = 140
        self.position_saved = True
        self.tray = self

    def resize(self, width, height):
        self.events.append(("resize", width, height))

    def move(self, x, y):
        self.events.append(("move", x, y))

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

    assert events.index("release_dock") < events.index("build")
    assert events.index("build") < events.index("old_destroy")
    assert app.window is new
    assert ("resize", 520, 360) in events
    assert ("move", 120, 140) in events
    assert "new_hide" in events
    assert "menu" in events


def test_restore_floating_geometry_skips_docked_windows():
    app = ViboardApplication.__new__(ViboardApplication)
    events = []
    window = SimpleNamespace(
        panel_mode=SimpleNamespace(is_docked=True),
        width=520,
        height=360,
        config_pos_x=120,
        config_pos_y=140,
        position_saved=True,
        resize=lambda *args: events.append(("resize", args)),
        move=lambda *args: events.append(("move", args)),
    )

    assert app.restore_floating_window_geometry(window) is False
    assert events == []


def test_restore_floating_geometry_supports_zero_position():
    app = ViboardApplication.__new__(ViboardApplication)
    events = []
    window = SimpleNamespace(
        panel_mode=SimpleNamespace(is_docked=False),
        width=520,
        height=360,
        config_pos_x=0,
        config_pos_y=0,
        position_saved=True,
        resize=lambda *args: events.append(("resize", args)),
        move=lambda *args: events.append(("move", args)),
    )

    assert app.restore_floating_window_geometry(window) is True
    assert events == [("resize", (520, 360)), ("move", (0, 0))]


def test_rebuild_ignores_old_window_visibility_callbacks():
    app = ViboardApplication.__new__(ViboardApplication)
    old = object()
    new = object()
    app.window = new
    calls = []
    app.auto_show = SimpleNamespace(
        set_window_visible=lambda visible: calls.append(("visible", visible))
    )
    app.desktop = SimpleNamespace(
        capabilities=DesktopCapabilities(focus_reporting=True),
        set_keyboard_visible=lambda visible: calls.append(
            ("keyboard", visible)
        ),
    )

    assert app._on_normal_window_mapped(old, None) is False
    assert app._on_normal_window_unmapped(old, None) is False
    assert calls == []

    app._on_normal_window_mapped(new, None)
    app._on_normal_window_unmapped(new, None)
    assert calls == [
        ("visible", True),
        ("keyboard", True),
        ("visible", False),
        ("keyboard", False),
    ]


def test_rebuild_with_preview_override_rebinds_shared_settings_ui():
    events = []
    app = ViboardApplication.__new__(ViboardApplication)
    old = FakeOldWindow(events, app)
    new = FakeNewWindow(events)
    calls = []

    class FakeAppearance:
        def apply_active_profile(self, sync_controls=True):
            calls.append(("apply", sync_controls))

    class FakeSettingsUI:
        def rebind_host(self, host):
            calls.append(("rebind", host))

    new.appearance_ui = FakeAppearance()
    app.settings_ui = FakeSettingsUI()
    app.window = old
    app._recreating_window = False
    app._screen_locked = False
    app.panel_backend = None
    app.build_normal_window = lambda **kwargs: (
        events.append("build") or new
    )
    app.show_normal_window = lambda force=False: events.append(
        ("show", force)
    )
    app.refresh_auto_show = lambda: events.append("refresh_auto_show")

    ViboardApplication.rebuild_normal_window(
        app,
        profile_override="docked_landscape",
        preview_original_mode="floating",
        force_show=True,
    )

    assert new.appearance_profile_override == "docked_landscape"
    assert new.appearance_preview_original_mode == "floating"
    assert calls == [("apply", False), ("rebind", new)]
    assert ("show", True) in events
