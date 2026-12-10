"""Hunspell dictionaries and the application-wide dictionary cache.

The dictionary is chosen from the keyboard language's metadata codes, not from
the system locale, so switching the keyboard language also switches the word
list used by both the suggestion strip and gesture typing.  A small LRU cache
keeps the current and the previous language in memory, which makes switching
back and forth between two languages instant.
"""

import bisect
import os
import re
import threading
import unicodedata
from collections import OrderedDict

from .constants import (
    SUGGESTION_DICTIONARY_CACHE_SIZE,
    SUGGESTION_LIMIT,
    SUPPORTED_WORD_CHARS,
)


DICTIONARY_SEARCH_DIRS = (
    os.path.expanduser("~/.local/share/hunspell"),
    os.path.expanduser("~/.hunspell"),
    "/usr/share/hunspell",
    "/usr/share/myspell",
    "/usr/share/myspell/dicts",
)

_LOCALE_CODE = re.compile(r"^[A-Za-z]{2,3}(?:[_-][A-Za-z]{2,4})?$")
_CANCEL_CHECK_INTERVAL = 4096


class HunspellDictionary:
    """One Hunspell ``.dic`` word list for a single keyboard language."""

    def __init__(self, language=None, system_codes=(), search_dirs=None):
        self.language = language
        self.system_codes = tuple(system_codes or ())
        self.words = []
        self.dictionary_path = None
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
        self._load_thread = None
        self._loaded_listeners = []

    @property
    def disposed(self):
        return self._stop.is_set()

    @property
    def is_loading(self):
        return self._load_started and not self.loaded and not self._stop.is_set()

    def add_loaded_listener(self, callback):
        """Register ``callback`` for the end of the current load.

        Returns ``True`` when the dictionary is already loaded; in that case
        the callback is not stored and the caller should evaluate immediately.
        """
        with self._state_lock:
            if self.loaded:
                return True
            self._loaded_listeners.append(callback)
            return False

    def _notify_loaded(self):
        with self._state_lock:
            listeners = self._loaded_listeners
            self._loaded_listeners = []
        for callback in listeners:
            try:
                callback(self)
            except Exception as exc:  # pragma: no cover - defensive
                print(f"Warning: dictionary load listener failed ({exc}).")

    def retry(self):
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
            self._ready.clear()
        return True

    def start_loading(self):
        """Start loading the dictionary on a background thread.

        Returns immediately; the dictionary is parsed off the main thread so
        the window can appear without waiting. Safe to call repeatedly: the
        load is only ever started once.
        """
        with self._state_lock:
            if self._load_started or self.loaded or self._stop.is_set():
                return
            self._load_started = True

        self._load_thread = threading.Thread(
            target=self._load_in_background,
            name="viboard-hunspell-loader",
            daemon=True,
        )
        self._load_thread.start()

    def ensure_loaded(self):
        """Block until the dictionary is ready.

        Starts the background load if it has not begun, then waits for it.
        This is the synchronization point for code that needs the word list
        right now, such as a fast typist who outruns the loader.
        """
        if self.loaded or self._stop.is_set():
            return
        self.start_loading()
        self._ready.wait()

    def dispose(self):
        """Stop loading and release the word list.

        Evicted cache entries call this so only the current and the previous
        dictionary stay in memory.
        """
        with self._state_lock:
            self._stop.set()
            self._ready.set()
            self.loaded = True
            self.load_error = None
            self.words = []
            self.dictionary_path = None
            self._loaded_listeners = []

    def _load_in_background(self):
        try:
            self._load_dictionary()
        finally:
            self.loaded = True
            self._ready.set()
            self._notify_loaded()

    def _load_dictionary(self):
        self.load_error = None
        if self._stop.is_set():
            return

        self.dictionary_path = self.find_dictionary_path()
        if self._stop.is_set():
            return
        if self.dictionary_path is None:
            self.load_error = "missing"
            if self.language:
                print(
                    "Warning: No Hunspell dictionary found for language "
                    f"'{self.language}'. Install the matching hunspell-* "
                    "package to enable suggestions."
                )
            return

        words = set()
        try:
            with open(
                self.dictionary_path,
                "r",
                encoding="utf-8",
                errors="ignore",
            ) as handle:
                for index, line in enumerate(handle):
                    if (
                        index % _CANCEL_CHECK_INTERVAL == 0
                        and self._stop.is_set()
                    ):
                        return
                    if index == 0 and line.strip().isdigit():
                        continue

                    word = self.parse_dictionary_line(line)
                    if word is not None:
                        words.add(word)
        except OSError as exc:
            if not self._stop.is_set():
                print(
                    "Warning: Could not read Hunspell dictionary "
                    f"({exc}). Suggestions disabled."
                )
                self.dictionary_path = None
                self.load_error = str(exc)
            return

        if self._stop.is_set():
            return
        self.words = sorted(words)

    def get_suggestions(self, prefix, limit=SUGGESTION_LIMIT):
        if self._stop.is_set():
            return []
        self.ensure_loaded()
        prefix = self.normalize_word(prefix)
        if not prefix or not self.words:
            return []

        start_index = bisect.bisect_left(self.words, prefix)
        matches = []
        for word in self.words[start_index:]:
            if not word.startswith(prefix):
                break
            if word == prefix:
                continue
            matches.append(word)
            if len(matches) >= 50:
                break

        matches.sort(key=lambda word: (len(word), word))
        return matches[:limit]

    def find_dictionary_path(self, search_dirs=None):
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

            available = {}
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

    def get_dictionary_candidates(self):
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
    def _locale_candidates():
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

    def parse_dictionary_line(self, line):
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

    def normalize_word(self, word):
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


class DictionaryService:
    """Application-wide LRU cache of language dictionaries."""

    def __init__(self, max_entries=SUGGESTION_DICTIONARY_CACHE_SIZE):
        self.max_entries = max(1, int(max_entries))
        self._entries = OrderedDict()
        self._dismissed_warnings = set()
        self._disposed = False

    @property
    def disposed(self):
        return self._disposed

    def get(self, language, system_codes=()):
        """Return the dictionary for ``language``, keeping the last two."""
        key = (language or "").strip().lower()
        engine = None if self._disposed else self._entries.get(key)
        if engine is not None:
            self._entries.move_to_end(key)
            return engine

        engine = HunspellDictionary(language, system_codes)
        if self._disposed:
            engine.dispose()
            return engine

        self._entries[key] = engine
        while len(self._entries) > self.max_entries:
            _old_key, old_engine = self._entries.popitem(last=False)
            old_engine.dispose()
        return engine

    def dispose(self):
        self._disposed = True
        self._dismissed_warnings.clear()
        for engine in self._entries.values():
            engine.dispose()
        self._entries.clear()

    def dismiss_warning(self, language, error_kind):
        self._dismissed_warnings.add(
            ((language or "").strip().lower(), error_kind)
        )

    def warning_dismissed(self, language, error_kind):
        return (
            (language or "").strip().lower(),
            error_kind,
        ) in self._dismissed_warnings

    def clear_dismissed_warning(self, language):
        key = (language or "").strip().lower()
        self._dismissed_warnings = {
            item for item in self._dismissed_warnings if item[0] != key
        }
