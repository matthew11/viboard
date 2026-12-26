"""Tests for docked-panel mode and its settings controls."""

from helpers import pump

from viboard.gtk import Gdk
from viboard.panel import (
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
)
from viboard.panel_layer_shell import LayerShellResizeGuide


class FakeEvent:
    def __init__(
        self,
        button=1,
        x=5,
        y=5,
        x_root=None,
        y_root=None,
        event_type=None,
    ):
        self.button = button
        self.x = x
        self.y = y
        self.x_root = x if x_root is None else x_root
        self.y_root = y if y_root is None else y_root
        self.type = event_type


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
        self.guide_created = 0
        self.guide_edge = None
        self.guide_shows = []
        self.guide_hidden = 0
        self.closed = 0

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

    def create_resize_guide(self, monitor=None, edge="bottom"):
        self.guide_created += 1
        self.guide_edge = edge
        return "guide"

    def show_resize_guide(self, guide, margin_top, monitor=None):
        self.guide_shows.append((guide, margin_top, monitor))
        return True

    def hide_resize_guide(self, guide):
        self.guide_hidden += 1
        return True

    def destroy_resize_guide(self, guide):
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

    def close(self):
        self.closed += 1
        self.stop_active_tracking()


def test_dock_settings_defaults_and_clamp(make_keyboard):
    keyboard = make_keyboard()
    assert keyboard.window_mode == "floating"
    assert keyboard.dock_height == 320
    assert keyboard.dock_resize_handle_height == 12
    assert keyboard.dock_monitor == "built_in"
    assert keyboard.dock_last_output == ""

    too_small = make_keyboard("[DEFAULT]\ndock_height = -5\n")
    assert too_small.dock_height == 120

    too_large = make_keyboard("[DEFAULT]\ndock_height = 99999\n")
    assert too_large.dock_height == 1200

    handle_small = make_keyboard(
        "[DEFAULT]\ndock_resize_handle_height = -5\n"
    )
    assert handle_small.dock_resize_handle_height == 6

    handle_large = make_keyboard(
        "[DEFAULT]\ndock_resize_handle_height = 99999\n"
    )
    assert handle_large.dock_resize_handle_height == 48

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
    keyboard.dock_resize_handle_height = 24
    keyboard.dock_monitor = "last_used"
    keyboard.dock_last_output = "DP-1"
    keyboard.header_ui.set_header_show_close("docked_portrait", False)
    keyboard.settings_io.save_settings()

    with open(isolated_home / "settings.json", encoding="utf-8") as config_file:
        settings = json.load(config_file)["settings"]

    assert settings["window_mode"] == "dock_top"
    assert settings["dock_height"] == 280
    assert settings["dock_resize_handle_height"] == 24
    assert settings["dock_monitor"] == "last_used"
    assert settings["dock_last_output"] == "DP-1"
    assert set(settings["appearance"]) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert (
        settings["appearance"]["docked_portrait"]["header"]["show_close"] is False
    )


def test_floating_window_does_not_attach(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(panel_backend=backend)

    assert keyboard.panel_mode.is_docked is False
    assert backend.attached is None


def test_release_dock_closes_backend_and_resets_state(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)

    assert keyboard.panel_mode.is_docked is True
    assert keyboard.panel_mode.release_dock() is True
    assert backend.closed == 1
    assert keyboard.panel_mode.is_docked is False
    assert keyboard.panel_mode.dock_edge is None
    assert keyboard.panel_mode.current_monitor is None
    assert keyboard.panel_mode.current_output_name is None
    assert keyboard.panel_mode._initial_dock_geometry_pending is False


def test_docked_window_attaches_to_the_requested_edge(make_keyboard):
    for mode, edge in (("dock_bottom", "bottom"), ("dock_top", "top")):
        backend = FakePanelBackend()
        config = DOCK_CONFIG.replace("dock_bottom", mode)
        keyboard = make_keyboard(config_text=config, panel_backend=backend)

        assert keyboard.panel_mode.is_docked is True
        assert keyboard.panel_mode.dock_edge == edge
        assert backend.attached == (edge, 260, None)
        assert keyboard.get_size_request() == (-1, 260)
        assert keyboard.panel_mode.current_output_name == "eDP-1"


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


def test_dock_shrink_updates_grid_row_heights_before_resize(
    make_keyboard, monkeypatch
):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    grid_ui = keyboard.grid_ui
    grid_ui.apply_row_gaps(640)
    before = {
        key: button.get_row_height()
        for key, button in grid_ui.key_buttons.items()
    }
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 700)
    monkeypatch.setattr(
        grid_ui.grid, "get_allocated_height", lambda: 640
    )

    keyboard.panel_mode.apply_dock_height(300)

    # The grid is 60 px shorter than the window; the new grid height is 240.
    assert grid_ui._row_gap_last_height == 240
    after = {
        key: button.get_row_height()
        for key, button in grid_ui.key_buttons.items()
    }
    assert all(after[key] <= before[key] for key in before)
    assert min(after.values()) < min(before.values())

    # Growing requests are not pre-shrunk from the old allocation.
    grid_ui.apply_row_gaps(640)
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 300)
    monkeypatch.setattr(
        grid_ui.grid, "get_allocated_height", lambda: 240
    )
    keyboard.panel_mode.apply_dock_height(700)
    assert grid_ui._row_gap_last_height == 640


