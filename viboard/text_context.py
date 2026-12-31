"""Text context abstraction for prediction and gesture replacement.

The default implementation tracks words from the virtual keyboard's own key
events.  Other implementations can later read the real word around the cursor
from an input method or compositor API without changing the UI.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


def is_word_character(char: str) -> bool:
    return char.isalpha() or char in {"'", "-"}


def is_word_text(text: str | None) -> bool:
    if not text:
        return False
    return all(is_word_character(char) for char in text)


def is_soft_separator_text(text: str | None) -> bool:
    """Return whether text is printable non-word punctuation or digits."""
    if not text:
        return False
    return all(
        char.isprintable()
        and not char.isspace()
        and not is_word_character(char)
        for char in text
    )


class TextContext(ABC):
    """Active word context used by prediction and gesture actions."""

    @property
    @abstractmethod
    def word_before_cursor(self) -> str:
        """Return the word prefix immediately before the cursor."""

    @abstractmethod
    def set_word(self, word: str) -> None:
        """Replace the tracked word and discard pending state."""

    @abstractmethod
    def reset(self) -> None:
        """Clear the active word and any pending restoration state."""

    @abstractmethod
    def append_word_characters(self, text: str) -> None:
        """Extend the active word with word characters."""

    @abstractmethod
    def observe_separator(self, text: str) -> None:
        """Suspend a word after printable non-word characters."""

    @abstractmethod
    def handle_backspace(self) -> None:
        """Handle one Backspace in the active context."""

    def undo_character_count(self) -> int:
        """Return how many Backspaces undo the current typed group."""
        return len(self.word_before_cursor)


class TrackedTextContext(TextContext):
    """Text context reconstructed from keys typed on the virtual keyboard.

    Printable non-word characters suspend the active word.  A following
    Backspace removes those characters and restores the word once all of
    them are deleted.  Any other input or a hard break discards the state.
    """

    def __init__(self) -> None:
        self._word = ""
        self._restore_word = ""
        self._separator_buffer = ""

    @property
    def word_before_cursor(self) -> str:
        return self._word

    def set_word(self, word: str) -> None:
        self._word = word
        self._restore_word = ""
        self._separator_buffer = ""

    def reset(self) -> None:
        self.set_word("")

    def append_word_characters(self, text: str) -> None:
        if not text:
            return
        self._restore_word = ""
        self._separator_buffer = ""
        self._word += text

    def observe_separator(self, text: str) -> None:
        if not text:
            return
        if self._word:
            self._restore_word = self._word
            self._separator_buffer = text
            self._word = ""
        elif self._restore_word:
            self._separator_buffer += text

    def handle_backspace(self) -> None:
        if self._separator_buffer:
            self._separator_buffer = self._separator_buffer[:-1]
            if not self._separator_buffer:
                self._word = self._restore_word
                self._restore_word = ""
            return
        self._restore_word = ""
        self._separator_buffer = ""
        if self._word:
            self._word = self._word[:-1]

    def undo_character_count(self) -> int:
        if self._word:
            return len(self._word)
        return len(self._restore_word) + len(self._separator_buffer)
