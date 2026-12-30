"""Tests for the dynamically sized suggestion strip."""

from helpers import (
    RecordingBackend,
    pump,
    pump_until,
    write_broken_test_layout,
)

from viboard.gtk import Gtk, Pango
from viboard.text_context import TextContext
from viboard.ui.suggestion_bar import fit_suggestion_layout

CONFIG = {
    "language": "en",
    "auto_layout": False,
    "width": 480,
    "height": 370,
    "text_prediction_enabled": True,
}


def test_fit_suggestion_layout_shrinks_text_before_removing_boxes():
    widths = [100] * 5

    count, font_size = fit_suggestion_layout(
        widths,
        available_width=400,
        preferred_font_size=20,
        min_font_size=10,
        button_chrome=0,
        spacing=0,
    )

    assert (count, font_size) == (5, 16)


def test_fit_suggestion_layout_drops_only_trailing_candidates():
    widths = [100, 100, 100, 100, 100]

    count, font_size = fit_suggestion_layout(
        widths,
        available_width=240,
        preferred_font_size=20,
        min_font_size=10,
        button_chrome=0,
        spacing=0,
    )

    assert (count, font_size) == (4, 12)


def test_fit_suggestion_layout_adds_more_boxes_when_space_allows():
    widths = [50] * 8

    narrow_count, narrow_font = fit_suggestion_layout(
        widths,
        100,
        20,
        10,
        button_chrome=16,
        spacing=4,
    )
    wide_count, wide_font = fit_suggestion_layout(
        widths,
        700,
        20,
        10,
        button_chrome=16,
        spacing=4,
    )

    assert narrow_count < wide_count
    assert wide_count == 8
    assert wide_font == 20
    assert narrow_font >= 10


def test_fit_suggestion_layout_uses_exact_font_widths():
    count, font_size = fit_suggestion_layout(
        [101] * 5,
        available_width=250,
        preferred_font_size=20,
        min_font_size=10,
        button_chrome=0,
        spacing=0,
        normal_count=5,
        measure_text_widths=lambda _size: [51] * 5,
    )

    assert (count, font_size) == (4, 20)


def test_fit_suggestion_layout_never_shrinks_for_extra_boxes():
    widths = [100] * 8

    def layout(available):
        return fit_suggestion_layout(
            widths,
            available_width=available,
            preferred_font_size=20,
            min_font_size=10,
            button_chrome=0,
            spacing=0,
            normal_count=5,
        )

    assert layout(450) == (5, 18)
    assert layout(550) == (5, 20)
    assert layout(600) == (6, 20)


def test_fit_suggestion_layout_keeps_one_box_for_start_ellipsis():
    count, font_size = fit_suggestion_layout(
        [500],
        available_width=100,
        preferred_font_size=20,
        min_font_size=10,
        button_chrome=16,
        spacing=4,
    )

    assert (count, font_size) == (1, 10)


def test_suggestion_labels_ellipsize_at_the_start(keyboard):
    for button in keyboard.suggestions_ui.suggestion_buttons:
        label = button.get_child()
        assert isinstance(label, Gtk.Label)
        assert label.get_ellipsize() == Pango.EllipsizeMode.START


def test_suggestion_layout_adapts_count_and_uniform_font_scale(
    make_keyboard, monkeypatch
):
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui
    suggestions.suggestion_font_size = 20
    suggestions._measure_suggestion_text_widths = (
        lambda texts, font_size=None: [
            max(1, int(50 * (font_size or 20) / 20))
            for _ in texts
        ]
    )
    suggestions._suggestion_button_metrics = lambda: (0, 0)
    suggestions.suggestion_override = [f"word{i}" for i in range(6)]

    monkeypatch.setattr(
        suggestions, "_suggestion_available_width", lambda: 100
    )
    suggestions.update_suggestions()
    assert suggestions._visible_suggestion_count == 3
    assert [
        button.get_visible()
        for button in suggestions.suggestion_buttons[:4]
    ] == [True, True, True, False]
    attributes = {
        button.get_child().get_attributes().to_string()
        for button in suggestions.suggestion_buttons[:3]
    }
    assert len(attributes) == 1
    assert "scale" in next(iter(attributes))

    monkeypatch.setattr(
        suggestions, "_suggestion_available_width", lambda: 400
    )
    suggestions._apply_suggestion_layout()
    assert suggestions._visible_suggestion_count == 6
    assert all(
        button.get_visible()
        for button in suggestions.suggestion_buttons[:6]
    )
    assert not any(
        button.get_visible()
        for button in suggestions.suggestion_buttons[6:]
    )


