"""Hunspell dictionaries and the application-wide dictionary cache.

The dictionary is chosen from the keyboard language's metadata codes, not from
the system locale, so switching the keyboard language also switches the word
list used by both the suggestion strip and gesture typing.  A small LRU cache
keeps the current and the previous language in memory, which makes switching
back and forth between two languages instant.
"""

from __future__ import annotations

import bisect
import json
import logging
import marshal
import os
import re
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from abc import ABC, abstractmethod
from collections import OrderedDict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from typing import Any

from ..constants import SUGGESTION_DICTIONARY_CACHE_SIZE, SUGGESTION_LIMIT
from ..gesture_model import GestureMorphology
from .hunspell_affix import (
    DEFAULT_MAX_DEPTH,
    DEFAULT_MAX_FORMS_PER_STEM,
    DEFAULT_MAX_WORD_LENGTH,
    HunspellAffix,
    UnsupportedAffixError,
)
from .morphology import (
    DEFAULT_MAX_STEPS,
    ExpansionBudget,
    MorphologyIndex,
    PrefixTarget,
    RouteTarget,
)
from .pre_generation import (
    PRE_GENERATED_CACHE_VERSION,
    cache_dir_for,
    normalize_dictionary_word,
    read_cache_with_status,
    write_cache,
)

logger = logging.getLogger(__name__)

DICTIONARY_SEARCH_DIRS = (
    os.path.expanduser("~/.local/share/hunspell"),
    os.path.expanduser("~/.hunspell"),
    "/usr/share/hunspell",
    "/usr/share/myspell",
    "/usr/share/myspell/dicts",
)

_LOCALE_CODE = re.compile(r"^[A-Za-z]{2,3}(?:[_-][A-Za-z]{2,4})?$")
_CANCEL_CHECK_INTERVAL = 4096
DICTIONARY_SOURCE_AUTO = "auto"
DICTIONARY_SOURCE_CUSTOM = "custom"
DICTIONARY_SOURCES = (DICTIONARY_SOURCE_AUTO, DICTIONARY_SOURCE_CUSTOM)
DICTIONARY_GENERATION_NEVER = "never"
DICTIONARY_GENERATION_ON_DEMAND = "on_demand"
DICTIONARY_GENERATION_PRE_GENERATE = "pre_generate"
DICTIONARY_GENERATION_MODES = (
    DICTIONARY_GENERATION_NEVER,
    DICTIONARY_GENERATION_ON_DEMAND,
    DICTIONARY_GENERATION_PRE_GENERATE,
)
PRE_GENERATE_MIN_LIMIT = 1000
PRE_GENERATE_DEFAULT_LIMIT = 500000
PRE_GENERATE_SPINBOX_MAX_THOUSANDS = 2147483647
GESTURE_MORPHOLOGY_MAX_WORDS = 4000
GESTURE_MORPHOLOGY_MAX_STEMS = 32
GESTURE_MORPHOLOGY_MAX_PREFIX_STEMS = 16
GESTURE_SUGGESTION_MAX_STEMS = 4
GESTURE_SUGGESTION_MAX_PREFIX_STEMS = 6
GESTURE_SUGGESTION_MIN_PREFIX_LENGTH = 2
GESTURE_SUGGESTION_MAX_RESULTS = 64

GENERATION_LIMIT_RANGES = {
    "max_depth": (0, 64),
    "max_forms_per_stem": (1, 10_000_000),
    "max_word_length": (4, 256),
    "max_steps": (1, 1_000_000),
}
GESTURE_LIMIT_RANGES = {
    "max_words": (1, 1_000_000),
    "max_stems": (1, 10_000),
    "max_prefix_stems": (0, 10_000),
}
SUGGESTION_LIMIT_RANGES = {
    "max_stems": (1, 1_000),
    "max_prefix_stems": (0, 1_000),
    "min_prefix_length": (0, 32),
    "max_results": (1, 10_000),
}


def default_dictionary_forms() -> dict[str, bool]:
    return {
        "prefixes": True,
        "suffixes": True,
        "suffix_chains": True,
        "cross_product": True,
    }


def default_generation_limits() -> dict[str, int]:
    return {
        "max_depth": DEFAULT_MAX_DEPTH,
        "max_forms_per_stem": DEFAULT_MAX_FORMS_PER_STEM,
        "max_word_length": DEFAULT_MAX_WORD_LENGTH,
        "max_steps": DEFAULT_MAX_STEPS,
    }


def default_gesture_limits() -> dict[str, int]:
    return {
        "max_words": GESTURE_MORPHOLOGY_MAX_WORDS,
        "max_stems": GESTURE_MORPHOLOGY_MAX_STEMS,
        "max_prefix_stems": GESTURE_MORPHOLOGY_MAX_PREFIX_STEMS,
    }


def default_suggestion_limits() -> dict[str, int]:
    return {
        "max_stems": GESTURE_SUGGESTION_MAX_STEMS,
        "max_prefix_stems": GESTURE_SUGGESTION_MAX_PREFIX_STEMS,
        "min_prefix_length": GESTURE_SUGGESTION_MIN_PREFIX_LENGTH,
        "max_results": GESTURE_SUGGESTION_MAX_RESULTS,
    }


def default_dictionary_config() -> dict[str, Any]:
    return {
        "source": DICTIONARY_SOURCE_AUTO,
        "dic_path": "",
        "aff_path": "",
        "generation": DICTIONARY_GENERATION_ON_DEMAND,
        "pre_generate_limit": PRE_GENERATE_DEFAULT_LIMIT,
        "forms": default_dictionary_forms(),
        "generation_limits": default_generation_limits(),
        "gesture_limits": default_gesture_limits(),
        "suggestion_limits": default_suggestion_limits(),
    }


def clamp_pre_generate_limit(value: Any) -> int:
    if isinstance(value, bool):
        return PRE_GENERATE_DEFAULT_LIMIT
    try:
        numeric = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        return PRE_GENERATE_DEFAULT_LIMIT
    return max(PRE_GENERATE_MIN_LIMIT, numeric)


def _clamp_limit_int(
    value: Any, default: int, minimum: int, maximum: int
) -> int:
    if isinstance(value, bool):
        return default
    try:
        numeric = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        return default
    return max(minimum, min(maximum, numeric))


def _normalize_limit_group(
    raw: Any,
    defaults: Mapping[str, int],
    ranges: Mapping[str, tuple[int, int]],
) -> dict[str, int]:
    result = dict(defaults)
    if not isinstance(raw, dict):
        return result
    for key, default in defaults.items():
        if key not in raw:
            continue
        minimum, maximum = ranges[key]
        result[key] = _clamp_limit_int(
            raw.get(key),
            default,
            minimum,
            maximum,
        )
    return result


def normalize_dictionary_config(raw: Any) -> dict[str, Any]:
    config = default_dictionary_config()
    if not isinstance(raw, dict):
        return config
    source = raw.get("source")
    if isinstance(source, str) and source in DICTIONARY_SOURCES:
        config["source"] = source
    for key in ("dic_path", "aff_path"):
        value = raw.get(key)
        if isinstance(value, str):
            config[key] = value.strip()
    generation = raw.get("generation")
    if (
        isinstance(generation, str)
        and generation in DICTIONARY_GENERATION_MODES
    ):
        config["generation"] = generation
    if "pre_generate_limit" in raw:
        config["pre_generate_limit"] = clamp_pre_generate_limit(
            raw.get("pre_generate_limit")
        )
    raw_forms = raw.get("forms")
    if isinstance(raw_forms, dict):
        for key in config["forms"]:
            value = raw_forms.get(key)
            if isinstance(value, bool):
                config["forms"][key] = value
    config["generation_limits"] = _normalize_limit_group(
        raw.get("generation_limits"),
        default_generation_limits(),
        GENERATION_LIMIT_RANGES,
    )
    config["gesture_limits"] = _normalize_limit_group(
        raw.get("gesture_limits"),
        default_gesture_limits(),
        GESTURE_LIMIT_RANGES,
    )
    config["suggestion_limits"] = _normalize_limit_group(
        raw.get("suggestion_limits"),
        default_suggestion_limits(),
        SUGGESTION_LIMIT_RANGES,
    )
    return config


def pre_generate_python_executable() -> str:
    candidate = sys.executable or ""
    basename = os.path.basename(candidate).lower()
    if candidate and "python" in basename:
        return candidate
    for name in ("python3", "python"):
        path = shutil.which(name)
        if path:
            return path
    return candidate or "python3"


def _diagnostic_summary(diagnostics: Sequence[str]) -> str:
    if not diagnostics:
        return ""
    text = " | ".join(diagnostics)
    if len(text) > 300:
        text = text[-300:]
    return text


def dictionary_config_signature(config: Any) -> tuple[Any, ...]:
    normalized = normalize_dictionary_config(config)
    forms = normalized["forms"]
    generation = normalized["generation_limits"]
    gesture = normalized["gesture_limits"]
    suggestion = normalized["suggestion_limits"]
    return (
        normalized["source"],
        normalized["dic_path"],
        normalized["aff_path"],
        normalized["generation"],
        normalized["pre_generate_limit"],
        forms["prefixes"],
        forms["suffixes"],
        forms["suffix_chains"],
        forms["cross_product"],
        generation["max_depth"],
        generation["max_forms_per_stem"],
        generation["max_word_length"],
        generation["max_steps"],
        gesture["max_words"],
        gesture["max_stems"],
        gesture["max_prefix_stems"],
        suggestion["max_stems"],
        suggestion["max_prefix_stems"],
        suggestion["min_prefix_length"],
        suggestion["max_results"],
    )


