"""Settings dialog prediction page builder."""

from __future__ import annotations

from ...dictionary.dictionaries import (
    DICTIONARY_GENERATION_NEVER,
    DICTIONARY_GENERATION_ON_DEMAND,
    DICTIONARY_GENERATION_PRE_GENERATE,
    DICTIONARY_SOURCE_AUTO,
    DICTIONARY_SOURCE_CUSTOM,
    PRE_GENERATE_MIN_LIMIT,
    PRE_GENERATE_SPINBOX_MAX_THOUSANDS,
)
from ...gesture_algorithms import algorithm_specs
from ...gtk import Gtk, Pango
from ..ui_availability import (
    VISUAL_FEEDBACK_TOOLTIP,
    VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP,
)


class PredictionPageMixin:
    """Page-building methods for the settings dialog."""

    def _build_prediction_page(self):
        prediction_page = self.create_settings_page()

        prediction_check = Gtk.CheckButton(label="Text Prediction")
        prediction_check.set_active(
            self.host.suggestions_ui.text_prediction_enabled
        )
        prediction_check.connect(
            "toggled", self.on_settings_prediction_toggled
        )
        prediction_page.attach(prediction_check, 0, 0, 2, 1)
        self.settings_prediction_check = prediction_check

        gesture_check = Gtk.CheckButton(label="Touch Typing")
        gesture_check.set_active(self.host.input.gesture_enabled)
        gesture_check.connect("toggled", self.on_settings_gesture_toggled)
        prediction_page.attach(gesture_check, 0, 1, 2, 1)
        self.settings_gesture_check = gesture_check

        visual_feedback_check = Gtk.CheckButton(label="Visual Feedback")
        visual_feedback_check.set_active(
            self.host.input.gesture_visual_feedback_enabled
        )
        visual_feedback_check.set_sensitive(
            self.host.input.gesture_enabled
        )
        visual_feedback_check.set_tooltip_text(
            VISUAL_FEEDBACK_TOOLTIP
            if self.host.input.gesture_enabled
            else VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP
        )
        visual_feedback_check.connect(
            "toggled", self.on_settings_visual_feedback_toggled
        )
        prediction_page.attach(visual_feedback_check, 0, 2, 2, 1)
        self.settings_visual_feedback_check = visual_feedback_check

        gesture_algorithm_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8
        )
        gesture_algorithm_label = Gtk.Label(
            label="Gesture Algorithm", xalign=0
        )
        gesture_algorithm_box.pack_start(
            gesture_algorithm_label, False, False, 0
        )
        gesture_algorithm_combo = Gtk.ComboBoxText()
        for spec in algorithm_specs():
            gesture_algorithm_combo.append(spec.id, spec.display_name)
        gesture_algorithm_combo.set_active_id(
            self.host.input.gesture_algorithm_id
        )
        gesture_algorithm_combo.connect(
            "changed", self.on_settings_gesture_algorithm_changed
        )
        gesture_algorithm_box.pack_start(
            gesture_algorithm_combo, True, True, 0
        )
        prediction_page.attach(gesture_algorithm_box, 0, 3, 2, 1)
        self.settings_gesture_algorithm_label = gesture_algorithm_label
        self.settings_gesture_algorithm_combo = gesture_algorithm_combo
        self.update_gesture_algorithm_controls()

        dictionary_header = Gtk.Label(label="Dictionary", xalign=0)
        dictionary_header.set_margin_top(8)
        prediction_page.attach(dictionary_header, 0, 4, 2, 1)

        dictionary_language_label = Gtk.Label(
            label="Language", xalign=0
        )
        dictionary_language_combo = Gtk.ComboBoxText()
        self.populate_dictionary_language_combo(
            dictionary_language_combo
        )
        dictionary_language_combo.connect(
            "changed",
            self.on_settings_dictionary_language_changed,
        )
        prediction_page.attach(dictionary_language_label, 0, 5, 1, 1)
        prediction_page.attach(dictionary_language_combo, 1, 5, 1, 1)
        self.settings_dictionary_language_combo = (
            dictionary_language_combo
        )

        dictionary_source_label = Gtk.Label(
            label="Source", xalign=0
        )
        dictionary_source_combo = Gtk.ComboBoxText()
        dictionary_source_combo.append(
            DICTIONARY_SOURCE_AUTO, "Automatic (system Hunspell)"
        )
        dictionary_source_combo.append(
            DICTIONARY_SOURCE_CUSTOM, "Custom Hunspell file"
        )
        dictionary_source_combo.connect(
            "changed",
            self.on_settings_dictionary_source_changed,
        )
        prediction_page.attach(dictionary_source_label, 0, 6, 1, 1)
        prediction_page.attach(dictionary_source_combo, 1, 6, 1, 1)
        self.settings_dictionary_source_combo = dictionary_source_combo

        dictionary_path_label_title = Gtk.Label(
            label="Dictionary file", xalign=0
        )
        dictionary_path_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        dictionary_path_label = Gtk.Label(
            label="", xalign=0, hexpand=True
        )
        dictionary_path_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        dictionary_path_label.set_selectable(False)
        dictionary_choose_button = Gtk.Button(label="Choose…")
        dictionary_choose_button.connect(
            "clicked", self.on_settings_dictionary_choose_clicked
        )
        dictionary_path_box.pack_start(
            dictionary_path_label, True, True, 0
        )
        dictionary_path_box.pack_start(
            dictionary_choose_button, False, False, 0
        )
        prediction_page.attach(
            dictionary_path_label_title, 0, 7, 1, 1
        )
        prediction_page.attach(dictionary_path_box, 1, 7, 1, 1)
        self.settings_dictionary_path_label = dictionary_path_label
        self.settings_dictionary_choose_button = (
            dictionary_choose_button
        )

        dictionary_status_label = Gtk.Label(
            label="", xalign=0, wrap=True
        )
        dictionary_status_label.set_max_width_chars(48)
        prediction_page.attach(
            dictionary_status_label, 0, 8, 2, 1
        )
        self.settings_dictionary_status_label = dictionary_status_label

        dictionary_generation_label = Gtk.Label(
            label="Inflected forms", xalign=0
        )
        dictionary_generation_combo = Gtk.ComboBoxText()
        dictionary_generation_combo.append(
            DICTIONARY_GENERATION_NEVER, "Never (base words only)"
        )
        dictionary_generation_combo.append(
            DICTIONARY_GENERATION_ON_DEMAND, "On demand"
        )
        dictionary_generation_combo.append(
            DICTIONARY_GENERATION_PRE_GENERATE, "Pre-generate"
        )
        dictionary_generation_combo.connect(
            "changed",
            self.on_settings_dictionary_generation_changed,
        )
        prediction_page.attach(
            dictionary_generation_label, 0, 9, 1, 1
        )
        prediction_page.attach(
            dictionary_generation_combo, 1, 9, 1, 1
        )
        self.settings_dictionary_generation_combo = (
            dictionary_generation_combo
        )

        dictionary_generation_hint = Gtk.Label(
            label="", xalign=0, wrap=True
        )
        dictionary_generation_hint.set_max_width_chars(48)
        prediction_page.attach(
            dictionary_generation_hint, 0, 10, 2, 1
        )
        self.settings_dictionary_generation_hint = (
            dictionary_generation_hint
        )

        dictionary_limit_label = Gtk.Label(
            label="Pre-generation limit", xalign=0
        )
        dictionary_limit_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        dictionary_limit_spin = Gtk.SpinButton.new_with_range(
            PRE_GENERATE_MIN_LIMIT / 1000.0,
            float(PRE_GENERATE_SPINBOX_MAX_THOUSANDS),
            10.0,
        )
        dictionary_limit_spin.set_numeric(True)
        dictionary_limit_spin.set_digits(0)
        dictionary_limit_spin.set_tooltip_text(
            "Maximum number of generated words, in thousands. If exceeded, "
            "Viboard falls back to On demand and does not write a cache. "
            "Larger limits use more memory and disk space."
        )
        dictionary_limit_spin.connect(
            "value-changed",
            self.on_settings_dictionary_limit_changed,
        )
        dictionary_limit_box.pack_start(
            dictionary_limit_spin, False, False, 0
        )
        dictionary_limit_unit = Gtk.Label(label="×1000 words")
        dictionary_limit_box.pack_start(
            dictionary_limit_unit, False, False, 0
        )
        dictionary_advanced_limits_button = Gtk.Button(
            label="Advanced limits…"
        )
        dictionary_advanced_limits_button.set_tooltip_text(
            "View and edit generation limits and their implications for "
            "the selected language."
        )
        dictionary_advanced_limits_button.connect(
            "clicked",
            self.on_settings_dictionary_advanced_limits_clicked,
        )
        dictionary_limit_box.pack_start(
            dictionary_advanced_limits_button, False, False, 0
        )
        prediction_page.attach(
            dictionary_limit_label, 0, 11, 1, 1
        )
        prediction_page.attach(
            dictionary_limit_box, 1, 11, 1, 1
        )
        self.settings_dictionary_limit_label = dictionary_limit_label
        self.settings_dictionary_limit_box = dictionary_limit_box
        self.settings_dictionary_limit_unit = dictionary_limit_unit
        self.settings_dictionary_limit_spin = dictionary_limit_spin
        self.settings_dictionary_advanced_limits_button = (
            dictionary_advanced_limits_button
        )

        dictionary_forms_frame = Gtk.Frame(label="Generated forms")
        dictionary_forms_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        dictionary_forms_box.set_border_width(6)
        form_check_options = (
            ("prefixes", "Prefixes (PFX)"),
            ("suffixes", "Suffixes (SFX)"),
            (
                "suffix_chains",
                "Multiple suffixes (continuation chains)",
            ),
            (
                "cross_product",
                "Prefix + suffix combinations",
            ),
        )
        for form_key, form_label in form_check_options:
            form_check = Gtk.CheckButton(label=form_label)
            form_check.connect(
                "toggled",
                self.on_settings_dictionary_form_toggled,
                form_key,
            )
            dictionary_forms_box.pack_start(
                form_check, False, False, 0
            )
            self.settings_dictionary_form_checks[form_key] = form_check
        dictionary_forms_frame.add(dictionary_forms_box)
        prediction_page.attach(
            dictionary_forms_frame, 0, 12, 2, 1
        )
        self.settings_dictionary_forms_frame = dictionary_forms_frame

        dictionary_progress_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=2
        )
        dictionary_progress_box.set_no_show_all(True)
        dictionary_progress_bar = Gtk.ProgressBar()
        dictionary_progress_bar.set_show_text(True)
        dictionary_progress_bar.set_hexpand(True)
        dictionary_progress_label = Gtk.Label(
            label="", xalign=0, wrap=True
        )
        dictionary_progress_label.set_max_width_chars(48)
        dictionary_progress_box.pack_start(
            dictionary_progress_bar, False, False, 0
        )
        dictionary_progress_box.pack_start(
            dictionary_progress_label, False, False, 0
        )
        prediction_page.attach(
            dictionary_progress_box, 0, 13, 2, 1
        )
        self.settings_dictionary_progress_box = (
            dictionary_progress_box
        )
        self.settings_dictionary_progress_bar = (
            dictionary_progress_bar
        )
        self.settings_dictionary_progress_label = (
            dictionary_progress_label
        )

        dictionary_generate_button = Gtk.Button(label="Generate")
        dictionary_generate_button.connect(
            "clicked",
            self.on_settings_dictionary_generate_clicked,
        )
        prediction_page.attach(
            dictionary_generate_button, 0, 14, 2, 1
        )
        self.settings_dictionary_generate_button = (
            dictionary_generate_button
        )
        # Compatibility alias for the always-visible Generate/Cancel action.
        self.settings_dictionary_progress_cancel_button = (
            dictionary_generate_button
        )
        self.update_dictionary_controls()
        return prediction_page
