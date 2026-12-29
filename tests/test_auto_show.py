"""Tests for focus-driven automatic keyboard visibility."""

import pytest

from viboard import auto_show as auto_show_module
from viboard.auto_show import AutoShowController
from viboard.gtk import GLib
from viboard.platform.desktop import DesktopCapabilities


class FakeWindow:
    def __init__(
        self,
        visible=False,
        auto_show=True,
        auto_hide=True,
        auto_visibility=True,
    ):
        self.visible = visible
        self.auto_show_on_focus = auto_show
        self.auto_hide_enabled = auto_hide
        self.auto_visibility_enabled = auto_visibility

    def get_visible(self):
        return self.visible


class FakeApp:
    def __init__(self, window, focus_reporting=True):
        self.window = window
        self.screen_locked = False
        self.shown = 0
        self.hidden = 0
        self.desktop = type(
            "FakeDesktop",
            (),
            {
                "capabilities": DesktopCapabilities(
                    focus_reporting=focus_reporting
                )
            },
        )()

    def show_normal_window(self, force=False):
        self.shown += 1
        self.window.visible = True

    def hide_normal_window_for_focus(self):
        self.hidden += 1
        self.window.visible = False


def enable_focus(monkeypatch, kde=True):
    monkeypatch.setattr(auto_show_module, "SHOW_DELAY_MS", 0)
    monkeypatch.setattr(auto_show_module, "HIDE_DELAY_MS", 0)
    monkeypatch.setattr(
        auto_show_module.Gtk, "grab_get_current", lambda: None
    )
    monkeypatch.setattr(
        auto_show_module.Gtk.Window,
        "list_toplevels",
        staticmethod(lambda: []),
    )


def pump_timeouts():
    context = GLib.MainContext.default()
    for _ in range(10):
        while context.pending():
            context.iteration(False)


def make_controller(
    visible=False,
    auto_show=True,
    auto_hide=True,
    auto_visibility=True,
    focus_reporting=True,
):
    window = FakeWindow(visible, auto_show, auto_hide, auto_visibility)
    app = FakeApp(window, focus_reporting=focus_reporting)
    return AutoShowController(app), app, window