class _MorphologyLoadStaging:
    """Temporary lists filled while worker frames are adopted."""

    __slots__ = (
        "stems",
        "prefix_stems",
        "prefix_stems_shortest",
        "gesture_lists",
        "anchor_lists",
        "prefix_gesture",
        "prefix_gesture_anchor",
    )

    def __init__(self) -> None:
        self.stems: list[tuple[str, tuple[int, ...]]] = []
        self.prefix_stems: dict[
            int, list[tuple[str, tuple[int, ...]]]
        ] = {}
        self.prefix_stems_shortest: dict[
            int, list[tuple[str, tuple[int, ...]]]
        ] = {}
        self.gesture_lists: dict[
            str, list[tuple[str, str, tuple[int, ...]]]
        ] = {}
        self.anchor_lists: dict[
            str, list[tuple[str, str, tuple[int, ...]]]
        ] = {}
        self.prefix_gesture: list[
            tuple[str, str, tuple[int, ...]]
        ] = []
        self.prefix_gesture_anchor: list[
            tuple[str, str, tuple[int, ...]]
        ] = []


class DictionaryEngine(GestureMorphology, ABC):
    """Contract exposed by a dictionary engine to UI and gesture controllers."""

    language: str | None
    loaded: bool
    load_error: str | None
    dictionary_path: str | None
    words: list[str]
    dictionary_config: dict[str, Any]
    generation_mode: str
    affix_available: bool
    pre_generate_status: str | None
    pre_generate_error: str | None
    pre_generate_progress: dict[str, Any] | None
    pre_generate_from_cache: bool

    @property
    @abstractmethod
    def pre_generation_running(self) -> bool:
        """Whether a pre-generation request or worker is currently active."""

    @abstractmethod
    def start_loading(self) -> None:
        """Begin loading the dictionary in the background."""

    @abstractmethod
    def ensure_loaded(self) -> None:
        """Block until loading completes."""

    @abstractmethod
    def retry(self) -> bool:
        """Restart a failed load."""

    @abstractmethod
    def dispose(self) -> None:
        """Release loaded words and affinity data."""

    @abstractmethod
    def add_loaded_listener(
        self, callback: Callable[[DictionaryEngine], None]
    ) -> bool:
        """Register a load-finished callback."""

    @abstractmethod
    def add_pre_generated_listener(
        self, callback: Callable[[DictionaryEngine], None]
    ) -> None:
        """Register a pre-generation state callback."""

    @abstractmethod
    def get_suggestions(
        self, prefix: str, limit: int = SUGGESTION_LIMIT
    ) -> list[str]:
        """Return word suggestions for a typed prefix."""

    @abstractmethod
    def start_pre_generation(self) -> bool:
        """Start manual cache pre-generation."""

    @abstractmethod
    def cancel_pre_generation(self) -> bool:
        """Cancel an active or pending pre-generation."""


class DictionaryStore(ABC):
    """Contract for the application-wide dictionary engine store."""

    @abstractmethod
    def get(
        self,
        language: str | None,
        system_codes: Sequence[str] = (),
        dictionary_config: Any = None,
    ) -> DictionaryEngine:
        """Return or create the engine for a language and config."""

    @abstractmethod
    def peek(
        self, language: str | None, dictionary_config: Any = None
    ) -> DictionaryEngine | None:
        """Return an existing engine without creating a new one."""

    @abstractmethod
    def invalidate(self, language: str | None = None) -> None:
        """Dispose and forget cached engines."""

    @abstractmethod
    def dispose(self) -> None:
        """Dispose all engines and stop accepting new requests."""

    @abstractmethod
    def dismiss_warning(
        self, language: str | None, error_kind: str
    ) -> None:
        """Remember a dismissed dictionary warning."""

    @abstractmethod
    def warning_dismissed(
        self, language: str | None, error_kind: str
    ) -> bool:
        """Return whether a warning was dismissed."""

    @abstractmethod
    def clear_dismissed_warning(self, language: str | None) -> None:
        """Clear dismissed warnings for one language."""


