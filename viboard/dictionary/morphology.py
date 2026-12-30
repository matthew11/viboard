"""Shared morphology expansion contracts for prediction and gesture typing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from typing import Any

DEFAULT_MAX_STEPS = 1500


@dataclass(frozen=True)
class ExpansionBudget:
    """Shared limits for expanding one dictionary stem."""

    max_depth: int = 6
    max_forms: int = 2048
    max_word_length: int = 64
    max_steps: int | None = None


class ExpansionTarget(ABC):
    """What a derived word is allowed to look like.

    The same target drives pruning of intermediate suffix-chain states,
    traversal priority and final result acceptance for both typed prefixes
    and swipe routes.
    """

    uses_priority: bool = False
    needs_compatible: bool = False
    count_rule_evaluations: bool = False
    universal: bool = False
    end_chars: Collection[str] | None = None

    def accepts(self, form: str) -> bool:
        return True

    def compatible(self, form: str, removable_tail: int) -> bool:
        return True

    def priority(self, form: str) -> tuple[int, ...]:
        return (0,)

    def suffix_stage_target(self) -> ExpansionTarget:
        return self

    def prefix_add_compatible(self, add: str, strip: str) -> bool:
        return True

    def prefix_cross_target(
        self, add: str, strip: str
    ) -> ExpansionTarget | None:
        return self


class AcceptAllTarget(ExpansionTarget):
    """Target used for full dictionary expansion and pre-generation."""

    universal = True


ACCEPT_ALL_TARGET = AcceptAllTarget()


class SimpleTarget(ExpansionTarget):
    """Target for generic predicates and start/end character bounds."""

    def __init__(
        self,
        accepts: Callable[[str], bool] | None = None,
        starts: Collection[str] | None = None,
        ends: Collection[str] | None = None,
    ) -> None:
        self._accepts = accepts
        self._starts = (
            frozenset(starts) if starts is not None else None
        )
        self._ends = frozenset(ends) if ends is not None else None
        self._suffix_target: SimpleTarget | None = None
        self.universal = (
            self._accepts is None
            and self._starts is None
            and self._ends is None
        )
        self.end_chars = self._ends

    def accepts(self, form: str) -> bool:
        if not form:
            return False
        if self._starts is not None and form[0] not in self._starts:
            return False
        if self._ends is not None and form[-1] not in self._ends:
            return False
        if self._accepts is not None and not self._accepts(form):
            return False
        return True

    def suffix_stage_target(self) -> ExpansionTarget:
        if self._starts is None:
            return self
        if self._suffix_target is None:
            self._suffix_target = SimpleTarget(
                self._accepts,
                starts=None,
                ends=self._ends,
            )
        return self._suffix_target

    def prefix_cross_target(
        self, add: str, strip: str
    ) -> ExpansionTarget | None:
        return self.suffix_stage_target()


class PrefixTarget(ExpansionTarget):
    """Target matching a typed text prefix."""

    uses_priority = True
    needs_compatible = True

    def __init__(
        self, prefix: str, min_cross_remainder: int = 0
    ) -> None:
        self.prefix = prefix
        self.min_cross_remainder = min_cross_remainder

    def __eq__(self, other: object) -> bool:
        return (
            isinstance(other, PrefixTarget)
            and self.prefix == other.prefix
            and self.min_cross_remainder
            == other.min_cross_remainder
        )

    def __hash__(self) -> int:
        return hash(
            ("prefix", self.prefix, self.min_cross_remainder)
        )

    def __repr__(self) -> str:
        return (
            f"PrefixTarget({self.prefix!r}, "
            f"min_cross_remainder={self.min_cross_remainder})"
        )

    def accepts(self, form: str) -> bool:
        return form.startswith(self.prefix)

    def compatible(
        self, form: str, removable_tail: int
    ) -> bool:
        removable = min(removable_tail, len(form))
        fixed = len(form) - removable
        compare = min(fixed, len(self.prefix))
        return form[:compare] == self.prefix[:compare]

    def priority(self, form: str) -> tuple[int, ...]:
        matched = 0
        for left, right in zip(form, self.prefix):
            if left != right:
                break
            matched += 1
        return (
            -matched,
            0 if form.startswith(self.prefix) else 1,
            -len(form),
        )

    def prefix_add_compatible(self, add: str, strip: str) -> bool:
        if not add:
            return False
        return (
            self.prefix.startswith(add)
            or add.startswith(self.prefix)
        )

    def prefix_cross_target(
        self, add: str, strip: str
    ) -> ExpansionTarget | None:
        if not add or not self.prefix.startswith(add):
            return None
        remainder = self.prefix[len(add) :]
        if len(remainder) < self.min_cross_remainder:
            return None
        target = strip + remainder
        if not target:
            return None
        return PrefixTarget(target)


@dataclass(frozen=True)
class RouteTarget(ExpansionTarget):
    """Target matching a swipe route and its start/end key bounds."""

    observed: str
    allowed: frozenset[str]
    starts: frozenset[str] | None = None
    ends: frozenset[str] | None = None

    uses_priority = True
    needs_compatible = True
    count_rule_evaluations = True
    end_chars: Collection[str] | None = None

    def __post_init__(self) -> None:
        if self.ends is not None:
            object.__setattr__(self, "end_chars", self.ends)

    def _route_position(self, word: str) -> int | None:
        position = 0
        previous = None
        find = self.observed.find
        allowed = self.allowed
        for char in word:
            if char == previous:
                continue
            if char not in allowed:
                return None
            index = find(char, position)
            if index < 0:
                return None
            position = index + 1
            previous = char
        return position

    def route_matches(self, word: str) -> bool:
        return self._route_position(word) is not None

    def accepts(self, form: str) -> bool:
        if not form:
            return False
        if self.starts is not None and form[0] not in self.starts:
            return False
        if self.ends is not None and form[-1] not in self.ends:
            return False
        return self.route_matches(form)

    def compatible(
        self, form: str, removable_tail: int
    ) -> bool:
        if not form:
            return False
        fixed_length = len(form) - min(
            removable_tail, len(form)
        )
        if fixed_length <= 0:
            return True
        return self.route_matches(form[:fixed_length])

    def priority(self, form: str) -> tuple[int, ...]:
        position = self._route_position(form)
        if position is None:
            return (1, len(form))
        return (
            0,
            -position,
            0 if self.accepts(form) else 1,
            -len(form),
        )

    def suffix_stage_target(self) -> ExpansionTarget:
        if self.starts is None:
            return self
        return RouteTarget(
            observed=self.observed,
            allowed=self.allowed,
            starts=None,
            ends=self.ends,
        )

    def prefix_add_compatible(self, add: str, strip: str) -> bool:
        return True

    def prefix_cross_target(
        self, add: str, strip: str
    ) -> ExpansionTarget | None:
        return self.suffix_stage_target()


@dataclass
class MorphologyIndex:
    """Indexes derived once while loading a dictionary."""

    gesture_entries_by_first: dict[
        str, tuple[tuple[str, str, tuple[int, ...]], ...]
    ] = field(default_factory=dict)
    prefix_gesture_entries: tuple[
        tuple[str, str, tuple[int, ...]], ...
    ] = ()
    suggestion_stems: tuple[
        tuple[str, tuple[int, ...]], ...
    ] = ()
    suggestion_flags_by_word: dict[
        str, tuple[int, ...]
    ] = field(default_factory=dict)
    suggestion_prefix_stems: dict[
        int, tuple[tuple[str, tuple[int, ...]], ...]
    ] = field(default_factory=dict)
    suggestion_prefix_stems_shortest: dict[
        int, tuple[tuple[str, tuple[int, ...]], ...]
    ] = field(default_factory=dict)
    suggestion_prefix_rules: tuple[tuple[int, Any], ...] = ()
    suggestion_suffix_anchor_stems: dict[
        str, tuple[tuple[str, tuple[int, ...]], ...]
    ] = field(default_factory=dict)
    gesture_suffix_anchors_by_first: dict[
        str, tuple[tuple[str, str, tuple[int, ...]], ...]
    ] = field(default_factory=dict)
    prefix_gesture_anchor_entries: tuple[
        tuple[str, str, tuple[int, ...]], ...
    ] = ()