def test_dock_shrink_prepares_suggestion_strip_for_target_height(
    make_keyboard, monkeypatch
):
    backend = FakePanelBackend()
    config = DOCK_CONFIG.replace(
        "text_prediction_enabled = False",
        "text_prediction_enabled = True",
    )
    keyboard = make_keyboard(config_text=config, panel_backend=backend)
    grid_ui = keyboard.grid_ui
    suggestions = keyboard.suggestions_ui
    grid_ui.apply_row_gaps(640)
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 700)
    monkeypatch.setattr(grid_ui.grid, "get_allocated_height", lambda: 640)
    monkeypatch.setattr(
        suggestions.suggestion_revealer,
        "get_allocated_height",
        lambda: 40,
    )
    for button in suggestions.suggestion_buttons:
        monkeypatch.setattr(
            button, "get_preferred_height", lambda: (1, 20)
        )

    # Fixed chrome = 700 - 640 - 40 = 20 px; available grid+strip = 280 px.
    width, _height = keyboard.get_size()
    scale = grid_ui.get_layout_scale_for_size(width, 300)
    _spacing, margin, margin_bottom = suggestions._scale_metrics(scale)
    bar_height = suggestions.compute_suggestion_bar_height(
        280,
        len(keyboard.layouts.get_active_key_rows()),
        margin,
        margin_bottom,
    )
    expected_strip = max(bar_height, 20) + margin + margin_bottom
    expected_grid = 280 - expected_strip

    keyboard.panel_mode.apply_dock_height(300)

    # The old strip allocation must not be treated as permanently fixed.
    assert grid_ui._row_gap_last_height == expected_grid
    assert suggestions.suggestion_height_spacer._target_height == bar_height
    assert suggestions.suggestion_bar.get_margin_top() == margin
    assert suggestions.suggestion_bar.get_margin_bottom() == margin_bottom


