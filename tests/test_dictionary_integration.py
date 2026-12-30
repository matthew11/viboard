"""Tests for switching the suggestion dictionary with the keyboard language."""

from helpers import pump

from viboard.dictionary.dictionaries import DictionaryEngine, DictionaryService, DictionaryStore


class FakeDictionary(DictionaryEngine):
    def __init__(self, language, loaded=False, words=(), load_error=None):
        self.language = language
        self.started = 0
        self.retried = 0
        self.words = list(words)
        self.loaded = loaded
        self.load_error = load_error
        self.dictionary_path = None
        self.dictionary_config = None
        self.generation_mode = "on_demand"
        self.affix_available = False
        self.pre_generate_status = None
        self.pre_generate_error = None
        self.pre_generate_progress = None
        self.pre_generate_from_cache = False
        self.listeners = []
        self.pre_generated_listeners = []

    @property
    def pre_generation_running(self):
        return self.pre_generate_status == "running"

    def gesture_candidates(
        self, observed_route, start_keys, end_keys, allowed_chars
    ):
        return ()

    def dispose(self):
        self.words = []
        self.loaded = True

    def start_pre_generation(self):
        return False

    def cancel_pre_generation(self):
        return False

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

    def add_pre_generated_listener(self, callback):
        self.pre_generated_listeners.append(callback)

    def finish_pre_generation(self, status, error=None, words=None):
        if words is not None:
            self.words = list(words)
        self.pre_generate_status = status
        self.pre_generate_error = error
        for callback in list(self.pre_generated_listeners):
            callback(self)


class FakeDictionaryService(DictionaryStore):
    def __init__(self):
        self.requested = []
        self.engines = {}
        self.dismissed = set()
        self.disposed = False

    def get(self, language, system_codes=(), dictionary_config=None):
        self.requested.append((language, tuple(system_codes)))
        return self.engines.setdefault(language, FakeDictionary(language))

    def peek(self, language, dictionary_config=None):
        return self.engines.get(language)

    def invalidate(self, language=None):
        if language is None:
            self.engines.clear()
        else:
            self.engines.pop(language, None)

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


class FakeGestureController:
    def __init__(self):
        self.lexicon = None

    def set_lexicon(self, engine):
        self.lexicon = engine

    def get_reference_key_pitch(self):
        return 50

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

    keyboard.suggestions_ui.set_language("qq")

    assert service.requested[-1][1] == ("qq", "qq_QQ", "Example")


def test_setting_the_same_language_again_keeps_the_current_word(keyboard):
    install_fake_service(keyboard)
    keyboard.suggestions_ui.set_language("hu")
    keyboard.suggestions_ui.current_word = "al"

    keyboard.suggestions_ui.set_language("hu")

    assert keyboard.suggestions_ui.current_word == "al"


def test_language_change_updates_the_gesture_lexicon(keyboard):
    service = install_fake_service(keyboard)
    gesture = FakeGestureController()
    keyboard.input.gesture_controller = gesture

    keyboard.suggestions_ui.set_language("hu")

    assert gesture.lexicon is service.engines["hu"]


def test_preload_requires_text_prediction(keyboard, monkeypatch):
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
    assert calls == []

    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.input.gesture_enabled = False
    keyboard.suggestions_ui.set_language("hu")
    assert calls == ["preload"]


def test_layout_language_change_switches_the_dictionary(keyboard):
    service = install_fake_service(keyboard)

    keyboard.layouts.apply_language("qq")

    assert keyboard.suggestions_ui.suggestion_engine is service.engines["qq"]


def test_dictionary_service_ownership(make_keyboard):
    service = DictionaryService()
    injected = make_keyboard(dictionaries=service)
    assert injected.dictionaries is service
    assert injected._owns_dictionaries is False
    injected.destroy()
    assert service.disposed is False

    owned = make_keyboard()
    owned_service = owned.dictionaries
    assert isinstance(owned_service, DictionaryService)
    assert owned._owns_dictionaries is True
    owned.destroy()
    assert owned_service.disposed is True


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
        not button.get_visible()
        for button in keyboard.suggestions_ui.suggestion_buttons
    )


