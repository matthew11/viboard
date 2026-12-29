"""Pure alternative-character collection for the active keyboard layout."""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .constants import MODIFIER_KEYS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KeyAlternativeContext:
    """Current layout data used to derive long-press alternatives."""

    key_events: Sequence[str]
    rows: Sequence[Sequence[str]]
    labels: Mapping[str, str]
    shifted_map: Mapping[str, str]
    altgr_map: Mapping[str, str]
    altgr_shift_map: Mapping[str, str]


def _add_alternative(
    alternatives: dict[str, list[str]],
    key_event: str | None,
    char: object,
) -> None:
    if (
        key_event is None
        or not isinstance(char, str)
        or len(char) != 1
        or not char.isprintable()
    ):
        return
    alternatives.setdefault(key_event, []).append(char)


def _collect_all_events(
    context: KeyAlternativeContext,
    key_map: Mapping[str, Any],
) -> list[str]:
    all_events: list[str] = []
    for row in context.rows:
        for key_event in row:
            if key_event not in all_events:
                all_events.append(key_event)
    for mapping in (
        context.labels,
        context.shifted_map,
        context.altgr_map,
        context.altgr_shift_map,
        key_map,
    ):
        for key_event in mapping:
            if key_event not in all_events:
                all_events.append(key_event)
    return all_events


def _accent_base_keys(
    key_events: Sequence[str],
    labels: Mapping[str, str],
) -> dict[str, str]:
    base_keys: dict[str, str] = {}
    for key_event in key_events:
        label = labels.get(key_event, key_event)
        if len(label) == 1 and label.isalpha():
            base_keys.setdefault(label.upper(), key_event)
    return base_keys


def _collect_key_map_accents(
    alternatives: dict[str, list[str]],
    key_map: Mapping[str, Any],
    base_keys: Mapping[str, str],
    visible_labels: set[str],
    include_visible: bool,
) -> None:
    for label in key_map:
        if len(label) != 1 or not label.isalpha():
            continue
        if not include_visible and label in visible_labels:
            continue
        decomposed = unicodedata.normalize("NFD", label)
        if len(decomposed) <= 1:
            continue
        base = decomposed[0].upper()
        key_event = base_keys.get(base)
        if key_event is not None:
            _add_alternative(alternatives, key_event, label)


def _collect_level_accents(
    accent_sources: Sequence[str],
    context: KeyAlternativeContext,
    base_keys: Mapping[str, str],
    visible_labels: set[str],
    include_visible: bool,
) -> dict[str, set[str]]:
    accents: dict[str, set[str]] = {}
    for hidden_key in accent_sources:
        for _attribute, mapping in (
            ("label", context.labels),
            ("shifted", context.shifted_map),
            ("altgr", context.altgr_map),
            ("altgr_shift", context.altgr_shift_map),
        ):
            value = mapping.get(hidden_key)
            if (
                not isinstance(value, str)
                or len(value) != 1
                or not value.isalpha()
            ):
                continue
            decomposed = unicodedata.normalize("NFD", value)
            if len(decomposed) <= 1:
                continue
            base = decomposed[0].upper()
            key_event = base_keys.get(base)
            if key_event is None or (
                not include_visible and value in visible_labels
            ):
                continue
            accents.setdefault(key_event, set()).add(value.lower())
    return accents


def _collect_accent_alternatives(
    alternatives: dict[str, list[str]],
    include_visible: bool,
    context: KeyAlternativeContext,
    key_map: Mapping[str, Any],
    all_events: Sequence[str],
    hidden_keys: Sequence[str],
    visible_labels: set[str],
) -> None:
    base_keys = _accent_base_keys(context.key_events, context.labels)
    _collect_key_map_accents(
        alternatives,
        key_map,
        base_keys,
        visible_labels,
        include_visible,
    )
    # Accented characters may live on hidden keys (the mini layout hides its
    # number row and rarely used punctuation) or, for all_accents, on visible
    # key levels as well.
    accent_sources: Sequence[str]
    if include_visible:
        accent_sources = [
            key_event
            for key_event in all_events
            if key_event not in MODIFIER_KEYS and not key_event.isspace()
        ]
    else:
        accent_sources = hidden_keys
    accents = _collect_level_accents(
        accent_sources,
        context,
        base_keys,
        visible_labels,
        include_visible,
    )
    for key_event, characters in accents.items():
        for character in sorted(characters):
            _add_alternative(alternatives, key_event, character)


