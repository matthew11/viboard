"""Tests for the dynamically sized suggestion strip."""

from helpers import pump, write_broken_test_layout

from viboard.gtk import Gtk
from viboard.text_context import TextContext

CONFIG = {
    "language": "en",
    "auto_layout": False,
    "width": 480,
    "height": 370,
    "text_prediction_enabled": True,
}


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
