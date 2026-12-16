"""Tests for modifier gestures, states and repeat lifetime."""

from viboard import window as window_module
from viboard.gtk import Gdk, Gtk
from viboard.modifier_options import ModifierOptionsPanel

from helpers import pump


class FakeEvent:
    def __init__(self, button=1, x=5, y=5, event_type=None):
        self.button = button
        self.x = x
        self.y = y
        self.type = event_type


class RecordingBackend:
    def __init__(self):
        self.events = []
        self.key_map = {}

    def set_key_map(self, key_map):
        self.key_map = key_map

    def emit_key(self, key_event, modifiers):
        self.events.append((key_event, dict(modifiers)))


class FakeGestureController:
    gesture_key_pitch = 50

    def can_start_gesture(self, key_event):
        return True

    def begin_gesture_at(self, widget, key_event, start_point):
        pass

    def handle_key_motion(self, widget, event):
        return True

    def handle_key_release(self, widget, event, key_event):
        return True

    def note_non_gesture_key(self):
        pass

    def has_committed_text(self):
        return False

    def clear_committed_text(self):
        pass

    def refresh_layout_cache(self):
        pass

    def queue_overlay_draw(self):
        pass


def patch_timers(monkeypatch):
    scheduled = []

    def fake_timeout_add(ms, callback, *args):
        scheduled.append((ms, callback, args))
        return len(scheduled)

    monkeypatch.setattr(window_module.GLib, "timeout_add", fake_timeout_add)
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)
    return scheduled


def press_modifier(keyboard, key_event="Shift_L", event=None):
    widget = keyboard.grid_ui.modifier_buttons[key_event]
    keyboard.input.on_key_button_press_event(widget, event or FakeEvent(), key_event)
    return widget


def release_modifier(keyboard, widget, key_event="Shift_L"):
    keyboard.input.on_key_button_release_event(widget, FakeEvent(), key_event)


def reset_modifier(keyboard, key_event="Shift_L"):
    keyboard.input.set_modifier_state(key_event, window_module.MODIFIER_OFF)
    keyboard.input._modifier_last_single.clear()


def tap_modifier(keyboard, key_event="Shift_L", clear_double=True):
    if clear_double:
        keyboard.input._modifier_last_single.clear()
    widget = press_modifier(keyboard, key_event)
    release_modifier(keyboard, widget, key_event)


def long_press(keyboard, key_event="Shift_L"):
    keyboard.input._modifier_last_single.clear()
    widget = press_modifier(keyboard, key_event)
    keyboard.input.on_modifier_long_press(key_event)
    return widget


def double_press(keyboard, key_event="Shift_L"):
    return press_modifier(
        keyboard,
        key_event,
        FakeEvent(event_type=Gdk.EventType._2BUTTON_PRESS),
    )


def click_modifier_option(keyboard, value):
    popover = keyboard.input.modifier_options_popover
    assert popover is not None
    button = popover.buttons[value]
    button.emit("clicked")
    pump()


def test_packaged_hungarian_layout_uses_a_regular_super_modifier(keyboard):
    keyboard.layouts.set_keyboard_layout("hu-compact")

    assert "Super_R" in keyboard.grid_ui.key_buttons
    assert "Super_R" in keyboard.grid_ui.modifier_buttons
    assert "Super_R_Press" not in keyboard.grid_ui.key_buttons


def test_single_click_actions(keyboard):
    reset_modifier(keyboard)
    tap_modifier(keyboard)
    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_ONESHOT
    )
    assert keyboard.input.modifiers["Shift_L"] is True

    reset_modifier(keyboard)
    keyboard.input.set_modifier_action(
        "single", window_module.MODIFIER_ACTION_ONESHOT
    )
    tap_modifier(keyboard)
    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_ONESHOT
    )
    tap_modifier(keyboard)
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF

    reset_modifier(keyboard)
    keyboard.input.set_modifier_action(
        "single", window_module.MODIFIER_ACTION_LOCKED
    )
    tap_modifier(keyboard)
    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_LOCKED
    )
    tap_modifier(keyboard)
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF

    reset_modifier(keyboard)
    keyboard.input.set_modifier_state(
        "Shift_L", window_module.MODIFIER_LOCKED
    )
    keyboard.input.set_modifier_action(
        "single", window_module.MODIFIER_ACTION_OFF
    )
    tap_modifier(keyboard)
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_single_click_turns_off_a_locked_modifier(keyboard):
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_LOCKED)
    keyboard.input.set_modifier_action(
        "single", window_module.MODIFIER_ACTION_ONESHOT
    )

    tap_modifier(keyboard)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF

    # From off, the configured single-click action still arms one-shot.
    tap_modifier(keyboard)
    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_ONESHOT
    )


