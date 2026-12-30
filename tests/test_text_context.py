"""Tests for the text context abstraction used by prediction."""

from viboard.text_context import (
    TextContext,
    TrackedTextContext,
    is_soft_separator_text,
    is_word_text,
)


def test_tracked_context_types_word_characters():
    context: TextContext = TrackedTextContext()

    context.append_word_characters("alma")
    context.append_word_characters("'")
    context.append_word_characters("-")

    assert context.word_before_cursor == "alma'-"


def test_tracked_context_restores_word_after_backspaced_separator():
    context = TrackedTextContext()
    context.append_word_characters("alma")
    context.observe_separator("1")
    assert context.word_before_cursor == ""

    context.handle_backspace()
    assert context.word_before_cursor == "alma"

    context.handle_backspace()
    assert context.word_before_cursor == "alm"


def test_tracked_context_restores_word_after_multiple_separators():
    context = TrackedTextContext()
    context.append_word_characters("alma")
    context.observe_separator(",")
    context.observe_separator("1")

    context.handle_backspace()
    assert context.word_before_cursor == ""
    context.handle_backspace()
    assert context.word_before_cursor == "alma"


def test_tracked_context_discards_restore_when_typing_another_word():
    context = TrackedTextContext()
    context.append_word_characters("alma")
    context.observe_separator("1")
    context.append_word_characters("b")

    assert context.word_before_cursor == "b"
    context.handle_backspace()
    assert context.word_before_cursor == ""
    context.handle_backspace()
    assert context.word_before_cursor == ""


def test_tracked_context_hard_reset_clears_restore_state():
    context = TrackedTextContext()
    context.append_word_characters("alma")
    context.observe_separator("1")
    context.reset()

    context.handle_backspace()
    assert context.word_before_cursor == ""


def test_text_classification_separates_word_and_soft_separator_chars():
    assert is_word_text("alma")
    assert is_word_text("'")
    assert is_word_text("-")
    assert not is_word_text("1")
    assert not is_word_text("alma,")

    assert is_soft_separator_text(",")
    assert is_soft_separator_text("1")
    assert not is_soft_separator_text(" ")
    assert not is_soft_separator_text("\n")
    assert not is_soft_separator_text("a")