def test_widening_the_window_adds_more_suggestion_boxes(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)
    keyboard.show_all()
    pump()
    suggestions = keyboard.suggestions_ui
    suggestions.suggestion_override = [
        "alma",
        "alom",
        "álom",
        "ajtó",
        "ablak",
        "asztal",
        "almafa",
        "almák",
    ]
    suggestions.update_suggestions()
    pump()
    narrow_count = suggestions._visible_suggestion_count

    assert 1 <= narrow_count < 8
    assert [
        button.get_visible()
        for button in suggestions.suggestion_buttons
    ] == [
        index < narrow_count for index in range(8)
    ]

    keyboard.resize(1000, keyboard.get_size()[1])
    assert pump_until(
        lambda: suggestions._visible_suggestion_count == 8
    )
    assert all(
        button.get_visible()
        for button in suggestions.suggestion_buttons
    )


def test_suggestion_font_never_shrinks_below_half_original(
    make_keyboard, monkeypatch
):
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui
    suggestions.suggestion_font_size = 30
    suggestions.suggestion_override = ["a", "b", "c", "d", "e"]
    suggestions._suggestion_button_metrics = lambda: (0, 0)
    suggestions._suggestion_available_width = lambda: 200
    suggestions.suggestion_list_box.set_spacing(0)
    suggestions._measure_suggestion_text_widths = (
        lambda texts, font_size=None: [
            (100 * (font_size or 30) + 29) // 30
            for _ in texts
        ]
    )

    suggestions.update_suggestions()

    assert suggestions._last_suggestion_layout[:2] == (4, 15)


