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


class FakeClock:
    def __init__(self):
        self.now = 1_000_000

    def __call__(self):
        return self.now

    def advance_ms(self, milliseconds):
        self.now += int(milliseconds * 1000)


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
    clock=None,
    popup_probe=None,
):
    window = FakeWindow(visible, auto_show, auto_hide, auto_visibility)
    app = FakeApp(window, focus_reporting=focus_reporting)
    controller = AutoShowController(
        app,
        show_delay_ms=0,
        hide_delay_ms=0,
        clock=clock,
        popup_probe=popup_probe,
    )
    return controller, app, window


def test_active_shows_hidden_window():
    controller, app, window = make_controller(visible=False)

    controller.handle_active(True)
    pump_timeouts()

    assert app.shown == 1
    assert window.visible is True


def test_active_does_not_show_when_disabled():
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
def test_focus_loss_hides_only_when_enabled(auto_hide, expected_hides):
    controller, app, window = make_controller(
        visible=True, auto_hide=auto_hide
    )

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == expected_hides
    assert window.visible is (expected_hides == 0)


def test_focus_loss_does_not_hide_an_already_hidden_window():
    controller, app, window = make_controller(
        visible=False, auto_hide=True
    )

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is False


def test_focus_return_cancels_pending_hide():
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.handle_active(False)
    controller.handle_active(True)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is True


def test_hide_is_postponed_while_a_popup_is_open():
    popup_open = {"value": True}
    controller, app, window = make_controller(
        visible=True, auto_hide=True, popup_probe=lambda: popup_open["value"]
    )

    controller.handle_active(False)
    controller.cancel_hide()
    controller.hide_now()

    assert app.hidden == 0
    assert controller.hide_pending is True
    controller.cancel_hide()

    popup_open["value"] = False
    controller.hide_now()

    assert app.hidden == 1
    assert window.visible is False


def test_hide_is_postponed_while_a_dialog_is_open():
    controller, app, window = make_controller(
        visible=True, auto_hide=True, popup_probe=lambda: True
    )

    controller.handle_active(False)
    controller.cancel_hide()
    controller.hide_now()

    assert app.hidden == 0
    assert controller.hide_pending is True
    controller.cancel_hide()


def test_focus_loss_while_keyboard_popup_is_open_is_ignored():
    controller, app, window = make_controller(
        visible=True, auto_hide=True, popup_probe=lambda: True
    )

    # The popup still must win because the deactivation was caused by the
    # keyboard's own dropdown.
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is True
    assert controller.hide_pending is False


def test_focus_loss_after_keyboard_popup_closes_is_ignored():
    clock = FakeClock()
    popup_open = {"value": False}
    controller, app, window = make_controller(
        visible=True,
        auto_hide=True,
        clock=clock,
        popup_probe=lambda: popup_open["value"],
    )
    controller.set_window_visible(True)
    popup_open["value"] = True
    controller.refresh_popup_state()
    popup_open["value"] = False
    controller.refresh_popup_state()

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0

    # Once the settle window has elapsed, a normal focus loss hides again.
    clock.advance_ms(auto_show_module.UI_SETTLE_MS + 1)
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 1
    assert window.visible is False


def test_focus_loss_while_window_is_being_moved_is_ignored():
    clock = FakeClock()
    controller, app, window = make_controller(
        visible=True, auto_hide=True, clock=clock
    )

    controller.notify_own_activity()
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert window.visible is True
    assert controller.hide_pending is False

    # Once the move/resize settle window has elapsed, normal focus loss
    # hides the keyboard again.
    clock.advance_ms(auto_show_module.OWN_ACTIVITY_SETTLE_MS + 1)
    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 1
    assert window.visible is False


def test_notify_own_activity_cancels_pending_hide():
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )

    controller.handle_active(False)
    assert controller.hide_pending is True

    controller.notify_own_activity()
    pump_timeouts()

    assert controller.hide_pending is False
    assert app.hidden == 0
    assert window.visible is True


def test_hide_is_postponed_inside_own_activity_settle():
    controller, app, window = make_controller(
        visible=True, auto_hide=True
    )
    controller.notify_own_activity()

    controller.hide_now()

    assert app.hidden == 0
    assert controller.hide_pending is True
    controller.cancel_hide()


def test_hide_is_postponed_inside_ui_settle():
    clock = FakeClock()
    popup_open = {"value": False}
    controller, app, window = make_controller(
        visible=True,
        auto_hide=True,
        clock=clock,
        popup_probe=lambda: popup_open["value"],
    )
    controller.set_window_visible(True)
    popup_open["value"] = True
    controller.refresh_popup_state()
    popup_open["value"] = False
    controller.refresh_popup_state()

    controller.hide_now()

    assert app.hidden == 0
    assert controller.hide_pending is True
    controller.cancel_hide()


def test_popup_watcher_detects_open_and_close():
    popup_open = {"value": False}
    controller, app, window = make_controller(
        visible=True,
        auto_hide=True,
        popup_probe=lambda: popup_open["value"],
    )

    controller.set_window_visible(True)
    assert controller.popup_watcher_active is True

    controller.handle_active(False)
    assert controller.hide_pending is True

    popup_open["value"] = True
    controller.refresh_popup_state()
    assert controller.popup_open is True
    assert controller.hide_pending is False

    popup_open["value"] = False
    controller.refresh_popup_state()
    assert controller.popup_open is False
    assert controller.in_ui_settle() is True

    controller.set_window_visible(False)
    assert controller.popup_watcher_active is False
    assert controller.popup_open is False
    assert controller.in_ui_settle() is False


def test_visible_menu_toplevel_counts_as_an_open_popup(monkeypatch):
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
    monkeypatch.setattr(
        auto_show_module.Gtk, "grab_get_current", lambda: None
    )
    controller, _app, _window = make_controller(
        visible=True, auto_hide=True
    )

    assert controller.has_open_popup() is True


def test_manual_visibility_action_cancels_pending_show():
    controller, app, window = make_controller(visible=False)

    controller.handle_active(True)
    controller.cancel()
    pump_timeouts()

    assert app.shown == 0
    assert window.visible is False


def test_locked_screen_disables_auto_visibility():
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


def test_non_kde_sessions_are_ignored():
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


def test_master_switch_disables_automatic_visibility():
    controller, app, window = make_controller(
        visible=True, auto_visibility=False
    )

    controller.handle_active(False)
    pump_timeouts()

    assert app.hidden == 0
    assert controller.hide_pending is False

    window.visible = False
    controller.handle_active(True)
    pump_timeouts()

    assert app.shown == 0
    assert controller.show_pending is False


def test_disabling_master_cancels_pending_timers():
    controller, app, window = make_controller(visible=True)

    controller.handle_active(False)
    assert controller.hide_pending is True

    controller.set_enabled(False)
    assert controller.hide_pending is False

    window.visible = False
    controller.handle_active(True)
    assert controller.show_pending is True

    controller.set_enabled(False)
    assert controller.show_pending is False
    pump_timeouts()
    assert app.hidden == 0
    assert app.shown == 0
