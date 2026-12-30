"""Pre-generation cache helpers and subprocess worker.

The worker is deliberately GUI-free so it can run in a child process without
sharing GTK state or the GIL.  Progress is emitted as JSON lines on stdout.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import tempfile
import time
import unicodedata
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from typing import Any, TypedDict

from ..constants import SUPPORTED_WORD_CHARS

logger = logging.getLogger(__name__)

PRE_GENERATED_CACHE_VERSION = 1
_CANCEL_CHECK_INTERVAL = 4096


class CacheMetadata(TypedDict):
    version: int
    signature: dict[str, Any]
    word_count: int


def normalize_dictionary_word(word: str) -> str | None:
    if not word:
        return None

    normalized = unicodedata.normalize("NFC", word).strip().lower()
    if len(normalized) < 2:
        return None
    if any(
        not (char.isalpha() or char in SUPPORTED_WORD_CHARS)
        for char in normalized
    ):
        return None
    if not any(char.isalpha() for char in normalized):
        return None
    return normalized


def cache_dir_for(cache_dir: str | None = None) -> str:
    if cache_dir:
        return cache_dir
    return os.path.join(
        os.path.expanduser("~"),
        ".cache",
        "viboard",
        "pre_generated",
    )


def cache_paths(cache_dir: str | None, language: str) -> tuple[str, str, str]:
    directory = cache_dir_for(cache_dir)
    safe_language = re.sub(
        r"[^A-Za-z0-9_.-]",
        "_",
        (language or "default").strip(),
    ) or "default"
    return (
        directory,
        os.path.join(directory, f"{safe_language}.words"),
        os.path.join(directory, f"{safe_language}.meta.json"),
    )


def sort_words_cooperatively(words: Iterable[str]) -> list[str]:
    """Sort words in small chunks so a loader thread can yield the GIL."""
    def sort_group(items: list[str], depth: int) -> list[str]:
        if len(items) <= 2048 or depth > 64:
            return sorted(items)
        groups: dict[str, list[str]] = {}
        for index, word in enumerate(items):
            key = word[depth] if len(word) > depth else ""
            groups.setdefault(key, []).append(word)
            if index % 1024 == 0:
                time.sleep(0)
        result: list[str] = []
        for key in sorted(groups):
            result.extend(sort_group(groups[key], depth + 1))
        return result

    return sort_group(list(words), 0)


def _read_cache_metadata(metadata_path: str) -> dict[str, Any] | None:
    try:
        with open(metadata_path, "r", encoding="utf-8") as handle:
            metadata = json.load(handle)
    except (OSError, ValueError, TypeError):
        return None
    return metadata if isinstance(metadata, dict) else None


def _read_cache_words(
    words_path: str,
    max_words: int,
    cancelled: Callable[[], bool] | None,
) -> tuple[set[str] | None, str]:
    words = set()
    try:
        with open(words_path, "r", encoding="utf-8") as handle:
            for index, line in enumerate(handle):
                if (
                    index % _CANCEL_CHECK_INTERVAL == 0
                    and cancelled is not None
                    and cancelled()
                ):
                    return None, "missing"
                word = line.strip()
                if not word:
                    continue
                words.add(word)
                if len(words) > max_words:
                    return None, "limit"
    except OSError:
        return None, "missing"
    if not words:
        return None, "missing"
    return words, "complete"


def read_cache_with_status(
    cache_dir: str | None,
    language: str,
    signature: Mapping[str, Any],
    max_words: int,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[set[str] | None, str]:
    """Read a pre-generated cache and report why it was rejected.

    Returns ``(words, status)`` where ``status`` is ``"complete"``,
    ``"missing"`` (no cache, invalid/corrupt cache) or ``"limit"`` (a
    matching cache exists but holds more words than allowed).
    """
    _directory, words_path, metadata_path = cache_paths(
        cache_dir, language
    )
    metadata = _read_cache_metadata(metadata_path)
    if (
        metadata is None
        or metadata.get("version") != PRE_GENERATED_CACHE_VERSION
        or metadata.get("signature") != signature
    ):
        return None, "missing"
    expected_count = metadata.get("word_count")
    if isinstance(expected_count, int) and expected_count > max_words:
        return None, "limit"
    words, status = _read_cache_words(words_path, max_words, cancelled)
    if words is None:
        return None, status
    if isinstance(expected_count, int) and expected_count != len(words):
        return None, "missing"
    return words, "complete"


def read_cache(
    cache_dir: str | None,
    language: str,
    signature: Mapping[str, Any],
    max_words: int,
    cancelled: Callable[[], bool] | None = None,
) -> set[str] | None:
    words, _status = read_cache_with_status(
        cache_dir,
        language,
        signature,
        max_words,
        cancelled,
    )
    return words


def _write_cache_words(
    directory: str,
    words_path: str,
    words: Collection[str],
    cancelled: Callable[[], bool] | None,
) -> bool:
    temporary_words: str | None = None
    try:
        descriptor, temporary_words = tempfile.mkstemp(
            prefix=".words-",
            dir=directory,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            for index, word in enumerate(
                sort_words_cooperatively(words)
            ):
                if (
                    index % _CANCEL_CHECK_INTERVAL == 0
                    and cancelled is not None
                    and cancelled()
                ):
                    return False
                if index % 512 == 0:
                    time.sleep(0)
                handle.write(f"{word}\n")
            handle.flush()
        if cancelled is not None and cancelled():
            return False
        os.replace(temporary_words, words_path)
        temporary_words = None
    except OSError:
        return False
    finally:
        if temporary_words is not None:
            try:
                os.unlink(temporary_words)
            except OSError:
                pass
    return True


def _write_cache_metadata(
    directory: str,
    metadata_path: str,
    metadata: dict[str, Any],
    cancelled: Callable[[], bool] | None,
) -> bool:
    temporary_metadata: str | None = None
    try:
        descriptor, temporary_metadata = tempfile.mkstemp(
            prefix=".meta-",
            dir=directory,
        )
        try:
            with os.fdopen(
                descriptor,
                "w",
                encoding="utf-8",
            ) as handle:
                json.dump(metadata, handle, sort_keys=True)
            if cancelled is not None and cancelled():
                return False
            os.replace(temporary_metadata, metadata_path)
            temporary_metadata = None
        finally:
            if temporary_metadata is not None:
                try:
                    os.unlink(temporary_metadata)
                except OSError:
                    pass
    except OSError:
        return False
    return True


def write_cache(
    cache_dir: str | None,
    language: str,
    signature: Mapping[str, Any],
    words: Collection[str],
    cancelled: Callable[[], bool] | None = None,
) -> bool:
    directory, words_path, metadata_path = cache_paths(
        cache_dir, language
    )
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError:
        return False
    if not _write_cache_words(directory, words_path, words, cancelled):
        return False
    if cancelled is not None and cancelled():
        return False
    metadata = {
        "version": PRE_GENERATED_CACHE_VERSION,
        "signature": signature,
        "word_count": len(words),
    }
    return _write_cache_metadata(
        directory, metadata_path, metadata, cancelled
    )








def _emit(payload: Mapping[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stdout.flush()


WORKER_USAGE = (
    "Usage: python -m viboard.dictionary.pre_generation [--help]\n\n"
    "The pre-generation worker reads a JSON job description from stdin\n"
    "and writes progress JSON lines to stdout. It is normally started by\n"
    "Viboard itself.\n"
)


def _worker_progress(
    started_at: float,
    last_emit: list[float],
    info: dict[str, Any],
) -> None:
    now = time.monotonic()
    is_final = info["processed"] >= info["total"]
    if not is_final and now - last_emit[0] < 0.2:
        return
    last_emit[0] = now
    weight = info.get("processed_weight", 0.0)
    total_weight = info.get("total_weight", 0.0)
    if total_weight > 0:
        fraction = min(1.0, weight / total_weight)
    elif info.get("total"):
        fraction = min(1.0, info["processed"] / info["total"])
    else:
        fraction = 0.0
    elapsed = now - started_at
    eta = None
    if fraction > 0.0:
        eta = max(0.0, elapsed * (1.0 - fraction) / fraction)
    _emit(
        {
            "type": "progress",
            "phase": info.get("phase", "generate"),
            "processed": info.get("processed", 0),
            "total": info.get("total", 0),
            "fraction": round(fraction, 4),
            "words": info.get("words", 0),
            "elapsed": round(elapsed, 3),
            "eta": None if eta is None else round(eta, 3),
        }
    )


def _worker_expand(
    payload: dict[str, Any],
    progress: Callable[[dict[str, Any]], None],
) -> tuple[int | None, str | None, str]:
    from .hunspell_affix import (
        DEFAULT_MAX_DEPTH,
        DEFAULT_MAX_FORMS_PER_STEM,
        DEFAULT_MAX_WORD_LENGTH,
        AffixLimitExceeded,
        HunspellAffix,
        UnsupportedAffixError,
    )

    try:
        affix = HunspellAffix(payload["affix_path"])
        with open(
            payload["stream_path"],
            "w",
            encoding="utf-8",
        ) as stream:

            def write_word(word: str) -> None:
                stream.write(f"{word}\n")

            expanded_count = affix.stream_dictionary(
                payload["dictionary_path"],
                normalize_dictionary_word,
                write_word,
                max_total_words=payload["max_words"],
                max_forms_per_stem=payload.get(
                    "max_forms_per_stem", DEFAULT_MAX_FORMS_PER_STEM
                ),
                max_depth=payload.get("max_depth", DEFAULT_MAX_DEPTH),
                max_word_length=payload.get(
                    "max_word_length", DEFAULT_MAX_WORD_LENGTH
                ),
                form_options=payload.get("forms"),
                progress_callback=progress,
            )
    except AffixLimitExceeded as exc:
        return None, "limit", str(exc)
    except (OSError, UnsupportedAffixError, ValueError, KeyError) as exc:
        return None, "failed", str(exc)
    except Exception as exc:
        logger.debug("Recovered from error in worker_main", exc_info=True)
        return None, "failed", f"{type(exc).__name__}: {exc}"
    return expanded_count, None, ""


def worker_main(argv: Sequence[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv in (["--help"], ["-h"]):
        sys.stdout.write(WORKER_USAGE)
        return 0
    if argv:
        sys.stderr.write(WORKER_USAGE)
        return 2

    payload: dict[str, Any] = json.load(sys.stdin)
    started_at = time.monotonic()
    last_emit = [0.0]

    def progress(info: dict[str, Any]) -> None:
        _worker_progress(started_at, last_emit, info)

    expanded_count, failure_status, reason = _worker_expand(
        payload, progress
    )
    if failure_status is not None:
        _emit(
            {
                "type": "done",
                "status": failure_status,
                "reason": reason,
            }
        )
        return 0
    if expanded_count is None:
        _emit(
            {
                "type": "done",
                "status": "failed",
                "reason": "expansion cancelled",
            }
        )
        return 0
    _emit(
        {
            "type": "done",
            "status": "complete",
            "word_count": expanded_count,
            "reason": "",
        }
    )
    return 0



if __name__ == "__main__":
    raise SystemExit(worker_main())
