"""Tests for language dictionaries and the application-wide cache."""

import os
import threading

import pytest

from viboard.constants import SUGGESTION_DICTIONARY_CACHE_SIZE
from viboard.dictionary.dictionaries import DictionaryEngine, DictionaryService, DictionaryStore, HunspellDictionary


def write_dictionary(directory, name, words):
    path = directory / f"{name}.dic"
    path.write_text(
        f"{len(words)}\n" + "\n".join(words) + "\n",
        encoding="utf-8",
    )
    return path


def load_dictionary(dictionary):
    dictionary.start_loading()
    dictionary.ensure_loaded()
    return dictionary


def test_language_dictionary_prefers_region_variant(tmp_path):
    write_dictionary(tmp_path, "hu", ["alma"])
    write_dictionary(tmp_path, "hu_HU", ["alma", "almák", "alatt"])

    dictionary = load_dictionary(
        HunspellDictionary(
            "hu",
            system_codes=("hu", "hu_HU", "Hungarian"),
            search_dirs=(tmp_path,),
        )
    )

    assert (
        os.path.basename(dictionary.dictionary_path) == "hu_HU.dic"
    )
    assert "almák" in dictionary.words
    assert dictionary.get_suggestions("al") == ["alma", "alatt", "almák"]


def test_prefix_scan_finds_a_different_region_dictionary(tmp_path):
    write_dictionary(tmp_path, "de_AT", ["apfel"])

    dictionary = load_dictionary(
        HunspellDictionary(
            "de",
            system_codes=("de", "de_DE", "German"),
            search_dirs=(tmp_path,),
        )
    )

    assert os.path.basename(dictionary.dictionary_path) == "de_AT.dic"


def test_known_language_does_not_fall_back_to_another_language(tmp_path):
    write_dictionary(tmp_path, "en_US", ["hello"])

    dictionary = load_dictionary(
        HunspellDictionary(
            "hu",
            system_codes=("hu", "hu_HU"),
            search_dirs=(tmp_path,),
        )
    )

    assert dictionary.dictionary_path is None
    assert dictionary.load_error == "missing"
    assert dictionary.words == []
    assert dictionary.get_suggestions("al") == []


def test_retry_loads_a_dictionary_installed_later(tmp_path):
    dictionary = load_dictionary(
        HunspellDictionary("hu", search_dirs=(tmp_path,))
    )
    assert dictionary.load_error == "missing"

    write_dictionary(tmp_path, "hu_HU", ["alma", "almák"])

    assert dictionary.retry() is True
    dictionary.start_loading()
    dictionary.ensure_loaded()

    assert dictionary.load_error is None
    assert "alma" in dictionary.words
    assert dictionary.get_suggestions("al")[0] == "alma"


def test_loaded_listener_fires_after_the_load(tmp_path):
    write_dictionary(tmp_path, "hu_HU", ["alma"])
    dictionary = HunspellDictionary("hu", search_dirs=(tmp_path,))
    seen = threading.Event()

    assert (
        dictionary.add_loaded_listener(lambda _dictionary: seen.set())
        is False
    )
    dictionary.start_loading()
    dictionary.ensure_loaded()

    assert seen.is_set()
    assert dictionary.loaded is True
    assert (
        dictionary.add_loaded_listener(lambda _dictionary: None) is True
    )


def test_dispose_clears_the_word_list_and_unblocks_waiters(tmp_path):
    write_dictionary(tmp_path, "hu_HU", ["alma", "almák"])
    dictionary = load_dictionary(
        HunspellDictionary("hu", search_dirs=(tmp_path,))
    )
    assert dictionary.words

    dictionary.dispose()
    assert dictionary.disposed is True
    assert dictionary.words == []

    # Must return immediately and not start another load.
    dictionary.ensure_loaded()
    assert dictionary.words == []


def test_service_keeps_the_current_and_previous_dictionary():
    service = DictionaryService()

    hungarian = service.get("hu")
    english = service.get("en")
    assert service.get("hu") is hungarian

    german = service.get("de")

    assert english.disposed is True
    assert hungarian.disposed is False
    assert german.disposed is False
    assert service.max_entries == SUGGESTION_DICTIONARY_CACHE_SIZE == 2


def test_service_dispose_releases_every_dictionary():
    service = DictionaryService()
    hungarian = service.get("hu")
    english = service.get("en")

    service.dispose()

    assert service.disposed is True
    assert hungarian.disposed is True
    assert english.disposed is True


def test_service_tracks_dismissed_warnings_per_language():
    service = DictionaryService()
    service.dismiss_warning("fr", "missing")

    assert service.warning_dismissed("fr", "missing") is True
    assert service.warning_dismissed("de", "missing") is False
    assert service.warning_dismissed("fr", "error") is False

    service.clear_dismissed_warning("fr")
    assert service.warning_dismissed("fr", "missing") is False


def test_dictionary_engine_and_store_follow_the_abstract_contract():
    assert issubclass(HunspellDictionary, DictionaryEngine)
    assert issubclass(DictionaryService, DictionaryStore)

    class IncompleteEngine(DictionaryEngine):
        def gesture_candidates(
            self, observed_route, start_keys, end_keys, allowed_chars
        ):
            return ()

    with pytest.raises(TypeError):
        IncompleteEngine()

    class IncompleteStore(DictionaryStore):
        pass

    with pytest.raises(TypeError):
        IncompleteStore()


def test_worker_loader_uses_no_transfer_files_and_cleans_up(tmp_path):
    write_dictionary(tmp_path, "xx", ["alma", "almák"])
    cache_dir = tmp_path / "cache"
    dictionary = HunspellDictionary(
        "xx",
        system_codes=("xx",),
        search_dirs=(tmp_path,),
        cache_dir=str(cache_dir),
    )
    dictionary.start_loading()
    assert dictionary._loader_process is not None
    dictionary.ensure_loaded()

    assert dictionary.loaded is True
    assert dictionary._loader_process is None
    assert dictionary.words == ["alma", "almák"]
    assert not cache_dir.exists()
    assert sorted(
        path.name for path in tmp_path.iterdir()
    ) == ["xx.dic"]
