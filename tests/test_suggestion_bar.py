"""Tests for the dynamically sized suggestion strip."""

from viboard.gtk import Gtk

CONFIG = """\
[DEFAULT]
language = en
auto_layout = False
width = 480
height = 370
text_prediction_enabled = True
"""


def settle(iterations=300):
    # The strip height is derived from the key row height, so a couple of
    # allocation cycles are needed until the values converge.
    for _ in range(iterations):
        Gtk.main_iteration_do(False)


def test_suggestion_strip_is_slightly_shorter_than_a_key_row(make_keyboard):
    keyboard = make_keyboard(config_text=CONFIG)
    keyboard.show_all()
    settle()

    key_heights = [
        button.get_allocation().height
        for button in keyboard.grid_ui.key_buttons.values()
        if button.get_allocation().height > 1
    ]
    assert key_heights
    key_height = min(key_heights)
    strip_height = keyboard.suggestions_ui.suggestion_revealer.get_allocation().height

    assert 0 < strip_height < key_height
    assert key_height - strip_height <= 6


def test_suggestion_strip_does_not_raise_the_window_minimum(make_keyboard):
    keyboard = make_keyboard(config_text=CONFIG)

    # The spacer only contributes a natural height, so the strip cannot push
    # the window minimum upwards.
    assert keyboard.suggestions_ui.suggestion_height_spacer.get_preferred_height()[0] == 1
    assert keyboard.suggestions_ui.suggestion_bar.get_size_request() == (-1, -1)


def test_layout_error_hides_the_suggestion_strip(make_keyboard):
    keyboard = make_keyboard(config_text=CONFIG)
    suggestions = keyboard.suggestions_ui
    assert suggestions.suggestion_revealer.get_reveal_child() is True

    keyboard.layouts.set_keyboard_layout("hu-erroneous")

    assert keyboard.layouts.current_layout_error is not None
    assert suggestions.suggestion_revealer.get_reveal_child() is False

    keyboard.layouts.set_keyboard_layout("en")

    assert keyboard.layouts.current_layout_error is None
    assert suggestions.suggestion_revealer.get_reveal_child() is True


def test_layout_error_hides_the_suggestion_spinner(make_keyboard):
    keyboard = make_keyboard(config_text=CONFIG)
    suggestions = keyboard.suggestions_ui

    keyboard.layouts.set_keyboard_layout("hu-erroneous")
    suggestions._dictionary_loading = True
    suggestions.update_suggestion_bar_visibility()

    assert suggestions.suggestion_revealer.get_reveal_child() is False
    assert suggestions.suggestion_spinner.get_visible() is False
