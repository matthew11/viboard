"""Tests for GNOME Phase 5 indicator, control actions and OSK sync."""

from types import SimpleNamespace

from viboard.app import ViboardApplication


class FakeWindow:
    def __init__(self, visible=True):
        self.visible = visible
        self.gnome_indicator_enabled = True
        self.auto_visibility_enabled = True
        self.events = []
        self.panel_mode = SimpleNamespace(
            update_active_tracking=lambda enabled=False: self.events.append(
                ("tracking", enabled)
            )
        )
        self.tray = SimpleNamespace(
            update_tray_menu=lambda: self.events.append("menu")
        )
        self.settings_ui = SimpleNamespace(
            open_settings_dialog=lambda: self.events.append("settings")
        )

    def get_visible(self):
        return self.visible

    def hide(self):
        self.visible = False
        self.events.append("hide")

    def present(self):
        self.events.append("present")


def make_app():
    app = ViboardApplication.__new__(ViboardApplication)
    app._screen_locked = False
    app._screen_keyboard_visible = False
    app.auto_show = SimpleNamespace(
        cancel=lambda: app.events.append("cancel"),
    )
    app.events = []
    return app


def test_control_actions_show_hide_and_toggle_window():
    app = make_app()
    window = FakeWindow(visible=True)
    app.window = window

    def fake_show(force=False):
        window.visible = True
        window.events.append(("show", force))

    app.get_or_create_normal_window = lambda: window
    app.show_normal_window = fake_show

    assert app._control_visible() is True
    assert app._control_hide() is True
    assert window.get_visible() is False
    assert ("tracking", False) in window.events
    assert "menu" in window.events

    assert app._control_toggle() is True
    assert window.get_visible() is True
    assert app._control_show() is True
    assert "present" in window.events

    window.visible = False
    assert app._control_toggle() is True
    assert window.get_visible() is True
    assert ("show", True) in window.events


def test_control_open_settings_and_quit(monkeypatch):
    app = make_app()
    window = FakeWindow(visible=False)
    app.window = window
    assert app._control_open_settings() is True
    assert "settings" in window.events

    idle = []
    monkeypatch.setattr(
        "viboard.app.GLib.idle_add",
        lambda callback: idle.append(callback) or 1,
    )
    assert app._control_quit() is True
    assert len(idle) == 1
    quit_calls = []
    window.tray.on_tray_quit = lambda widget: quit_calls.append(widget)
    idle[0]()
    assert quit_calls == [None]


def test_screen_keyboard_visible_hides_and_suppresses_viboard():
    app = make_app()
    window = FakeWindow(visible=True)
    app.window = window
    refreshed = []
    app.show_normal_window = lambda force=False: refreshed.append(force)
    app.refresh_auto_show = lambda: refreshed.append("refresh")
    app.desktop = SimpleNamespace(
        capabilities=SimpleNamespace(focus_reporting=True),
        set_keyboard_visible=lambda visible: app.events.append(
            ("backend_visible", visible)
        ),
    )

    app._on_screen_keyboard_changed(True)

    assert app._screen_keyboard_visible is True
    assert window.get_visible() is False
    assert app._focus_following_enabled() is False
    assert "cancel" in app.events

    app._on_screen_keyboard_changed(False)
    assert app._screen_keyboard_visible is False
    assert app._focus_following_enabled() is True
    assert refreshed == ["refresh"]


def test_capabilities_change_swaps_panel_backend():
    from viboard.platform.desktop import DesktopCapabilities
    from viboard.platform.panel import PanelBackend

    class OldBackend(PanelBackend):
        def resolve_monitor(self, policy, last_output=None):
            return None, None

    class NewBackend(PanelBackend):
        def resolve_monitor(self, policy, last_output=None):
            return None, None

    class CapabilityWindow(FakeWindow):
        def __init__(self):
            super().__init__(visible=True)
            self.header_ui = SimpleNamespace(
                sync_capability_controls=lambda: events.append("header")
            )
            self.settings_ui = SimpleNamespace(
                open_settings_dialog=lambda: None,
                sync_capability_controls=lambda: events.append("settings"),
            )

    app = make_app()
    events = []
    old_backend = OldBackend()
    panel_mode = SimpleNamespace(
        panel_backend=old_backend,
        is_docked=True,
        release_dock=lambda: events.append("release"),
        setup_panel_mode=lambda: events.append("setup"),
    )
    window = CapabilityWindow()
    window.panel_mode = panel_mode
    app.window = window
    app.desktop = SimpleNamespace(
        capabilities=DesktopCapabilities(
            focus_reporting=True, shell_indicator=True
        ),
        create_panel_backend=NewBackend,
        set_shell_indicator_visible=lambda visible: events.append(
            ("indicator", visible)
        ),
        set_keyboard_visible=lambda visible: events.append(
            ("visible", visible)
        ),
    )
    app.refresh_auto_show = lambda: events.append("refresh")

    app._on_capabilities_changed()

    assert isinstance(app.panel_backend, NewBackend)
    assert isinstance(panel_mode.panel_backend, NewBackend)
    assert "release" in events
    assert "setup" in events
    assert events.index("release") < events.index("setup")


def test_sync_shell_indicator_forwards_window_setting():
    app = make_app()
    window = FakeWindow()
    window.gnome_indicator_enabled = False
    calls = []
    app.desktop = SimpleNamespace(
        capabilities=SimpleNamespace(shell_indicator=True),
        set_shell_indicator_visible=lambda visible: calls.append(visible)
    )

    app._sync_shell_indicator(window)

    assert calls == [False]
