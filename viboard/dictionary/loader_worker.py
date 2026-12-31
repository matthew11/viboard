"""Worker process that prepares a Hunspell dictionary off the UI process.

The worker reads a small JSON job description on stdin and writes length-
prefixed ``marshal`` frames on stdout.  No files are written for the
transfer; all IPC travels through the anonymous pipe.
"""

from __future__ import annotations

import json
import logging
import marshal
import struct
import sys
from collections.abc import Iterable, Iterator
from typing import Any, TypeVar

from ..logging_setup import best_effort

T = TypeVar("T")
logger = logging.getLogger(__name__)

_WORDS_CHUNK = 2048
_STEMS_CHUNK = 1024
_IDS_CHUNK = 1024
_ANCHOR_SHARD = 256
_ENTRY_CHUNK = 512


def _chunks(items: Iterable[T], size: int) -> Iterator[list[T]]:
    chunk: list[T] = []
    for item in items:
        chunk.append(item)
        if len(chunk) >= size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def _write_frame(
    out: Any, kind: str, data: Any
) -> None:
    payload = marshal.dumps((kind, data), 4)
    out.write(struct.pack("!I", len(payload)))
    out.write(payload)
    out.flush()


def run(payload: dict[str, Any]) -> None:
    from .dictionaries import HunspellDictionary

    search_dirs = payload.get("search_dirs")
    dictionary = HunspellDictionary(
        payload.get("language"),
        system_codes=tuple(payload.get("system_codes") or ()),
        search_dirs=(
            tuple(search_dirs) if search_dirs is not None else None
        ),
        dictionary_config=payload.get("dictionary_config"),
        cache_dir=payload.get("cache_dir"),
    )
    if "pre_generate_limit" in payload:
        dictionary.pre_generate_limit = payload["pre_generate_limit"]
    dictionary._load_dictionary()

    out = sys.stdout.buffer
    _write_frame(
        out,
        "meta",
        {
            "dictionary_path": dictionary.dictionary_path,
            "load_error": dictionary.load_error,
            "affix_available": dictionary.affix_available,
            "pre_generate_status": dictionary.pre_generate_status,
            "pre_generate_from_cache": (
                dictionary.pre_generate_from_cache
            ),
            "pre_generate_error": dictionary.pre_generate_error,
            "pre_generate_progress": dictionary.pre_generate_progress,
        },
    )
    affix = dictionary._affix
    if affix is not None:
        conditions: list[tuple[bool, str]] = []
        condition_ids: dict[tuple[bool, int], int] = {}

        def condition_id(
            condition: Any, is_suffix: bool
        ) -> int:
            key = (is_suffix, id(condition))
            index = condition_ids.get(key)
            if index is None:
                index = len(conditions)
                condition_ids[key] = index
                conditions.append(
                    (is_suffix, condition.text)
                )
            return index

        records: list[tuple[Any, ...]] = []
        for flag, rules in affix.suffix_rules.items():
            for rule in rules:
                records.append(
                    (
                        True,
                        flag,
                        rule.strip,
                        rule.add,
                        condition_id(rule.condition, True),
                        rule.continuation,
                    )
                )
        for flag, rules in affix.prefix_rules.items():
            for rule in rules:
                records.append(
                    (
                        False,
                        flag,
                        rule.strip,
                        rule.add,
                        condition_id(rule.condition, False),
                        rule.continuation,
                    )
                )
        _write_frame(
            out,
            "affix_meta",
            {
                "affix_path": affix.affix_path,
                "encoding": affix.encoding,
                "aliases": {
                    int(key): tuple(value)
                    for key, value in affix.aliases.items()
                },
                "suffix_cross": {
                    int(key): bool(value)
                    for key, value in (
                        affix.suffix_cross.items()
                    )
                },
                "prefix_cross": {
                    int(key): bool(value)
                    for key, value in (
                        affix.prefix_cross.items()
                    )
                },
                "conditions": conditions,
            },
        )
        for chunk in _chunks(records, 512):
            _write_frame(out, "affix_rules", chunk)
        _write_frame(out, "affix_done", None)

    for chunk in _chunks(dictionary.words, _WORDS_CHUNK):
        _write_frame(out, "words_chunk", chunk)

    morphology = dictionary._morphology
    stems = morphology.suggestion_stems
    word_to_id = {
        word: index
        for index, (word, _flags) in enumerate(stems)
    }

    for chunk in _chunks(stems, _STEMS_CHUNK):
        _write_frame(out, "stems_chunk", chunk)

    for field_name, mapping in (
        ("prefix_stems", morphology.suggestion_prefix_stems),
        (
            "prefix_stems_shortest",
            morphology.suggestion_prefix_stems_shortest,
        ),
    ):
        for flag, items in mapping.items():
            ids = [word_to_id[word] for word, _flags in items]
            for chunk in _chunks(ids, _IDS_CHUNK):
                _write_frame(
                    out,
                    "prefix_stem_ids",
                    (field_name, flag, chunk),
                )

    shard: dict[str, tuple[int, ...]] = {}
    for anchor, items in (
        morphology.suggestion_suffix_anchor_stems.items()
    ):
        shard[anchor] = tuple(
            word_to_id[word] for word, _flags in items
        )
        if len(shard) >= _ANCHOR_SHARD:
            _write_frame(out, "suffix_anchors", shard)
            shard = {}
    if shard:
        _write_frame(out, "suffix_anchors", shard)

    for first, entries in (
        morphology.gesture_entries_by_first.items()
    ):
        entries_ids = [
            (route, word_to_id[word])
            for route, word, _flags in entries
        ]
        for chunk in _chunks(entries_ids, _ENTRY_CHUNK):
            _write_frame(out, "gesture_entries", (first, chunk))

    for chunk in _chunks(
        (
            (route, word_to_id[word])
            for route, word, _flags in (
                morphology.prefix_gesture_entries
            )
        ),
        _ENTRY_CHUNK,
    ):
        _write_frame(out, "prefix_gesture_entries", chunk)

    for first, entries in (
        morphology.gesture_suffix_anchors_by_first.items()
    ):
        entries_ids = [
            (route, word_to_id[word])
            for route, word, _flags in entries
        ]
        for chunk in _chunks(entries_ids, _ENTRY_CHUNK):
            _write_frame(
                out, "gesture_anchor_entries", (first, chunk)
            )

    for chunk in _chunks(
        (
            (route, word_to_id[word])
            for route, word, _flags in (
                morphology.prefix_gesture_anchor_entries
            )
        ),
        _ENTRY_CHUNK,
    ):
        _write_frame(
            out, "prefix_gesture_anchor_entries", chunk
        )

    _write_frame(out, "done", None)


def main() -> int:
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        run(payload)
    except Exception as exc:  # pragma: no cover - defensive
        with best_effort("write loader error frame", logger=logger):
            out = sys.stdout.buffer
            _write_frame(
                out,
                "error",
                f"{type(exc).__name__}: {exc}",
            )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
