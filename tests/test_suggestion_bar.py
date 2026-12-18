"""Tests for the dynamically sized suggestion strip."""

from helpers import write_broken_test_layout

CONFIG = """\
[DEFAULT]
language = en
auto_layout = False
width = 480
height = 370
text_prediction_enabled = True
"""


def test_suggestion_strip_does_not_raise_the_window_minimum(make_keyboard):
    keyboard = make_keyboard(config_text=CONFIG)

    # The spacer only contributes a natural height, so the strip cannot push
    # the window minimum upwards.
    assert keyboard.suggestions_ui.suggestion_height_spacer.get_preferred_height()[0] == 1
    assert keyboard.suggestions_ui.suggestion_bar.get_size_request() == (-1, -1)


def test_layout_error_hides_the_suggestion_strip(make_keyboard, isolated_home):
    write_broken_test_layout(isolated_home)
    keyboard = make_keyboard(config_text=CONFIG)
    suggestions = keyboard.suggestions_ui
    assert suggestions.suggestion_revealer.get_reveal_child() is True

    keyboard.layouts.refresh_layout_discovery()
    keyboard.layouts.set_keyboard_layout("qq-erroneous")

    assert keyboard.layouts.current_layout_error is not None
    assert suggestions.suggestion_revealer.get_reveal_child() is False

    keyboard.layouts.set_keyboard_layout("en")

    assert keyboard.layouts.current_layout_error is None
    assert suggestions.suggestion_revealer.get_reveal_child() is True


def test_layout_error_hides_the_suggestion_spinner(make_keyboard, isolated_home):
    write_broken_test_layout(isolated_home)
    keyboard = make_keyboard(config_text=CONFIG)
    suggestions = keyboard.suggestions_ui

    keyboard.layouts.refresh_layout_discovery()
    keyboard.layouts.set_keyboard_layout("qq-erroneous")
    suggestions._dictionary_loading = True
    suggestions.update_suggestion_bar_visibility()

    assert suggestions.suggestion_revealer.get_reveal_child() is False
    assert suggestions.suggestion_spinner.get_visible() is False
