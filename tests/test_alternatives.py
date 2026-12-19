"""Tests for long-press alternatives on a compact layout."""

import time

from viboard import window as window_module

from helpers import pump

from viboard.gtk import Gtk


class FakeEvent:
    def __init__(self, button=1, x=5, y=5):
        self.button = button
        self.x = x
        self.y = y
        self.type = None


class RecordingBackend:
    def __init__(self):
        self.events = []
        self.key_map = {}

    def set_key_map(self, key_map):
        self.key_map = key_map

    def emit_key(self, key_event, modifiers=None):
        self.events.append((key_event, dict(modifiers or {})))

    def press(self, *args, **kwargs):
        pass

    def release(self, *args, **kwargs):
        pass


class FakeGestureController:
    gesture_key_pitch = 50

    def __init__(self):
        self.began = None
        self.motions = 0
        self.released = None

    def can_start_gesture(self, key_event):
        return True

    def begin_gesture_at(self, widget, key_event, start_point):
        self.began = (widget, key_event, start_point)

    def handle_key_motion(self, widget, event):
        self.motions += 1
        return True

    def handle_key_release(self, widget, event, key_event):
        self.released = (widget, key_event)
        return True

    def note_non_gesture_key(self):
        pass

    def has_committed_text(self):
        return False

    def clear_committed_text(self):
        pass


def patch_timers(monkeypatch):
    scheduled = []

    def fake_timeout_add(ms, callback, *args):
        scheduled.append((ms, callback, args))
        return len(scheduled)

    monkeypatch.setattr(window_module.GLib, "timeout_add", fake_timeout_add)
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)
    return scheduled


def press(keyboard, key_event, x=5, y=5):
    widget = keyboard.grid_ui.key_buttons[key_event]
    keyboard.input.on_key_button_press_event(widget, FakeEvent(x=x, y=y), key_event)
    return widget


def motion(keyboard, widget, key_event, x=5, y=5):
    keyboard.input.on_key_button_motion_event(
        widget,
        FakeEvent(x=x, y=y),
        key_event,
    )


def release(keyboard, widget, key_event, x=5, y=5):
    keyboard.input.on_key_button_release_event(
        widget,
        FakeEvent(x=x, y=y),
        key_event,
    )


def select_cell(keyboard, popup, index):
    pump()
    cell = popup.cells[index]
    rect = popup._get_cell_rect(cell)
    assert rect is not None
    center = (rect[0] + rect[2] / 2.0, rect[1] + rect[3] / 2.0)
    return popup.update_selection(center), center, cell