def test_locked_modifier_tooltip_reflects_single_click_off(keyboard):
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_LOCKED)
    button = keyboard.grid_ui.modifier_buttons["Shift_L"]

    assert button.get_tooltip_text().startswith("Locked. Tap: off;")


def test_modifier_actions_toggle_only_the_matching_state(keyboard):
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_ONESHOT)

    keyboard.input.apply_modifier_action(
        "Shift_L", window_module.MODIFIER_ACTION_LOCKED
    )
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED

    keyboard.input.apply_modifier_action(
        "Shift_L", window_module.MODIFIER_ACTION_LOCKED
    )
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF

    keyboard.input.apply_modifier_action(
        "Shift_L", window_module.MODIFIER_ACTION_ONESHOT
    )
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_ONESHOT

    keyboard.input.apply_modifier_action(
        "Shift_L", window_module.MODIFIER_ACTION_ONESHOT
    )
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_single_click_can_open_the_panel(keyboard):
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)
    pump()

    widget = press_modifier(keyboard)
    assert keyboard.input.modifier_options_popover is None

    release_modifier(keyboard, widget)

    popover = keyboard.input.modifier_options_popover
    assert popover is not None
    assert set(popover.buttons) == {
        window_module.MODIFIER_OFF,
        window_module.MODIFIER_ONESHOT,
        window_module.MODIFIER_LOCKED,
        window_module.MODIFIER_DIRECT,
        window_module.MODIFIER_DIRECT_LOCKED,
    }
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF

    click_modifier_option(keyboard, window_module.MODIFIER_LOCKED)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def test_modifier_long_press_uses_the_configured_delay(keyboard, monkeypatch):
    scheduled = patch_timers(monkeypatch)
    keyboard.input.set_modifier_long_press_delay(750)

    widget = press_modifier(keyboard)

    assert scheduled[-1][0] == 750
    assert scheduled[-1][2] == ("Shift_L",)
    release_modifier(keyboard, widget)


def test_long_press_defaults_to_lock_and_toggles_off(keyboard, monkeypatch):
    patch_timers(monkeypatch)
    reset_modifier(keyboard)

    widget = long_press(keyboard)
    release_modifier(keyboard, widget)
    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_LOCKED
    )

    widget = long_press(keyboard)
    release_modifier(keyboard, widget)
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_long_press_can_open_the_panel_before_release(keyboard, monkeypatch):
    keyboard.input.set_modifier_action("long", window_module.MODIFIER_ACTION_PANEL)
    patch_timers(monkeypatch)
    pump()

    widget = long_press(keyboard)
    # The pinned panel opens when the hold threshold is reached, without
    # waiting for the finger to be lifted.
    popover = keyboard.input.modifier_options_popover
    assert popover is not None
    assert popover.is_showing()
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF

    release_modifier(keyboard, widget)

    # Releasing must keep the panel open and must not rebuild it.
    assert keyboard.input.modifier_options_popover is popover
    assert popover.is_showing()
    click_modifier_option(keyboard, window_module.MODIFIER_LOCKED)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def test_double_click_defaults_to_panel_and_restores_the_single_state(
    keyboard,
):
    pump()
    tap_modifier(keyboard)
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_ONESHOT

    widget = double_press(keyboard)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF
    assert keyboard.input.modifier_options_popover is None

    release_modifier(keyboard, widget)

    assert keyboard.input.modifier_options_popover is not None
    click_modifier_option(keyboard, window_module.MODIFIER_LOCKED)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def test_double_click_can_lock(keyboard):
    keyboard.input.set_modifier_action("double", window_module.MODIFIER_ACTION_LOCKED)
    tap_modifier(keyboard)

    widget = double_press(keyboard)
    release_modifier(keyboard, widget)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def test_double_click_can_turn_off(keyboard):
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_LOCKED)
    keyboard.input.set_modifier_action("double", window_module.MODIFIER_ACTION_OFF)
    tap_modifier(keyboard)
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED

    widget = double_press(keyboard)
    release_modifier(keyboard, widget)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_double_click_panel_works_when_character_alternatives_are_disabled(
    keyboard,
):
    keyboard.input.set_alternatives_enabled(False)
    pump()
    tap_modifier(keyboard)

    widget = double_press(keyboard)
    release_modifier(keyboard, widget)

    popover = keyboard.input.modifier_options_popover
    assert popover is not None
    assert set(popover.buttons)
    click_modifier_option(keyboard, window_module.MODIFIER_OFF)
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_double_click_detection_falls_back_to_timestamps(keyboard):
    import time

    keyboard.input.set_modifier_action("double", window_module.MODIFIER_ACTION_LOCKED)
    tap_modifier(keyboard)
    keyboard.input._modifier_last_single["Shift_L"] = (time.monotonic(), "off")

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def test_panel_selection_emit_once_sends_the_modifier_and_returns_off(
    keyboard,
):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)
    pump()

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)
    click_modifier_option(keyboard, window_module.MODIFIER_DIRECT)

    assert backend.events[-1][0] == "Shift_L"
    assert backend.events[-1][1]["Shift_L"] is False
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_panel_selection_emit_locked_persists_and_emits_on_tap(keyboard):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)
    pump()

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)
    click_modifier_option(keyboard, window_module.MODIFIER_DIRECT_LOCKED)

    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_DIRECT_LOCKED
    )
    assert keyboard.input.modifiers["Shift_L"] is False

    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_ONESHOT)
    tap_modifier(keyboard)

    assert backend.events[-1][0] == "Shift_L"
    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_DIRECT_LOCKED
    )