def test_apply_dock_height_forces_gdk_window_resize(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    resized = []

    class FakeGdkWindow:
        def resize(self, width, height):
            resized.append((width, height))

    keyboard.get_window = lambda: FakeGdkWindow()
    keyboard.get_size = lambda: (1600, 260)

    keyboard.dock_height = 310
    keyboard.panel_mode.apply_dock_height()
    assert resized[-1] == (1600, 310)

    keyboard.dock_height = 180
    keyboard.panel_mode.apply_dock_height()
    assert resized[-1] == (1600, 180)
    assert keyboard.get_size_request() == (-1, 180)


def test_apply_dock_height_leaves_geometry_to_managing_backend(make_keyboard):
    backend = FakePanelBackend()
    backend.manages_window_geometry = True
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    resized = []

    class FakeGdkWindow:
        def resize(self, width, height):
            resized.append((width, height))

    keyboard.get_window = lambda: FakeGdkWindow()
    keyboard.get_size = lambda: (1024, 310)

    keyboard.dock_height = 300
    keyboard.panel_mode.apply_dock_height()

    # The backend (GNOME Shell extension / EWMH X11) moves and resizes the
    # whole geometry. A client-side height-only resize first races with that
    # request and can leave the window at the old top (gap at the bottom).
    assert resized == []
    assert backend.height == 300
    assert keyboard.get_size_request() == (-1, 300)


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


def test_docked_header_can_be_toggled_without_rebuilding(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    header_ui = keyboard.header_ui

    assert header_ui.get_header_enabled("docked_portrait") is True
    assert header_ui._content_header is True
    assert header_ui.header.get_parent() is keyboard.get_child()

    header_ui.set_header_enabled("docked_portrait", False)
    assert header_ui.get_header_enabled("docked_portrait") is False
    assert header_ui._content_header is False
    assert header_ui.header.get_parent() is None
    assert keyboard.get_titlebar() is None

    header_ui.set_header_enabled("docked_portrait", True)
    assert header_ui.get_header_enabled("docked_portrait") is True
    assert header_ui._content_header is True
    assert header_ui.header.get_parent() is keyboard.get_child()
    children = keyboard.get_child().get_children()
    assert children[0] is keyboard.dock_resize_handle
    assert children[1] is header_ui.header


def test_docked_disabled_header_is_not_packed(make_keyboard):
    backend = FakePanelBackend()
    config = DOCK_CONFIG + (
        'appearance = {"docked":{"header":{"enabled":false}}}\n'
    )
    keyboard = make_keyboard(config_text=config, panel_backend=backend)

    assert keyboard.panel_mode.is_docked is True
    assert keyboard.get_titlebar() is None
    assert keyboard.header_ui.header.get_parent() is None


def test_docked_header_toggle_keeps_resize_handle_at_inner_edge(
    make_keyboard,
):
    bottom = make_keyboard(
        config_text=DOCK_CONFIG, panel_backend=FakePanelBackend()
    )
    content = bottom.get_child()
    handle = bottom.dock_resize_handle
    header = bottom.header_ui.header
    children = content.get_children()
    assert children[0] is handle
    assert children[1] is header

    bottom.header_ui.set_header_enabled("docked_portrait", False)
    pump()
    assert header.get_parent() is None
    assert content.get_children()[0] is handle

    bottom.header_ui.set_header_enabled("docked_portrait", True)
    pump()
    assert header.get_parent() is content
    children = content.get_children()
    assert children[0] is handle
    assert children[1] is header

    top_config = DOCK_CONFIG.replace("dock_bottom", "dock_top")
    top = make_keyboard(
        config_text=top_config, panel_backend=FakePanelBackend()
    )
    top_content = top.get_child()
    top_handle = top.dock_resize_handle
    top_header = top.header_ui.header
    assert top_content.get_children()[0] is top_header
    assert top_content.get_children()[-1] is top_handle

    top.header_ui.set_header_enabled("docked_portrait", False)
    pump()
    assert top_content.get_children()[-1] is top_handle
    top.header_ui.set_header_enabled("docked_portrait", True)
    pump()
    assert top_header.get_parent() is top_content
    assert top_content.get_children()[0] is top_header
    assert top_content.get_children()[-1] is top_handle


def test_docked_opacity_icon_respects_show_icon_option(make_keyboard):
    backend = FakePanelBackend()
    config = DOCK_CONFIG + (
        'appearance = {"docked":{"header":{"right":['
        '{"id":"opacity","options":{"show_icon":false}},"menu"]}}}\n'
    )
    keyboard = make_keyboard(config_text=config, panel_backend=backend)
    pump()

    header_ui = keyboard.header_ui
    assert header_ui._content_header is True
    assert header_ui.opacity_icon.get_visible() is False

    keyboard.show_all()
    pump()
    assert header_ui.opacity_icon.get_visible() is False


def test_docked_settings_dialog_is_independent_top_level(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    assert keyboard.settings_ui.settings_dialog.get_transient_for() is None
    assert keyboard.settings_ui.settings_dialog.get_modal() is False

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_floating_settings_dialog_is_independent_top_level(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    assert keyboard.settings_ui.settings_dialog.get_transient_for() is None
    assert keyboard.settings_ui.settings_dialog.get_modal() is False

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_docked_resize_handle_is_placed_at_inner_edge(make_keyboard):
    bottom = make_keyboard(
        config_text=DOCK_CONFIG, panel_backend=FakePanelBackend()
    )
    content = bottom.get_child()
    handle = bottom.dock_resize_handle
    assert handle.get_parent() is content
    assert content.get_children()[0] is handle
    assert handle.get_visible() is True
    assert handle.edge == "bottom"

    top = make_keyboard(
        config_text=DOCK_CONFIG.replace("dock_bottom", "dock_top"),
        panel_backend=FakePanelBackend(),
    )
    top_content = top.get_child()
    assert top_content.get_children()[-1] is top.dock_resize_handle
    assert top.dock_resize_handle.edge == "top"


def test_floating_window_has_no_resize_handle(keyboard):
    assert keyboard.dock_resize_handle.get_parent() is None


def test_dock_resize_handle_requests_button_motion_events(make_keyboard):
    keyboard = make_keyboard(
        config_text=DOCK_CONFIG, panel_backend=FakePanelBackend()
    )
    events = keyboard.dock_resize_handle.get_events()
    assert events & Gdk.EventMask.BUTTON_MOTION_MASK


def test_dock_resize_handle_drag_previews_and_commits_on_release(
    make_keyboard, monkeypatch
):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 1200
    saves = []
    original_save = keyboard.settings_io.save_settings

    def track_save():
        saves.append(keyboard.dock_height)
        return original_save()

    monkeypatch.setattr(keyboard.settings_io, "save_settings", track_save)
    handle = keyboard.dock_resize_handle

    # Dragging up increases a bottom-docked panel.  The preview must start at
    # the current panel height before any pointer offset arrives.
    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    assert keyboard.dock_resize_preview.get_visible() is True
    assert keyboard.dock_resize_preview.get_text() == "260 px"

    handle.on_drag_update(handle._drag_gesture, 0, -30)
    assert keyboard.dock_height == 260
    assert backend.height is None
    assert keyboard.get_size_request() == (-1, 260)
    assert keyboard.dock_resize_preview.get_text() == "290 px"
    assert saves == []

    handle.on_drag_end(handle._drag_gesture, 0, -30)
    # The surface resize is deferred until after the release handler returns.
    assert keyboard.dock_height == 260
    assert keyboard.dock_resize_preview.get_visible() is False
    pump()
    assert keyboard.dock_height == 290
    assert backend.height == 290
    assert keyboard.get_size_request() == (-1, 290)
    assert saves == [290]


def test_dock_resize_handle_drag_down_decreases_height(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 1200
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, 40)
    assert keyboard.dock_resize_preview.get_text() == "220 px"
    handle.on_drag_end(handle._drag_gesture, 0, 40)
    pump()
    assert keyboard.dock_height == 220
    assert backend.height == 220
    assert keyboard.get_size_request() == (-1, 220)

    # The next drag starts from the newly applied height.
    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    assert keyboard.dock_resize_preview.get_text() == "220 px"
    handle.on_drag_update(handle._drag_gesture, 0, -20)
    handle.on_drag_end(handle._drag_gesture, 0, -20)
    pump()
    assert keyboard.dock_height == 240


def test_dock_resize_handle_follows_top_dock_direction(make_keyboard):
    backend = FakePanelBackend()
    config = DOCK_CONFIG.replace("dock_bottom", "dock_top")
    keyboard = make_keyboard(config_text=config, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 1200
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, 50)
    assert keyboard.dock_height == 260
    assert keyboard.dock_resize_preview.get_text() == "310 px"
    handle.on_drag_end(handle._drag_gesture, 0, 50)
    pump()
    assert keyboard.dock_height == 310
    assert backend.height == 310


def test_dock_resize_handle_rounds_and_clamps(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 500
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, -43)
    assert keyboard.dock_height == 260
    assert keyboard.dock_resize_preview.get_text() == "300 px"

    handle.on_drag_update(handle._drag_gesture, 0, 1000)
    assert keyboard.dock_resize_preview.get_text() == "120 px"

    handle.on_drag_update(handle._drag_gesture, 0, -10003)
    assert keyboard.dock_resize_preview.get_text() == "500 px"
    handle.on_drag_end(handle._drag_gesture, 0, -10003)
    pump()
    assert keyboard.dock_height == 500
    assert backend.height == 500

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, 10000)
    handle.on_drag_end(handle._drag_gesture, 0, 10000)
    pump()
    assert keyboard.dock_height == 120
    assert backend.height == 120


def test_dock_resize_guide_follows_projected_edge(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    assert backend.guide_created == 1
    assert backend.guide_edge == "bottom"
    # The strip straddles the current panel edge (height 6, margin -3).
    assert backend.guide_shows[-1] == ("guide", -3, None)

    handle.on_drag_update(handle._drag_gesture, 0, -30)
    assert backend.guide_shows[-1][1] == 27

    handle.on_drag_end(handle._drag_gesture, 0, -30)
    assert backend.guide_hidden == 1


def test_dock_resize_guide_follows_top_dock_edge(make_keyboard):
    backend = FakePanelBackend()
    config = DOCK_CONFIG.replace("dock_bottom", "dock_top")
    keyboard = make_keyboard(config_text=config, panel_backend=backend)
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    assert backend.guide_edge == "top"
    assert backend.guide_shows[-1][1] == -3

    handle.on_drag_update(handle._drag_gesture, 0, 50)
    assert backend.guide_shows[-1][1] == 47

    handle.on_drag_end(handle._drag_gesture, 0, 50)
    assert backend.guide_hidden == 1


def test_dock_resize_guide_is_hidden_on_cancel(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, -30)
    handle.on_drag_cancel(handle._drag_gesture)
    assert backend.guide_hidden == 1
    assert keyboard.dock_height == 260
    assert backend.height is None


def test_resize_guide_is_input_passthrough():
    class FakeGdkWindow:
        def __init__(self):
            self.pass_through = False
            self.input_region = None

        def set_pass_through(self, value):
            self.pass_through = value

        def input_shape_combine_region(self, region, x, y):
            self.input_region = region

    class FakeWidget:
        def __init__(self):
            self.gdk_window = FakeGdkWindow()

        def get_window(self):
            return self.gdk_window

    widget = FakeWidget()
    LayerShellResizeGuide.on_realize(None, widget)
    assert widget.gdk_window.pass_through is True
    assert widget.gdk_window.input_region is not None


def test_dock_resize_interrupted_drag_cleans_up(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 1200
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, -30)
    assert keyboard.dock_resize_preview.get_visible() is True
    handle.on_host_hidden()
    assert handle._dragging is False
    assert keyboard.dock_resize_preview.get_visible() is False
    assert backend.guide_hidden == 1
    assert keyboard.dock_height == 260
    pump()
    assert keyboard.dock_height == 260

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    assert keyboard.dock_resize_preview.get_text() == "260 px"
    handle.on_drag_update(handle._drag_gesture, 0, -30)
    handle.on_drag_end(handle._drag_gesture, 0, -30)
    pump()
    assert keyboard.dock_height == 290


def test_dock_resize_start_height_ignores_stale_allocation(
    make_keyboard, monkeypatch
):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 1200
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 300)
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    assert keyboard.dock_resize_preview.get_text() == "260 px"
    handle.on_drag_update(handle._drag_gesture, 0, -20)
    assert keyboard.dock_resize_preview.get_text() == "280 px"
    handle.on_drag_end(handle._drag_gesture, 0, -20)
    pump()
    assert keyboard.dock_height == 280


def test_new_drag_flushes_pending_commit(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 1200
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, -30)
    handle.on_drag_end(handle._drag_gesture, 0, -30)
    assert keyboard.dock_height == 260
    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    assert keyboard.dock_height == 290
    assert backend.height == 290
    assert keyboard.dock_resize_preview.get_text() == "290 px"
    handle.on_drag_cancel(handle._drag_gesture)


def test_resize_guide_margin_is_relative_to_current_edge(make_keyboard):
    keyboard = make_keyboard(
        config_text=DOCK_CONFIG, panel_backend=FakePanelBackend()
    )
    assert keyboard.panel_mode.get_resize_guide_margin(260) == -3
    assert keyboard.panel_mode.get_resize_guide_margin(300) == 37
    assert keyboard.panel_mode.get_resize_guide_margin(200) == -63


class FakeGesture:
    def __init__(self, event=None):
        self.event = event

    def get_last_event(self):
        return self.event


def test_dock_resize_double_click_resets_height(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    handle = keyboard.dock_resize_handle
    gesture = FakeGesture(
        FakeEvent(y=3, event_type=Gdk.EventType._2BUTTON_PRESS)
    )

    handle.on_drag_begin(gesture, 0, 3)
    assert handle._dragging is False
    assert keyboard.dock_height == 320
    assert backend.height == 320


def test_dock_resize_handle_height_is_configurable(make_keyboard):
    backend = FakePanelBackend()
    config = DOCK_CONFIG + "dock_resize_handle_height = 24\n"
    keyboard = make_keyboard(config_text=config, panel_backend=backend)
    handle = keyboard.dock_resize_handle

    assert keyboard.dock_resize_handle_height == 24
    assert handle.get_handle_size() == 24
    assert handle.get_size_request() == (-1, 24)
    assert handle.grip.get_size_request() == (96, 6)

    keyboard.set_dock_resize_handle_height(16)
    assert keyboard.dock_resize_handle_height == 16
    assert handle.get_handle_size() == 16
    assert handle.get_size_request() == (-1, 16)
    assert handle.grip.get_size_request() == (64, 4)


def test_settings_dock_resize_handle_height_is_live(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    spin = keyboard.settings_ui.settings_dock_resize_handle_height
    assert spin is not None
    assert spin.get_sensitive() is True
    assert spin.get_value() == 12

    spin.set_value(26)
    pump()
    assert keyboard.dock_resize_handle_height == 26
    assert keyboard.dock_resize_handle.get_size_request() == (-1, 26)

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_docked_settings_height_applies_immediately(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.settings_ui.open_settings_dialog()
    pump()

    spin = keyboard.settings_ui.settings_dock_height
    spin.set_value(410)
    pump()
    assert keyboard.dock_height == 410
    assert backend.height == 410
    assert keyboard.get_size_request() == (-1, 410)

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_dock_resize_handle_syncs_settings_spin(make_keyboard):
    backend = FakePanelBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    keyboard.panel_mode.get_dock_height_limit = lambda: 1200
    keyboard.settings_ui.open_settings_dialog()
    pump()
    handle = keyboard.dock_resize_handle

    handle.on_drag_begin(handle._drag_gesture, 0, 3)
    handle.on_drag_update(handle._drag_gesture, 0, -30)
    assert keyboard.settings_ui.settings_dock_height.get_value() == 260
    handle.on_drag_end(handle._drag_gesture, 0, -30)
    pump()
    assert keyboard.settings_ui.settings_dock_height.get_value() == 290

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


def test_floating_resize_saves_position_when_mapped(keyboard, monkeypatch):
    keyboard.pos_x = 0
    keyboard.pos_y = 0
    keyboard.position_saved = False
    keyboard.width = 480
    keyboard.height = 370
    monkeypatch.setattr(keyboard, "get_size", lambda: (480, 370))
    monkeypatch.setattr(keyboard, "get_visible", lambda: True)
    monkeypatch.setattr(keyboard, "get_mapped", lambda: True)
    monkeypatch.setattr(keyboard, "get_position", lambda: (-900, 120))

    keyboard.on_resize(None, None)

    assert (keyboard.pos_x, keyboard.pos_y) == (-900, 120)
    assert keyboard.position_saved is True


def test_floating_resize_ignores_premap_zero_position(keyboard, monkeypatch):
    keyboard.pos_x = 120
    keyboard.pos_y = 140
    keyboard.position_saved = True
    monkeypatch.setattr(keyboard, "get_size", lambda: (480, 370))
    monkeypatch.setattr(keyboard, "get_visible", lambda: True)
    monkeypatch.setattr(keyboard, "get_mapped", lambda: False)
    monkeypatch.setattr(keyboard, "get_position", lambda: (0, 0))

    keyboard.on_resize(None, None)

    assert (keyboard.pos_x, keyboard.pos_y) == (120, 140)
    assert keyboard.position_saved is True


def test_floating_resize_ignores_hidden_window_position(keyboard, monkeypatch):
    keyboard.pos_x = 300
    keyboard.pos_y = 220
    keyboard.position_saved = True
    monkeypatch.setattr(keyboard, "get_size", lambda: (480, 370))
    monkeypatch.setattr(keyboard, "get_visible", lambda: False)
    monkeypatch.setattr(keyboard, "get_mapped", lambda: True)
    monkeypatch.setattr(keyboard, "get_position", lambda: (0, 0))

    keyboard.on_resize(None, None)

    assert (keyboard.pos_x, keyboard.pos_y) == (300, 220)
    assert keyboard.position_saved is True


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


def test_header_dock_buttons_toggle_modes(make_keyboard, monkeypatch):
    keyboard = make_keyboard(panel_backend=FakePanelBackend())
    application = FakeApplication()
    monkeypatch.setattr(keyboard, "get_application", lambda: application)
    header_ui = keyboard.header_ui

    def is_checked(button):
        return "checked" in button.get_style_context().list_classes()

    assert keyboard.window_mode == WINDOW_MODE_FLOATING
    assert not is_checked(header_ui.dock_bottom_button)
    assert not is_checked(header_ui.dock_top_button)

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
    assert is_checked(header_ui.dock_bottom_button)
    assert not is_checked(header_ui.dock_top_button)

    # Toggling the active dock mode returns to floating.
    header_ui.toggle_dock_mode(WINDOW_MODE_DOCK_BOTTOM)
    pump()
    assert keyboard.window_mode == WINDOW_MODE_FLOATING
    assert application.rebuilds == 2
    assert not is_checked(header_ui.dock_bottom_button)
    assert not is_checked(header_ui.dock_top_button)

    header_ui.toggle_dock_mode(WINDOW_MODE_DOCK_TOP)
    pump()
    assert keyboard.window_mode == WINDOW_MODE_DOCK_TOP
    assert application.rebuilds == 3
    assert not is_checked(header_ui.dock_bottom_button)
    assert is_checked(header_ui.dock_top_button)

    # The two toggles switch directly between the two dock edges.
    header_ui.toggle_dock_mode(WINDOW_MODE_DOCK_BOTTOM)
    pump()
    assert keyboard.window_mode == WINDOW_MODE_DOCK_BOTTOM
    assert application.rebuilds == 4
    assert is_checked(header_ui.dock_bottom_button)


def test_mode_change_requests_window_rebuild(make_keyboard, monkeypatch):
    backend = FakePanelBackend()
    keyboard = make_keyboard(panel_backend=backend)
    application = FakeApplication()
    monkeypatch.setattr(keyboard, "get_application", lambda: application)

    keyboard.settings_ui.open_settings_dialog()
    pump()

    # A height change while floating does not rebuild the window.
    keyboard.settings_ui.settings_dock_height.set_value(430)
    pump()
    assert keyboard.dock_height == 430
    assert application.rebuilds == 0

    keyboard.settings_ui.settings_window_mode_combo.set_active_id("dock_bottom")
    pump()
    assert keyboard.window_mode == "dock_bottom"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()
    assert application.rebuilds == 1

def test_backend_managed_geometry_is_resizable_and_applied_after_map(
    make_keyboard, monkeypatch
):
    class GeometryBackend(FakePanelBackend):
        manages_window_geometry = True

    backend = GeometryBackend()
    keyboard = make_keyboard(config_text=DOCK_CONFIG, panel_backend=backend)
    calls = []
    monkeypatch.setattr(
        keyboard.panel_mode,
        "apply_dock_height",
        lambda height=None, persist=True: calls.append(
            (height, persist)
        )
        or True,
    )

    assert keyboard.panel_mode.manages_window_geometry is True
    assert keyboard.get_resizable() is True
    assert keyboard.panel_mode._initial_dock_geometry_pending is True

    keyboard.panel_mode.on_map_keep_above(keyboard, None)
    pump()

    assert calls == [(260, False)]

def test_header_dock_buttons_are_disabled_without_available_panel_backend(
    make_keyboard, monkeypatch
):
    class UnavailableBackend(FakePanelBackend):
        available = False
        reason = "no panel backend"

    keyboard = make_keyboard(panel_backend=UnavailableBackend())
    application = FakeApplication()
    monkeypatch.setattr(keyboard, "get_application", lambda: application)
    header_ui = keyboard.header_ui

    for button, mode in (
        (header_ui.dock_bottom_button, WINDOW_MODE_DOCK_BOTTOM),
        (header_ui.dock_top_button, WINDOW_MODE_DOCK_TOP),
    ):
        assert button.get_sensitive() is False
        tooltip = button.get_tooltip_text()
        assert "Docked mode is unavailable" in tooltip
        assert "window will stay floating" in tooltip
        header_ui.on_dock_button_press_event(button, FakeEvent(), mode)
        header_ui.on_dock_button_release_event(button, FakeEvent(), mode)
        header_ui.toggle_dock_mode(mode)
        header_ui.set_dock_mode(mode)

    assert keyboard.window_mode == WINDOW_MODE_FLOATING
    assert application.rebuilds == 0