def test_dictionary_load_starts_after_the_spinner_is_shown(
    keyboard, monkeypatch
):
    from viboard.ui import suggestion_bar as suggestion_bar_module

    scheduled = []
    monkeypatch.setattr(
        suggestion_bar_module.GLib,
        "timeout_add",
        lambda ms, callback, *args: scheduled.append((callback, args)) or 1,
    )
    monkeypatch.setattr(
        suggestion_bar_module.GLib, "source_remove", lambda source: True
    )
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    engine = install_engine(service, "hu")
    keyboard.suggestions_ui.set_language("hu", preload=False)

    keyboard.suggestions_ui._start_dictionary_load(engine)

    assert keyboard.suggestions_ui.suggestion_spinner.get_visible() is True
    assert engine.started == 0

    callback, args = scheduled[-1]
    callback(*args)

    assert engine.started == 1


def test_language_switch_cancels_a_pending_load_start(keyboard, monkeypatch):
    from viboard.ui import suggestion_bar as suggestion_bar_module

    scheduled = []
    removed = []
    monkeypatch.setattr(
        suggestion_bar_module.GLib,
        "timeout_add",
        lambda ms, callback, *args: scheduled.append((callback, args)) or 1,
    )
    monkeypatch.setattr(
        suggestion_bar_module.GLib,
        "source_remove",
        lambda source: removed.append(source),
    )
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    hungarian = install_engine(service, "hu")
    install_engine(service, "en", loaded=True, words=["hello"])

    keyboard.suggestions_ui.set_language("hu", preload=False)
    keyboard.suggestions_ui._start_dictionary_load(hungarian)
    keyboard.suggestions_ui.set_language("en", preload=False)

    assert removed
    callback, args = scheduled[-1]
    callback(*args)

    assert hungarian.started == 0


def test_missing_dictionary_hides_the_strip_and_shows_a_warning(keyboard):
    service = install_fake_service(keyboard)
    keyboard.layouts.language_metadata["fr"] = {"label": "French"}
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

def test_pre_generated_dictionary_warnings_lifecycle(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    engine = install_engine(service, "hu", loaded=True, words=["alma"])
    engine.generation_mode = "pre_generate"
    engine.pre_generate_status = "missing"

    keyboard.suggestions_ui.set_language("hu")
    assert keyboard.dictionary_warning.is_showing() is True
    assert "not built yet" in keyboard.dictionary_warning.message_label.get_text()
    detail = keyboard.dictionary_warning.detail_label.get_text()
    assert "Settings → Prediction" in detail
    assert "Generate" in detail
    assert keyboard.suggestions_ui._suggestions_unavailable is False

    engine.finish_pre_generation(
        "failed",
        error="worker cannot start",
        words=["alma", "almak"],
    )
    pump()

    assert keyboard.dictionary_warning.is_showing() is True
    message = keyboard.dictionary_warning.message_label.get_text()
    assert "Pre-generation failed" in message
    detail = keyboard.dictionary_warning.detail_label.get_text()
    assert "worker cannot start" in detail
    assert "On demand" in detail
    assert keyboard.suggestions_ui._suggestions_unavailable is False

    engine.finish_pre_generation(
        "complete",
        words=["alma", "almak", "almakban"],
    )
    pump()

    assert keyboard.dictionary_warning.is_showing() is False

def test_disabling_text_prediction_disables_touch_typing(keyboard):
    service = install_fake_service(keyboard)
    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.input.gesture_enabled = True
    install_engine(service, "hu", loaded=True, words=["alma"])
    keyboard.suggestions_ui.set_language("hu")

    keyboard.suggestions_ui.set_text_prediction_enabled(False)

    assert keyboard.input.gesture_enabled is False
    assert keyboard.suggestions_ui._needs_dictionary() is False
    assert (
        keyboard.suggestions_ui.suggestion_revealer.get_reveal_child()
        is False
    )