def test_active_shows_hidden_window(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(visible=False)

    controller.handle_active(True)
    pump_timeouts()

    assert app.shown == 1
    assert window.visible is True


def test_active_does_not_show_when_disabled(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(visible=False, auto_show=False)

    controller.handle_active(True)
    pump_timeouts()

    assert app.shown == 0
    assert window.visible is False


@pytest.mark.parametrize(
    "auto_hide,expected_hides",
    [
        (False, 0),
        (True, 1),
    ],
)
def test_focus_loss_hides_only_when_enabled(
    monkeypatch, auto_hide, expected_hides
):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_hide=auto_hide
    )

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == expected_hides
    assert window.visible is (expected_hides == 0)


def test_focus_loss_does_not_hide_an_already_hidden_window(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=False, auto_hide=True
    )

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is False


def test_focus_return_cancels_pending_hide(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.handle_active(False)
    controller.handle_active(True)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is True


def test_hide_is_postponed_while_a_popup_is_open(monkeypatch):
    enable_focus(monkeypatch)

    class FakeMenuShell:
        pass

    monkeypatch.setattr(auto_show_module.Gtk, "MenuShell", FakeMenuShell)
    monkeypatch.setattr(
        auto_show_module.Gtk,
        "grab_get_current",
        lambda: FakeMenuShell(),
    )
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.handle_active(False)
    controller.cancel_hide()
    controller._hide_now()

    assert app.hidden == 0
    assert controller._hide_timer_id is not None
    controller.cancel_hide()

    monkeypatch.setattr(
        auto_show_module.Gtk, "grab_get_current", lambda: None
    )
    controller._hide_now()

    assert app.hidden == 1
    assert window.visible is False


def test_hide_is_postponed_while_a_dialog_is_open(monkeypatch):
    enable_focus(monkeypatch)

    class FakeDialog:
        def get_visible(self):
            return True

    dialog = FakeDialog()
    monkeypatch.setattr(auto_show_module.Gtk, "Dialog", FakeDialog)
    monkeypatch.setattr(
        auto_show_module.Gtk.Window,
        "list_toplevels",
        staticmethod(lambda: [dialog]),
    )
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.handle_active(False)
    controller.cancel_hide()
    controller._hide_now()

    assert app.hidden == 0
    assert controller._hide_timer_id is not None
    controller.cancel_hide()


def test_focus_loss_while_keyboard_popup_is_open_is_ignored(monkeypatch):
    enable_focus(monkeypatch)

    class FakeMenuShell:
        pass

    monkeypatch.setattr(auto_show_module.Gtk, "MenuShell", FakeMenuShell)
    monkeypatch.setattr(
        auto_show_module.Gtk,
        "grab_get_current",
        lambda: FakeMenuShell(),
    )
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    # The popup still must win because the deactivation was caused by the
    # keyboard's own dropdown.
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is True
    assert controller._hide_timer_id is None


def test_focus_loss_after_keyboard_popup_closes_is_ignored(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )
    controller._last_popup_closed_at = GLib.get_monotonic_time()

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0

    # Once the settle window has elapsed, a normal focus loss hides again.
    controller._last_popup_closed_at -= (
        auto_show_module.UI_SETTLE_MS + 1
    ) * 1000
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 1
    assert window.visible is False


def test_focus_loss_while_window_is_being_moved_is_ignored(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.notify_own_activity()
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is True
    assert controller._hide_timer_id is None

    # Once the move/resize settle window has elapsed, normal focus loss
    # hides the keyboard again.
    controller._last_own_activity_at -= (
        auto_show_module.OWN_ACTIVITY_SETTLE_MS + 1
    ) * 1000
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 1
    assert window.visible is False


def test_notify_own_activity_cancels_pending_hide(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.handle_active(False)
    assert controller._hide_timer_id is not None

    controller.notify_own_activity()
    pump_timeouts()

    assert controller._hide_timer_id is None
    assert app.hidden == 0
    assert window.visible is True


def test_hide_is_postponed_inside_own_activity_settle(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )
    controller.notify_own_activity()

    controller._hide_now()

    assert app.hidden == 0
    assert controller._hide_timer_id is not None
    controller.cancel_hide()


def test_hide_is_postponed_inside_ui_settle(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )
    controller._last_popup_closed_at = GLib.get_monotonic_time()

    controller._hide_now()

    assert app.hidden == 0
    assert controller._hide_timer_id is not None
    controller.cancel_hide()


def test_popup_watcher_detects_open_and_close(monkeypatch):
    enable_focus(monkeypatch)
    grab = {"current": None}

    class FakeMenuShell:
        pass

    monkeypatch.setattr(auto_show_module.Gtk, "MenuShell", FakeMenuShell)
    monkeypatch.setattr(
        auto_show_module.Gtk,
        "grab_get_current",
        lambda: grab["current"],
    )
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.set_window_visible(True)
    assert controller._popup_watch_id is not None

    controller.handle_active(False)
    assert controller._hide_timer_id is not None

    grab["current"] = FakeMenuShell()
    controller._watch_popups()
    assert controller._popup_open is True
    assert controller._hide_timer_id is None

    grab["current"] = None
    controller._watch_popups()
    assert controller._popup_open is False
    assert controller._in_ui_settle() is True

    controller.set_window_visible(False)
    assert controller._popup_watch_id is None
    assert controller._popup_open is False
    assert controller._last_popup_closed_at is None


def test_visible_menu_toplevel_counts_as_an_open_popup(monkeypatch):
    enable_focus(monkeypatch)

    class FakeMenu:
        def get_visible(self):
            return True

    menu = FakeMenu()
    monkeypatch.setattr(auto_show_module.Gtk, "Menu", FakeMenu)
    monkeypatch.setattr(
        auto_show_module.Gtk.Window,
        "list_toplevels",
        staticmethod(lambda: [menu]),
    )
    controller, _app, _window = make_controller(
        visible=True, auto_hide=True
    )

    assert controller._has_open_popup() is True


def test_manual_visibility_action_cancels_pending_show(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(visible=False)

    controller.handle_active(True)
    controller.cancel()
    pump_timeouts()

    assert app.shown == 0
    assert window.visible is False


def test_locked_screen_disables_auto_visibility(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=False, auto_hide=True
    )
    app.screen_locked = True

    controller.handle_active(True)
    pump_timeouts()
    assert app.shown == 0

    window.visible = True
    controller.handle_active(False)
    pump_timeouts()
    assert app.hidden == 0


def test_non_kde_sessions_are_ignored(monkeypatch):
    enable_focus(monkeypatch, kde=False)
    controller, app, window = make_controller(
        visible=False, auto_hide=True, focus_reporting=False
    )

    controller.handle_active(True)
    pump_timeouts()
    assert app.shown == 0

    window.visible = True
    controller.handle_active(False)
    pump_timeouts()
    assert app.hidden == 0


def test_master_switch_disables_automatic_visibility(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(
        visible=True, auto_visibility=False
    )

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert controller._hide_timer_id is None

    window.visible = False
    controller.handle_active(True)
    pump_timeouts()

    assert app.shown == 0
    assert controller._show_timer_id is None


def test_disabling_master_cancels_pending_timers(monkeypatch):
    enable_focus(monkeypatch)
    controller, app, window = make_controller(visible=True)

    controller.handle_active(False)
    assert controller._hide_timer_id is not None

    controller.set_enabled(False)
    assert controller._hide_timer_id is None

    window.visible = False
    controller.handle_active(True)
    assert controller._show_timer_id is not None

    controller.set_enabled(False)
    assert controller._show_timer_id is None
    pump_timeouts()
    assert app.hidden == 0
    assert app.shown == 0