def test_direct_locked_single_click_emits_and_stays(keyboard):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    keyboard.input.set_modifier_state(
        "Shift_L", window_module.MODIFIER_DIRECT_LOCKED
    )

    tap_modifier(keyboard)

    assert backend.events[-1][0] == "Shift_L"
    assert (
        keyboard.input.modifier_states["Shift_L"]
        == window_module.MODIFIER_DIRECT_LOCKED
    )


def test_direct_locked_single_click_off_turns_it_off(keyboard):
    keyboard.input.set_modifier_state(
        "Shift_L", window_module.MODIFIER_DIRECT_LOCKED
    )
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_OFF)

    tap_modifier(keyboard)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_panel_without_a_selection_keeps_the_current_state(keyboard):
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_LOCKED)
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def modifier_option_icon_names(keyboard):
    popover = keyboard.input.modifier_options_popover
    assert popover is not None
    names = []
    for button in popover.buttons.values():
        content = button.get_child()
        for child in content.get_children():
            if isinstance(child, Gtk.Image):
                name = child.get_icon_name()
                if isinstance(name, tuple):
                    name = name[0]
                names.append(name)
    return names


def test_modifier_panel_uses_icons(keyboard):
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)
    pump()

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)

    names = modifier_option_icon_names(keyboard)
    assert "action-unavailable-symbolic" in names
    assert "input-keyboard-symbolic" in names
    assert "changes-prevent-symbolic" in names
    assert names.count("document-send-symbolic") == 2


def test_modifier_visual_states(keyboard):
    button = keyboard.grid_ui.modifier_buttons["Shift_L"]
    style = button.get_style_context()
    state_classes = (
        "modifier-oneshot",
        "modifier-locked",
        "modifier-direct-locked",
        "active-modifier",
        "active-command-modifier",
        "locked-modifier",
        "direct-modifier",
    )

    def assert_only(expected):
        active = [name for name in state_classes if style.has_class(name)]
        assert active == ([expected] if expected else [])

    assert_only(None)

    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_ONESHOT)
    assert_only("modifier-oneshot")
    assert button.get_tooltip_text().startswith("One key. ")

    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_LOCKED)
    assert_only("modifier-locked")
    assert button.get_tooltip_text().startswith("Locked. ")

    keyboard.input.set_modifier_state(
        "Shift_L", window_module.MODIFIER_DIRECT_LOCKED
    )
    assert_only("modifier-direct-locked")
    assert button.get_tooltip_text().startswith("Emit locked. ")

    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_DIRECT)
    assert_only(None)

    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_OFF)
    assert_only(None)

    caps_button = keyboard.grid_ui.key_buttons["CapsLock"]
    caps_style = caps_button.get_style_context()
    keyboard.input.set_caps_lock_active(True, update_system=False)
    assert caps_style.has_class("modifier-locked")
    assert not caps_style.has_class("modifier-oneshot")
    keyboard.input.set_caps_lock_active(False, update_system=False)
    assert not caps_style.has_class("modifier-locked")


