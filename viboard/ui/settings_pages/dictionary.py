"""Settings dialog dictionary page controller mixin."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from typing import Any

from ...dictionary.dictionaries import (
    DICTIONARY_GENERATION_NEVER,
    DICTIONARY_GENERATION_PRE_GENERATE,
    DICTIONARY_SOURCE_CUSTOM,
    GENERATION_LIMIT_RANGES,
    GESTURE_LIMIT_RANGES,
    SUGGESTION_LIMIT_RANGES,
    clamp_pre_generate_limit,
    default_generation_limits,
    default_gesture_limits,
    default_suggestion_limits,
    normalize_dictionary_config,
)
from ...gtk import GLib, Gtk

logger = logging.getLogger(__name__)

GENERATION_LIMITS_RESET_RESPONSE = 101

GENERATION_LIMIT_DEFAULTS = {
    "generation_limits": default_generation_limits,
    "gesture_limits": default_gesture_limits,
    "suggestion_limits": default_suggestion_limits,
}

GENERATION_LIMIT_SECTIONS = (
    (
        "generation_limits",
        "Affix expansion",
        "Shared limits for affix expansion used by pre-generation and "
        "dictionary expansion.",
        (
            (
                "max_depth",
                "Maximum affix chain depth",
                "Maximum number of continuation steps when chaining "
                "prefix and suffix rules.",
                "Higher allows deeper chains and more inflected forms, but "
                "increases generation time and combinatorial growth. Lower "
                "is faster, but multiple-suffix forms may be omitted.",
            ),
            (
                "max_forms_per_stem",
                "Maximum forms per stem",
                "Maximum number of generated forms produced from one base "
                "word.",
                "Higher gives more complete coverage for heavily inflected "
                "stems, but a single stem can consume much more time and "
                "memory. Lower is faster, but stems exceeding the limit can "
                "be skipped or stop pre-generation with a limit error.",
            ),
            (
                "max_word_length",
                "Maximum word length",
                "Maximum length in characters of a generated word.",
                "Higher keeps very long agglutinated words but increases "
                "cache size and processing cost. Lower drops long words "
                "sooner.",
            ),
        ),
    ),
    (
        "gesture_limits",
        "Touch typing / swipe morphology",
        "Budgets applied while deriving inflected words for a swipe "
        "gesture. These affect response time and recall, not the cache "
        "contents.",
        (
            (
                "max_words",
                "Maximum derived words per swipe",
                "Maximum number of derived candidates returned to gesture "
                "scoring for a single swipe.",
                "Higher may improve recognition by scoring more candidates, "
                "but costs more CPU and memory per swipe. Lower is faster, "
                "but the intended word may be cut off.",
            ),
            (
                "max_stems",
                "Maximum suffix stems per swipe",
                "Maximum number of suffix-capable stems expanded for one "
                "swipe.",
                "Higher improves recall for heavily inflected words, but "
                "increases swipe latency. Lower reacts faster, but expands "
                "fewer possible stems.",
            ),
            (
                "max_prefix_stems",
                "Maximum prefix stems per swipe",
                "Maximum number of prefix-capable stems expanded for one "
                "swipe.",
                "Higher covers more prefixed verbs and derived words, but "
                "costs more time. Lower is faster, but may miss prefixed "
                "forms.",
            ),
            (
                "max_forms_per_stem",
                "Maximum forms per swipe stem",
                "Maximum number of forms generated from one stem during a "
                "swipe.",
                "Higher avoids cutting off the right inflected form, but "
                "increases latency and candidate count. Lower is faster, "
                "but may miss forms for rich stems.",
            ),
        ),
    ),
    (
        "suggestion_limits",
        "Suggestion morphology",
        "Budgets for deriving inflected completions in the suggestion "
        "strip while typing. These affect typing response time and the "
        "variety of completions.",
        (
            (
                "max_stems",
                "Maximum suffix stems per suggestion update",
                "Maximum number of suffix stems expanded for the current "
                "typed prefix.",
                "Higher can suggest completions from more stems, but slows "
                "key updates. Lower keeps typing responsive, but may omit "
                "derived completions.",
            ),
            (
                "max_prefix_stems",
                "Maximum prefix stems per suggestion update",
                "Maximum number of prefix-rule stems expanded to find "
                "prefixed completions.",
                "Higher offers more prefixed suggestions, but costs more "
                "CPU per keystroke. Lower is faster, but can miss prefixed "
                "words.",
            ),
            (
                "max_forms_per_stem",
                "Maximum suggestion forms per stem",
                "Form budget per stem when deriving suggestion "
                "completions; extra forms are truncated.",
                "Higher finds more long or rare completions, but slows "
                "typing updates. Lower is faster, but fewer forms are "
                "available.",
            ),
            (
                "max_steps",
                "Maximum affix steps per suggestion stem",
                "Maximum number of affix rule evaluations per stem while "
                "deriving suggestions.",
                "Higher produces more complete suggestions, but can make "
                "the UI less responsive. Lower protects responsiveness, "
                "but may miss completions.",
            ),
            (
                "min_prefix_length",
                "Minimum prefix length for suffix suggestions",
                "Minimum typed length before on-demand suffix completions "
                "are derived.",
                "Higher avoids work on very short prefixes, but shows only "
                "base-word suggestions longer. Lower derives completions "
                "earlier, at the cost of more work per keystroke.",
            ),
            (
                "max_results",
                "Maximum retained derived suggestions",
                "Maximum number of derived candidates retained before "
                "sorting and limiting the suggestion list.",
                "Higher gives better ordering among candidates, but uses "
                "more memory and sorting time. Lower is faster, but some "
                "candidates may never be considered.",
            ),
        ),
    ),
)


class DictionarySettingsMixin:
    """Dictionary and generation-limit controls for the settings dialog."""

    def populate_dictionary_language_combo(self, combo: Any) -> None:
        language_names = {}
        metadata_map = getattr(
            self.host.layouts, "language_metadata", {}
        ) or {}
        for language_id, metadata in metadata_map.items():
            if not isinstance(language_id, str) or not language_id:
                continue
            if not isinstance(metadata, dict):
                metadata = {}
            language_names[language_id] = (
                metadata.get("label")
                or metadata.get("id")
                or language_id
            )
        current_language = self.host.language
        if current_language:
            metadata = metadata_map.get(current_language, {})
            language_names.setdefault(
                current_language,
                metadata.get("label") or current_language,
            )
        for language_id, language_name in sorted(
            language_names.items(), key=lambda item: str(item[1]).lower()
        ):
            combo.append(language_id, str(language_name))
        if current_language in language_names:
            combo.set_active_id(current_language)
        elif language_names:
            combo.set_active_id(next(iter(language_names)))
    def _selected_dictionary_language(self) -> str:
        combo = self.settings_dictionary_language_combo
        if combo is not None:
            language = combo.get_active_id()
            if language:
                return language
        return self.host.language or "en"
    def _dictionary_config_for(self, language: str) -> dict[str, Any]:
        settings = self.host.dictionary_settings
        raw = settings.get(language) if isinstance(settings, dict) else None
        return normalize_dictionary_config(raw)
    def _dictionary_engine_for(
        self,
        language: str,
        config: Mapping[str, Any],
        create: bool = False,
    ) -> Any:
        dictionaries = self.host.dictionaries
        current = self.host.suggestions_ui.suggestion_engine
        if current is not None and current.language == language:
            current_config = current.dictionary_config
            if current_config is None or (
                normalize_dictionary_config(current_config) == config
            ):
                return current
        if dictionaries is not None:
            engine = dictionaries.peek(
                language, dictionary_config=config
            )
            if engine is not None:
                return engine
        if create and dictionaries is not None:
            metadata_map = getattr(
                self.host.layouts, "language_metadata", {}
            ) or {}
            metadata = metadata_map.get(language, {})
            if not isinstance(metadata, dict):
                metadata = {}
            return dictionaries.get(
                language,
                metadata.get("system_codes", ()),
                dictionary_config=config,
            )
        return None
    def _pre_generation_running(self, engine: Any) -> bool:
        if engine is None:
            return False
        return bool(engine.pre_generation_running)
    def _update_dictionary_action_button(
        self, language: str, config: Mapping[str, Any]
    ) -> None:
        button = self.settings_dictionary_generate_button
        if button is None:
            return
        engine = self._dictionary_engine_for(language, config)
        if self._pre_generation_running(engine):
            button.set_label("Cancel")
            button.set_sensitive(True)
            button.set_tooltip_text(
                "Stop the running pre-generation worker."
            )
            return
        button.set_label("Generate")
        if config["generation"] != DICTIONARY_GENERATION_PRE_GENERATE:
            button.set_sensitive(False)
            button.set_tooltip_text(
                "Select Pre-generate mode to build a pre-generated cache."
            )
        elif (
            engine is not None
            and engine.pre_generate_status == "complete"
        ):
            button.set_sensitive(False)
            button.set_tooltip_text(
                "The pre-generated dictionary cache is already up to date."
            )
        elif (
            engine is not None
            and engine.loaded
            and not engine.affix_available
        ):
            button.set_sensitive(False)
            button.set_tooltip_text(
                "No Hunspell affix data is available for pre-generation."
            )
        else:
            button.set_sensitive(True)
            button.set_tooltip_text(
                "Build the pre-generated dictionary cache now."
            )
    def _clear_generation_limits_state(self) -> None:
        self.generation_limits_language = None
        self.generation_limits_spins = {}
        self.generation_limits_apply_button = None
        self.generation_limits_warning_label = None
    def _close_generation_limits_dialog(self) -> None:
        dialog = getattr(self, "generation_limits_dialog", None)
        if dialog is None:
            self._clear_generation_limits_state()
            return
        self.generation_limits_dialog = None
        try:
            dialog.destroy()
        except Exception:
            logger.debug(
                "Could not destroy generation limits dialog", exc_info=True
            )
        self._clear_generation_limits_state()
    def on_generation_limits_dialog_destroy(self, dialog: Any) -> None:
        if dialog is self.generation_limits_dialog:
            self.generation_limits_dialog = None
            self._clear_generation_limits_state()
    @staticmethod
    def _limit_spin_step(
        minimum: int, maximum: int
    ) -> float:
        span = maximum - minimum
        if span <= 100:
            return 1.0
        if span <= 10_000:
            return 10.0
        if span <= 1_000_000:
            return 100.0
        return 1000.0
    def on_settings_dictionary_advanced_limits_clicked(
        self, widget: Any
    ) -> None:
        self.open_generation_limits_dialog()
    def open_generation_limits_dialog(self) -> None:
        self._close_generation_limits_dialog()
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        dialog = Gtk.Dialog(
            title=f"Generation limits – {language}",
            transient_for=self.settings_dialog,
            modal=False,
        )
        dialog.add_button(
            "_Reset to defaults", GENERATION_LIMITS_RESET_RESPONSE
        )
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        apply_button = dialog.add_button(
            "_Apply", Gtk.ResponseType.APPLY
        )
        content = dialog.get_content_area()
        content.set_spacing(8)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC
        )
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        scrolled.set_size_request(-1, 520)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_margin_start(10)
        outer.set_margin_end(10)
        outer.set_margin_top(10)
        outer.set_margin_bottom(10)
        scrolled.add(outer)
        content.pack_start(scrolled, True, True, 0)

        warning_label = Gtk.Label(label="", xalign=0, wrap=True)
        warning_label.set_no_show_all(True)
        warning_label.set_max_width_chars(70)
        warning_label.get_style_context().add_class(
            "warning-banner-detail"
        )
        content.pack_start(warning_label, False, False, 6)

        spins = {}
        ranges_by_group = {
            "generation_limits": GENERATION_LIMIT_RANGES,
            "gesture_limits": GESTURE_LIMIT_RANGES,
            "suggestion_limits": SUGGESTION_LIMIT_RANGES,
        }
        for (
            group_key,
            section_title,
            section_description,
            rows,
        ) in GENERATION_LIMIT_SECTIONS:
            frame = Gtk.Frame(label=section_title)
            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL, spacing=10
            )
            box.set_border_width(8)
            section_label = Gtk.Label(
                label=section_description, xalign=0, wrap=True
            )
            section_label.set_max_width_chars(70)
            section_label.get_style_context().add_class(
                "dim-label"
            )
            box.pack_start(section_label, False, False, 0)
            for key, label_text, description, implication in rows:
                if label_text is None:
                    continue
                row_box = Gtk.Box(
                    orientation=Gtk.Orientation.VERTICAL, spacing=3
                )
                top_row = Gtk.Box(
                    orientation=Gtk.Orientation.HORIZONTAL, spacing=8
                )
                name_label = Gtk.Label(xalign=0)
                name_label.set_markup(f"<b>{label_text}</b>")
                name_label.set_hexpand(True)
                default = GENERATION_LIMIT_DEFAULTS[group_key]()[key]
                minimum, maximum = ranges_by_group[group_key][key]
                spin = Gtk.SpinButton.new_with_range(
                    float(minimum),
                    float(maximum),
                    self._limit_spin_step(minimum, maximum),
                )
                spin.set_numeric(True)
                spin.set_digits(0)
                spin.set_value(float(config[group_key][key]))
                spin.set_tooltip_text(
                    f"{description}\n\nImplications: {implication}"
                )
                top_row.pack_start(name_label, True, True, 0)
                top_row.pack_start(spin, False, False, 0)
                meta_label = Gtk.Label(
                    label=(
                        f"Default: {default} · Range: {minimum}–{maximum}"
                    ),
                    xalign=0,
                )
                meta_label.get_style_context().add_class("dim-label")
                description_label = Gtk.Label(
                    label=description, xalign=0, wrap=True
                )
                description_label.set_max_width_chars(70)
                implication_label = Gtk.Label(
                    label=f"Implications: {implication}",
                    xalign=0,
                    wrap=True,
                )
                implication_label.set_max_width_chars(70)
                implication_label.get_style_context().add_class(
                    "dim-label"
                )
                row_box.pack_start(top_row, False, False, 0)
                row_box.pack_start(meta_label, False, False, 0)
                row_box.pack_start(description_label, False, False, 0)
                row_box.pack_start(implication_label, False, False, 0)
                box.pack_start(row_box, False, False, 0)
                spins[(group_key, key)] = spin
            frame.add(box)
            outer.pack_start(frame, False, False, 0)

        engine = self._dictionary_engine_for(language, config)
        if self._pre_generation_running(engine):
            apply_button.set_sensitive(False)
            warning_label.set_text(
                "Pre-generation is running. Cancel it in the Prediction "
                "tab before applying new limits."
            )

        dialog.connect(
            "response", self.on_generation_limits_dialog_response
        )
        dialog.connect(
            "destroy", self.on_generation_limits_dialog_destroy
        )
        dialog.set_default_size(720, 760)
        self.generation_limits_dialog = dialog
        self.generation_limits_language = language
        self.generation_limits_spins = spins
        self.generation_limits_apply_button = apply_button
        self.generation_limits_warning_label = warning_label
        dialog.show_all()
        if warning_label.get_text():
            warning_label.show()
        else:
            warning_label.hide()
    def on_generation_limits_dialog_response(
        self, dialog: Any, response: int
    ) -> None:
        if dialog is not self.generation_limits_dialog:
            return
        if response == GENERATION_LIMITS_RESET_RESPONSE:
            for (group_key, key), spin in self.generation_limits_spins.items():
                default = GENERATION_LIMIT_DEFAULTS[group_key]()[key]
                spin.set_value(float(default))
            dialog.show()
            return
        if response != Gtk.ResponseType.APPLY:
            self._close_generation_limits_dialog()
            return

        language = self.generation_limits_language
        config = self._dictionary_config_for(language)
        engine = self._dictionary_engine_for(language, config)
        if self._pre_generation_running(engine):
            apply_button = self.generation_limits_apply_button
            if apply_button is not None:
                apply_button.set_sensitive(False)
            warning = self.generation_limits_warning_label
            if warning is not None:
                warning.set_text(
                    "Pre-generation is running. Cancel it in the Prediction "
                    "tab before applying new limits."
                )
                warning.show()
            return

        new_config = normalize_dictionary_config(config)
        for (group_key, key), spin in self.generation_limits_spins.items():
            new_config[group_key][key] = int(round(spin.get_value()))
        self._close_generation_limits_dialog()
        self._apply_dictionary_config(language, new_config)
    def _apply_dictionary_config(
        self, language: str, config: Mapping[str, Any]
    ) -> None:
        normalized = normalize_dictionary_config(config)
        settings = self.host.dictionary_settings
        if not isinstance(settings, dict):
            settings = {}
            self.host.dictionary_settings = settings
        settings[language] = normalized
        dictionaries = self.host.dictionaries
        if dictionaries is not None:
            dictionaries.invalidate(language)
        if language == self.host.language:
            self.host.suggestions_ui.set_language(language, preload=True)
        self.host.settings_io.save_settings()
        self.update_dictionary_controls()
    def _update_dictionary_selector_controls(self, config: Mapping[str, Any]) -> None:
        source_combo = self.settings_dictionary_source_combo
        generation_combo = self.settings_dictionary_generation_combo
        limit_spin = self.settings_dictionary_limit_spin
        limit_enabled = (
            config["generation"] == DICTIONARY_GENERATION_PRE_GENERATE
        )
        self._syncing_dictionary_controls = True
        try:
            source_combo.set_active_id(config["source"])
            generation_combo.set_active_id(config["generation"])
            if limit_spin is not None:
                limit_spin.set_value(
                    config["pre_generate_limit"] / 1000.0
                )
                limit_spin.set_sensitive(limit_enabled)
            limit_label = self.settings_dictionary_limit_label
            if limit_label is not None:
                limit_label.set_sensitive(limit_enabled)
            limit_unit = self.settings_dictionary_limit_unit
            if limit_unit is not None:
                limit_unit.set_sensitive(limit_enabled)
        finally:
            self._syncing_dictionary_controls = False

    def _update_dictionary_path_controls(self, config: Mapping[str, Any]) -> None:
        path_label = self.settings_dictionary_path_label
        choose_button = self.settings_dictionary_choose_button
        if path_label is not None:
            if config["source"] == DICTIONARY_SOURCE_CUSTOM:
                display_path = config.get("dic_path") or (
                    "No custom .dic file selected"
                )
                path_label.set_text(os.path.basename(display_path))
                path_label.set_tooltip_text(display_path)
            else:
                path_label.set_text("System search paths")
                path_label.set_tooltip_text(
                    "Search the standard Hunspell dictionary locations."
                )
        if choose_button is not None:
            choose_button.set_sensitive(
                config["source"] == DICTIONARY_SOURCE_CUSTOM
            )

    def _update_dictionary_generation_hint(self, config: Mapping[str, Any]) -> None:
        generation = config["generation"]
        if generation == DICTIONARY_GENERATION_NEVER:
            hint = (
                "Only base dictionary words are used. No affixed forms are "
                "generated."
            )
        elif generation == DICTIONARY_GENERATION_PRE_GENERATE:
            hint = (
                "Affixed forms are generated only when you press Generate. "
                "The ready cache is loaded on later starts; until then, or "
                "if generation fails, On demand is used."
            )
        else:
            hint = (
                "Affixed forms are derived while swiping. Low memory use, "
                "with some CPU cost per swipe."
            )
        hint_label = self.settings_dictionary_generation_hint
        if hint_label is not None:
            hint_label.set_text(hint)

    def _update_dictionary_form_controls(self, config: Mapping[str, Any]) -> None:
        forms_enabled = (
            config["generation"] != DICTIONARY_GENERATION_NEVER
        )
        forms = config["forms"]
        self._syncing_dictionary_controls = True
        try:
            for key, check in self.settings_dictionary_form_checks.items():
                check.set_active(bool(forms.get(key, True)))
                check.set_sensitive(forms_enabled)
            suffix_chains_check = self.settings_dictionary_form_checks.get(
                "suffix_chains"
            )
            if suffix_chains_check is not None:
                suffix_chains_check.set_sensitive(
                    forms_enabled and bool(forms.get("suffixes", True))
                )
            cross_check = self.settings_dictionary_form_checks.get(
                "cross_product"
            )
            if cross_check is not None:
                cross_check.set_sensitive(
                    forms_enabled
                    and bool(forms.get("prefixes", True))
                    and bool(forms.get("suffixes", True))
                )
            frame = self.settings_dictionary_forms_frame
            if frame is not None:
                frame.set_sensitive(forms_enabled)
        finally:
            self._syncing_dictionary_controls = False

    def update_dictionary_controls(self) -> None:
        source_combo = self.settings_dictionary_source_combo
        generation_combo = self.settings_dictionary_generation_combo
        if source_combo is None or generation_combo is None:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        self._update_dictionary_selector_controls(config)
        self._update_dictionary_path_controls(config)
        self._update_dictionary_generation_hint(config)
        self._update_dictionary_form_controls(config)
        status_label = self.settings_dictionary_status_label
        if status_label is not None:
            status_text = self._dictionary_status_text(language, config)
            status_label.set_text(status_text)
            status_label.set_tooltip_text(status_text)
        self._update_dictionary_action_button(language, config)
        self._ensure_dictionary_progress_poll(
            self._refresh_dictionary_progress(language, config)
        )


    def on_settings_dictionary_generate_clicked(
        self, widget: Any
    ) -> None:
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        engine = self._dictionary_engine_for(language, config, create=True)
        if engine is None:
            return
        if self._pre_generation_running(engine):
            if engine.cancel_pre_generation():
                engine.pre_generate_progress = None
        else:
            if config["generation"] != DICTIONARY_GENERATION_PRE_GENERATE:
                return
            engine.start_pre_generation()
        self.update_dictionary_controls()
    def on_settings_dictionary_progress_cancel_clicked(
        self, widget: Any
    ) -> None:
        self.on_settings_dictionary_generate_clicked(widget)
    def _ensure_dictionary_progress_poll(self, visible: bool) -> None:
        if visible:
            if self._dictionary_progress_source is None:
                self._dictionary_progress_source = GLib.timeout_add(
                    250,
                    self._on_dictionary_progress_tick,
                )
        elif self._dictionary_progress_source is not None:
            GLib.source_remove(self._dictionary_progress_source)
            self._dictionary_progress_source = None
    def _on_dictionary_progress_tick(self) -> bool:
        self._dictionary_progress_source = None
        if self.settings_dialog is None:
            return False
        self.update_dictionary_controls()
        return False
    @staticmethod
    def _progress_fraction(progress: Mapping[str, Any]) -> float:
        fraction = progress.get("fraction", 0.0)
        try:
            return max(0.0, min(1.0, float(fraction)))
        except (TypeError, ValueError):
            return 0.0

    def _update_progress_bar(
        self, fraction: float, preparing: bool
    ) -> None:
        bar = self.settings_dictionary_progress_bar
        if bar is None:
            return
        bar.set_fraction(fraction)
        if preparing:
            bar.set_text("Preparing…")
        else:
            bar.set_text(f"{int(round(fraction * 100))}%")
        bar.show()

    def _update_progress_label(self, text: str) -> None:
        label = self.settings_dictionary_progress_label
        if label is None:
            return
        label.set_text(text)
        label.show()

    @staticmethod
    def _progress_remaining_text(eta: Any) -> str:
        if not isinstance(eta, (int, float)):
            return "estimating remaining time…"
        if eta < 1:
            return "almost done"
        if eta < 60:
            return f"about {eta:.0f} s remaining"
        return f"about {eta / 60:.1f} min remaining"

    def _refresh_dictionary_progress(
        self,
        language: str | None = None,
        config: Mapping[str, Any] | None = None,
    ) -> bool:
        box = self.settings_dictionary_progress_box
        if box is None:
            return False
        if language is None:
            language = self._selected_dictionary_language()
        if config is None:
            config = self._dictionary_config_for(language)
        engine = self._dictionary_engine_for(language, config)
        if not (
            config["generation"]
            == DICTIONARY_GENERATION_PRE_GENERATE
            and self._pre_generation_running(engine)
        ):
            box.hide()
            return False
        progress = engine.pre_generate_progress
        preparing = not isinstance(progress, dict)
        if preparing:
            progress = {}
        fraction = self._progress_fraction(progress)
        self._update_progress_bar(fraction, preparing)
        if preparing:
            self._update_progress_label("Preparing pre-generation…")
            box.show()
            return True
        processed = int(progress.get("processed", 0))
        total = int(progress.get("total", 0))
        words = int(progress.get("words", 0))
        remaining = self._progress_remaining_text(progress.get("eta"))
        self._update_progress_label(
            "Generating inflected forms: "
            f"{processed} / {total} stems, {words} words — {remaining}"
        )
        box.show()
        return True

    def sync_dictionary_controls(self) -> None:
        if self.settings_dictionary_language_combo is None:
            return
        current = self._selected_dictionary_language()
        combo = self.settings_dictionary_language_combo
        if not combo.get_active_id():
            if current == self.host.language:
                self.populate_dictionary_language_combo(combo)
        self.update_dictionary_controls()

    def on_settings_dictionary_language_changed(
        self, combo: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        self.update_dictionary_controls()
    def on_settings_dictionary_source_changed(
        self, combo: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        source = combo.get_active_id()
        if not source:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["source"] = source
        self._apply_dictionary_config(language, config)
    def choose_dictionary_file(self) -> str | None:
        dialog = Gtk.FileChooserNative.new(
            "Choose Hunspell dictionary",
            self.settings_dialog,
            Gtk.FileChooserAction.OPEN,
            "_Open",
            "_Cancel",
        )
        dictionary_filter = Gtk.FileFilter()
        dictionary_filter.set_name("Hunspell dictionary (*.dic)")
        dictionary_filter.add_pattern("*.dic")
        dialog.add_filter(dictionary_filter)
        all_filter = Gtk.FileFilter()
        all_filter.set_name("All files")
        all_filter.add_pattern("*")
        dialog.add_filter(all_filter)
        response = dialog.run()
        path = (
            dialog.get_filename()
            if response == Gtk.ResponseType.ACCEPT
            else None
        )
        dialog.destroy()
        return path
    def on_settings_dictionary_choose_clicked(
        self, widget: Any
    ) -> None:
        path = self.choose_dictionary_file()
        if not path:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["source"] = DICTIONARY_SOURCE_CUSTOM
        config["dic_path"] = path
        stem, _extension = os.path.splitext(path)
        affix_path = stem + ".aff"
        config["aff_path"] = (
            affix_path if os.path.isfile(affix_path) else ""
        )
        self._apply_dictionary_config(language, config)
    def on_settings_dictionary_generation_changed(
        self, combo: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        generation = combo.get_active_id()
        if not generation:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["generation"] = generation
        self._apply_dictionary_config(language, config)
    def on_settings_dictionary_form_toggled(
        self, check: Any, form_key: str
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["forms"][form_key] = bool(check.get_active())
        self._apply_dictionary_config(language, config)
    def on_settings_dictionary_limit_changed(
        self, spin: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["pre_generate_limit"] = clamp_pre_generate_limit(
            round(spin.get_value() * 1000)
        )
        self._apply_dictionary_config(language, config)
    @staticmethod
    def _pre_generation_status_suffix(
        engine: Any, config: Mapping[str, Any]
    ) -> str:
        pregen_status = engine.pre_generate_status
        if pregen_status == "complete":
            if engine.pre_generate_from_cache:
                return " (pre-generated, cached)"
            return " (pre-generated)"
        if pregen_status == "missing":
            return (
                " (pre-generated cache missing; using on demand — "
                "press Generate)"
            )
        if pregen_status == "running":
            return " (generating pre-generated forms…)"
        if pregen_status == "limit":
            return (
                " (pre-generation limit "
                f"{config['pre_generate_limit']} words; using on "
                "demand, no cache)"
            )
        if pregen_status == "cancelled":
            return " (pre-generation cancelled; using on demand, no cache)"
        if pregen_status == "failed":
            detail = engine.pre_generate_error
            if detail:
                return (
                    f" (pre-generation failed: {detail}; "
                    "using on demand, no cache)"
                )
            return " (pre-generation failed; using on demand, no cache)"
        if pregen_status == "no_affix":
            return " (no affix generation)"
        if config["generation"] == DICTIONARY_GENERATION_NEVER:
            return " (affix generation disabled)"
        if not engine.affix_available:
            return " (no affix rules)"
        return ""

    def _engine_dictionary_status(
        self, engine: Any, config: Mapping[str, Any]
    ) -> str:
        if not engine.loaded:
            return "Loading dictionary…"
        if not engine.dictionary_path:
            if config["source"] == DICTIONARY_SOURCE_CUSTOM:
                return "Custom dictionary file not found."
            return "No Hunspell dictionary found for this language."
        name = os.path.basename(engine.dictionary_path)
        message = f"{name} — {len(engine.words)} words"
        return message + self._pre_generation_status_suffix(engine, config)

    @staticmethod
    def _fallback_dictionary_status(
        language: str, config: Mapping[str, Any]
    ) -> str:
        if config["source"] == DICTIONARY_SOURCE_CUSTOM:
            path = config.get("dic_path")
            if not path:
                return "No custom .dic file selected."
            if not os.path.isfile(path):
                return f"Custom dictionary not found: {path}"
            return (
                f"{os.path.basename(path)} will load when {language} is "
                "active."
            )
        return (
            "Automatic system dictionary will load when this language is "
            "active."
        )

    def _dictionary_status_text(
        self, language: str, config: Mapping[str, Any]
    ) -> str:
        engine = self._dictionary_engine_for(language, config)
        if engine is not None and engine.language == language:
            return self._engine_dictionary_status(engine, config)
        return self._fallback_dictionary_status(language, config)


