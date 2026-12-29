"""Tests for GNOME Phase 5 indicator, control actions and OSK sync."""

from types import SimpleNamespace

from viboard.app import ViboardApplication
from viboard.app_lifecycle import ApplicationLifecycle
from viboard.platform.desktop import DesktopCapabilities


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


def make_lifecycle(desktop=None, auto_show=None):
    if desktop is None:
        desktop = SimpleNamespace(
            capabilities=DesktopCapabilities(focus_reporting=False),
            set_keyboard_visible=lambda visible: None,
        )
    if auto_show is None:
        auto_show = SimpleNamespace(
            cancel=lambda: None,
            set_window_visible=lambda visible: None,
        )
    return ApplicationLifecycle(
        desktop=desktop,
        window_factory=lambda **kwargs: None,
        auto_show=auto_show,
    )


def test_control_actions_show_hide_and_toggle_window():
    lifecycle = make_lifecycle()
    window = FakeWindow(visible=True)
    lifecycle.window = window

    def fake_show(force=False):
        window.visible = True
        window.events.append(("show", force))

    lifecycle.get_or_create_normal_window = lambda: window
    lifecycle.show_normal_window = fake_show

    assert lifecycle.control_visible() is True
    assert lifecycle.control_hide() is True
    assert window.get_visible() is False
    assert ("tracking", False) in window.events
    assert "menu" in window.events

    assert lifecycle.control_toggle() is True
    assert window.get_visible() is True
    assert lifecycle.control_show() is True
    assert "present" in window.events

    window.visible = False
    assert lifecycle.control_toggle() is True
    assert window.get_visible() is True
    assert ("show", True) in window.events


def test_control_open_settings_and_quit(monkeypatch):
    lifecycle = make_lifecycle()
    window = FakeWindow(visible=False)
    lifecycle.window = window
    assert lifecycle.control_open_settings() is True
    assert "settings" in window.events

    idle = []
    monkeypatch.setattr(
        "viboard.app_lifecycle.GLib.idle_add",
        lambda callback: idle.append(callback) or 1,
    )
    assert lifecycle.control_quit() is True
    assert len(idle) == 1
    quit_calls = []
    window.tray.on_tray_quit = lambda widget: quit_calls.append(widget)
    idle[0]()
    assert quit_calls == [None]


def test_application_control_methods_delegate_to_lifecycle():
    calls = []

    class FakeLifecycle:
        def control_visible(self):
            calls.append("visible")
            return True

        def control_show(self):
            calls.append("show")
            return True

        def control_hide(self):
            calls.append("hide")
            return True

        def control_toggle(self):
            calls.append("toggle")
            return True

        def control_open_settings(self):
            calls.append("settings")
            return True

        def control_quit(self):
            calls.append("quit")
            return True

    app = ViboardApplication(
        desktop=SimpleNamespace(),
        lifecycle=FakeLifecycle(),
    )

    assert app._control_visible() is True
    assert app._control_show() is True
    assert app._control_hide() is True
    assert app._control_toggle() is True
    assert app._control_open_settings() is True
    assert app._control_quit() is True
    assert calls == [
        "visible",
        "show",
        "hide",
        "toggle",
        "settings",
        "quit",
    ]


def test_screen_keyboard_visible_hides_and_suppresses_viboard():
    events = []
    lifecycle = make_lifecycle(
        auto_show=SimpleNamespace(cancel=lambda: events.append("cancel"))
    )
    window = FakeWindow(visible=True)
    lifecycle.window = window
    refreshed = []
    lifecycle.show_normal_window = lambda force=False: refreshed.append(force)
    lifecycle.refresh_auto_show = lambda: refreshed.append("refresh")
    lifecycle.desktop = SimpleNamespace(
        capabilities=SimpleNamespace(focus_reporting=True),
        set_keyboard_visible=lambda visible: events.append(
            ("backend_visible", visible)
        ),
    )

    lifecycle.on_screen_keyboard_changed(True)

    assert lifecycle._screen_keyboard_visible is True
    assert window.get_visible() is False
    assert lifecycle.focus_following_enabled() is False
    assert "cancel" in events

    lifecycle.on_screen_keyboard_changed(False)
    assert lifecycle._screen_keyboard_visible is False
    assert lifecycle.focus_following_enabled() is True
    assert refreshed == ["refresh"]


def test_capabilities_change_swaps_panel_backend():
    from viboard.platform.panel import PanelBackend

    class OldBackend(PanelBackend):
        def resolve_monitor(self, policy, last_output=None):
            return None, None

    class NewBackend(PanelBackend):
        def resolve_monitor(self, policy, last_output=None):
            return None, None

    events = []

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

    lifecycle = make_lifecycle(auto_show=SimpleNamespace(cancel=lambda: None))
    old_backend = OldBackend()
    panel_mode = SimpleNamespace(
        panel_backend=old_backend,
        is_docked=True,
        release_dock=lambda: events.append("release"),
        setup_panel_mode=lambda: events.append("setup"),
    )
    window = CapabilityWindow()
    window.panel_mode = panel_mode
    lifecycle.window = window
    lifecycle.desktop = SimpleNamespace(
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
    lifecycle.refresh_auto_show = lambda: events.append("refresh")

    lifecycle.on_capabilities_changed()

    assert isinstance(lifecycle.panel_backend, NewBackend)
    assert isinstance(panel_mode.panel_backend, NewBackend)
    assert "release" in events
    assert "setup" in events
    assert events.index("release") < events.index("setup")


def test_sync_shell_indicator_forwards_window_setting():
    lifecycle = make_lifecycle()
    window = FakeWindow()
    window.gnome_indicator_enabled = False
    calls = []
    lifecycle.desktop = SimpleNamespace(
        capabilities=SimpleNamespace(shell_indicator=True),
        set_shell_indicator_visible=lambda visible: calls.append(visible),
    )

    lifecycle.sync_shell_indicator(window)

    assert calls == [False]
