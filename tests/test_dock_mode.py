"""Tests for docked-panel mode and its settings controls."""

from helpers import pump

from viboard.panel import (
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
)


class FakeEvent:
    def __init__(self, button=1, x=5, y=5):
        self.button = button
        self.x = x
        self.y = y


DOCK_CONFIG = """\
[DEFAULT]
bg_color = 0,0,0
opacity = 0.90
style_variant = onboard
text_prediction_enabled = False
gesture_enabled = False
language = en
auto_layout = False
tray_icon_enabled = False
window_mode = dock_bottom
dock_height = 260
dock_monitor = built_in
"""


class FakePanelBackend:
    available = True
    reason = None

    def __init__(self):
        self.attached = None
        self.monitor = None
        self.height = None
        self.tracking_callback = None
        self.tracking_started = False
        self.attach_result = True
        self.resolved_monitor = None
        self.monitor_value = "eDP-1"

    def resolve_monitor(self, policy, last_output=None):
        return self.resolved_monitor, self.monitor_value

    def attach(self, window, edge, height, monitor=None):
        self.attached = (edge, height, monitor)
        return self.attach_result

    def set_monitor(self, window, monitor):
        self.monitor = monitor
        return True

    def set_height(self, window, height):
        self.height = height
        return True

    def refresh_outputs(self):
        return True

    def start_active_tracking(self, callback):
        self.tracking_callback = callback
        self.tracking_started = True
        return True

    def stop_active_tracking(self):
        self.tracking_started = False
        return True


def test_dock_settings_defaults_and_clamp(make_keyboard):
    keyboard = make_keyboard()
    assert keyboard.window_mode == "floating"
    assert keyboard.dock_height == 320
    assert keyboard.dock_monitor == "built_in"
    assert keyboard.dock_last_output == ""

    too_small = make_keyboard("[DEFAULT]\ndock_height = -5\n")
    assert too_small.dock_height == 120

    too_large = make_keyboard("[DEFAULT]\ndock_height = 99999\n")
    assert too_large.dock_height == 1200

    invalid = make_keyboard(
        "[DEFAULT]\nwindow_mode = sideways\ndock_monitor = random\n"
    )
    assert invalid.window_mode == "floating"
    assert invalid.dock_monitor == "built_in"


def test_dock_settings_save_round_trip(make_keyboard, isolated_home):
    import json

    keyboard = make_keyboard()
    keyboard.window_mode = "dock_top"
    keyboard.dock_height = 280
    keyboard.dock_monitor = "last_used"
    keyboard.dock_last_output = "DP-1"
    keyboard.header_layout = {"version": 1, "modes": {}}
    keyboard.settings_io.save_settings()

    with open(isolated_home / "settings.json", encoding="utf-8") as config_file:
        settings = json.load(config_file)["settings"]

    assert settings["window_mode"] == "dock_top"
    assert settings["dock_height"] == 280
    assert settings["dock_monitor"] == "last_used"
    assert settings["dock_last_output"] == "DP-1"
    assert settings["header_layout"]["version"] == 1
    assert set(settings["header_layout"]["modes"]) == {"floating", "docked"}


def test_floating_window_does_not_attach(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(panel_backend=backend)

    assert keyboard.panel_mode.is_docked is False
    assert backend.attached is None


def test_docked_window_attaches_to_bottom(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)

    assert keyboard.panel_mode.is_docked is True
    assert keyboard.panel_mode.dock_edge == "bottom"
    assert backend.attached == ("bottom", 260, None)
    assert keyboard.get_size_request() == (-1, 260)
    assert keyboard.panel_mode.current_output_name == "eDP-1"


def test_docked_window_attaches_to_top(make_keyboard):
    backend = FakePanelBackend()
    config = DOCK_CONFIG.replace("dock_bottom", "dock_top")
    keyboard = make_keyboard(config_text=config, panel_backend=backend)

    assert keyboard.panel_mode.is_docked is True
    assert keyboard.panel_mode.dock_edge == "top"
    assert backend.attached == ("top", 260, None)


def test_attach_failure_falls_back_to_floating(make_keyboard):
    backend = FakePanelBackend()
    backend.attach_result = False
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)

    assert keyboard.panel_mode.is_docked is False
    assert keyboard.warning_banner.is_showing() is True