class HunspellDictionary(DictionaryEngine):
    """One Hunspell ``.dic`` word list for a single keyboard language."""

    def __init__(
        self,
        language: str | None = None,
        system_codes: Sequence[str] = (),
        search_dirs: Sequence[str] | None = None,
        dictionary_config: Mapping[str, Any] | None = None,
        cache_dir: str | None = None,
    ) -> None:
        self.language = language
        self.system_codes = tuple(system_codes or ())
        self.dictionary_config = normalize_dictionary_config(
            dictionary_config
        )
        self.generation_mode = self.dictionary_config["generation"]
        self.pre_generate_limit = self.dictionary_config[
            "pre_generate_limit"
        ]
        self.form_options = dict(self.dictionary_config["forms"])
        self.generation_limits = dict(
            self.dictionary_config["generation_limits"]
        )
        self.gesture_limits = dict(
            self.dictionary_config["gesture_limits"]
        )
        self.suggestion_limits = dict(
            self.dictionary_config["suggestion_limits"]
        )
        self._cache_dir = cache_dir
        self.pre_generate_status = None
        self.pre_generate_from_cache = False
        self.pre_generate_error = None
        self.pre_generate_progress = None
        self._pre_generate_process: subprocess.Popen[str] | None = None
        self._pre_generate_cancel_event = threading.Event()
        self._pre_generate_active = False
        self._pre_generate_requested = False
        self._pre_generate_thread: threading.Thread | None = None
        self._pre_generated_listeners: list[
            Callable[[DictionaryEngine], None]
        ] = []
        self.affix_available = False
        self.words: list[str] = []
        self.dictionary_path: str | None = None
        self.loaded = False
        self.load_error = None
        self._search_dirs = (
            tuple(search_dirs)
            if search_dirs is not None
            else DICTIONARY_SEARCH_DIRS
        )
        self._state_lock = threading.Lock()
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._load_started = False
        self._loader_process: subprocess.Popen[bytes] | None = None
        self._loader_buffer = bytearray()
        self._loader_eof = False
        self._loader_staging: _MorphologyLoadStaging | None = None
        self._loaded_listeners: list[
            Callable[[DictionaryEngine], None]
        ] = []
        self._affix: HunspellAffix | None = None
        self._morphology = MorphologyIndex()

    @property
    def disposed(self) -> bool:
        return self._stop.is_set()

    @property
    def is_loading(self) -> bool:
        return (
            self._load_started
            and not self.loaded
            and not self._stop.is_set()
        )

    @property
    def pre_generation_running(self) -> bool:
        with self._state_lock:
            return bool(
                self._pre_generate_active
                or self._pre_generate_requested
                or self.pre_generate_status == "running"
            )

    def add_loaded_listener(
        self, callback: Callable[[DictionaryEngine], None]
    ) -> bool:
        """Register ``callback`` for the end of the current load.

        Returns ``True`` when the dictionary is already loaded; in that case
        the callback is not stored and the caller should evaluate immediately.
        """
        with self._state_lock:
            if self.loaded:
                return True
            self._loaded_listeners.append(callback)
            return False

    def _notify_loaded(self) -> None:
        with self._state_lock:
            listeners = self._loaded_listeners
            self._loaded_listeners = []
        for callback in listeners:
            try:
                callback(self)
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning(
                    "Dictionary load listener failed (%s).", exc
                )

    def add_pre_generated_listener(
        self, callback: Callable[[DictionaryEngine], None]
    ) -> None:
        with self._state_lock:
            if self._stop.is_set():
                return
            self._pre_generated_listeners.append(callback)

    def _notify_pre_generated(self) -> None:
        with self._state_lock:
            listeners = list(self._pre_generated_listeners)
        for callback in listeners:
            try:
                callback(self)
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning(
                    "Pre-generation listener failed (%s).", exc
                )

    def retry(self) -> bool:
        """Restart a finished load after a missing or unreadable dictionary."""
        with self._state_lock:
            if self._stop.is_set():
                return False
            if self._load_started and not self.loaded:
                return False
            self._load_started = False
            self.loaded = False
            self.load_error = None
            self.words = []
            self.dictionary_path = None
            self.pre_generate_status = None
            self.pre_generate_from_cache = False
            self.pre_generate_error = None
            self.pre_generate_progress = None
            self._pre_generate_cancel_event = threading.Event()
            self._pre_generate_active = False
            self._pre_generate_requested = False
            self._pre_generate_thread = None
            self.affix_available = False
            self._affix = None
            self._morphology = MorphologyIndex()
            self._loader_buffer = bytearray()
            self._loader_eof = False
            self._loader_staging = None
            self._ready.clear()
        return True

    def start_loading(self) -> None:
        """Start loading the dictionary in a separate worker process."""
        with self._state_lock:
            if self._load_started or self.loaded or self._stop.is_set():
                return
            self._load_started = True
            self.load_error = None
            self.affix_available = False
            self.words = []
            self.dictionary_path = None
            self._affix = None
            self._morphology = MorphologyIndex()
            self._loader_buffer = bytearray()
            self._loader_eof = False
            self._loader_staging = _MorphologyLoadStaging()
        payload = {
            "language": self.language,
            "system_codes": list(self.system_codes),
            "search_dirs": [
                os.fspath(path) for path in self._search_dirs
            ],
            "dictionary_config": self.dictionary_config,
            "pre_generate_limit": self.pre_generate_limit,
            "cache_dir": (
                os.fspath(self._cache_dir)
                if self._cache_dir is not None
                else None
            ),
        }
        environment = os.environ.copy()
        package_root = os.path.dirname(
            os.path.dirname(os.path.dirname(__file__))
        )
        existing_path = environment.get("PYTHONPATH", "")
        environment["PYTHONPATH"] = (
            package_root
            + (os.pathsep + existing_path if existing_path else "")
        )
        try:
            process = subprocess.Popen(
                [
                    pre_generate_python_executable(),
                    "-m",
                    "viboard.dictionary.loader_worker",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=environment,
            )
        except OSError as exc:
            self._finish_loader_error(
                f"dictionary loader failed to start: {exc}"
            )
            return
        self._loader_process = process
        try:
            if process.stdin is not None:
                process.stdin.write(
                    json.dumps(payload).encode("utf-8")
                )
                process.stdin.close()
            if process.stdout is not None:
                os.set_blocking(process.stdout.fileno(), False)
        except OSError as exc:
            self._finish_loader_error(
                f"dictionary loader communication failed: {exc}"
            )

    def poll_loading(
        self,
        time_budget: float = 0.004,
        wait: float = 0.0,
    ) -> bool:
        """Adopt one small slice of worker output on the calling thread.

        Returns True when bytes or frames were processed (or loading
        finished), False when the caller may wait before polling again.
        """
        if self.loaded:
            return True
        if self._stop.is_set() or not self._load_started:
            return False
        process = self._loader_process
        if process is None or process.stdout is None:
            if self._loader_process is None and not self.loaded:
                self._finish_loader_error(
                    "dictionary loader is not running"
                )
                return True
            return False
        fd = process.stdout.fileno()
        if wait > 0 and not self._loader_buffer:
            try:
                ready, _, _ = select.select([fd], [], [], wait)
            except (OSError, ValueError):
                ready = []
            if not ready:
                return False
        deadline = time.monotonic() + time_budget
        worked = False
        while True:
            try:
                data: bytes | None = os.read(fd, 65536)
            except BlockingIOError:
                data = None
            except OSError:
                data = b""
            if data:
                self._loader_buffer.extend(data)
                worked = True
            elif data == b"":
                self._loader_eof = True
            while len(self._loader_buffer) >= 4:
                length = struct.unpack_from(
                    "!I", self._loader_buffer, 0
                )[0]
                if len(self._loader_buffer) < 4 + length:
                    break
                payload = bytes(
                    self._loader_buffer[4 : 4 + length]
                )
                del self._loader_buffer[: 4 + length]
                try:
                    kind, frame_data = marshal.loads(payload)
                except (TypeError, ValueError) as exc:
                    self._finish_loader_error(
                        f"dictionary loader protocol error: {exc}"
                    )
                    return True
                self._apply_loader_frame(kind, frame_data)
                worked = True
                if self.loaded:
                    return True
                if time.monotonic() >= deadline:
                    break
            if self.loaded:
                return True
            if self._loader_eof:
                detail = "dictionary loader closed unexpectedly"
                if not self.loaded:
                    self._finish_loader_error(detail)
                return True
            if data is None or time.monotonic() >= deadline:
                break
        return worked

    def _apply_loader_frame(
        self, kind: str, data: Any
    ) -> None:
        if kind == "meta":
            self.dictionary_path = data.get("dictionary_path")
            self.load_error = data.get("load_error")
            self.affix_available = bool(
                data.get("affix_available", False)
            )
            self.pre_generate_status = data.get(
                "pre_generate_status"
            )
            self.pre_generate_from_cache = bool(
                data.get("pre_generate_from_cache", False)
            )
            self.pre_generate_error = data.get("pre_generate_error")
            self.pre_generate_progress = data.get(
                "pre_generate_progress"
            )
            if self._loader_staging is None:
                self._loader_staging = _MorphologyLoadStaging()
            return
        if kind == "affix_meta":
            try:
                self._affix = HunspellAffix.create_from_wire_meta(
                    data
                )
            except Exception as exc:
                self._finish_loader_error(
                    f"dictionary affix data could not be loaded: {exc}"
                )
            return
        if kind == "affix_rules":
            if self._affix is not None:
                self._affix.append_wire_rules(data)
            return
        if kind == "affix_done":
            if self._affix is not None:
                self._affix.finish_wire_rules()
            return
        if kind == "words_chunk":
            self.words.extend(data)
            return
        if kind == "stems_chunk":
            staging = self._loader_staging
            if staging is None:
                return
            staging.stems.extend(data)
            self._morphology.suggestion_flags_by_word.update(data)
            return
        if kind == "prefix_stem_ids":
            staging = self._loader_staging
            if staging is None:
                return
            field_name, flag, ids = data
            stems = staging.stems
            pairs = [stems[index] for index in ids]
            target = (
                staging.prefix_stems
                if field_name == "prefix_stems"
                else staging.prefix_stems_shortest
            )
            target.setdefault(flag, []).extend(pairs)
            return
        if kind == "suffix_anchors":
            staging = self._loader_staging
            if staging is None:
                return
            stems = staging.stems
            self._morphology.suggestion_suffix_anchor_stems.update(
                {
                    anchor: tuple(
                        stems[index] for index in ids
                    )
                    for anchor, ids in data.items()
                }
            )
            return
        if kind == "gesture_entries":
            staging = self._loader_staging
            if staging is None:
                return
            first, chunk = data
            stems = staging.stems
            gesture_target = staging.gesture_lists.setdefault(first, [])
            for route, stem_id in chunk:
                pair = stems[stem_id]
                gesture_target.append((route, pair[0], pair[1]))
            return
        if kind == "gesture_anchor_entries":
            staging = self._loader_staging
            if staging is None:
                return
            first, chunk = data
            stems = staging.stems
            anchor_target = staging.anchor_lists.setdefault(first, [])
            for route, stem_id in chunk:
                pair = stems[stem_id]
                anchor_target.append((route, pair[0], pair[1]))
            return
        if kind == "prefix_gesture_entries":
            staging = self._loader_staging
            if staging is None:
                return
            stems = staging.stems
            for route, stem_id in data:
                pair = stems[stem_id]
                staging.prefix_gesture.append(
                    (route, pair[0], pair[1])
                )
            return
        if kind == "prefix_gesture_anchor_entries":
            staging = self._loader_staging
            if staging is None:
                return
            stems = staging.stems
            for route, stem_id in data:
                pair = stems[stem_id]
                staging.prefix_gesture_anchor.append(
                    (route, pair[0], pair[1])
                )
            return
        if kind == "done":
            self._finish_loader_done()
            return
        if kind == "error":
            self._finish_loader_error(str(data))
            return

    def _finish_loader_done(self) -> None:
        staging = self._loader_staging
        self._loader_staging = None
        if staging is not None:
            morphology = self._morphology
            morphology.suggestion_stems = tuple(staging.stems)
            morphology.suggestion_prefix_stems = {
                flag: tuple(items)
                for flag, items in staging.prefix_stems.items()
            }
            morphology.suggestion_prefix_stems_shortest = {
                flag: tuple(items)
                for flag, items in (
                    staging.prefix_stems_shortest.items()
                )
            }
            morphology.gesture_entries_by_first = {
                first: tuple(items)
                for first, items in staging.gesture_lists.items()
            }
            morphology.gesture_suffix_anchors_by_first = {
                first: tuple(items)
                for first, items in staging.anchor_lists.items()
            }
            morphology.prefix_gesture_entries = tuple(
                staging.prefix_gesture
            )
            morphology.prefix_gesture_anchor_entries = tuple(
                staging.prefix_gesture_anchor
            )
        if self._affix is not None:
            self._morphology.suggestion_prefix_rules = tuple(
                (flag, rule)
                for flag, rules in self._affix.prefix_rules.items()
                for rule in rules
                if rule.add
            )
        self._cleanup_loader_process()
        self.loaded = True
        self._ready.set()
        self._notify_loaded()
        if (
            not self._stop.is_set()
            and self._pre_generate_requested
        ):
            self._pre_generate_requested = False
            self.start_pre_generation()

    def _finish_loader_error(self, message: str) -> None:
        self.load_error = message
        self.words = []
        self._affix = None
        self._morphology = MorphologyIndex()
        self._loader_staging = None
        self._cleanup_loader_process()
        self.loaded = True
        self._ready.set()
        self._notify_loaded()

    def _cleanup_loader_process(self) -> None:
        process = self._loader_process
        self._loader_process = None
        if process is None:
            return
        for stream in (
            process.stdin,
            process.stdout,
            process.stderr,
        ):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
        if process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
        try:
            process.wait(timeout=0.2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                process.kill()
            except OSError:
                pass

    def ensure_loaded(self) -> None:
        """Block until the dictionary is ready."""
        if self.loaded or self._stop.is_set():
            return
        self.start_loading()
        while not self.loaded and not self._stop.is_set():
            self.poll_loading(time_budget=0.02, wait=0.05)

    def dispose(self) -> None:
        """Stop loading and release the word list."""
        with self._state_lock:
            self._stop.set()
            self._ready.set()
            self.loaded = True
            self.load_error = None
            self.words = []
            self.dictionary_path = None
            self.pre_generate_status = None
            self.pre_generate_from_cache = False
            self.pre_generate_error = None
            self.pre_generate_progress = None
            self._pre_generate_cancel_event.set()
            self._pre_generate_active = False
            self._pre_generate_requested = False
            self.affix_available = False
            self._loaded_listeners = []
            self._pre_generated_listeners = []
            self._affix = None
            self._morphology = MorphologyIndex()
            self._loader_buffer = bytearray()
            self._loader_eof = False
            self._loader_staging = None
            process = self._pre_generate_process
            self._pre_generate_process = None
        self._cleanup_loader_process()
        self._terminate_process(process)

    def _load_dictionary(self) -> None:
        self.load_error = None
        self.affix_available = False
        if self._stop.is_set():
            return

        if (
            self.dictionary_config["source"]
            == DICTIONARY_SOURCE_CUSTOM
        ):
            configured = os.path.expanduser(
                self.dictionary_config.get("dic_path", "")
            )
            if configured and os.path.isfile(configured):
                self.dictionary_path = configured
            else:
                self.dictionary_path = None
        else:
            self.dictionary_path = self.find_dictionary_path()
        if self._stop.is_set():
            return
        if self.dictionary_path is None:
            self.load_error = "missing"
            if self.language:
                logger.warning(
                    "No Hunspell dictionary found for language '%s'. "
                    "Install the matching hunspell-* package to enable "
                    "suggestions.",
                    self.language,
                )
            return

        try:
            words = self._parse_dictionary_file()
        except OSError as exc:
            if not self._stop.is_set():
                logger.warning(
                    "Could not read Hunspell dictionary (%s). "
                    "Suggestions disabled.",
                    exc,
                )
                self.dictionary_path = None
                self.load_error = str(exc)
            return

        if self._stop.is_set():
            return
        self.words = sorted(words)

        if self.generation_mode == DICTIONARY_GENERATION_NEVER:
            return

        self._load_gesture_morphology()
        if self._stop.is_set():
            return
        if (
            self.generation_mode
            == DICTIONARY_GENERATION_PRE_GENERATE
        ):
            words = self._load_pre_generated_cache(words)
            if self._stop.is_set():
                return
            self.words = sorted(words)

    def cancel_pre_generation(self) -> bool:
        notify = False
        with self._state_lock:
            if self._pre_generate_active:
                self._pre_generate_cancel_event.set()
                process = self._pre_generate_process
            elif self._pre_generate_requested:
                self._pre_generate_requested = False
                self._pre_generate_cancel_event.set()
                self.pre_generate_status = "cancelled"
                self.pre_generate_error = "cancelled by user"
                process = None
                notify = True
            else:
                return False
        self._terminate_process(process)
        if notify:
            self._notify_pre_generated()
        return True

    def start_pre_generation(self) -> bool:
        """Start building the pre-generated word cache in a worker process."""
        with self._state_lock:
            if self._stop.is_set():
                return False
            if self.generation_mode != DICTIONARY_GENERATION_PRE_GENERATE:
                return False
            if self._pre_generate_active or self._pre_generate_requested:
                return False
            if self.pre_generate_status == "complete":
                return False
            self.pre_generate_error = None
            self.pre_generate_progress = None
            self._pre_generate_cancel_event = threading.Event()
            if not self.loaded:
                self._pre_generate_requested = True
                self.pre_generate_status = "running"
                need_load = True
                thread: threading.Thread | None = None
            else:
                if self._affix is None:
                    self.pre_generate_status = "no_affix"
                    return False
                self._pre_generate_active = True
                self.pre_generate_status = "running"
                need_load = False
                thread = threading.Thread(
                    target=self._run_pre_generation_job,
                    name="viboard-pregenerate",
                    daemon=True,
                )
                self._pre_generate_thread = thread

        if need_load or thread is None:
            self.start_loading()
            self._notify_pre_generated()
            return True
        thread.start()
        self._notify_pre_generated()
        return True

    def wait_for_pre_generation(
        self, timeout: float | None = None
    ) -> None:
        deadline = (
            time.monotonic() + timeout
            if timeout is not None
            else None
        )
        if not self.loaded and not self._stop.is_set():
            self.start_loading()
            while not self.loaded and not self._stop.is_set():
                self.poll_loading(time_budget=0.02, wait=0.05)
                if deadline is not None and time.monotonic() >= deadline:
                    break
        with self._state_lock:
            thread = self._pre_generate_thread
        if thread is not None and thread is not threading.current_thread():
            remaining = None
            if deadline is not None:
                remaining = max(0.0, deadline - time.monotonic())
            thread.join(remaining)

    def _load_pre_generated_cache(
        self, words: set[str]
    ) -> set[str]:
        self.pre_generate_from_cache = False
        self.pre_generate_error = None
        self.pre_generate_progress = None
        if self._affix is None:
            self.pre_generate_status = "no_affix"
            return words
        affix_path = self._affix.affix_path
        signature = self._pre_generate_signature(affix_path)
        language = self.language or ""
        cached, cache_status = read_cache_with_status(
            self._cache_dir,
            language,
            signature,
            self.pre_generate_limit,
            self._stop.is_set,
        )
        if cache_status == "complete" and cached is not None:
            combined = set(words or ())
            combined.update(cached)
            self._finish_pre_generated_morphology()
            self.pre_generate_status = "complete"
            self.pre_generate_from_cache = True
            return combined
        if cache_status == "limit":
            self.pre_generate_status = "limit"
            self.pre_generate_error = (
                "cached word count exceeds the configured limit "
                f"({self.pre_generate_limit} words)"
            )
            return words
        self.pre_generate_status = "missing"
        return words

    def _run_pre_generation_job(self) -> None:
        try:
            with self._state_lock:
                affix = self._affix
            if affix is None or self._stop.is_set():
                with self._state_lock:
                    self.pre_generate_status = "no_affix"
                return
            affix_path = affix.affix_path
            signature = self._pre_generate_signature(affix_path)
            status, reason, expanded = self._run_pre_generate_worker(
                affix_path,
                signature,
            )
            if self._stop.is_set():
                return
            if status == "complete" and expanded is not None:
                written = write_cache(
                    self._cache_dir,
                    self.language or "",
                    signature,
                    expanded,
                    self._stop.is_set,
                )
                if not written and not self._stop.is_set():
                    logger.warning(
                        "Could not write pre-generated cache for "
                        "language '%s'.",
                        self.language,
                    )
                combined = set(self.words or ())
                combined.update(expanded)
                self.words = sorted(combined)
                self._finish_pre_generated_morphology()
                self.pre_generate_status = "complete"
                self.pre_generate_from_cache = False
                self.pre_generate_error = None
            elif status == "cancelled":
                self.pre_generate_status = "cancelled"
                self.pre_generate_error = reason
                logger.info(
                    "Pre-generation cancelled for language '%s'. "
                    "Using on-demand inflected forms; no cache was "
                    "written.",
                    self.language,
                )
            elif status == "limit":
                self.pre_generate_status = "limit"
                self.pre_generate_error = reason
                logger.warning(
                    "Pre-generation limit exceeded (%s) for language '%s' "
                    "(configured limit: %s words). Using on-demand "
                    "inflected forms; no cache was written.",
                    reason,
                    self.language,
                    self.pre_generate_limit,
                )
            else:
                self.pre_generate_status = "failed"
                self.pre_generate_error = reason
                logger.warning(
                    "Could not pre-generate inflected forms for language "
                    "'%s' (%s). Using on-demand forms; no cache was "
                    "written.",
                    self.language,
                    reason,
                )
        finally:
            with self._state_lock:
                self._pre_generate_active = False
                self._pre_generate_requested = False
                self._pre_generate_process = None
                self._pre_generate_thread = None
                self.pre_generate_progress = None
            if not self._stop.is_set():
                self._notify_pre_generated()

    def _prepare_pre_generate_stream(self) -> tuple[str | None, str | None]:
        cache_dir = cache_dir_for(self._cache_dir)
        try:
            os.makedirs(cache_dir, exist_ok=True)
            stream_descriptor, stream_path = tempfile.mkstemp(
                prefix=".stream-",
                suffix=".txt",
                dir=cache_dir,
            )
        except OSError as exc:
            return None, f"cannot create cache directory ({exc})"
        os.close(stream_descriptor)
        return stream_path, None

    def _pre_generate_payload(
        self, affix_path: str, stream_path: str
    ) -> dict[str, Any]:
        return {
            "dictionary_path": self.dictionary_path,
            "affix_path": affix_path,
            "max_words": self.pre_generate_limit,
            "max_depth": self.generation_limits["max_depth"],
            "max_forms_per_stem": self.generation_limits[
                "max_forms_per_stem"
            ],
            "max_word_length": self.generation_limits[
                "max_word_length"
            ],
            "forms": self.form_options,
            "stream_path": stream_path,
        }

    def _start_pre_generate_worker(
        self, payload: dict[str, Any]
    ) -> tuple[subprocess.Popen[str] | None, tuple[str, str] | None]:
        if self._pre_generate_cancel_event.is_set():
            return None, ("cancelled", "cancelled by user")
        process = self._spawn_pre_generate_worker()
        stdin = process.stdin
        stdout = process.stdout
        if stdin is None or stdout is None:
            self._terminate_process(process)
            return None, ("failed", "worker pipes unavailable")
        with self._state_lock:
            if self._stop.is_set():
                self._terminate_process(process)
                return None, ("failed", "cancelled")
            if self._pre_generate_cancel_event.is_set():
                self._terminate_process(process)
                return None, ("cancelled", "cancelled by user")
            self._pre_generate_process = process
        stdin.write(json.dumps(payload))
        stdin.close()
        return process, None

    def _consume_worker_line(
        self, line: str, diagnostics: list[str]
    ) -> tuple[str, str] | None:
        try:
            message = json.loads(line)
        except (TypeError, ValueError):
            stripped = line.strip()
            if stripped:
                diagnostics.append(stripped)
                if len(diagnostics) > 8:
                    diagnostics[:] = diagnostics[-8:]
            return None
        if not isinstance(message, dict):
            return None
        if message.get("type") == "progress":
            self.pre_generate_progress = message
        elif message.get("type") == "done":
            return (
                str(message.get("status", "failed")),
                str(message.get("reason", "")),
            )
        return None

    def _read_worker_messages(
        self,
        stdout: Any,
        diagnostics: list[str],
        status: str,
        reason: str,
    ) -> tuple[str, str, bool]:
        cancelled = False
        for line in stdout:
            if (
                self._stop.is_set()
                or self._pre_generate_cancel_event.is_set()
            ):
                cancelled = self._pre_generate_cancel_event.is_set()
                break
            result = self._consume_worker_line(line, diagnostics)
            if result is not None:
                status, reason = result
        return status, reason, cancelled

    def _finish_pre_generate_worker_result(
        self,
        process: subprocess.Popen[str],
        stream_path: str,
        status: str,
        reason: str,
        diagnostics: list[str],
        cancelled: bool,
    ) -> tuple[str, str, set[str] | None]:
        returncode = process.wait()
        if self._stop.is_set():
            return "failed", "cancelled", None
        if cancelled or self._pre_generate_cancel_event.is_set():
            return "cancelled", "cancelled by user", None
        if returncode != 0 and status != "complete":
            detail = diagnostics[-1] if diagnostics else "no diagnostics"
            return (
                "failed",
                f"worker exit code {returncode}: {detail}",
                None,
            )
        if status != "complete" and _diagnostic_summary(diagnostics):
            reason = f"{reason} ({_diagnostic_summary(diagnostics)})"
        if status == "complete":
            expanded, read_status = self._read_pre_generate_stream(
                stream_path
            )
            if read_status == "cancelled":
                return "cancelled", "cancelled by user", None
            if read_status != "complete":
                return read_status, "stream limit or read failure", None
            return status, reason, expanded
        return status, reason, None

    def _run_pre_generate_worker(
        self, affix_path: str, signature: Mapping[str, Any]
    ) -> tuple[str, str, set[str] | None]:
        stream_path, failure = self._prepare_pre_generate_stream()
        if stream_path is None:
            return "failed", failure or "", None
        payload = self._pre_generate_payload(affix_path, stream_path)
        process: subprocess.Popen[str] | None = None
        diagnostics: list[str] = []
        status = "failed"
        reason = "worker did not finish"
        cancelled = False
        try:
            process, start_error = self._start_pre_generate_worker(payload)
            if start_error is not None:
                return start_error[0], start_error[1], None
            if process is None:
                return "failed", "worker did not start", None
            status, reason, cancelled = self._read_worker_messages(
                process.stdout, diagnostics, status, reason
            )
            if process.stdout is not None:
                try:
                    process.stdout.close()
                except OSError:
                    pass
            return self._finish_pre_generate_worker_result(
                process, stream_path, status, reason, diagnostics, cancelled
            )
        except OSError as exc:
            return "failed", str(exc), None
        finally:
            if process is not None:
                self._terminate_process(process)
            with self._state_lock:
                if self._pre_generate_process is process:
                    self._pre_generate_process = None
            self.pre_generate_progress = None
            try:
                os.unlink(stream_path)
            except OSError:
                pass


    def _spawn_pre_generate_worker(self) -> subprocess.Popen[str]:
        package_root = os.path.dirname(
            os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
        )
        environment = os.environ.copy()
        existing = environment.get("PYTHONPATH", "")
        environment["PYTHONPATH"] = (
            package_root + (os.pathsep + existing if existing else "")
        )
        return subprocess.Popen(
            [
                pre_generate_python_executable(),
                "-m",
                "viboard.dictionary.pre_generation",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=environment,
        )

    def _read_pre_generate_stream(
        self, stream_path: str
    ) -> tuple[set[str] | None, str]:
        expanded = set()
        try:
            with open(stream_path, "r", encoding="utf-8") as handle:
                for index, line in enumerate(handle):
                    if index % _CANCEL_CHECK_INTERVAL == 0:
                        if self._stop.is_set():
                            return None, "failed"
                        if self._pre_generate_cancel_event.is_set():
                            return None, "cancelled"
                    word = line.strip()
                    if not word:
                        continue
                    expanded.add(word)
                    if len(expanded) > self.pre_generate_limit:
                        return None, "limit"
        except OSError:
            return None, "failed"
        if not expanded:
            return None, "failed"
        return expanded, "complete"

    @staticmethod
    def _terminate_process(
        process: subprocess.Popen[str] | None,
    ) -> None:
        if process is None or process.poll() is not None:
            return
        try:
            process.terminate()
            process.wait(timeout=1.0)
        except (OSError, subprocess.TimeoutExpired):
            try:
                process.kill()
            except OSError:
                pass

    def _finish_pre_generated_morphology(self) -> None:
        self._morphology = MorphologyIndex()
        self._affix = None

    def _pre_generate_signature(
        self, affix_path: str | None
    ) -> dict[str, Any]:
        def stat_fields(
            path: str | None,
        ) -> tuple[int | None, int | None]:
            if not path:
                return None, None
            try:
                stat = os.stat(path)
            except OSError:
                return None, None
            return stat.st_mtime_ns, stat.st_size

        dic_mtime, dic_size = stat_fields(self.dictionary_path)
        aff_mtime, aff_size = stat_fields(affix_path)
        dictionary_path = self.dictionary_path
        if dictionary_path is None:
            return {}
        return {
            "version": PRE_GENERATED_CACHE_VERSION,
            "dictionary_path": os.path.abspath(dictionary_path),
            "dictionary_mtime_ns": dic_mtime,
            "dictionary_size": dic_size,
            "affix_path": os.path.abspath(affix_path) if affix_path else "",
            "affix_mtime_ns": aff_mtime,
            "affix_size": aff_size,
            "forms": dict(self.form_options),
            "generation_limits": dict(self.generation_limits),
        }

    def _parse_dictionary_file(self) -> set[str]:
        dictionary_path = self.dictionary_path
        if dictionary_path is None:
            return set()
        words: set[str] = set()
        with open(
            dictionary_path,
            "r",
            encoding="utf-8",
            errors="ignore",
        ) as handle:
            for index, line in enumerate(handle):
                if (
                    index % _CANCEL_CHECK_INTERVAL == 0
                    and self._stop.is_set()
                ):
                    return words
                if index == 0 and line.strip().isdigit():
                    continue

                word = self.parse_dictionary_line(line)
                if word is not None:
                    words.add(word)
        return words

    def _find_affix_path(self) -> str | None:
        dictionary_path = self.dictionary_path
        if not dictionary_path:
            return None
        if self.dictionary_config["source"] == DICTIONARY_SOURCE_CUSTOM:
            explicit = os.path.expanduser(
                self.dictionary_config.get("aff_path", "")
            )
            if explicit and os.path.isfile(explicit):
                return explicit
        stem, _extension = os.path.splitext(dictionary_path)
        for suffix in (".aff", ".AFF"):
            candidate = stem + suffix
            if os.path.isfile(candidate):
                return candidate
        return None

    def _load_gesture_morphology(self) -> None:
        self.affix_available = False
        self._affix = None
        self._morphology = MorphologyIndex()
        affix_path = self._find_affix_path()
        if affix_path is None:
            return
        dictionary_path = self.dictionary_path
        if dictionary_path is None:
            return
        try:
            affix = HunspellAffix(affix_path)
            entries: dict[str, tuple[str, tuple[int, ...]]] = {}
            for _entry_index, (word, flags) in enumerate(
                affix._iter_dictionary_entries(
                    dictionary_path,
                    self.normalize_word,
                    self._stop.is_set,
                )
            ):
                if self._stop.is_set():
                    return
                route = self._collapsed_route(word)
                if not route:
                    continue
                previous = entries.get(word)
                if previous is None:
                    entries[word] = (route, flags)
                else:
                    combined = tuple(
                        dict.fromkeys(previous[1] + flags)
                    )
                    entries[word] = (route, combined)
        except (OSError, UnsupportedAffixError) as exc:
            if not self._stop.is_set():
                logger.warning(
                    "Could not process Hunspell affixes for %s (%s). "
                    "Using base words.",
                    self.dictionary_path,
                    exc,
                )
            return

        self._affix = affix
        self.affix_available = True
        gesture_entries = tuple(
            (route, word, flags)
            for word, (route, flags) in entries.items()
            if flags
        )
        prefix_entries = []
        by_first: dict[
            str, list[tuple[str, str, tuple[int, ...]]]
        ] = {}
        for entry in gesture_entries:
            route, word, flags = entry
            by_first.setdefault(word[0], []).append(entry)
            if any(flag in affix.prefix_rules for flag in flags):
                prefix_entries.append(entry)
        self._morphology.gesture_entries_by_first = {
            first: tuple(values)
            for first, values in by_first.items()
        }
        self._morphology.prefix_gesture_entries = tuple(
            prefix_entries
        )
        self._build_suggestion_indexes(entries, affix)
        self._build_morphology_anchors(entries, affix)

    def _expansion_budget(self) -> ExpansionBudget:
        limits = self.generation_limits
        return ExpansionBudget(
            max_depth=limits["max_depth"],
            max_forms=limits["max_forms_per_stem"],
            max_word_length=limits["max_word_length"],
            max_steps=limits["max_steps"],
        )

    def _build_morphology_anchors(
        self,
        entries: Mapping[str, tuple[str, tuple[int, ...]]],
        affix: HunspellAffix,
    ) -> None:
        if not self.form_options.get("suffixes", True):
            return
        include_chains = bool(
            self.form_options.get("suffix_chains", True)
        )
        max_depth = (
            max(1, int(self.generation_limits.get("max_depth", 6)))
            if include_chains
            else 1
        )
        suffix_rules = affix.suffix_rules
        max_flag_cache: dict[tuple[int, int], int] = {}

        def max_strip_flags(flags: tuple[int, ...], depth: int) -> int:
            # Conservative upper bound on how many characters a suffix
            # chain can remove from the stem, including characters removed
            # after an intermediate suffix has been added.
            if depth <= 0 or not flags:
                return 0
            best = 0
            for flag in flags:
                key = (flag, depth)
                cached = max_flag_cache.get(key)
                if cached is None:
                    cached = 0
                    for rule in suffix_rules.get(flag, ()):
                        child = max_strip_flags(
                            rule.continuation, depth - 1
                        )
                        cut = len(rule.strip) + max(
                            0, child - len(rule.add)
                        )
                        if cut > cached:
                            cached = cut
                    max_flag_cache[key] = cached
                if cached > best:
                    best = cached
            return best

        cut_by_flag_strip: dict[tuple[int, str], int] = {}
        for flag, rules in suffix_rules.items():
            for rule in rules:
                child = max_strip_flags(rule.continuation, max_depth - 1)
                cut = len(rule.strip) + max(0, child - len(rule.add))
                if cut <= 0:
                    continue
                key = (flag, rule.strip)
                if cut > cut_by_flag_strip.get(key, 0):
                    cut_by_flag_strip[key] = cut
        rules_by_last: dict[str, list[tuple[int, str, int]]] = {}
        empty_strip_rules: list[tuple[int, int]] = []
        for (flag, strip), cut in cut_by_flag_strip.items():
            if strip:
                rules_by_last.setdefault(strip[-1], []).append(
                    (flag, strip, cut)
                )
            else:
                empty_strip_rules.append((flag, cut))
        anchor_stems: dict[
            str, list[tuple[str, tuple[int, ...]]]
        ] = {}
        gesture_anchors: dict[
            str, list[tuple[str, str, tuple[int, ...]]]
        ] = {}
        prefix_gesture_anchors: list[
            tuple[str, str, tuple[int, ...]]
        ] = []
        include_prefixes = bool(
            self.form_options.get("prefixes", True)
        )
        prefix_flag_set = set(affix.prefix_rules)
        for word, (_route, flags) in entries.items():
            if not flags:
                continue
            word_length = len(word)
            anchors = set()
            flag_set = set(flags)
            for flag, strip, cut in rules_by_last.get(word[-1], ()):
                if (
                    flag in flag_set
                    and cut < word_length
                    and word.endswith(strip)
                ):
                    anchors.add(word[:-cut])
            for flag, cut in empty_strip_rules:
                if flag in flag_set and cut < word_length:
                    anchors.add(word[:-cut])
            if not anchors:
                continue
            for anchor in anchors:
                anchor_stems.setdefault(anchor, []).append((word, flags))
            anchor_routes = {
                self._collapsed_route(anchor)
                for anchor in anchors
                if anchor
            }
            anchor_routes.discard("")
            if not anchor_routes:
                continue
            first = word[0]
            has_prefix = include_prefixes and any(
                flag in prefix_flag_set for flag in flags
            )
            for anchor_route in anchor_routes:
                entry = (anchor_route, word, flags)
                gesture_anchors.setdefault(first, []).append(entry)
                if has_prefix:
                    prefix_gesture_anchors.append(entry)
        self._morphology.suggestion_suffix_anchor_stems = {
            anchor: tuple(items)
            for anchor, items in anchor_stems.items()
        }
        self._morphology.gesture_suffix_anchors_by_first = {
            first: tuple(items)
            for first, items in gesture_anchors.items()
        }
        self._morphology.prefix_gesture_anchor_entries = tuple(
            prefix_gesture_anchors
        )

    def _build_suggestion_indexes(
        self,
        entries: Mapping[str, tuple[str, tuple[int, ...]]],
        affix: HunspellAffix,
    ) -> None:
        stem_items = sorted(
            (word, flags)
            for word, (_route, flags) in entries.items()
            if flags
        )
        self._morphology.suggestion_stems = tuple(stem_items)
        self._morphology.suggestion_flags_by_word = dict(stem_items)
        prefix_flag_set = set(affix.prefix_rules)
        prefix_stems: dict[
            int, list[tuple[str, tuple[int, ...]]]
        ] = {}
        for word, flags in stem_items:
            for flag in flags:
                if flag in prefix_flag_set:
                    prefix_stems.setdefault(flag, []).append((word, flags))
        self._morphology.suggestion_prefix_stems = {
            flag: tuple(items)
            for flag, items in prefix_stems.items()
        }
        self._morphology.suggestion_prefix_stems_shortest = {
            flag: tuple(
                sorted(
                    items,
                    key=lambda item: (len(item[0]), item[0]),
                )
            )
            for flag, items in prefix_stems.items()
        }
        self._morphology.suggestion_prefix_rules = tuple(
            (flag, rule)
            for flag, rules in affix.prefix_rules.items()
            for rule in rules
            if rule.add
        )

    @staticmethod
    def _collapsed_route(word: str) -> str:
        route = []
        previous = None
        for char in word:
            if char == previous:
                continue
            route.append(char)
            previous = char
        return "".join(route)

    @staticmethod
    def _route_match_end(route: str, observed: str) -> int | None:
        position = 0
        for char in route:
            index = observed.find(char, position)
            if index < 0:
                return None
            position = index + 1
        return position

    @classmethod
    def _route_is_subsequence(
        cls, route: str, observed: str
    ) -> bool:
        return cls._route_match_end(route, observed) is not None

    @staticmethod
    def _gesture_normalize_generated(word: str) -> str | None:
        if len(word) < 2:
            return None
        return word

    def _gesture_suffix_stems(
        self, observed: str, allowed: set[str]
    ) -> list[tuple[float, int, str, tuple[int, ...]]]:
        matching_stems: dict[
            str, tuple[float, int, str, tuple[int, ...]]
        ] = {}
        observed_start = observed[0]
        observed_length = len(observed)
        find = observed.find
        for entries in (
            self._morphology.gesture_entries_by_first.get(observed_start, ()),
            self._morphology.gesture_suffix_anchors_by_first.get(observed_start, ()),
        ):
            for route, word, flags in entries:
                if route[0] != observed_start:
                    continue
                position = 0
                for char in route:
                    index = find(char, position)
                    if index < 0:
                        break
                    position = index + 1
                else:
                    if position >= observed_length:
                        continue
                    if any(char not in allowed for char in route):
                        continue
                    candidate = (
                        position / len(route),
                        -len(route),
                        word,
                        flags,
                    )
                    existing = matching_stems.get(word)
                    if existing is None or candidate[:2] < existing[:2]:
                        matching_stems[word] = candidate
        return list(matching_stems.values())

    def _gesture_prefix_stems(
        self,
        observed: str,
        allowed: set[str],
        route_target: RouteTarget,
        normalize_generated: Callable[[str], str | None],
        affix: HunspellAffix,
    ) -> list[tuple[float, int, str, tuple[int, ...]]]:
        prefix_stems: dict[
            str, tuple[float, int, str, tuple[int, ...]]
        ] = {}
        find = observed.find
        prefix_rules = affix.prefix_rules
        for entries in (
            self._morphology.prefix_gesture_entries,
            self._morphology.prefix_gesture_anchor_entries,
        ):
            for route, word, flags in entries:
                position = 0
                for char in route:
                    index = find(char, position)
                    if index < 0:
                        break
                    position = index + 1
                else:
                    if any(char not in allowed for char in route):
                        continue
                    for flag in flags:
                        rules = prefix_rules.get(flag)
                        if not rules:
                            continue
                        if not self._prefix_route_matches(
                            word,
                            rules,
                            route_target,
                            normalize_generated,
                            word_route=route,
                        ):
                            continue
                        candidate = (
                            position / len(route),
                            -len(route),
                            word,
                            flags,
                        )
                        existing = prefix_stems.get(word)
                        if existing is None or candidate[:2] < existing[:2]:
                            prefix_stems[word] = candidate
                        break
        return list(prefix_stems.values())

    def gesture_candidates(
        self,
        observed_route: Sequence[str],
        start_keys: Collection[str],
        end_keys: Collection[str],
        allowed_chars: Collection[str],
        max_words: int | None = None,
    ) -> tuple[str, ...]:
        """Derive inflected forms whose route fits the traced swipe."""
        gesture_limits = self.gesture_limits
        if max_words is None:
            max_words = gesture_limits["max_words"]
        affix = self._affix
        if affix is None or not self._morphology.gesture_entries_by_first:
            return ()
        if self._stop.is_set():
            return ()
        observed = "".join(observed_route)
        if not observed:
            return ()
        starts = set(start_keys)
        ends = set(end_keys)
        allowed = set(allowed_chars)
        if not starts or not ends:
            return ()

        form_options = self.form_options
        allow_prefixes = bool(form_options.get("prefixes", True))
        allow_suffixes = bool(form_options.get("suffixes", True))
        if not allow_prefixes and not allow_suffixes:
            return ()
        route_target = RouteTarget(
            observed=observed,
            allowed=frozenset(allowed),
            starts=frozenset(starts),
            ends=frozenset(ends),
        )
        normalize_generated = self._gesture_normalize_generated
        matching_stems = (
            self._gesture_suffix_stems(observed, allowed)
            if allow_suffixes
            else []
        )
        prefix_stems = (
            self._gesture_prefix_stems(
                observed,
                allowed,
                route_target,
                normalize_generated,
                affix,
            )
            if allow_prefixes
            else []
        )

        matching_stems.sort(key=lambda item: (item[0], item[1], item[2]))
        matching_stems = matching_stems[: gesture_limits["max_stems"]]
        prefix_stems.sort(key=lambda item: (item[0], item[1], item[2]))
        prefix_stems = prefix_stems[
            : gesture_limits["max_prefix_stems"]
        ]
        prefix_words = {word for _ratio, _length, word, _flags in prefix_stems}
        work = [
            (word, flags, False)
            for _ratio, _length, word, flags in matching_stems
            if word not in prefix_words
        ]
        work.extend(
            (word, flags, True)
            for _ratio, _length, word, flags in prefix_stems
        )

        return self._collect_gesture_forms(
            work,
            affix,
            route_target,
            self._expansion_budget(),
            max_words,
            form_options,
        )

    def _collect_gesture_forms(
        self,
        work: list[tuple[str, tuple[int, ...], bool]],
        affix: HunspellAffix,
        route_target: RouteTarget,
        budget: ExpansionBudget,
        max_words: int,
        form_options: Mapping[str, bool],
    ) -> tuple[str, ...]:
        results = []
        seen = set()
        for word, flags, include_prefixes in work:
            if self._stop.is_set():
                return ()
            try:
                forms = affix.derive_forms(
                    word,
                    flags,
                    None,
                    target=route_target,
                    budget=budget,
                    options=form_options,
                    include_prefixes=include_prefixes,
                    cancelled=self._stop.is_set,
                    raise_on_limit=False,
                )
            except UnsupportedAffixError:
                continue
            for form in forms:
                if form == word or form in seen:
                    continue
                if not route_target.accepts(form):
                    continue
                seen.add(form)
                results.append(form)
                if len(results) >= max_words:
                    return tuple(results)
        return tuple(results)

    def _prefix_route_matches(
        self,
        word: str,
        prefix_rules: Sequence[Any],
        route_target: RouteTarget,
        normalize_generated: Callable[[str], str | None],
        word_route: str | None = None,
    ) -> bool:
        starts = route_target.starts or frozenset()
        for rule in prefix_rules:
            if rule.strip and not word.startswith(rule.strip):
                continue
            if rule.condition.match(word) is None:
                continue
            stripped = (
                word[len(rule.strip) :] if rule.strip else word
            )
            prefixed = rule.add + stripped
            if not prefixed:
                continue
            normalized = normalize_generated(prefixed)
            if normalized is None:
                continue
            if normalized[0] not in starts:
                continue
            if route_target.route_matches(normalized):
                return True
            if word_route and not rule.strip:
                route_candidate = normalize_generated(
                    rule.add + word_route
                )
                if (
                    route_candidate
                    and route_target.route_matches(route_candidate)
                ):
                    return True
        return False

    def get_suggestions(
        self, prefix: str, limit: int = SUGGESTION_LIMIT
    ) -> list[str]:
        if self._stop.is_set():
            return []
        self.ensure_loaded()
        normalized_prefix = self.normalize_word(prefix)
        if not normalized_prefix or not self.words:
            return []

        start_index = bisect.bisect_left(self.words, normalized_prefix)
        matches = []
        for word in self.words[start_index:]:
            if not word.startswith(normalized_prefix):
                break
            if word == normalized_prefix:
                continue
            matches.append(word)
            if len(matches) >= 50:
                break

        derived = self._derived_suggestions(normalized_prefix, limit)
        if derived:
            seen = set(matches)
            for word in derived:
                if word not in seen:
                    seen.add(word)
                    matches.append(word)

        matches.sort(key=lambda word: (len(word), word))
        return matches[:limit]

    @staticmethod
    def _add_derived_forms(
        derived: set[str],
        forms: Iterable[str],
        prefix: str,
        max_results: int,
    ) -> None:
        for form in forms:
            if form and form != prefix and form.startswith(prefix):
                derived.add(form)
        if len(derived) > max_results:
            shortest = sorted(
                derived,
                key=lambda word: (len(word), word),
            )[:max_results]
            derived.clear()
            derived.update(shortest)

    def _collect_derived_suffixes(
        self,
        affix: HunspellAffix,
        prefix: str,
        suggestion_limits: Mapping[str, int],
        add_forms: Callable[[Iterable[str]], None],
    ) -> bool:
        max_stems = suggestion_limits["max_stems"]
        min_prefix_length = suggestion_limits["min_prefix_length"]
        if (
            not self.form_options.get("suffixes", True)
            or not self._morphology.suggestion_stems
            or len(prefix) < min_prefix_length
        ):
            return True
        stems = self._morphology.suggestion_stems
        candidate_stems = []
        seen_stems = set()
        # A stem may already be slightly shorter than the typed prefix
        # (for example typing "láthatatlanu" while the base stem is
        # "láthatatlan" with the suffix "ul").
        for length in range(len(prefix) - 1, 1, -1):
            stem_word = prefix[:length]
            flags = self._morphology.suggestion_flags_by_word.get(stem_word)
            if flags is not None:
                candidate_stems.append((stem_word, flags))
                seen_stems.add(stem_word)
                if len(candidate_stems) >= max_stems:
                    break
        lower = bisect.bisect_left(stems, (prefix,))
        upper = bisect.bisect_left(stems, (prefix + "\U0010ffff",))
        count = upper - lower
        if count > 0:
            end = min(upper, lower + max_stems)
            for index in range(lower, end):
                word, flags = stems[index]
                if word not in seen_stems:
                    candidate_stems.append((word, flags))
                    seen_stems.add(word)
                    if len(candidate_stems) >= max_stems:
                        break
        if len(candidate_stems) < max_stems and prefix:
            min_anchor_length = max(1, min_prefix_length)
            for length in range(len(prefix) - 1, min_anchor_length - 1, -1):
                anchor = prefix[:length]
                items = self._morphology.suggestion_suffix_anchor_stems.get(anchor)
                if not items:
                    continue
                for word, flags in items:
                    if word in seen_stems:
                        continue
                    candidate_stems.append((word, flags))
                    seen_stems.add(word)
                    if len(candidate_stems) >= max_stems:
                        break
                if len(candidate_stems) >= max_stems:
                    break
        target = PrefixTarget(prefix)
        budget = self._expansion_budget()
        for word, flags in candidate_stems:
            if self._stop.is_set():
                return False
            try:
                forms = affix.derive_forms(
                    word,
                    flags,
                    self.normalize_word,
                    target=target,
                    budget=budget,
                    options=self.form_options,
                    include_prefixes=False,
                    cancelled=self._stop.is_set,
                    raise_on_limit=False,
                )
            except UnsupportedAffixError:
                continue
            add_forms(forms)
        return True

    def _collect_derived_prefixes(
        self,
        affix: HunspellAffix,
        prefix: str,
        suggestion_limits: Mapping[str, int],
        add_forms: Callable[[Iterable[str]], None],
    ) -> bool:
        if (
            not self.form_options.get("prefixes", True)
            or not self._morphology.suggestion_prefix_rules
        ):
            return True
        max_prefix_stems = suggestion_limits["max_prefix_stems"]
        min_prefix_length = suggestion_limits["min_prefix_length"]
        candidates = {}
        cross_candidates = set()
        remaining = max_prefix_stems
        for flag, rule in self._morphology.suggestion_prefix_rules:
            if remaining <= 0 or self._stop.is_set():
                break
            add = rule.add
            if not add:
                continue
            if prefix.startswith(add):
                remainder = prefix[len(add) :]
                required = rule.strip + remainder
                items = self._morphology.suggestion_prefix_stems.get(flag)
                if items:
                    lower = bisect.bisect_left(items, (required,))
                    upper = bisect.bisect_left(
                        items, (required + "\U0010ffff",)
                    )
                    for word, flags in items[lower:upper]:
                        if word not in candidates:
                            candidates[word] = flags
                            remaining -= 1
                            if remaining <= 0:
                                break
                if remaining > 0 and required:
                    min_anchor_length = max(1, min_prefix_length)
                    for length in range(
                        len(required) - 1, min_anchor_length - 1, -1
                    ):
                        stem_word = required[:length]
                        exact_flags = self._morphology.suggestion_flags_by_word.get(
                            stem_word
                        )
                        if (
                            exact_flags is not None
                            and flag in exact_flags
                            and (
                                not rule.strip
                                or stem_word.startswith(rule.strip)
                            )
                        ):
                            if stem_word not in candidates:
                                candidates[stem_word] = exact_flags
                                remaining -= 1
                            cross_candidates.add(stem_word)
                            if remaining <= 0:
                                break
                        anchor_items = (
                            self._morphology.suggestion_suffix_anchor_stems.get(
                                stem_word
                            )
                        )
                        if not anchor_items:
                            continue
                        for word, flags in anchor_items:
                            if flag not in flags:
                                continue
                            if rule.strip and not word.startswith(
                                rule.strip
                            ):
                                continue
                            if word not in candidates:
                                candidates[word] = flags
                                remaining -= 1
                            cross_candidates.add(word)
                            if remaining <= 0:
                                break
                        if remaining <= 0:
                            break
            elif add.startswith(prefix):
                required = rule.strip
                items = self._morphology.suggestion_prefix_stems_shortest.get(flag)
                if not items:
                    continue
                for word, flags in items:
                    if required and not word.startswith(required):
                        continue
                    if word not in candidates:
                        candidates[word] = flags
                        remaining -= 1
                        if remaining <= 0:
                            break

        full_options = dict(self.form_options)
        prefix_only_options = dict(self.form_options)
        prefix_only_options["suffixes"] = False
        prefix_only_options["cross_product"] = False
        cross_enabled = bool(
            full_options.get("suffixes", True)
            and full_options.get("cross_product", True)
        )
        target = PrefixTarget(
            prefix, min_cross_remainder=min_prefix_length
        )
        budget = self._expansion_budget()
        for word, flags in candidates.items():
            if self._stop.is_set():
                return False
            options = (
                full_options
                if cross_enabled and word in cross_candidates
                else prefix_only_options
            )
            try:
                forms = affix.derive_forms(
                    word,
                    flags,
                    self.normalize_word,
                    target=target,
                    budget=budget,
                    options=options,
                    include_prefixes=True,
                    cancelled=self._stop.is_set,
                    raise_on_limit=False,
                )
            except UnsupportedAffixError:
                continue
            add_forms(forms)
        return True

    def _derived_suggestions(self, prefix: str, limit: int) -> list[str]:
        affix = self._affix
        if affix is None or not prefix:
            return []
        if self._stop.is_set():
            return []
        suggestion_limits = self.suggestion_limits
        max_results = suggestion_limits["max_results"]
        derived: set[str] = set()

        def add_forms(forms: Iterable[str]) -> None:
            self._add_derived_forms(derived, forms, prefix, max_results)

        if not self._collect_derived_suffixes(
            affix, prefix, suggestion_limits, add_forms
        ):
            return []
        if not self._collect_derived_prefixes(
            affix, prefix, suggestion_limits, add_forms
        ):
            return []
        return sorted(derived, key=lambda word: (len(word), word))

    def find_dictionary_path(
        self, search_dirs: Sequence[str] | None = None
    ) -> str | None:
        search_dirs = (
            self._search_dirs if search_dirs is None else tuple(search_dirs)
        )
        candidates = [
            candidate.lower() for candidate in self.get_dictionary_candidates()
        ]
        language = (self.language or "").lower()
        fallback = None

        for directory in search_dirs:
            if not os.path.isdir(directory):
                continue

            try:
                entries = sorted(os.listdir(directory))
            except OSError:
                continue

            available: dict[str, str] = {}
            for entry in entries:
                if not entry.lower().endswith(".dic"):
                    continue
                available.setdefault(
                    entry[:-4].lower(), os.path.join(directory, entry)
                )

            for candidate in candidates:
                path = available.get(candidate)
                if path is not None:
                    return path

            if language:
                prefix = language + "_"
                dash_prefix = language + "-"
                for name in sorted(available):
                    if (
                        name == language
                        or name.startswith(prefix)
                        or name.startswith(dash_prefix)
                    ):
                        return available[name]
            elif fallback is None and available:
                fallback = available[sorted(available)[0]]

        if language:
            return None
        return fallback

    def get_dictionary_candidates(self) -> list[str]:
        if self.language:
            candidates = []
            for code in (self.language, *self.system_codes):
                if not isinstance(code, str):
                    continue
                code = code.strip()
                if code and _LOCALE_CODE.match(code):
                    candidates.append(code)

            ordered = []
            seen = set()
            # Prefer region-specific dictionaries (hu_HU over hu) while
            # keeping the metadata order for otherwise equal candidates.
            for code in sorted(
                candidates,
                key=lambda value: 0 if ("_" in value or "-" in value) else 1,
            ):
                key = code.lower()
                if key in seen:
                    continue
                seen.add(key)
                ordered.append(code)
            return ordered

        return self._locale_candidates()

    @staticmethod
    def _locale_candidates() -> list[str]:
        candidates = []
        for value in (
            os.environ.get("LC_ALL", ""),
            os.environ.get("LC_MESSAGES", ""),
            os.environ.get("LC_CTYPE", ""),
            os.environ.get("LANG", ""),
            os.environ.get("LANGUAGE", ""),
        ):
            for locale_name in value.split(":"):
                locale_name = locale_name.strip()
                if not locale_name:
                    continue

                locale_name = locale_name.split(".", 1)[0]
                locale_name = locale_name.split("@", 1)[0]
                if not locale_name:
                    continue

                candidates.append(locale_name)
                if "_" in locale_name:
                    candidates.append(locale_name.split("_", 1)[0])

        candidates.extend(["en_US", "en_GB", "en"])

        ordered = []
        seen = set()
        for candidate in candidates:
            if candidate not in seen:
                ordered.append(candidate)
                seen.add(candidate)
        return ordered

    def parse_dictionary_line(self, line: str) -> str | None:
        token = line.strip()
        if not token:
            return None

        token = token.split(maxsplit=1)[0]
        if not token:
            return None

        word_chars = []
        escaped = False
        for char in token:
            if escaped:
                word_chars.append(char)
                escaped = False
                continue
            if char == "\\":
                escaped = True
                continue
            if char == "/":
                break
            word_chars.append(char)

        return self.normalize_word("".join(word_chars))

    def normalize_word(self, word: str) -> str | None:
        return normalize_dictionary_word(word)


class DictionaryService(DictionaryStore):
    """Application-wide LRU cache of language dictionaries."""

    def __init__(
        self, max_entries: int = SUGGESTION_DICTIONARY_CACHE_SIZE
    ) -> None:
        self.max_entries = max(1, int(max_entries))
        self._entries: OrderedDict[
            tuple[str, tuple[Any, ...]], HunspellDictionary
        ] = OrderedDict()
        self._dismissed_warnings: set[tuple[str, str]] = set()
        self._disposed = False

    @property
    def disposed(self) -> bool:
        return self._disposed

    @staticmethod
    def _cache_key(
        language: str | None, dictionary_config: Any
    ) -> tuple[str, tuple[Any, ...]]:
        normalized_config = normalize_dictionary_config(dictionary_config)
        return (
            (language or "").strip().lower(),
            dictionary_config_signature(normalized_config),
        )

    def peek(
        self, language: str | None, dictionary_config: Any = None
    ) -> HunspellDictionary | None:
        if self._disposed:
            return None
        return self._entries.get(
            self._cache_key(language, dictionary_config)
        )

    def get(
        self,
        language: str | None,
        system_codes: Sequence[str] = (),
        dictionary_config: Any = None,
    ) -> HunspellDictionary:
        """Return the dictionary for ``language`` and its configuration."""
        normalized_config = normalize_dictionary_config(dictionary_config)
        key = self._cache_key(language, normalized_config)
        engine = None if self._disposed else self._entries.get(key)
        if engine is not None:
            self._entries.move_to_end(key)
            return engine

        engine = HunspellDictionary(
            language,
            system_codes,
            dictionary_config=normalized_config,
        )
        if self._disposed:
            engine.dispose()
            return engine

        self._entries[key] = engine
        while len(self._entries) > self.max_entries:
            _old_key, old_engine = self._entries.popitem(last=False)
            old_engine.dispose()
        return engine

    def invalidate(self, language: str | None = None) -> None:
        if language is None:
            for engine in self._entries.values():
                engine.dispose()
            self._entries.clear()
            return
        language_key = (language or "").strip().lower()
        removed = [
            key
            for key in self._entries
            if key[0] == language_key
        ]
        for key in removed:
            self._entries.pop(key).dispose()

    def dispose(self) -> None:
        self._disposed = True
        self._dismissed_warnings.clear()
        for engine in self._entries.values():
            engine.dispose()
        self._entries.clear()

    def dismiss_warning(
        self, language: str | None, error_kind: str
    ) -> None:
        self._dismissed_warnings.add(
            ((language or "").strip().lower(), error_kind)
        )

    def warning_dismissed(
        self, language: str | None, error_kind: str
    ) -> bool:
        return (
            (language or "").strip().lower(),
            error_kind,
        ) in self._dismissed_warnings

    def clear_dismissed_warning(self, language: str | None) -> None:
        key = (language or "").strip().lower()
        self._dismissed_warnings = {
            item for item in self._dismissed_warnings if item[0] != key
        }