def test_oneshot_modifier_is_consumed_by_the_next_key(keyboard):
    keyboard.input.backend = RecordingBackend()
    keyboard.input.update_modifier("Shift_L", True)

    keyboard.input.emit_key("A")

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF
    assert keyboard.input.modifiers["Shift_L"] is False


def test_locked_modifier_survives_key_emissions(keyboard):
    keyboard.input.backend = RecordingBackend()
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_LOCKED)

    keyboard.input.emit_key("A")
    keyboard.input.emit_key("B")

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED
    assert keyboard.input.modifiers["Shift_L"] is True


def test_repeat_keeps_a_oneshot_modifier_until_release(
    keyboard, monkeypatch
):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    keyboard.input.update_modifier("Shift_L", True)

    widget = keyboard.grid_ui.key_buttons["A"]
    keyboard.input.on_key_button_press_event(widget, FakeEvent(), "A")
    assert backend.events[0][1]["Shift_L"] is True

    keyboard.input.start_repeat("A")
    keyboard.input.repeat_key("A")
    assert backend.events[1][1]["Shift_L"] is True
    assert keyboard.input.modifiers["Shift_L"] is True

    keyboard.input.on_key_button_release_event(widget, FakeEvent(), "A")

    assert keyboard.input.modifiers["Shift_L"] is False
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_OFF


def test_repeat_keeps_a_locked_modifier_after_release(keyboard, monkeypatch):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_LOCKED)

    widget = keyboard.grid_ui.key_buttons["A"]
    keyboard.input.on_key_button_press_event(widget, FakeEvent(), "A")
    keyboard.input.start_repeat("A")
    keyboard.input.repeat_key("A")
    keyboard.input.on_key_button_release_event(widget, FakeEvent(), "A")

    assert keyboard.input.modifiers["Shift_L"] is True
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def test_quick_tap_consumes_a_oneshot_modifier_on_release(
    keyboard, monkeypatch
):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    keyboard.input.update_modifier("Shift_L", True)

    widget = keyboard.grid_ui.key_buttons["A"]
    keyboard.input.on_key_button_press_event(widget, FakeEvent(), "A")
    keyboard.input.on_key_button_release_event(widget, FakeEvent(), "A")

    assert backend.events[0][1]["Shift_L"] is True
    assert keyboard.input.modifiers["Shift_L"] is False


def test_deferred_repeat_emission_keeps_a_oneshot_modifier(
    keyboard, monkeypatch
):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    keyboard.input.gesture_controller = FakeGestureController()
    keyboard.input.update_modifier("Shift_L", True)

    widget = keyboard.grid_ui.key_buttons["A"]
    keyboard.input.on_key_button_press_event(widget, FakeEvent(), "A")
    assert backend.events == []

    keyboard.input.start_repeat("A")
    assert backend.events[0][1]["Shift_L"] is True

    keyboard.input.repeat_key("A")
    assert backend.events[1][1]["Shift_L"] is True

    keyboard.input.on_key_button_release_event(widget, FakeEvent(), "A")
    assert keyboard.input.modifiers["Shift_L"] is False


def test_oneshot_command_modifier_is_consumed_by_a_shortcut(keyboard):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    keyboard.input.update_modifier("Ctrl_L", True)

    widget = keyboard.grid_ui.key_buttons["A"]
    keyboard.input.on_key_button_press_event(widget, FakeEvent(), "A")
    keyboard.input.on_key_button_release_event(widget, FakeEvent(), "A")

    assert backend.events[-1][1]["Ctrl_L"] is True
    assert keyboard.input.modifier_states["Ctrl_L"] == window_module.MODIFIER_OFF
    assert keyboard.input.modifiers["Ctrl_L"] is False