def _collect_hidden_alternatives(
    alternatives: dict[str, list[str]],
    hidden_map: Mapping[str, Any],
    context: KeyAlternativeContext,
    visible: set[str],
) -> None:
    for host, hidden_list in hidden_map.items():
        if host not in visible:
            continue
        for hidden_key in hidden_list:
            if hidden_key in visible:
                continue
            if context.labels.get(hidden_key) is None and len(hidden_key) == 1:
                _add_alternative(alternatives, host, hidden_key)
            for _attribute, mapping in (
                ("label", context.labels),
                ("shifted", context.shifted_map),
                ("altgr", context.altgr_map),
                ("altgr_shift", context.altgr_shift_map),
            ):
                value = mapping.get(hidden_key)
                if value:
                    _add_alternative(alternatives, host, value)


def _collect_digit_shift_alternatives(
    alternatives: dict[str, list[str]],
    context: KeyAlternativeContext,
) -> None:
    for key_event in context.key_events:
        label = context.labels.get(key_event, key_event)
        if len(label) == 1 and label.isdigit():
            char = context.shifted_map.get(key_event)
            if char:
                _add_alternative(alternatives, key_event, char)


def _collect_visible_mapping(
    alternatives: dict[str, list[str]],
    mapping: Mapping[str, str],
    visible: set[str],
    accept: Callable[[str], bool],
) -> None:
    for key_event, char in mapping.items():
        if key_event in visible and accept(char):
            _add_alternative(alternatives, key_event, char)


def _collect_explicit_alternatives(
    alternatives: dict[str, list[str]],
    config: Mapping[str, Any] | None,
) -> None:
    raw = (config or {}).get("alternatives", {})
    if isinstance(raw, dict):
        for key_event, chars in raw.items():
            for char in chars:
                _add_alternative(alternatives, key_event, char)


def _collect_group_alternatives(
    alternatives: dict[str, list[str]],
    group: str,
    config: Mapping[str, Any] | None,
    context: KeyAlternativeContext,
    visible: set[str],
    key_map: Mapping[str, Any],
    all_events: list[str],
    hidden_keys: list[str],
    visible_labels: set[str],
) -> None:
    if group in ("accents", "all_accents"):
        _collect_accent_alternatives(
            alternatives,
            group == "all_accents",
            context,
            key_map,
            all_events,
            hidden_keys,
            visible_labels,
        )
    elif group == "hidden":
        _collect_hidden_alternatives(
            alternatives,
            (config or {}).get("hidden_alternatives", {}),
            context,
            visible,
        )
    elif group == "digit_shift":
        _collect_digit_shift_alternatives(alternatives, context)
    elif group in ("altgr", "altgr_shift"):
        source = (
            context.altgr_map
            if group == "altgr"
            else context.altgr_shift_map
        )
        _collect_visible_mapping(
            alternatives,
            source,
            visible,
            lambda char: not char.isalpha(),
        )
    elif group == "rare_letters":
        for source in (context.altgr_map, context.altgr_shift_map):
            _collect_visible_mapping(
                alternatives,
                source,
                visible,
                lambda char: char.isalpha(),
            )
    elif group == "shift":
        _collect_visible_mapping(
            alternatives,
            context.shifted_map,
            visible,
            lambda _char: True,
        )
    else:
        logger.warning("Unknown alternative_include group: %s", group)


def collect_key_alternatives(
    config: Mapping[str, Any] | None,
    context: KeyAlternativeContext,
) -> dict[str, list[str]]:
    """Collect explicit and generated alternatives for the active layout."""
    alternatives: dict[str, list[str]] = {}
    _collect_explicit_alternatives(alternatives, config)

    visible = set(context.key_events)
    labels = context.labels
    key_map = (config or {}).get("key_map", {})
    visible_labels = {
        labels.get(key_event, key_event) for key_event in context.key_events
    }

    # Hidden keys are still part of the layout, but have no buttons. The
    # accent and hidden alternative groups need them as a character source.
    all_events = _collect_all_events(context, key_map)
    hidden_keys = [
        key_event
        for key_event in all_events
        if key_event not in visible and key_event not in MODIFIER_KEYS
    ]

    for group in (config or {}).get("alternative_include", ()):
        _collect_group_alternatives(
            alternatives,
            group,
            config,
            context,
            visible,
            key_map,
            all_events,
            hidden_keys,
            visible_labels,
        )
    return alternatives
