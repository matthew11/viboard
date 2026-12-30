"""Regression tests for gesture typing with the real GestureTypingController.

The regular keyboard fixtures disable gesture typing, so the composed
controllers were never exercised through the real gesture controller. These
tests install one explicitly and verify that key presses, long-press
alternatives and gesture commits use the feature controllers instead of the
old monolithic window API.
"""

from helpers import FakeEvent, RecordingBackend, patch_timers, pump

from viboard.gesture import GestureTypingController
from viboard.gesture_model import GestureLayout, TraceSample
from viboard.ui import window as window_module


def install_gesture_controller(keyboard):
    keyboard.suggestions_ui.text_prediction_enabled = True
    controller = GestureTypingController(
        keyboard, keyboard.grid_ui.grid_overlay
    )
    keyboard.input.gesture_controller = controller
    return controller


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

    for key in ("A", "7"):
        backend.events.clear()
        widget = press(keyboard, key)
        if key == "A":
            assert backend.events == []
        release(keyboard, widget, key)
        pump()
        assert [event[0] for event in backend.events] == [key]


def test_long_press_opens_alternatives_with_gesture_typing(keyboard, monkeypatch):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    install_gesture_controller(keyboard)
    patch_timers(monkeypatch, window_module)

    widget = press(keyboard, "O")
    assert backend.events == []
    assert keyboard.input.press_state == "pending"

    assert keyboard.input.show_alternatives_for_press("O") is False
    pump()

    assert keyboard.input.press_state == "alternatives"
    popup = keyboard.input.alternatives_popup
    assert popup is not None
    assert popup.chars[:3] == ("ó", "ö", "ő")

    release(keyboard, widget, "O")
    assert [event[0] for event in backend.events] == ["O"]


class ReadyEngine:
    language = "hu"

    def __init__(self, words):
        self.loaded = True
        self.words = list(words)


