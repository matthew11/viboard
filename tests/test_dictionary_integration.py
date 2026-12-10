"""Tests for switching the suggestion dictionary with the keyboard language."""

import time

from helpers import pump

from viboard.dictionaries import DictionaryService


class FakeDictionary:
    def __init__(self, language, loaded=False, words=(), load_error=None):
        self.language = language
        self.started = 0
        self.retried = 0
        self.words = list(words)
        self.loaded = loaded
        self.load_error = load_error
        self.listeners = []

    def start_loading(self):
        self.started += 1

    def ensure_loaded(self):
        pass

    def get_suggestions(self, prefix, limit=5):
        return []

    def add_loaded_listener(self, callback):
        if self.loaded:
            return True
        self.listeners.append(callback)
        return False

    def retry(self):
        self.retried += 1
        self.loaded = False
        self.load_error = None
        self.words = []
        return True

    def finish_loading(self, words=(), load_error=None):
        self.words = list(words)
        self.load_error = load_error
        self.loaded = True
        listeners = self.listeners
        self.listeners = []
        for callback in listeners:
            callback(self)


class FakeDictionaryService:
    def __init__(self):
        self.requested = []
        self.engines = {}
        self.dismissed = set()
        self.disposed = False

    def get(self, language, system_codes=()):
        self.requested.append((language, tuple(system_codes)))
        return self.engines.setdefault(language, FakeDictionary(language))

    def dispose(self):
        self.disposed = True

    def dismiss_warning(self, language, error_kind):
        self.dismissed.add((language, error_kind))

    def warning_dismissed(self, language, error_kind):
        return (language, error_kind) in self.dismissed

    def clear_dismissed_warning(self, language):
        self.dismissed = {
            item for item in self.dismissed if item[0] != language
        }


class FakeDecoder:
    def __init__(self):
        self.suggestion_engine = None

    def set_suggestion_engine(self, engine):
        self.suggestion_engine = engine


class FakeGestureController:
    def __init__(self):
        self.decoder = FakeDecoder()

    def has_committed_text(self):
        return False

    def clear_committed_text(self):
        pass


def install_fake_service(keyboard):
    service = FakeDictionaryService()
    keyboard.dictionaries = service
    return service


def install_engine(service, language, **kwargs):
    engine = FakeDictionary(language, **kwargs)
    service.engines[language] = engine
    return engine


