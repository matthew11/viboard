"""Plain data passed from the gesture controller to swipe algorithms.

The objects here deliberately contain only raw observations.  Layout
semantics, key hit testing, route extraction, normalization and scoring all
belong to the algorithm, so the controller does not have to grow new fields
whenever a new decoding approach needs them.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Collection, Sequence
from typing import NamedTuple


class TraceSample(NamedTuple):
    """One pointer sample in overlay coordinates.

    ``t`` is milliseconds elapsed since the initial press, or ``None`` when
    timing is unavailable (for example in synthetic tests).
    """

    x: float
    y: float
    t: float | None = None


class LayoutKey(NamedTuple):
    """Geometry and gesture character of one allocated keyboard key."""

    key_event: str
    gesture_char: str | None
    rect: tuple[float, float, float, float]


class GestureLayout(NamedTuple):
    """Immutable snapshot of the complete keyboard geometry."""

    revision: int
    keys: tuple[LayoutKey, ...]
    width: float
    height: float


class GestureMorphology(ABC):
    """Contract for on-demand inflected-form providers used while swiping."""

    @abstractmethod
    def gesture_candidates(
        self,
        observed_route: Sequence[str],
        start_keys: Collection[str],
        end_keys: Collection[str],
        allowed_chars: Collection[str],
    ) -> Sequence[str]:
        """Return derived words whose routes fit the traced swipe."""


class GestureLexicon:
    """Read-only view of a dictionary that has finished loading.

    ``words`` is shared by reference to avoid copying a potentially large
    word list for every gesture.  Algorithms must treat it as read-only.
    """

    __slots__ = ("words", "language", "morphology")

    def __init__(
        self,
        words: Sequence[str],
        language: str | None = None,
        morphology: GestureMorphology | None = None,
    ) -> None:
        self.words = words
        self.language = language
        self.morphology = morphology

    def gesture_candidates(
        self,
        observed_route: Sequence[str],
        start_keys: Collection[str],
        end_keys: Collection[str],
        allowed_chars: Collection[str],
    ) -> Sequence[str]:
        provider = self.morphology
        if provider is None:
            return ()
        return provider.gesture_candidates(
            observed_route,
            start_keys,
            end_keys,
            allowed_chars,
        )


class GestureRequest(NamedTuple):
    """Everything an algorithm receives for one completed swipe."""

    trace: tuple[TraceSample, ...]
    layout: GestureLayout
    lexicon: GestureLexicon
    start_char: str | None
    limit: int