def test_gesture_commit_emits_suggested_word(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    controller = install_gesture_controller(keyboard)
    engine = ReadyEngine(["alma", "almafa"])
    keyboard.suggestions_ui.suggestion_engine = engine
    controller.set_lexicon(engine)
    controller.algorithm.decode = lambda request: ["alma"]
    controller.schedule_gesture_feedback_clear = lambda: None
    controller.begin_gesture_with_samples(
        keyboard.grid_ui.key_buttons["A"],
        "A",
        [
            TraceSample(0, 0, 0),
            TraceSample(20, 20, 10),
            TraceSample(40, 40, 20),
        ],
    )

    controller.finish_gesture("A")

    assert [event[0] for event in backend.events] == ["A", "L", "M", "A"]
    assert keyboard.suggestions_ui.current_word == "alma"
    assert keyboard.suggestions_ui.suggestion_override == ["alma"]
    assert controller.gesture_committed_text == "alma"


def test_gesture_capture_keeps_raw_samples_with_timestamps(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    install_gesture_controller(keyboard)

    widget = press(keyboard, "A", x=5, y=5)
    assert len(keyboard.input.press_pending_samples) == 1

    keyboard.input.on_key_button_motion_event(
        widget, FakeEvent(x=10, y=5), "A"
    )
    assert keyboard.input.press_state == "pending"
    assert len(keyboard.input.press_pending_samples) == 2

    keyboard.input.on_key_button_motion_event(
        widget, FakeEvent(x=90, y=5), "A"
    )
    controller = keyboard.input.gesture_controller
    assert keyboard.input.press_state == "swipe"
    samples = controller.active_gesture["samples"]
    assert len(samples) == 3
    assert samples[0].t == 0.0
    assert all(sample.t is not None for sample in samples)
    assert [sample.t for sample in samples] == sorted(
        sample.t for sample in samples
    )
    keyboard.input.cancel_press_session()


def test_layout_snapshot_contains_all_keys_and_uses_layout_labels(
    keyboard, monkeypatch
):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    controller = install_gesture_controller(keyboard)

    layout = controller.ensure_layout_snapshot()
    assert layout.revision == 1
    assert {key.key_event for key in layout.keys} == set(
        keyboard.grid_ui.key_buttons
    )
    assert any(key.gesture_char is None for key in layout.keys)
    assert all(
        rect[2] > 0 and rect[3] > 0
        for key in layout.keys
        for rect in (key.rect,)
    )

    controller.refresh_layout_cache()
    assert controller.layout_dirty is True
    assert controller.layout_snapshot is layout

    rebuilt = controller.ensure_layout_snapshot()
    assert rebuilt.revision == 2
    assert rebuilt is not layout

    monkeypatch.setattr(
        keyboard.layouts,
        "get_active_key_labels",
        lambda: {"0": "ö", ";": "é", "A": "a", "/": "-"},
    )
    controller.refresh_layout_cache()
    layout = controller.ensure_layout_snapshot()
    chars = {key.key_event: key.gesture_char for key in layout.keys}

    assert chars["0"] == "ö"
    assert chars[";"] == "é"
    assert chars["A"] == "a"
    assert chars["/"] == "-"
    assert controller.can_start_gesture("0") is True

    controller.begin_gesture_with_samples(
        keyboard.grid_ui.key_buttons["0"],
        "0",
        [TraceSample(0, 0, 0), TraceSample(20, 20, 10)],
    )
    assert controller.active_gesture["start_char"] == "ö"
    keyboard.input.cancel_press_session()


def test_gesture_decode_does_not_wait_for_a_loading_dictionary(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    controller = install_gesture_controller(keyboard)

    class LoadingEngine:
        language = "hu"
        loaded = False
        words = []

        def ensure_loaded(self):
            raise AssertionError("gesture decoding must not block on a load")

    engine = LoadingEngine()
    keyboard.suggestions_ui.suggestion_engine = engine
    keyboard.suggestions_ui._dictionary_loading = True
    controller.set_lexicon(engine)
    decode_calls = []
    controller.algorithm.decode = lambda request: (
        decode_calls.append(request) or ["should-not-run"]
    )
    controller.schedule_gesture_feedback_clear = lambda: None
    controller.begin_gesture_with_samples(
        keyboard.grid_ui.key_buttons["A"],
        "A",
        [TraceSample(0, 0, 0), TraceSample(40, 20, 10)],
    )

    controller.finish_gesture("A")

    assert decode_calls == []
    assert [event[0] for event in backend.events] == ["A"]


def test_set_algorithm_swaps_and_closes_old_or_keeps_it_on_failure(
    keyboard, monkeypatch
):
    import viboard.gesture as gesture_module

    keyboard.layouts.set_keyboard_layout("qq-compact")
    controller = install_gesture_controller(keyboard)
    old_algorithm = controller.algorithm
    assert controller.algorithm_id == "shape-match"

    closed = []
    evicted = []
    monkeypatch.setattr(
        gesture_module, "normalize_algorithm_id", lambda value: value
    )
    monkeypatch.setattr(
        gesture_module, "evict_algorithm_module", evicted.append
    )

    def fail_load(algorithm_id):
        raise ImportError("missing")

    monkeypatch.setattr(gesture_module, "load_algorithm", fail_load)
    assert controller.set_algorithm("broken") is False
    assert controller.algorithm is old_algorithm
    assert closed == []
    assert evicted == []

    class NewAlgorithm:
        def decode(self, request):
            return ["new"]

        def reset(self):
            pass

        def close(self):
            closed.append("new")

    new_algorithm = NewAlgorithm()
    monkeypatch.setattr(
        gesture_module,
        "load_algorithm",
        lambda algorithm_id: (algorithm_id, new_algorithm),
    )
    old_algorithm.close = lambda: closed.append("old")

    assert controller.set_algorithm("other") is True
    assert controller.algorithm is new_algorithm
    assert controller.algorithm_id == "other"
    assert closed == ["old"]
    assert evicted == ["shape-match"]
    controller.algorithm = None
    controller.algorithm_id = None


def test_gesture_release_outside_keyboard_discards_the_swipe(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    controller = install_gesture_controller(keyboard)
    decode_calls = []
    controller.algorithm.decode = lambda request: (
        decode_calls.append(request) or ["alma"]
    )
    controller.schedule_gesture_feedback_clear = lambda: None
    controller.begin_gesture_with_samples(
        keyboard.grid_ui.key_buttons["A"],
        "A",
        [
            TraceSample(20, 20, 0),
            TraceSample(450, 50, 20),
        ],
    )
    controller.active_gesture["layout"] = GestureLayout(
        revision=1,
        keys=(),
        width=400.0,
        height=300.0,
    )
    controller.auto_space_pending = True
    controller.gesture_committed_text = "alma"
    keyboard.suggestions_ui.current_word = "alma"
    keyboard.suggestions_ui.suggestion_override = ["alma", "almafa"]

    controller.finish_gesture("A")

    assert backend.events == []
    assert decode_calls == []
    assert controller.gesture_committed_text == ""
    assert controller.auto_space_pending is True
    assert keyboard.suggestions_ui.current_word == ""
    assert keyboard.suggestions_ui.suggestion_override is None
    assert all(
        keyboard.suggestions_ui.get_suggestion_text(button) == ""
        for button in keyboard.suggestions_ui.suggestion_buttons
    )

    bounds = GestureLayout(
        revision=1,
        keys=(),
        width=400.0,
        height=300.0,
    )
    assert controller.gesture_ended_outside_keyboard(
        bounds, TraceSample(0, 0)
    ) is False
    assert controller.gesture_ended_outside_keyboard(
        bounds, TraceSample(400, 300)
    ) is False
    assert controller.gesture_ended_outside_keyboard(
        bounds, TraceSample(-0.1, 100)
    ) is True
    assert controller.gesture_ended_outside_keyboard(
        bounds, TraceSample(100, 300.1)
    ) is True


def commit_gesture(keyboard, controller, suggestions):
    controller.algorithm.decode = lambda request: list(suggestions)
    controller.begin_gesture_with_samples(
        keyboard.grid_ui.key_buttons["A"],
        "A",
        [
            TraceSample(0, 0, 0),
            TraceSample(20, 20, 10),
            TraceSample(40, 40, 20),
        ],
    )
    controller.finish_gesture("A")


def test_undo_button_removes_committed_gesture_and_leading_space(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    controller = install_gesture_controller(keyboard)
    engine = ReadyEngine(["alma", "almafa"])
    keyboard.suggestions_ui.suggestion_engine = engine
    controller.set_lexicon(engine)
    controller.schedule_gesture_feedback_clear = lambda: None
    undo_button = keyboard.suggestions_ui.suggestion_undo_button
    assert undo_button.get_visible() is False

    commit_gesture(keyboard, controller, ["alma", "almafa"])
    assert [event[0] for event in backend.events] == ["A", "L", "M", "A"]
    assert undo_button.get_visible() is True
    assert undo_button.get_sensitive() is True
    backend.events.clear()

    keyboard.suggestions_ui.on_suggestion_undo_clicked(undo_button)

    assert [event[0] for event in backend.events] == [
        "Backspace",
        "Backspace",
        "Backspace",
        "Backspace",
    ]
    assert controller.gesture_committed_text == ""
    assert keyboard.suggestions_ui.suggestion_override is None
    assert keyboard.suggestions_ui.current_word == ""
    assert undo_button.get_visible() is False

    # A second word preceded by an automatic space is undone with 5 backspaces.
    controller.auto_space_pending = False
    backend.events.clear()
    commit_gesture(keyboard, controller, ["alma"])
    commit_gesture(keyboard, controller, ["alma"])
    assert [event[0] for event in backend.events] == [
        "A",
        "L",
        "M",
        "A",
        "Space",
        "A",
        "L",
        "M",
        "A",
    ]
    backend.events.clear()

    assert controller.undo_committed_gesture() is True

    assert len(backend.events) == 5
    assert [event[0] for event in backend.events] == ["Backspace"] * 5
    assert controller.auto_space_pending is True


def test_backspace_keeps_gesture_prefix_for_continued_swiping(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    controller = install_gesture_controller(keyboard)
    engine = ReadyEngine(["almafa", "alma"])
    keyboard.suggestions_ui.suggestion_engine = engine
    controller.set_lexicon(engine)
    controller.schedule_gesture_feedback_clear = lambda: None

    commit_gesture(keyboard, controller, ["almafa"])
    backend.events.clear()

    widget = press(keyboard, "Backspace")
    release(keyboard, widget, "Backspace")

    assert [event[0] for event in backend.events] == ["Backspace"]
    assert controller.gesture_committed_text == "almaf"
    assert controller.auto_space_pending is True
    assert keyboard.suggestions_ui.suggestion_override == ["almafa"]

    backend.events.clear()
    commit_gesture(keyboard, controller, ["alma"])

    assert [event[0] for event in backend.events] == [
        "Space",
        "A",
        "L",
        "M",
        "A",
    ]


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

def test_gesture_feedback_overlay_is_visible_after_recreation(keyboard):
    keyboard.show_all()
    pump()

    controller = install_gesture_controller(keyboard)
    pump()
    assert controller.gesture_overlay.get_visible() is True

    controller.destroy()
    keyboard.input.gesture_controller = None

    recreated = install_gesture_controller(keyboard)
    pump()
    assert recreated.gesture_overlay.get_visible() is True
    recreated.set_visual_feedback_enabled(True)
    recreated.show_gesture_feedback([(1.0, 1.0), (20.0, 20.0)], immediate=True)
    assert recreated.visible_gesture_points == [(1.0, 1.0), (20.0, 20.0)]

    recreated.destroy()
    keyboard.input.gesture_controller = None