def test_compact_layout_exposes_reachable_alternatives(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")

    assert "Á" in keyboard.layouts.get_key_alternatives("A")
    assert {"Ó", "Ö", "Ő"} <= set(keyboard.layouts.get_key_alternatives("O"))
    assert {"Ú", "Ü", "Ű"} <= set(keyboard.layouts.get_key_alternatives("U"))

    assert keyboard.layouts.get_key_alternatives_for_display("O")[:3] == (
        "ó",
        "ö",
        "ő",
    )
    keyboard.input.update_modifier("Shift_L", True)
    assert keyboard.layouts.get_key_alternatives_for_display("O")[:3] == (
        "Ó",
        "Ö",
        "Ő",
    )
    keyboard.input.update_modifier("Shift_L", False)

    assert keyboard.layouts.keyboard_layout == "qq-compact"
    assert keyboard.input.character_to_key_event("ó")[0] == "Ó"
    assert keyboard.input.character_to_key_event("ő")[0] == "Ő"
    assert keyboard.input.character_to_key_event("ű")[0] == "Ű"


def install_fake_altgr_maps(
    keyboard, monkeypatch, altgr=None, altgr_shift=None, shifted=None
):
    altgr = dict(altgr or {})
    altgr_shift = dict(altgr_shift or {})
    shifted = dict(shifted or {})

    def fake_discover():
        keyboard.layouts.altgr_map = altgr
        keyboard.layouts.altgr_shift_map = altgr_shift
        keyboard.layouts.discovered_shifted_map = shifted
        return altgr, altgr_shift

    monkeypatch.setattr(keyboard.layouts, "_discover_altgr_maps", fake_discover)
    keyboard.layouts.refresh_layout_character_lookup()


def test_generated_altgr_and_level4_alternatives(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    install_fake_altgr_maps(
        keyboard,
        monkeypatch,
        altgr={"Q": "\\", "O": "„", "E": "Ä"},
        altgr_shift={"5": "°"},
    )

    assert "\\" in keyboard.layouts.get_key_alternatives("Q")
    assert "„" in keyboard.layouts.get_key_alternatives("O")
    assert "°" in keyboard.layouts.get_key_alternatives("5")

    # The altgr groups ignore alphabetic characters; only rare_letters can
    # expose them.
    config = dict(keyboard.layouts.get_layout_config())
    config["alternative_include"] = ("accents", "altgr", "altgr_shift")
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.refresh_key_alternatives()
    assert "Ä" not in keyboard.layouts.get_key_alternatives("E")

    key_event, modifiers = keyboard.input.character_to_key_event("°")
    assert key_event == "5"
    assert modifiers["Shift_L"] is True
    assert modifiers["Alt_R"] is True

    backend = RecordingBackend()
    keyboard.input.backend = backend
    assert keyboard.input.emit_character("°") is True
    assert backend.events[-1][0] == "5"
    assert backend.events[-1][1]["Shift_L"] is True
    assert backend.events[-1][1]["Alt_R"] is True


def test_digit_shift_group_generates_number_alternatives(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    install_fake_altgr_maps(
        keyboard,
        monkeypatch,
        shifted={"1": "'", "2": '"'},
    )

    assert "'" in keyboard.layouts.get_key_alternatives("1")
    assert '"' in keyboard.layouts.get_key_alternatives("2")

    key_event, modifiers = keyboard.input.character_to_key_event("'")
    assert key_event == "1"
    assert modifiers["Shift_L"] is True

    keyboard.input.update_modifier("Shift_L", True)
    assert keyboard.grid_ui.get_button_label("1") == "'"
    keyboard.input.update_modifier("Shift_L", False)


def test_rare_letters_group_is_opt_in(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    install_fake_altgr_maps(
        keyboard,
        monkeypatch,
        altgr={"E": "Ä", "K": "ł"},
    )

    config = dict(keyboard.layouts.get_layout_config())
    config["alternative_include"] = ("accents", "altgr", "altgr_shift")
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.refresh_key_alternatives()
    assert "Ä" not in keyboard.layouts.get_key_alternatives("E")

    config["alternative_include"] = (
        "accents",
        "altgr",
        "altgr_shift",
        "rare_letters",
    )
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.refresh_key_alternatives()

    assert "Ä" in keyboard.layouts.get_key_alternatives("E")
    assert "ł" in keyboard.layouts.get_key_alternatives("K")


def test_groups_can_use_layout_altgr_fields(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")

    config = dict(keyboard.layouts.get_layout_config())
    config["alternative_include"] = ("altgr", "rare_letters")
    config["altgr"] = {"W": "~"}
    config["altgr_shift"] = {"E": "Ä"}
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.refresh_layout_character_lookup()
    keyboard.layouts.refresh_key_alternatives()

    assert "~" in keyboard.layouts.get_key_alternatives("W")
    assert "Ä" in keyboard.layouts.get_key_alternatives("E")


def test_alternatives_popup_uses_configured_keyboard_font(keyboard, monkeypatch):
    patch_timers(monkeypatch)
    keyboard.show_all()
    pump()
    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()
    mode = keyboard.appearance_ui.active_mode()
    keyboard.appearance_ui.set_key_font_family(mode, "DejaVu Serif")
    pump()

    press(keyboard, "O")
    keyboard.input.show_alternatives_for_press("O")
    popup = keyboard.input.alternatives_popup
    assert popup.cell_labels
    for label in popup.cell_labels:
        description = label.get_style_context().get_font(
            Gtk.StateFlags.NORMAL
        )
        assert description.get_family() == "DejaVu Serif"

    keyboard.appearance_ui.set_key_font_family(mode, "DejaVu Sans Mono")
    pump()
    for label in popup.cell_labels:
        description = label.get_style_context().get_font(
            Gtk.StateFlags.NORMAL
        )
        assert description.get_family() == "DejaVu Sans Mono"

    keyboard.input.cancel_press_session()


def test_alternative_popup_layout_follows_key_size(keyboard, monkeypatch):
    patch_timers(monkeypatch)
    keyboard.show_all()
    pump()
    # Mapping the window re-applies the orientation default, so switch the
    # layout afterwards to keep the compact alternative set under test.
    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()

    press(keyboard, "O")
    keyboard.input.show_alternatives_for_press("O")
    popup = keyboard.input.alternatives_popup

    key_allocation = keyboard.grid_ui.key_buttons["O"].get_allocation()
    cell = popup.cells[0]
    width_request, height_request = cell.get_size_request()
    assert width_request == key_allocation.width
    assert height_request == key_allocation.height

    label = cell.get_children()[0]
    assert label.get_xalign() == 0.5
    assert label.get_yalign() == 0.5

    old_width, old_height = cell.get_size_request()
    new_size = (old_width + 20, old_height + 20)
    monkeypatch.setattr(popup, "_get_cell_size", lambda widget: new_size)
    popup.refresh()
    assert popup.cells[0].get_size_request() == new_size

    monkeypatch.setattr(keyboard.layouts, "refresh_orientation", lambda: None)
    calls = []
    monkeypatch.setattr(popup, "refresh", lambda: calls.append(True))
    keyboard.grid_ui.on_grid_size_allocate(
        keyboard.grid_ui.grid, keyboard.grid_ui.grid.get_allocation()
    )
    assert calls

    keyboard.input.cancel_press_session()


def test_real_gtk_event_delivery_emits_a_key_event(keyboard):
    from viboard.gtk import Gdk

    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    keyboard.show_all()
    pump()

    button = keyboard.grid_ui.key_buttons["B"]
    for event_type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE):
        event = Gdk.Event.new(event_type)
        event.window = button.get_window()
        event.send_event = True
        event.time = 0
        event.x = 10
        event.y = 10
        event.button = 1
        event.state = 0
        button.event(event)
    pump()

    assert [event[0] for event in backend.events] == ["B"]


def test_emit_character_skips_unreachable_characters(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend

    assert keyboard.input.emit_character("ó") is True
    assert [event[0] for event in backend.events] == ["Ó"]

    assert keyboard.input.emit_character("漢") is False
    assert len(backend.events) == 1


def test_long_press_opens_alternatives_and_release_emits_primary(
    keyboard, monkeypatch
):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)

    widget = press(keyboard, "O")
    assert backend.events == []
    assert keyboard.input._press_state == "pending"

    assert keyboard.input.show_alternatives_for_press("O") is False
    pump()
    assert keyboard.input._press_state == "alternatives"
    popup = keyboard.input.alternatives_popup
    assert popup is not None
    assert popup.chars[:3] == ("ó", "ö", "ő")
    assert popup.get_selected_char() is None

    release(keyboard, widget, "O")
    assert [event[0] for event in backend.events] == ["O"]
    assert keyboard.input.alternatives_popup.get_selected_char() is None


def test_dragging_over_a_cell_emits_that_alternative(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)

    widget = press(keyboard, "O")
    keyboard.input.show_alternatives_for_press("O")
    popup = keyboard.input.alternatives_popup
    selected, center, _cell = select_cell(keyboard, popup, 1)

    assert selected == "ö"
    translated = widget.translate_coordinates(keyboard.grid_ui.grid_overlay, 0, 0)
    if translated is None:
        allocation = widget.get_allocation()
        translated = (allocation.x, allocation.y)
    motion(
        keyboard,
        widget,
        "O",
        x=center[0] - translated[0],
        y=center[1] - translated[1],
    )
    assert popup.get_selected_char() == "ö"

    release(keyboard, widget, "O")
    assert backend.events[-1][0] == "Ö"
    assert keyboard.input._press_state is None


def test_shift_makes_alternatives_uppercase(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)

    keyboard.input.update_modifier("Shift_L", True)
    widget = press(keyboard, "A")
    keyboard.input.show_alternatives_for_press("A")
    popup = keyboard.input.alternatives_popup
    assert "Á" in popup.chars

    selected, _center, _cell = select_cell(keyboard, popup, 0)
    assert selected == "Á"
    release(keyboard, widget, "A")

    key_event, modifiers = backend.events[-1]
    assert key_event == "Á"
    assert modifiers["Shift_L"] is True
    assert keyboard.input.modifiers["Shift_L"] is False


def test_long_press_without_alternatives_starts_repeat(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    keyboard.header_ui.set_hold_mode("repeat")

    widget = press(keyboard, "B")
    # Non-gesture keys emit immediately; the hold timer only starts repeating.
    assert [event[0] for event in backend.events] == ["B"]
    assert keyboard.input._press_state == "pending"

    assert keyboard.input.start_repeat("B") is False
    assert keyboard.input._press_state == "repeat"
    assert [event[0] for event in backend.events] == ["B"]

    release(keyboard, widget, "B")
    assert keyboard.input._press_state is None


def test_repeat_first_mode_skips_the_alternatives_popup(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    keyboard.header_ui.set_hold_mode("repeat")
    assert keyboard.input.get_hold_action("O") == window_module.HOLD_ACTION_REPEAT

    press(keyboard, "O")
    assert keyboard.input.show_alternatives_for_press("O") is False
    assert keyboard.input._press_state == "pending"
    assert keyboard.input.alternatives_popup.grid.get_visible() is False

    keyboard.input.start_repeat("O")
    assert keyboard.input._press_state == "repeat"
    assert [event[0] for event in backend.events] == ["O"]


def test_repeat_off_still_allows_alternatives(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    keyboard.header_ui.set_key_repeat_enabled(False)
    keyboard.layouts.key_alternatives = {
        "O": keyboard.layouts.get_key_alternatives("O"),
    }
    assert keyboard.input.get_hold_action("O") == window_module.HOLD_ACTION_ALTERNATIVES
    assert keyboard.input.get_hold_action("B") is None

    press(keyboard, "O")
    assert backend.events == []
    keyboard.input.show_alternatives_for_press("O")
    assert keyboard.input._press_state == "alternatives"

    keyboard.input.cancel_press_session()
    press(keyboard, "B")
    assert [event[0] for event in backend.events] == ["B"]


def test_moving_before_the_hold_timer_starts_gesture_typing(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    gesture = FakeGestureController()
    keyboard.input.gesture_controller = gesture

    widget = press(keyboard, "B", x=5, y=5)
    assert backend.events == []
    motion(keyboard, widget, "B", x=40, y=5)

    assert keyboard.input._press_state == "swipe"
    assert gesture.began is not None
    assert gesture.began[1] == "B"

    release(keyboard, widget, "B", x=40, y=5)
    assert gesture.released == (widget, "B")
    assert keyboard.input._press_state is None


def test_motion_after_repeat_starts_does_not_start_a_gesture(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)
    gesture = FakeGestureController()
    keyboard.input.gesture_controller = gesture
    keyboard.header_ui.set_hold_mode("repeat")

    widget = press(keyboard, "B")
    keyboard.input.start_repeat("B")
    assert keyboard.input._press_state == "repeat"

    motion(keyboard, widget, "B", x=40, y=5)
    assert gesture.began is None
    assert keyboard.input._press_state == "repeat"


def test_popup_uses_real_allocations_when_the_window_is_mapped(
    keyboard, monkeypatch
):
    keyboard.show_all()
    pump()
    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()
    patch_timers(monkeypatch)

    press(keyboard, "O")
    keyboard.input.show_alternatives_for_press("O")
    popup = keyboard.input.alternatives_popup
    for _ in range(20):
        pump()
        if popup.cells and popup.cells[0].get_allocated_width() > 1:
            break
        time.sleep(0.01)
    rects = [popup._get_cell_rect(cell) for cell in popup.cells]

    assert all(rect is not None for rect in rects)
    assert popup.cells[0].get_allocated_width() > 1
    assert popup.cells[0].get_allocated_height() > 1
    assert rects[0][2] > 1
    assert rects[0][3] > 1
    # Cells are laid out left to right without overlapping.
    assert rects[1][0] >= rects[0][0] + rects[0][2]

    center = (
        rects[1][0] + rects[1][2] / 2.0,
        rects[1][1] + rects[1][3] / 2.0,
    )
    assert popup.update_selection(center) == "ö"

    keyboard.input.cancel_press_session()


def test_layout_change_closes_the_alternatives_popup(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    patch_timers(monkeypatch)
    press(keyboard, "O")
    keyboard.input.show_alternatives_for_press("O")
    popup = keyboard.input.alternatives_popup
    assert popup.grid.get_visible() is True

    keyboard.layouts.set_keyboard_layout("en")

    assert keyboard.input._press_state is None
    assert popup.grid.get_visible() is False


def test_alternatives_popup_stays_hidden_when_window_is_shown(keyboard):
    keyboard.show_all()
    pump()

    assert keyboard.input.alternatives_popup is not None
    assert not keyboard.input.alternatives_popup.grid.get_visible()