def test_set_language_switches_engine_and_resets_state(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.current_word = "hel"
    keyboard.suggestions_ui.suggestion_override = ["hello"]

    keyboard.suggestions_ui.set_language(
        "hu", system_codes=("hu", "hu_HU")
    )

    engine = service.engines["hu"]
    assert keyboard.suggestions_ui.suggestion_engine is engine
    assert keyboard.suggestions_ui.current_word == ""
    assert keyboard.suggestions_ui.suggestion_override is None
    assert service.requested[-1] == ("hu", ("hu", "hu_HU"))


def test_set_language_uses_layout_metadata_codes(keyboard):
    service = install_fake_service(keyboard)

    keyboard.suggestions_ui.set_language("hu")

    assert service.requested[-1][1] == ("hu", "hu_HU", "Hungarian")


def test_setting_the_same_language_again_keeps_the_current_word(keyboard):
    install_fake_service(keyboard)
    keyboard.suggestions_ui.set_language("hu")
    keyboard.suggestions_ui.current_word = "al"

    keyboard.suggestions_ui.set_language("hu")

    assert keyboard.suggestions_ui.current_word == "al"


def test_language_change_updates_the_gesture_decoder(keyboard):
    service = install_fake_service(keyboard)
    gesture = FakeGestureController()
    keyboard.input.gesture_controller = gesture

    keyboard.suggestions_ui.set_language("hu")

    assert gesture.decoder.suggestion_engine is service.engines["hu"]


def test_gesture_typing_preloads_the_dictionary(keyboard, monkeypatch):
    install_fake_service(keyboard)
    calls = []
    monkeypatch.setattr(
        keyboard.suggestions_ui,
        "preload_suggestions",
        lambda: calls.append("preload") or False,
    )
    keyboard.suggestions_ui.text_prediction_enabled = False
    keyboard.input.gesture_enabled = True

    keyboard.suggestions_ui.set_language("hu")

    assert calls == ["preload"]


def test_no_preload_when_prediction_and_gesture_are_off(keyboard, monkeypatch):
    install_fake_service(keyboard)
    calls = []
    monkeypatch.setattr(
        keyboard.suggestions_ui,
        "preload_suggestions",
        lambda: calls.append("preload") or False,
    )
    keyboard.suggestions_ui.text_prediction_enabled = False
    keyboard.input.gesture_enabled = False

    keyboard.suggestions_ui.set_language("hu")

    assert calls == []


def test_layout_language_change_switches_the_dictionary(keyboard):
    service = install_fake_service(keyboard)

    keyboard.layouts.apply_language("hu")

    assert keyboard.suggestions_ui.suggestion_engine is service.engines["hu"]


def test_window_uses_an_injected_dictionary_service(make_keyboard):
    service = DictionaryService()
    keyboard = make_keyboard(dictionaries=service)

    assert keyboard.dictionaries is service
    assert keyboard._owns_dictionaries is False


def test_standalone_window_owns_its_dictionary_service(make_keyboard):
    keyboard = make_keyboard()

    assert isinstance(keyboard.dictionaries, DictionaryService)
    assert keyboard._owns_dictionaries is True


def test_injected_dictionary_service_survives_window_destroy(make_keyboard):
    service = DictionaryService()
    keyboard = make_keyboard(dictionaries=service)

    keyboard.destroy()

    assert service.disposed is False


def test_owned_dictionary_service_is_disposed_with_the_window(make_keyboard):
    keyboard = make_keyboard()
    service = keyboard.dictionaries

    keyboard.destroy()

    assert service.disposed is True


def test_startup_defers_dictionary_loading(keyboard, monkeypatch):
    calls = []
    monkeypatch.setattr(
        keyboard.suggestions_ui,
        "preload_suggestions",
        lambda: calls.append("preload") or False,
    )
    keyboard.suggestions_ui.text_prediction_enabled = True

    assert calls == []

    keyboard.suggestions_ui.schedule_preload()
    pump()

    assert calls == ["preload"]


def test_loading_shows_the_spinner_and_hides_the_buttons(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    engine = install_engine(service, "hu")
    keyboard.suggestions_ui.set_language("hu", preload=False)

    keyboard.suggestions_ui._start_dictionary_load(engine)

    assert keyboard.suggestions_ui._dictionary_loading is True
    assert keyboard.suggestions_ui.suggestion_spinner.get_visible() is True
    assert all(
        not button.get_visible()
        for button in keyboard.suggestions_ui.suggestion_buttons
    )

    engine.finish_loading(words=["alma"])
    pump()

    assert keyboard.suggestions_ui._dictionary_loading is False
    assert keyboard.suggestions_ui.suggestion_spinner.get_visible() is False
    assert all(
        button.get_visible()
        for button in keyboard.suggestions_ui.suggestion_buttons
    )


def test_dictionary_load_starts_after_the_spinner_is_shown(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    engine = install_engine(service, "hu")
    keyboard.suggestions_ui.set_language("hu", preload=False)

    keyboard.suggestions_ui._start_dictionary_load(engine)

    assert keyboard.suggestions_ui.suggestion_spinner.get_visible() is True
    assert engine.started == 0

    time.sleep(0.15)
    pump()

    assert engine.started == 1


def test_language_switch_cancels_a_pending_load_start(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    hungarian = install_engine(service, "hu")
    install_engine(service, "en", loaded=True, words=["hello"])

    keyboard.suggestions_ui.set_language("hu", preload=False)
    keyboard.suggestions_ui._start_dictionary_load(hungarian)
    keyboard.suggestions_ui.set_language("en", preload=False)

    time.sleep(0.15)
    pump()

    assert hungarian.started == 0


def test_missing_dictionary_hides_the_strip_and_shows_a_warning(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    install_engine(service, "fr", loaded=True, load_error="missing")

    keyboard.suggestions_ui.set_language("fr")

    assert keyboard.suggestions_ui._suggestions_unavailable is True
    assert (
        keyboard.suggestions_ui.suggestion_revealer.get_reveal_child()
        is False
    )
    assert keyboard.dictionary_warning.is_showing() is True
    assert "No Hunspell dictionary" in (
        keyboard.dictionary_warning.message_label.get_text()
    )
    assert "French" in keyboard.dictionary_warning.message_label.get_text()
    assert "hunspell-fr" in keyboard.dictionary_warning.detail_label.get_text()


def test_available_dictionary_restores_the_strip(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    install_engine(service, "hu", loaded=True, words=["alma"])

    keyboard.suggestions_ui.set_language("hu")

    assert keyboard.suggestions_ui._suggestions_unavailable is False
    assert (
        keyboard.suggestions_ui.suggestion_revealer.get_reveal_child()
        is True
    )
    assert keyboard.dictionary_warning.is_showing() is False


def test_dismissed_missing_warning_is_not_shown_again(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    engine = install_engine(
        service, "fr", loaded=True, load_error="missing"
    )

    keyboard.suggestions_ui.set_language("fr")
    assert keyboard.dictionary_warning.is_showing() is True

    keyboard.dictionary_warning.close_button.emit("clicked")
    assert keyboard.dictionary_warning.is_showing() is False
    assert service.warning_dismissed("fr", "missing") is True

    # A completed retry that fails again must stay silent for this run.
    engine.loaded = True
    engine.load_error = "missing"
    keyboard.suggestions_ui.set_language("fr", preload=False)

    assert keyboard.dictionary_warning.is_showing() is False


def test_reselecting_a_missing_language_retries_the_load(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    engine = install_engine(
        service, "fr", loaded=True, load_error="missing"
    )
    keyboard.suggestions_ui.set_language("fr")

    keyboard.suggestions_ui.set_language("fr")

    assert engine.retried == 1
    assert engine.loaded is False
    assert keyboard.suggestions_ui._dictionary_loading is True
    assert keyboard.dictionary_warning.is_showing() is False
    assert keyboard.dictionary_warning.get_visible() is False
    assert keyboard.suggestions_ui.suggestion_spinner.get_visible() is True


def test_stale_load_callback_does_not_override_the_new_language(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    hungarian = install_engine(service, "hu")
    install_engine(service, "en", loaded=True, words=["hello"])

    keyboard.suggestions_ui.set_language("hu", preload=False)
    keyboard.suggestions_ui._start_dictionary_load(hungarian)
    keyboard.suggestions_ui.set_language("en")

    hungarian.finish_loading(words=[])
    pump()

    assert keyboard.suggestions_ui.suggestion_engine is service.engines["en"]
    assert keyboard.dictionary_warning.is_showing() is False


def test_dictionary_warning_is_a_separate_banner(keyboard):
    keyboard.warning_banner.show_warning("Input problem", dismissible=False)
    keyboard.dictionary_warning.show_warning("Dictionary problem")

    assert keyboard.warning_banner.is_showing() is True
    assert keyboard.dictionary_warning.is_showing() is True
    assert keyboard.warning_banner is not keyboard.dictionary_warning
