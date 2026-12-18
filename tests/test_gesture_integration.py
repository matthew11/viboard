"""Regression tests for gesture typing with the real GestureTypingController.

The regular keyboard fixtures disable gesture typing, so the composed
controllers were never exercised through the real gesture controller. These
tests install one explicitly and verify that key presses, long-press
alternatives and gesture commits use the feature controllers instead of the
old monolithic window API.
"""

from viboard import window as window_module
from viboard.gesture import GestureTypingController

from helpers import pump


class FakeEvent:
    def __init__(self, x=5, y=5, button=1):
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


def install_gesture_controller(keyboard):
    controller = GestureTypingController(
        keyboard, keyboard.grid_ui.grid_overlay
    )
    keyboard.input.gesture_controller = controller
    return controller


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


def release(keyboard, widget, key_event, x=5, y=5):
    keyboard.input.on_key_button_release_event(
        widget,
        FakeEvent(x=x, y=y),
        key_event,
    )


def test_tap_with_gesture_typing_emits_the_key(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    install_gesture_controller(keyboard)

    widget = press(keyboard, "A")
    assert backend.events == []

    release(keyboard, widget, "A")
    pump()

    assert [event[0] for event in backend.events] == ["A"]


def test_number_key_still_emits_with_gesture_typing(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    install_gesture_controller(keyboard)

    widget = press(keyboard, "7")
    release(keyboard, widget, "7")
    pump()

    assert [event[0] for event in backend.events] == ["7"]


def test_long_press_opens_alternatives_with_gesture_typing(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    install_gesture_controller(keyboard)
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

    release(keyboard, widget, "O")
    assert [event[0] for event in backend.events] == ["O"]


def test_gesture_commit_emits_suggested_word(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    controller = install_gesture_controller(keyboard)
    controller.decoder.get_suggestions = lambda *args, **kwargs: ["alma"]
    controller.schedule_gesture_feedback_clear = lambda: None
    controller.gesture_key_pitch = 50
    controller.active_gesture = {
        "widget": keyboard.grid_ui.key_buttons["A"],
        "points": [(0, 0), (20, 20), (40, 40)],
        "key_path": ["a", "l", "m", "a"],
        "total_distance": 120.0,
    }

    controller.finish_gesture("A")

    assert [event[0] for event in backend.events] == ["A", "L", "M", "A"]
    assert keyboard.suggestions_ui.current_word == "alma"
    assert keyboard.suggestions_ui.suggestion_override == ["alma"]
    assert controller.gesture_committed_text == "alma"


def test_replace_committed_word_rewrites_the_suggestion(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    controller = install_gesture_controller(keyboard)
    controller.gesture_committed_text = "alma"
    keyboard.suggestions_ui.suggestion_override = ["alma", "almafa"]

    assert controller.replace_committed_word("almafa") is True

    assert [event[0] for event in backend.events] == [
        "Backspace",
        "Backspace",
        "Backspace",
        "Backspace",
        "A",
        "L",
        "M",
        "A",
        "F",
        "A",
    ]
    assert keyboard.suggestions_ui.current_word == "almafa"
    assert controller.gesture_committed_text == "almafa"
    assert keyboard.suggestions_ui.suggestion_override[0] == "almafa"