def test_apply_dock_height_updates_request_and_backend(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)

    keyboard.dock_height = 310
    keyboard.panel_mode.apply_dock_height()

    assert keyboard.get_size_request() == (-1, 310)
    assert backend.height == 310


def test_apply_dock_monitor_policy_moves_the_panel(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    sentinel = object()
    backend.resolved_monitor = sentinel
    backend.monitor_value = "DP-1"
    keyboard.dock_monitor = "active"

    keyboard.panel_mode.apply_dock_monitor_policy()

    assert backend.monitor is sentinel
    assert backend.tracking_started is True
    assert keyboard.panel_mode.current_output_name == "DP-1"


def test_active_output_change_is_ignored_for_same_monitor(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    backend.resolved_monitor = object()
    backend.monitor_value = "DP-1"
    keyboard.dock_monitor = "active"
    keyboard.panel_mode.apply_dock_monitor_policy()

    backend.monitor = None
    keyboard.panel_mode.on_active_output_changed(object(), "DP-1")
    assert backend.monitor is None

    new_monitor = object()
    keyboard.panel_mode.on_active_output_changed(new_monitor, "eDP-1")
    assert backend.monitor is new_monitor
    assert keyboard.panel_mode.current_output_name == "eDP-1"


def test_docked_header_is_packed_into_content(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)

    assert keyboard.panel_mode.is_docked is True
    assert keyboard.header_ui._content_header is True
    assert keyboard.header_ui.header.get_parent() is keyboard.get_child()
    assert keyboard.header_ui.header.get_visible() is True


def test_docked_disabled_header_is_not_packed(make_keyboard):
    backend = FakePanelBackend()
    config = DOCK_CONFIG + (
        'header_layout = {"version":1,"modes":{"docked":{"enabled":false}}}\n'
    )
    keyboard = make_keyboard(config_text=config, panel_backend=backend)

    assert keyboard.panel_mode.is_docked is True
    assert keyboard.get_titlebar() is None
    assert keyboard.header_ui.header.get_parent() is None


def test_docked_settings_dialog_has_no_layer_surface_transient(
    make_keyboard,
):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    assert keyboard.settings_ui.dialog_parent() is None
    assert keyboard.settings_ui.settings_dialog.get_transient_for() is None

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_floating_settings_dialog_keeps_window_as_transient(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    assert keyboard.settings_ui.dialog_parent() is keyboard
    assert keyboard.settings_ui.settings_dialog.get_transient_for() is keyboard

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_docked_resize_does_not_clobber_floating_geometry(
    keyboard, monkeypatch
):
    keyboard.width = 480
    keyboard.height = 370
    keyboard.panel_mode.is_docked = True
    monkeypatch.setattr(keyboard, "get_size", lambda: (1920, 260))

    keyboard.on_resize(None, None)

    assert keyboard.width == 480
    assert keyboard.height == 370


def test_settings_dock_height_is_always_sensitive(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(panel_backend=backend)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    spin = keyboard.settings_ui.settings_dock_height
    assert spin is not None
    assert spin.get_sensitive() is True
    assert spin.get_value() == 320

    spin.set_value(410)
    pump()
    assert keyboard.dock_height == 410

    monitor_combo = keyboard.settings_ui.settings_dock_monitor_combo
    assert monitor_combo is not None
    monitor_combo.set_active_id("active")
    pump()
    assert keyboard.dock_monitor == "active"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


class FakeApplication:
    def __init__(self):
        self.rebuilds = 0

    def rebuild_normal_window(self):
        self.rebuilds += 1


def test_header_dock_buttons_toggle_modes(keyboard, monkeypatch):
    application = FakeApplication()
    monkeypatch.setattr(keyboard, "get_application", lambda: application)
    header_ui = keyboard.header_ui

    assert keyboard.window_mode == WINDOW_MODE_FLOATING

    header_ui.toggle_dock_mode(WINDOW_MODE_DOCK_BOTTOM)
    pump()
    assert keyboard.window_mode == WINDOW_MODE_DOCK_BOTTOM
    assert application.rebuilds == 1
    assert (
        keyboard.config["settings"]["window_mode"]
        == WINDOW_MODE_DOCK_BOTTOM
    )

    # Toggling the active dock mode returns to floating.
    header_ui.toggle_dock_mode(WINDOW_MODE_DOCK_BOTTOM)
    pump()
    assert keyboard.window_mode == WINDOW_MODE_FLOATING
    assert application.rebuilds == 2

    header_ui.toggle_dock_mode(WINDOW_MODE_DOCK_TOP)
    pump()
    assert keyboard.window_mode == WINDOW_MODE_DOCK_TOP
    assert application.rebuilds == 3

    # The two toggles switch directly between the two dock edges.
    header_ui.toggle_dock_mode(WINDOW_MODE_DOCK_BOTTOM)
    pump()
    assert keyboard.window_mode == WINDOW_MODE_DOCK_BOTTOM
    assert application.rebuilds == 4


def test_header_dock_button_click_toggles(keyboard, monkeypatch):
    application = FakeApplication()
    monkeypatch.setattr(keyboard, "get_application", lambda: application)
    header_ui = keyboard.header_ui
    button = header_ui.dock_bottom_button

    header_ui.on_dock_button_press_event(
        button, FakeEvent(), WINDOW_MODE_DOCK_BOTTOM
    )
    header_ui.on_dock_button_release_event(
        button, FakeEvent(), WINDOW_MODE_DOCK_BOTTOM
    )
    pump()

    assert keyboard.window_mode == WINDOW_MODE_DOCK_BOTTOM
    assert application.rebuilds == 1


def test_header_dock_button_appearance_reflects_mode(keyboard):
    header_ui = keyboard.header_ui

    def is_checked(button):
        return "checked" in button.get_style_context().list_classes()

    keyboard.window_mode = WINDOW_MODE_FLOATING
    header_ui.update_dock_button_appearance()
    assert is_checked(header_ui.dock_bottom_button) is False
    assert is_checked(header_ui.dock_top_button) is False

    keyboard.window_mode = WINDOW_MODE_DOCK_BOTTOM
    header_ui.update_dock_button_appearance()
    assert is_checked(header_ui.dock_bottom_button) is True
    assert is_checked(header_ui.dock_top_button) is False

    keyboard.window_mode = WINDOW_MODE_DOCK_TOP
    header_ui.update_dock_button_appearance()
    assert is_checked(header_ui.dock_bottom_button) is False
    assert is_checked(header_ui.dock_top_button) is True


def test_dock_buttons_can_be_added_to_the_header(keyboard):
    header_ui = keyboard.header_ui
    assert header_ui.add_header_item(
        "floating", "left", "dock_bottom"
    )
    assert header_ui.dock_bottom_button.get_parent() is header_ui.header
    assert (
        header_ui.header.get_children().count(header_ui.dock_bottom_button)
        == 1
    )


def test_mode_change_requests_window_rebuild(make_keyboard, monkeypatch):
    backend = FakePanelBackend()
    keyboard = make_keyboard(panel_backend=backend)

    class FakeApplication:
        def __init__(self):
            self.rebuilds = 0

        def rebuild_normal_window(self):
            self.rebuilds += 1

    application = FakeApplication()
    monkeypatch.setattr(keyboard, "get_application", lambda: application)

    keyboard.settings_ui.open_settings_dialog()
    pump()
    keyboard.settings_ui.settings_window_mode_combo.set_active_id("dock_bottom")
    pump()
    assert keyboard.window_mode == "dock_bottom"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()
    assert application.rebuilds == 1


def test_height_change_while_floating_does_not_rebuild(
    make_keyboard, monkeypatch
):
    backend = FakePanelBackend()
    keyboard = make_keyboard(panel_backend=backend)

    class FakeApplication:
        def __init__(self):
            self.rebuilds = 0

        def rebuild_normal_window(self):
            self.rebuilds += 1

    application = FakeApplication()
    monkeypatch.setattr(keyboard, "get_application", lambda: application)

    keyboard.settings_ui.open_settings_dialog()
    pump()
    keyboard.settings_ui.settings_dock_height.set_value(430)
    pump()
    assert keyboard.dock_height == 430

    keyboard.settings_ui.settings_dialog.destroy()
    pump()
    assert application.rebuilds == 0