def test_suggestion_completion_can_be_undone(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    suggestions = keyboard.suggestions_ui
    suggestions.current_word = "al"
    suggestions.suggestion_override = ["alma"]
    suggestions.update_suggestions()
    undo_button = suggestions.suggestion_undo_button
    assert undo_button.get_visible() is True
    assert undo_button.get_sensitive() is True
    assert suggestions._suggestion_completion_undo is None

    suggestions.on_suggestion_clicked(suggestions.suggestion_buttons[0])

    assert suggestions.current_word == "alma"
    assert len(backend.events) == 2
    assert undo_button.get_visible() is True
    assert undo_button.get_sensitive() is True
    backend.events.clear()

    suggestions.on_suggestion_undo_clicked(undo_button)

    assert [event[0] for event in backend.events] == [
        "Backspace",
        "Backspace",
    ]
    assert suggestions.current_word == "al"
    assert undo_button.get_visible() is True
    assert undo_button.get_sensitive() is True
    assert suggestions._suggestion_completion_undo is None


def test_prediction_suggestion_can_be_undone_without_override(make_keyboard):
    class _Engine:
        loaded = True

        def get_suggestions(self, prefix, limit):
            if prefix == "al":
                return ["alma", "almafa"]
            return []

    keyboard = make_keyboard(config=CONFIG)
    keyboard.layouts.set_keyboard_layout("qq-compact")
    keyboard.show_all()
    pump()
    backend = RecordingBackend()
    keyboard.input.backend = backend
    suggestions = keyboard.suggestions_ui
    suggestions.suggestion_engine = _Engine()
    suggestions.current_word = "al"
    suggestions.update_suggestions()
    pump()

    assert suggestions.suggestion_override is None
    button = suggestions.suggestion_buttons[0]
    assert button.get_visible() is True
    assert suggestions.get_suggestion_text(button) == "alma"
    button.emit("clicked")
    pump()

    assert suggestions.current_word == "alma"
    assert suggestions.suggestion_undo_button.get_sensitive() is True
    assert suggestions._suggestion_completion_undo is not None
    backend.events.clear()

    suggestions.on_suggestion_undo_clicked(
        suggestions.suggestion_undo_button
    )

    assert suggestions.current_word == "al"
    assert [event[0] for event in backend.events] == [
        "Backspace",
        "Backspace",
    ]
    assert suggestions.suggestion_undo_button.get_sensitive() is True
    assert suggestions._suggestion_completion_undo is None
    backend.events.clear()

    suggestions.on_suggestion_undo_clicked(
        suggestions.suggestion_undo_button
    )

    assert suggestions.current_word == ""
    assert [event[0] for event in backend.events] == [
        "Backspace",
        "Backspace",
    ]


def test_shrunk_suggestion_labels_are_not_ellipsized(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)
    keyboard.show_all()
    pump()
    suggestions = keyboard.suggestions_ui
    suggestions.suggestion_override = [
        "kapcsolat",
        "kapcsolatok",
        "kapcsolatos",
        "kapcsolatban",
        "kapcsolatokat",
        "kapcsolata",
        "kapcsolatával",
        "kapcsolataik",
    ]
    suggestions.update_suggestions()
    pump()
    pump()

    visible_buttons = [
        button
        for button in suggestions.suggestion_buttons
        if button.get_visible()
    ]
    assert 1 < len(visible_buttons) < 8
    for button in visible_buttons:
        label = button.get_child()
        assert label.get_allocated_width() >= label.get_preferred_width()[1]


def test_prediction_typed_word_can_be_undone(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    suggestions = keyboard.suggestions_ui
    for key_event in ("A", "L", "M", "A"):
        suggestions.track_current_word(key_event)
    assert suggestions.current_word == "alma"
    undo_button = suggestions.suggestion_undo_button
    assert undo_button.get_visible() is True
    assert undo_button.get_sensitive() is True

    suggestions.on_suggestion_undo_clicked(undo_button)

    assert [event[0] for event in backend.events] == ["Backspace"] * 4
    assert suggestions.current_word == ""
    assert undo_button.get_visible() is False
    suggestions.on_suggestion_undo_clicked(undo_button)
    assert len(backend.events) == 4


def test_prediction_undo_removes_trailing_separator_and_word(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    suggestions = keyboard.suggestions_ui
    for key_event in ("A", "L", "M", "A", "Space"):
        suggestions.track_current_word(key_event)
    assert suggestions.current_word == ""

    suggestions.on_suggestion_undo_clicked(
        suggestions.suggestion_undo_button
    )

    assert [event[0] for event in backend.events] == ["Backspace"] * 5
    assert suggestions.current_word == ""


def test_typing_clears_completion_undo(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)
    keyboard.layouts.set_keyboard_layout("qq-compact")
    backend = RecordingBackend()
    keyboard.input.backend = backend
    suggestions = keyboard.suggestions_ui
    suggestions.current_word = "al"
    suggestions.suggestion_override = ["alma"]
    suggestions.update_suggestions()
    suggestions.on_suggestion_clicked(suggestions.suggestion_buttons[0])
    assert suggestions._suggestion_completion_undo is not None

    suggestions.clear_suggestion_override()

    assert suggestions._suggestion_completion_undo is None
    assert suggestions.suggestion_undo_button.get_sensitive() is True
    backend.events.clear()
    suggestions.on_suggestion_undo_clicked(
        suggestions.suggestion_undo_button
    )
    assert [event[0] for event in backend.events] == ["Backspace"] * 4
    assert suggestions.current_word == ""


def test_suggestion_strip_does_not_raise_the_window_minimum(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)

    # The spacer only contributes a natural height, so the strip cannot push
    # the window minimum upwards.
    assert keyboard.suggestions_ui.suggestion_height_spacer.get_preferred_height()[0] == 1
    assert keyboard.suggestions_ui.suggestion_bar.get_size_request() == (-1, -1)


def test_suggestions_expand_and_undo_is_packed_at_the_right_edge(
    make_keyboard,
):
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui
    bar = suggestions.suggestion_bar
    list_box = suggestions.suggestion_list_box
    undo_button = suggestions.suggestion_undo_button

    assert (
        bar.child_get_property(undo_button, "pack-type")
        == Gtk.PackType.END
    )
    assert bar.child_get_property(undo_button, "expand") is False
    assert bar.child_get_property(list_box, "expand") is True
    assert bar.child_get_property(list_box, "fill") is True
    for button in suggestions.suggestion_buttons:
        assert list_box.child_get_property(button, "expand") is True
        assert list_box.child_get_property(button, "fill") is True
    assert bar.get_margin_end() == 0
    assert bar.get_hexpand() is True
    assert suggestions.suggestion_revealer.get_hexpand() is True
    assert undo_button.get_child().get_hexpand() is False
    suggestions.update_suggestion_bar_scale()
    assert bar.get_margin_end() == 0


def test_undo_button_aligns_to_the_right_edge_after_allocation(
    make_keyboard,
):
    keyboard = make_keyboard(config=CONFIG)
    keyboard.show_all()
    pump()
    suggestions = keyboard.suggestions_ui
    bar = suggestions.suggestion_bar
    list_box = suggestions.suggestion_list_box
    undo_button = suggestions.suggestion_undo_button
    suggestions.suggestion_override = ["alma"]
    undo_button.show()
    pump()

    def border_right(widget):
        allocation = widget.get_allocation()
        x, _y = widget.translate_coordinates(keyboard, 0, 0)
        return x + allocation.width

    assert border_right(undo_button) == border_right(bar)
    assert border_right(list_box) <= undo_button.translate_coordinates(
        keyboard, 0, 0
    )[0]


def test_layout_error_hides_the_suggestion_strip(make_keyboard, isolated_home):
    write_broken_test_layout(isolated_home)
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui
    assert suggestions.suggestion_revealer.get_reveal_child() is True

    keyboard.layouts.refresh_layout_discovery()
    keyboard.layouts.set_keyboard_layout("qq-erroneous")

    assert keyboard.layouts.current_layout_error is not None
    assert suggestions.suggestion_revealer.get_reveal_child() is False

    suggestions._dictionary_loading = True
    suggestions.update_suggestion_bar_visibility()
    assert suggestions.suggestion_revealer.get_reveal_child() is False
    assert suggestions.suggestion_spinner.get_visible() is False

    keyboard.layouts.set_keyboard_layout("en")

    assert keyboard.layouts.current_layout_error is None
    assert suggestions.suggestion_revealer.get_reveal_child() is True


class _FakeTextContext(TextContext):
    def __init__(self):
        self.word = "abc"

    @property
    def word_before_cursor(self):
        return self.word

    def set_word(self, word):
        self.word = word

    def reset(self):
        self.word = ""

    def append_word_characters(self, text):
        self.word += text

    def observe_separator(self, text):
        self.word = ""

    def handle_backspace(self):
        self.word = self.word[:-1]


def test_suggestion_bar_restores_word_after_backspaced_separator(
    make_keyboard,
):
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui

    for key_event in ("A", "L", "M", "A"):
        suggestions.track_current_word(key_event)
    assert suggestions.current_word == "alma"

    suggestions.track_current_word("1")
    assert suggestions.current_word == ""

    suggestions.track_current_word("Backspace")
    assert suggestions.current_word == "alma"

    suggestions.track_current_word("Backspace")
    assert suggestions.current_word == "alm"


def test_suggestion_bar_space_restores_word_after_backspace(
    make_keyboard,
):
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui

    for key_event in ("A", "L", "M", "A"):
        suggestions.track_current_word(key_event)
    suggestions.track_current_word("Space")
    assert suggestions.current_word == ""

    suggestions.track_current_word("Backspace")
    assert suggestions.current_word == "alma"


def test_suggestion_bar_space_and_number_restore_after_backspaces(
    make_keyboard,
):
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui

    for key_event in ("A", "L", "M", "A"):
        suggestions.track_current_word(key_event)
    suggestions.track_current_word("Space")
    suggestions.track_current_word("1")
    assert suggestions.current_word == ""

    suggestions.track_current_word("Backspace")
    assert suggestions.current_word == ""
    suggestions.track_current_word("Backspace")
    assert suggestions.current_word == "alma"


def test_suggestion_bar_can_use_a_different_text_context(make_keyboard):
    keyboard = make_keyboard(config=CONFIG)
    suggestions = keyboard.suggestions_ui
    context = _FakeTextContext()

    suggestions.set_text_context(context)

    assert suggestions.current_word == "abc"
    suggestions.track_current_word("Backspace")
    assert suggestions.current_word == "ab"
