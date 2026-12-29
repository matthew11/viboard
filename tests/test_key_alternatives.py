"""Pure tests for layout key-alternative collection."""

import logging

from viboard.key_alternatives import (
    KeyAlternativeContext,
    collect_key_alternatives,
)


def make_context(**overrides):
    values = {
        "key_events": ("A", "B"),
        "rows": (("A", "B"),),
        "labels": {"A": "A", "B": "B"},
        "shifted_map": {},
        "altgr_map": {},
        "altgr_shift_map": {},
    }
    values.update(overrides)
    return KeyAlternativeContext(**values)


def test_explicit_alternatives_filter_invalid_values():
    context = make_context()

    result = collect_key_alternatives(
        {
            "alternatives": {
                "A": ["Á", "", "AB", "\n", 3],
                None: ["x"],
            }
        },
        context,
    )

    assert result == {"A": ["Á"]}


def test_accents_group_collects_key_map_accents():
    context = make_context(
        key_events=("A", "Q"),
        rows=(("A", "Q"),),
        labels={"A": "A", "Q": "Q"},
    )

    result = collect_key_alternatives(
        {
            "key_map": {"Á": "KEY_X", "É": "KEY_Y", "Q": "KEY_Q"},
            "alternative_include": ["accents"],
        },
        context,
    )

    assert result == {"A": ["Á"]}


def test_accents_and_all_accents_differ_for_visible_labels():
    context = make_context(
        key_events=("A", "X"),
        rows=(("A", "X"),),
        labels={"A": "A", "X": "Á"},
    )
    config = {"key_map": {"Á": "KEY_X"}}

    accents = collect_key_alternatives(
        {**config, "alternative_include": ["accents"]},
        context,
    )
    all_accents = collect_key_alternatives(
        {**config, "alternative_include": ["all_accents"]},
        context,
    )

    assert accents == {}
    assert all_accents == {"A": ["Á", "á"]}


def test_accents_group_collects_hidden_key_levels():
    context = make_context(
        key_events=("A",),
        rows=(("A", "1"),),
        labels={"A": "A"},
        altgr_map={"1": "á"},
        altgr_shift_map={"1": "é"},
    )

    result = collect_key_alternatives(
        {"alternative_include": ["accents"]},
        context,
    )

    assert result == {"A": ["á"]}


def test_hidden_group_adds_hidden_key_and_level_values():
    context = make_context(
        key_events=("A",),
        rows=(("A", "B"),),
        labels={"A": "A"},
        shifted_map={"B": "!"},
        altgr_map={"B": "@"},
        altgr_shift_map={"B": "#"},
    )

    result = collect_key_alternatives(
        {
            "alternative_include": ["hidden"],
            "hidden_alternatives": {
                "A": ["B", "A", "1"],
                "Z": ["B"],
            },
        },
        context,
    )

    assert result == {"A": ["B", "!", "@", "#", "1"]}


def test_digit_shift_group_adds_shifted_digit_characters():
    context = make_context(
        key_events=("1", "q"),
        rows=(("1", "q"),),
        shifted_map={"1": "!", "q": "Q"},
    )

    result = collect_key_alternatives(
        {"alternative_include": ["digit_shift"]},
        context,
    )

    assert result == {"1": ["!"]}


def test_altgr_groups_only_add_non_letters_for_visible_keys():
    context = make_context(
        key_events=("A", "B"),
        rows=(("A", "B", "C"),),
        altgr_map={"A": "@", "B": "x", "C": "@"},
        altgr_shift_map={"A": "€", "B": "y", "C": "€"},
    )

    result = collect_key_alternatives(
        {"alternative_include": ["altgr", "altgr_shift"]},
        context,
    )

    assert result == {"A": ["@", "€"]}


def test_rare_letters_group_adds_visible_letters_from_both_maps():
    context = make_context(
        key_events=("A", "B"),
        rows=(("A", "B", "C"),),
        altgr_map={"A": "á", "B": "@", "C": "é"},
        altgr_shift_map={"A": "Á"},
    )

    result = collect_key_alternatives(
        {"alternative_include": ["rare_letters"]},
        context,
    )

    assert result == {"A": ["á", "Á"]}


def test_shift_group_adds_shifted_characters_for_visible_keys():
    context = make_context(
        key_events=("A",),
        rows=(("A", "B"),),
        shifted_map={"A": "!", "B": "?"},
    )

    result = collect_key_alternatives(
        {"alternative_include": ["shift"]},
        context,
    )

    assert result == {"A": ["!"]}


def test_unknown_group_is_logged_and_ignored(caplog):
    context = make_context()

    with caplog.at_level(
        logging.WARNING, logger="viboard.key_alternatives"
    ):
        result = collect_key_alternatives(
            {"alternative_include": ["unknown-group"]},
            context,
        )

    assert result == {}
    assert "Unknown alternative_include group: unknown-group" in caplog.text