def test_locked_command_modifier_survives_a_shortcut(keyboard):
    backend = RecordingBackend()
    keyboard.input.backend = backend
    keyboard.input.set_modifier_state("Ctrl_L", window_module.MODIFIER_LOCKED)

    widget = keyboard.grid_ui.key_buttons["A"]
    keyboard.input.on_key_button_press_event(widget, FakeEvent(), "A")
    keyboard.input.on_key_button_release_event(widget, FakeEvent(), "A")

    assert backend.events[-1][1]["Ctrl_L"] is True
    assert keyboard.input.modifier_states["Ctrl_L"] == window_module.MODIFIER_LOCKED
    assert keyboard.input.modifiers["Ctrl_L"] is True


def test_settings_dialog_exposes_modifier_gesture_actions(keyboard):
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_ONESHOT)
    keyboard.input.set_modifier_action("double", window_module.MODIFIER_ACTION_PANEL)
    keyboard.input.set_modifier_action("long", window_module.MODIFIER_ACTION_LOCKED)

    keyboard.settings_ui.open_settings_dialog()
    pump()

    combos = keyboard.settings_ui.settings_modifier_action_combos
    assert set(combos) == {"single", "double", "long"}
    assert combos["single"].get_active_id() == "oneshot"
    assert combos["double"].get_active_id() == "panel"
    assert combos["long"].get_active_id() == "locked"

    combos["single"].set_active_id("locked")
    pump()
    assert keyboard.modifier_single_action == "locked"

    delay = keyboard.settings_ui.settings_modifier_long_press_delay
    assert delay is not None
    assert delay.get_value() == 400
    delay.set_value(650)
    pump()
    assert keyboard.modifier_long_press_delay_ms == 650

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_modifier_action_combos_include_off(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    for gesture, combo in keyboard.settings_ui.settings_modifier_action_combos.items():
        assert combo.set_active_id("off") is True
        assert keyboard.input.get_modifier_action(gesture) == "off"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_modifier_panel_is_rendered_inside_the_keyboard(keyboard):
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)
    keyboard.show_all()
    pump()

    # The overlay widgets are prepared before the window is mapped, but the
    # public attribute stays None until the picker is actually opened.
    assert keyboard.input._modifier_options_panel is not None
    assert keyboard.input.modifier_options_popover is None
    # Window.show_all() must not reveal the empty picker or its layer.
    assert not keyboard.input._modifier_options_panel.panel.get_visible()

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)

    panel = keyboard.input.modifier_options_popover
    assert isinstance(panel, ModifierOptionsPanel)
    assert not isinstance(panel, Gtk.Popover)
    assert panel.is_showing()
    assert panel.panel.get_visible()
    assert panel.layer in keyboard.grid_ui.grid_overlay.get_children()
    assert panel.panel in panel.layer.get_children()
    # No extra GdkWindow/subsurface may be created on the lock screen.
    assert not panel.layer.get_has_window()
    assert not panel.panel.get_has_window()


def test_modifier_panel_closes_on_outside_click_without_changing_the_state(
    keyboard,
):
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_LOCKED)
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)
    pump()

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)
    panel = keyboard.input.modifier_options_popover
    assert panel.is_showing()

    outside = FakeEvent(button=1, x=1000, y=1000)
    assert panel._on_window_button_press(panel._window, outside) is True
    assert panel.is_showing()
    assert panel._on_window_button_release(panel._window, outside) is True
    pump()

    assert not panel.is_showing()
    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED


def test_lockscreen_modifier_panel_opens_and_selects(make_keyboard):
    keyboard = make_keyboard(role="lockscreen")
    keyboard.input.set_modifier_action("single", window_module.MODIFIER_ACTION_PANEL)
    pump()

    widget = press_modifier(keyboard)
    release_modifier(keyboard, widget)

    panel = keyboard.input.modifier_options_popover
    assert isinstance(panel, ModifierOptionsPanel)
    assert set(panel.buttons) == {
        window_module.MODIFIER_OFF,
        window_module.MODIFIER_ONESHOT,
        window_module.MODIFIER_LOCKED,
        window_module.MODIFIER_DIRECT,
        window_module.MODIFIER_DIRECT_LOCKED,
    }
    # Tooltips would create another Wayland popup surface on the lock screen.
    assert all(
        button.get_tooltip_text() is None
        for button in panel.buttons.values()
    )

    panel.buttons[window_module.MODIFIER_LOCKED].emit("clicked")
    pump()

    assert keyboard.input.modifier_states["Shift_L"] == window_module.MODIFIER_LOCKED
    assert not panel.is_showing()
