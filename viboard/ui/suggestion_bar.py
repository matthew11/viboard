"""Suggestion strip UI and current-word tracking."""

from __future__ import annotations

import math
from typing import Any

from ..constants import (
    COMMAND_MODIFIER_KEYS,
    SUGGESTION_LIMIT,
    SUGGESTION_MAX_LIMIT,
)
from ..context import ControllerBase, SuggestionHost
from ..dictionary.dictionaries import DICTIONARY_GENERATION_PRE_GENERATE
from ..gtk import GLib, Gtk, Pango
from ..text_context import (
    TextContext,
    TrackedTextContext,
    is_soft_separator_text,
    is_word_text,
)
from .widgets import ShrinkableLabel, SuggestionHeightSpacer

# Give the spinner one frame before the loader thread starts competing for the
# GIL. Without this delay the dictionary can finish before the first paint.
DICTIONARY_LOAD_START_DELAY_MS = 100


def _suggestion_row_width(
    text_widths,
    count,
    button_chrome,
    min_button_width,
    spacing,
):
    width = 0
    for index in range(count):
        text_width = max(0, int(text_widths[index]))
        width += max(min_button_width, text_width + button_chrome)
    return width + max(0, count - 1) * spacing


def fit_suggestion_layout(
    text_widths,
    available_width,
    preferred_font_size,
    min_font_size,
    button_chrome,
    spacing,
    normal_count=SUGGESTION_LIMIT,
    min_button_width=None,
    measure_text_widths=None,
):
    """Choose a ranked prefix of suggestions and one uniform font size.

    The engine's ranking is never changed: only trailing suggestions are
    dropped. Up to ``normal_count`` boxes the text shrinks down to
    ``min_font_size`` before a box is removed. Boxes beyond ``normal_count``
    are shown only when they fit at the preferred font size without any
    shrinking. If even a single suggestion does not fit at the minimum size
    it is still shown and the label falls back to start ellipsis.

    ``measure_text_widths`` can supply exact Pango measurements for a given
    font size; without it widths are scaled linearly from ``text_widths``.
    """
    if not text_widths or available_width <= 0:
        return 0, preferred_font_size

    preferred = max(1, int(preferred_font_size))
    minimum = min(preferred, max(1, int(min_font_size)))
    chrome = max(0, int(button_chrome))
    gap = max(0, int(spacing))
    floor_width = (
        chrome
        if min_button_width is None
        else max(chrome, int(min_button_width))
    )
    upper_count = len(text_widths)
    normal = min(upper_count, max(1, int(normal_count)))
    widths_cache = {}

    def row_width(count, font_size):
        if font_size not in widths_cache:
            if measure_text_widths is None:
                widths_cache[font_size] = [
                    max(0, int(width)) * font_size // preferred
                    for width in text_widths
                ]
            else:
                widths_cache[font_size] = [
                    max(0, int(width))
                    for width in measure_text_widths(font_size)
                ]
        return _suggestion_row_width(
            widths_cache[font_size],
            count,
            chrome,
            floor_width,
            gap,
        )

    for count in range(upper_count, normal, -1):
        if row_width(count, preferred) <= available_width:
            return count, preferred

    for count in range(normal, 0, -1):
        if row_width(count, minimum) > available_width:
            continue
        if row_width(count, preferred) <= available_width:
            return count, preferred
        low, high = minimum, preferred
        while low < high:
            middle = (low + high + 1) // 2
            if row_width(count, middle) <= available_width:
                low = middle
            else:
                high = middle - 1
        return count, low

    return 1, minimum


class SuggestionBarController(ControllerBase[SuggestionHost]):
    """Suggestion buttons, sizing, visibility and word tracking."""

    def __init__(self, host):
        super().__init__(host)
        self.text_prediction_enabled = True
        self.text_context: TextContext = TrackedTextContext()
        self.suggestion_engine = None
        self.suggestion_buttons = []
        self.suggestion_undo_button = None
        self.suggestion_override = None
        self.suggestion_revealer = None
        self.suggestion_bar = None
        self.suggestion_list_box = None
        self.suggestion_spinner = None
        self.suggestion_height_spacer = None
        self.suggestion_font_size = host.BASE_SUGGESTION_FONT_SIZE
        self.suggestion_bar_height = 0
        self._last_suggestion_scale = None
        self._suggestion_refresh_pending = False
        self._suggestion_scale_update_pending = False
        self._suggestion_layout_update_pending = False
        self._suggestion_texts = []
        self._visible_suggestion_count = 0
        self._last_suggestion_layout = None
        self._last_suggestion_width = None
        self._suggestion_completion_undo = None
        self._dictionary_loading = False
        self._suggestions_unavailable = False
        self._dictionary_listener_engine = None
        self._pregen_listener_engine = None
        self._preload_scheduled = False
        self._load_start_source_id = None
        self._load_poll_source_id = None
        self._disposed = False

    def create_suggestion_buttons(self):
        list_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        list_box.set_hexpand(True)
        self.suggestion_bar.pack_start(list_box, True, True, 0)
        self.suggestion_list_box = list_box

        self.suggestion_height_spacer = SuggestionHeightSpacer()
        list_box.pack_start(
            self.suggestion_height_spacer, False, False, 0
        )
        self.suggestion_spinner = Gtk.Spinner()
        self.suggestion_spinner.set_no_show_all(True)
        self.suggestion_spinner.set_halign(Gtk.Align.CENTER)
        self.suggestion_spinner.set_valign(Gtk.Align.CENTER)
        self.suggestion_spinner.set_hexpand(True)
        list_box.pack_start(
            self.suggestion_spinner, True, True, 0
        )
        self.suggestion_spinner.hide()
        for _ in range(SUGGESTION_MAX_LIMIT):
            button = Gtk.Button()
            button.set_name("suggestion-button")
            label = ShrinkableLabel(label=" ")
            self.host.make_shrinkable(label)
            button.add(label)
            button.set_sensitive(False)
            button.connect("clicked", self.on_suggestion_clicked)
            self.host.make_shrinkable(button)
            # The typed prefix is common to prediction candidates, so keep the
            # distinguishing end of a word if ellipsis is unavoidable.
            label.set_ellipsize(Pango.EllipsizeMode.START)
            list_box.pack_start(button, True, True, 0)
            self.suggestion_buttons.append(button)
        list_box.connect("size-allocate", self.on_suggestion_list_size_allocate)

        undo_button = Gtk.Button(label="↶")
        undo_button.set_name("suggestion-button")
        undo_button.set_no_show_all(True)
        undo_button.get_style_context().add_class("has-suggestion")
        undo_button.set_tooltip_text("Undo")
        accessible = undo_button.get_accessible()
        if accessible is not None:
            accessible.set_name("Undo")
        undo_button.connect("clicked", self.on_suggestion_undo_clicked)
        undo_button.set_halign(Gtk.Align.END)
        undo_button.set_valign(Gtk.Align.FILL)
        self.suggestion_bar.pack_end(undo_button, False, False, 0)
        undo_button.hide()
        self.suggestion_undo_button = undo_button

    def _has_undoable_action(self) -> bool:
        controller = self.host.input.gesture_controller
        if controller is not None and controller.has_committed_text():
            return True
        if self._suggestion_completion_undo is not None:
            return True
        return int(self.text_context.undo_character_count()) > 0

    def sync_suggestion_undo_button(self) -> None:
        button = self.suggestion_undo_button
        if button is None:
            return
        show = bool(self._suggestion_texts) or self._has_undoable_action()
        was_visible = button.get_visible()
        if show:
            button.show()
            button.set_sensitive(True)
            button.set_opacity(1.0)
            button.get_style_context().add_class("has-suggestion")
        else:
            button.hide()
        if was_visible != show:
            self.schedule_suggestion_layout_update()

    def on_suggestion_undo_clicked(self, widget: Any) -> None:
        controller = self.host.input.gesture_controller
        if controller is not None and controller.has_committed_text():
            if controller.undo_committed_gesture():
                self.sync_suggestion_undo_button()
            return
        if self._undo_suggestion_completion():
            self.sync_suggestion_undo_button()
            return
        if self._undo_typed_text():
            self.sync_suggestion_undo_button()

    def _undo_typed_text(self) -> bool:
        count = int(self.text_context.undo_character_count())
        if count <= 0:
            return False
        empty_modifiers = {
            modifier: False for modifier in self.host.input.modifiers
        }
        for _ in range(count):
            self.host.input.backend.emit_key(
                "Backspace", empty_modifiers
            )
        self.text_context.reset()
        self.update_suggestions()
        return True

    def _undo_suggestion_completion(self) -> bool:
        undo = self._suggestion_completion_undo
        if undo is None:
            return False
        prefix, inserted = undo
        self._suggestion_completion_undo = None
        empty_modifiers = {
            modifier: False for modifier in self.host.input.modifiers
        }
        for _ in inserted:
            self.host.input.backend.emit_key(
                "Backspace", empty_modifiers
            )
        self.current_word = prefix
        self.update_suggestions()
        return True

    def set_suggestion_button_label(self, button, text):
        child = button.get_child()
        if isinstance(child, ShrinkableLabel):
            child.set_text(text)
        else:
            button.set_label(text)

    def _suggestion_bar_allowed(self):
        return bool(
            self.text_prediction_enabled
            and not self._suggestions_unavailable
            and self.host.layouts.current_layout_error is None
        )

    def update_suggestion_bar_visibility(self):
        visible = self._suggestion_bar_allowed()
        self.suggestion_revealer.set_reveal_child(visible)
        if visible:
            self.suggestion_revealer.show()
            self.suggestion_bar.show_all()
        else:
            self.suggestion_revealer.hide()
        self._last_suggestion_scale = None
        self.suggestion_bar_height = 0
        self.update_suggestion_bar_scale()
        self.schedule_suggestion_bar_scale_update()
        self._apply_suggestion_display_state()
        self.sync_suggestion_undo_button()

    def set_text_prediction_enabled(self, enabled: bool) -> None:
        if self.host.lockscreen_mode:
            return
        enabled = bool(enabled)
        input_controller = self.host.input
        gesture_enabled = bool(input_controller.gesture_enabled)
        if enabled == self.text_prediction_enabled and (
            enabled or not gesture_enabled
        ):
            return

        self.text_prediction_enabled = enabled
        if not enabled and gesture_enabled:
            input_controller.disable_gesture_typing(
                sync_controls=False, save=False
            )
        self.text_context.reset()
        self.clear_suggestion_override(update=False)
        self.update_suggestion_bar_visibility()
        self.update_suggestions()
        self.refresh_dictionary_needs()
        self.host.tray.sync_tray_items()
        settings_ui = self.host.settings_ui
        if settings_ui is not None:
            sync_prediction = getattr(
                settings_ui, "sync_prediction_controls", None
            )
            if sync_prediction is not None:
                sync_prediction()
            sync_gesture = getattr(
                settings_ui, "sync_gesture_controls", None
            )
            if sync_gesture is not None:
                sync_gesture()
            sync_feedback = getattr(
                settings_ui, "sync_visual_feedback_controls", None
            )
            if sync_feedback is not None:
                sync_feedback()

        self.host.settings_io.save_settings()

    def schedule_preload(self) -> None:
        """Start loading after the window is visible, without blocking it."""
        if self._disposed or self._preload_scheduled:
            return
        self._preload_scheduled = True
        GLib.idle_add(self._preload_after_show, priority=GLib.PRIORITY_DEFAULT)

    def _preload_after_show(self) -> bool:
        self._preload_scheduled = False
        if not self._disposed and self._needs_dictionary():
            self.preload_suggestions()
        return False

    def preload_suggestions(self) -> bool:
        if self._disposed:
            return False
        if self.suggestion_engine is None:
            self.set_language(
                self.host.language or "en",
                preload=False,
            )
        if self.suggestion_engine is not None and self._needs_dictionary():
            self._start_dictionary_load(self.suggestion_engine)
        return False

    def set_language(self, language, system_codes=None, preload=True):
        """Switch the suggestion strip to the dictionary of ``language``."""
        if not language or self._disposed:
            return

        if system_codes is None:
            metadata = self.host.layouts.language_metadata
            system_codes = metadata.get(language, {}).get("system_codes", ())

        dictionary_settings = getattr(
            self.host, "dictionary_settings", {}
        )
        dictionary_config = (
            dictionary_settings.get(language)
            if isinstance(dictionary_settings, dict)
            else None
        )
        engine = self.host.dictionaries.get(
            language,
            system_codes,
            dictionary_config=dictionary_config,
        )
        if engine is self.suggestion_engine:
            if engine.loaded:
                if (
                    preload
                    and self._needs_dictionary()
                    and engine.load_error is not None
                ):
                    self._start_dictionary_load(engine, retry=True)
                else:
                    self._apply_dictionary_state(engine)
            elif preload and self._needs_dictionary():
                self.preload_suggestions()
            return

        self.suggestion_engine = engine
        self._attach_pre_generation_listener(engine)
        self._cancel_pending_load_start()
        self._dictionary_listener_engine = None
        self._dictionary_loading = False
        self._suggestions_unavailable = False
        self.text_context.reset()
        self.clear_suggestion_override(update=False)
        self._sync_gesture_engine(engine)
        self._hide_dictionary_warning(immediate=True)
        self.update_suggestion_bar_visibility()
        self.update_suggestions()
        if engine.loaded:
            self._apply_dictionary_state(engine)
        elif preload and self._needs_dictionary():
            self.preload_suggestions()

    def refresh_dictionary_needs(self) -> None:
        """React to text prediction / gesture typing being toggled."""
        if not self._needs_dictionary():
            self._dictionary_loading = False
            self._cancel_pending_load_start()
            self._hide_dictionary_warning(immediate=True)
            self.update_suggestion_bar_visibility()
            self.update_suggestions()
            return
        if self.suggestion_engine is not None and self.host.get_visible():
            self.preload_suggestions()

    def _cancel_pending_load_start(self) -> None:
        if self._load_start_source_id is not None:
            GLib.source_remove(self._load_start_source_id)
            self._load_start_source_id = None
        if self._load_poll_source_id is not None:
            GLib.source_remove(self._load_poll_source_id)
            self._load_poll_source_id = None

    def _start_dictionary_load(
        self, engine: Any, retry: bool = False
    ) -> None:
        if self._disposed or engine is not self.suggestion_engine:
            return
        if not self._needs_dictionary():
            self._apply_dictionary_state(engine)
            return

        if retry and not engine.retry():
            return
        if engine.loaded:
            self._apply_dictionary_state(engine)
            return

        self._dictionary_loading = True
        self._suggestions_unavailable = False
        self._hide_dictionary_warning(immediate=True)
        self.update_suggestion_bar_visibility()
        self.update_suggestions()
        self._sync_dictionary_settings_ui()

        if self._dictionary_listener_engine is not engine:
            self._dictionary_listener_engine = engine
            if engine.add_loaded_listener(
                self._on_dictionary_loaded_from_thread
            ):
                self._dictionary_listener_engine = None
                self._on_dictionary_loaded(engine)
                return
        if self._load_start_source_id is None:
            self._load_start_source_id = GLib.timeout_add(
                DICTIONARY_LOAD_START_DELAY_MS,
                self._start_engine_load,
                engine,
            )

    def _attach_pre_generation_listener(self, engine: Any) -> None:
        if engine is self._pregen_listener_engine:
            return
        self._pregen_listener_engine = engine
        engine.add_pre_generated_listener(
            self._on_pre_generation_changed_from_thread
        )

    def _on_pre_generation_changed_from_thread(self, engine: Any) -> None:
        GLib.idle_add(self._on_pre_generation_changed, engine)

    def _on_pre_generation_changed(self, engine: Any) -> bool:
        if (
            self._disposed
            or engine is not self.suggestion_engine
            or not engine.loaded
        ):
            return False
        self._apply_dictionary_state(engine)
        return False

    def _start_engine_load(self, engine: Any) -> int:
        self._load_start_source_id = None
        if self._disposed or engine is not self.suggestion_engine:
            return GLib.SOURCE_REMOVE
        if not engine.loaded:
            engine.start_loading()
            self._schedule_dictionary_poll(engine)
        return GLib.SOURCE_REMOVE

    def _schedule_dictionary_poll(self, engine: Any) -> None:
        if self._disposed or engine is not self.suggestion_engine:
            return
        if not hasattr(engine, "poll_loading"):
            return
        if self._load_poll_source_id is not None:
            return
        self._load_poll_source_id = GLib.idle_add(
            self._poll_dictionary_load, engine
        )

    def _poll_dictionary_load(self, engine: Any) -> bool:
        self._load_poll_source_id = None
        if (
            self._disposed
            or engine is not self.suggestion_engine
            or engine.loaded
        ):
            return False
        worked = engine.poll_loading(time_budget=0.004)
        if self._disposed or engine is not self.suggestion_engine:
            return False
        if not getattr(engine, "is_loading", False):
            return False
        if worked:
            self._load_poll_source_id = GLib.idle_add(
                self._poll_dictionary_load, engine
            )
        else:
            self._load_poll_source_id = GLib.timeout_add(
                8, self._poll_dictionary_load, engine
            )
        return False

    def _on_dictionary_loaded_from_thread(self, engine):
        GLib.idle_add(self._on_dictionary_loaded, engine)

    def _on_dictionary_loaded(self, engine: Any) -> bool:
        if self._disposed or engine is not self.suggestion_engine:
            return False
        if self._dictionary_listener_engine is engine:
            self._dictionary_listener_engine = None
        self._dictionary_loading = False
        self._apply_dictionary_state(engine)
        return False

    def _apply_dictionary_state(self, engine: Any) -> None:
        if self._disposed or engine is not self.suggestion_engine:
            return
        if not engine.loaded:
            return

        self._dictionary_loading = False
        if not self._needs_dictionary():
            self._suggestions_unavailable = False
            self._hide_dictionary_warning(immediate=True)
            self.update_suggestion_bar_visibility()
            self.update_suggestions()
            self._sync_dictionary_settings_ui()
            return

        if engine.words:
            self._suggestions_unavailable = False
            self.host.dictionaries.clear_dismissed_warning(engine.language)
            self._hide_dictionary_warning(immediate=True)
            self._show_pre_generation_warning(engine)
        else:
            self._suggestions_unavailable = True
            self._show_dictionary_warning(engine)
        self.update_suggestion_bar_visibility()
        self.update_suggestions()
        self._sync_dictionary_settings_ui()

    def _sync_dictionary_settings_ui(self) -> None:
        settings_ui = self.host.settings_ui
        if settings_ui is not None:
            settings_ui.sync_dictionary_controls()

    def _show_dictionary_warning(self, engine):
        error_kind = "missing" if engine.load_error == "missing" else "error"
        if self.host.dictionaries.warning_dismissed(
            engine.language, error_kind
        ):
            self._hide_dictionary_warning(immediate=True)
            return

        banner = self.host.dictionary_warning
        if banner is None:
            return

        label = self._language_label(engine.language)
        if error_kind == "missing":
            message = f"No Hunspell dictionary for {label}"
            detail = (
                f"Install the matching hunspell-{engine.language} package, "
                "then reselect the language or restart Viboard to enable "
                "suggestions and swipe typing."
            )
        else:
            message = f"Could not load the Hunspell dictionary for {label}"
            detail = engine.load_error or (
                "Check the dictionary package and try again."
            )

        banner.show_warning(
            message,
            detail=detail,
            dismissible=True,
            on_dismiss=lambda: self._dictionary_warning_dismissed(
                engine.language, error_kind
            ),
        )

    def _show_pre_generation_warning(self, engine: Any) -> None:
        if engine.generation_mode != DICTIONARY_GENERATION_PRE_GENERATE:
            return
        status = engine.pre_generate_status
        if status not in {
            "missing",
            "limit",
            "failed",
            "cancelled",
            "no_affix",
        }:
            return
        error_kind = f"pre_generate_{status}"
        if self.host.dictionaries.warning_dismissed(
            engine.language, error_kind
        ):
            self._hide_dictionary_warning(immediate=True)
            return
        banner = self.host.dictionary_warning
        if banner is None:
            return
        label = self._language_label(engine.language)
        reason = engine.pre_generate_error
        if status == "missing":
            message = (
                f"Pre-generated dictionary for {label} is not built yet"
            )
            detail = (
                "Open Settings → Prediction and press Generate to build "
                "it. On-demand inflected forms are used until then."
            )
        elif status == "limit":
            message = f"Pre-generation stopped for {label}"
            detail = (
                f"Reason: {reason or 'limit exceeded'}. Using On demand. "
                "Adjust the pre-generation limit or form options in "
                "Settings → Prediction, then press Generate."
            )
        elif status == "failed":
            message = f"Pre-generation failed for {label}"
            detail = (
                f"Reason: {reason or 'unknown error'}. Using On demand. "
                "Open Settings → Prediction and press Generate to retry."
            )
        elif status == "cancelled":
            message = f"Pre-generation cancelled for {label}"
            detail = (
                "Using On demand. Open Settings → Prediction and press "
                "Generate to try again."
            )
        else:
            message = f"Pre-generation unavailable for {label}"
            detail = (
                "No Hunspell affix data is available. Using base words; "
                "select another dictionary source in Settings → Prediction."
            )
        banner.show_warning(
            message,
            detail=detail,
            dismissible=True,
            on_dismiss=lambda: self._dictionary_warning_dismissed(
                engine.language, error_kind
            ),
        )

    def _dictionary_warning_dismissed(self, language, error_kind):
        self.host.dictionaries.dismiss_warning(language, error_kind)
        self._hide_dictionary_warning()

    def _hide_dictionary_warning(self, immediate=False):
        banner = self.host.dictionary_warning
        if banner is not None:
            banner.hide_warning(immediate=immediate)

    def _language_label(self, language):
        metadata = self.host.layouts.language_metadata
        return metadata.get(language, {}).get("label", language)

    def _apply_suggestion_display_state(self):
        loading = bool(
            self._dictionary_loading and self._suggestion_bar_allowed()
        )
        if self.suggestion_spinner is not None:
            if loading:
                self.suggestion_spinner.show()
                self.suggestion_spinner.start()
            else:
                self.suggestion_spinner.stop()
                self.suggestion_spinner.hide()
        visible_count = 0 if loading else self._visible_suggestion_count
        for index, button in enumerate(self.suggestion_buttons):
            if index < visible_count:
                button.show()
            else:
                button.hide()

    def _apply_suggestion_text_scale(self, scale):
        for button in self.suggestion_buttons:
            child = button.get_child()
            if isinstance(child, ShrinkableLabel):
                child.set_text_scale(scale)

    def _suggestion_button_metrics(self):
        """Return ``(text_chrome, minimum_button_width)`` from button CSS."""
        if not self.suggestion_buttons:
            return 0, 0
        context = self.suggestion_buttons[0].get_style_context()
        state = context.get_state()
        padding = context.get_padding(state)
        border = context.get_border(state)
        margin = context.get_margin(state)
        chrome = max(
            0,
            padding.left
            + padding.right
            + border.left
            + border.right
            + margin.left
            + margin.right,
        )
        try:
            css_min_width = max(0, int(context.get_property("min-width", state)))
        except (AttributeError, TypeError, ValueError):
            css_min_width = 0
        return chrome, chrome + css_min_width

    def _measure_suggestion_text_widths(self, texts, font_size=None):
        if not self.suggestion_buttons:
            return []
        child = self.suggestion_buttons[0].get_child()
        if not isinstance(child, ShrinkableLabel):
            return []
        if font_size is None:
            font_size = self.suggestion_font_size
        # Reserve a pixel per label for Pango rounding and CSS scaling so a
        # fitted label is never left a hair narrower than its natural width.
        return [
            child.measure_text_width(text, font_size) + 1
            for text in texts
        ]

    def _suggestion_available_width(self):
        list_box = self.suggestion_list_box
        if list_box is None:
            return 0
        width = int(list_box.get_allocated_width())
        if width <= 1:
            return 0
        spacing = max(0, int(list_box.get_spacing()))
        spacer_width = 0
        spacer = self.suggestion_height_spacer
        if spacer is not None:
            try:
                spacer_width = max(
                    0, int(spacer.get_preferred_width()[1])
                )
            except (AttributeError, TypeError, ValueError):
                spacer_width = 0
        # The always-visible height spacer adds one spacing gap before the
        # first suggestion button.
        return max(0, width - spacing - spacer_width)

    def _apply_suggestion_layout(self):
        if self._disposed:
            return False
        if self._dictionary_loading or not self._suggestion_bar_allowed():
            self._apply_suggestion_display_state()
            return False
        texts = list(self._suggestion_texts)
        preferred_font_size = self.suggestion_font_size
        if not texts:
            visible_count = 0
            font_size = preferred_font_size
        else:
            widths = self._measure_suggestion_text_widths(texts)
            spacing = 0
            if self.suggestion_list_box is not None:
                spacing = max(0, int(self.suggestion_list_box.get_spacing()))
            button_chrome, min_button_width = (
                self._suggestion_button_metrics()
            )
            min_font_size = max(
                self.host.MIN_SUGGESTION_FONT_SIZE,
                math.ceil(
                    preferred_font_size
                    * self.host.MIN_SUGGESTION_FONT_SCALE
                ),
            )
            visible_count, font_size = fit_suggestion_layout(
                widths,
                self._suggestion_available_width(),
                preferred_font_size,
                min_font_size,
                button_chrome,
                spacing,
                normal_count=SUGGESTION_LIMIT,
                min_button_width=min_button_width,
                measure_text_widths=lambda size: (
                    self._measure_suggestion_text_widths(texts, size)
                ),
            )
        state = (visible_count, font_size, tuple(texts))
        if state != self._last_suggestion_layout:
            self._last_suggestion_layout = state
            self._visible_suggestion_count = visible_count
            scale = font_size / max(1, preferred_font_size)
            self._apply_suggestion_text_scale(scale)
        self._apply_suggestion_display_state()
        return False

    def on_suggestion_list_size_allocate(self, widget, allocation):
        width = int(allocation.width)
        if width == self._last_suggestion_width:
            return
        self._last_suggestion_width = width
        self.schedule_suggestion_layout_update()

    def schedule_suggestion_layout_update(self):
        if (
            self._disposed
            or self._suggestion_layout_update_pending
            or self.suggestion_list_box is None
        ):
            return False
        self._suggestion_layout_update_pending = True
        GLib.idle_add(self._apply_scheduled_suggestion_layout_update)
        return True

    def _apply_scheduled_suggestion_layout_update(self):
        self._suggestion_layout_update_pending = False
        if not self._disposed:
            self._apply_suggestion_layout()
        return False

    def dispose(self):
        self._disposed = True
        self._dictionary_loading = False
        self._preload_scheduled = False
        self._dictionary_listener_engine = None
        self._cancel_pending_load_start()
        self._hide_dictionary_warning()
        if self.suggestion_spinner is not None:
            self.suggestion_spinner.stop()

    def _needs_dictionary(self) -> bool:
        # Text Prediction is the master switch for the dictionary. Touch
        # Typing is a sub-feature and can only be active while prediction is
        # enabled, so no dictionary needs to be loaded otherwise.
        return bool(self.text_prediction_enabled)

    def _sync_gesture_engine(self, engine: Any) -> None:
        gesture_controller = self.host.input.gesture_controller
        if gesture_controller is not None:
            gesture_controller.set_lexicon(engine)

    def compute_suggestion_bar_height(
        self, available, rows, margin, margin_bottom
    ):
        """Return the strip height for the space shared with the key grid.

        ``available`` is the total height of the key grid plus the suggestion
        strip. Deriving the target from that total, instead of from the grid
        allocation that the strip itself has already reduced, keeps the
        calculation independent of the height this method is about to
        request. Feeding the post-allocation height back in let the strip and
        the grid shrink and grow in response to each other during a resize.

        The strip should be one ``SUGGESTION_KEY_HEIGHT_GAP`` shorter than a
        key row, and its margins sit inside the revealer. With ``rows`` rows
        and ``key = grid / rows``::

            available = grid + strip + margins
            strip     = key - gap - margins

        Solving for ``strip`` gives the formula below.
        """
        rows = max(1, int(rows))
        gap = self.host.SUGGESTION_KEY_HEIGHT_GAP
        return max(
            1,
            int(
                round(
                    (available - gap * rows) / (rows + 1)
                    - margin
                    - margin_bottom
                )
            ),
        )

    def is_suggestion_strip_visible(self):
        if not self._suggestion_bar_allowed():
            return False
        return bool(
            self.suggestion_revealer is not None
            and self.suggestion_revealer.get_reveal_child()
        )

    def scale_metrics(self, scale):
        """Return the scaled suggestion spacing and vertical margins."""
        spacing = max(1, int(round(self.host.BASE_SUGGESTION_SPACING * scale)))
        margin = max(1, int(round(self.host.BASE_SUGGESTION_MARGIN * scale)))
        margin_bottom = max(
            0, int(round(self.host.BASE_SUGGESTION_MARGIN_BOTTOM * scale))
        )
        return spacing, margin, margin_bottom

    def prepare_for_window_height(self, available, scale):
        """Prepare the strip for a target grid+strip height.

        Returns a conservative upper bound for the revealer's natural height at
        the target size so the grid can be shrunk enough for the new window
        height.  The strip's own allocation is then refreshed after the resize.
        """
        if not self.is_suggestion_strip_visible():
            return 0
        spacing, margin, margin_bottom = self.scale_metrics(scale)
        rows = len(self.host.layouts.get_active_key_rows())
        bar_height = self.compute_suggestion_bar_height(
            available, rows, margin, margin_bottom
        )
        # Shrinking cannot increase layout scale or suggestion font size, so
        # the current button natural height is a safe upper bound for the
        # target strip's non-spacer content.
        button_height = 0
        for button in self.suggestion_buttons:
            if not button.get_visible():
                continue
            try:
                _minimum, natural = button.get_preferred_height()
                button_height = max(button_height, int(natural))
            except (AttributeError, TypeError, ValueError):
                continue
        spacer = self.suggestion_height_spacer
        if spacer is not None:
            spacer.set_target_height(bar_height)
        bar = self.suggestion_bar
        if bar is not None:
            bar.set_spacing(spacing)
            if self.suggestion_list_box is not None:
                self.suggestion_list_box.set_spacing(spacing)
            bar.set_margin_start(margin)
            bar.set_margin_end(0)
            bar.set_margin_top(margin)
            bar.set_margin_bottom(margin_bottom)
        revealer = self.suggestion_revealer
        if revealer is not None:
            revealer.queue_resize()
        self.schedule_suggestion_strip_refresh()
        return max(1, max(bar_height, button_height) + margin + margin_bottom)

    def update_suggestion_bar_scale(self):
        if not self.text_prediction_enabled:
            return False

        scale = self.host.grid_ui.get_layout_scale()
        spacing, margin, margin_bottom = self.scale_metrics(scale)

        grid = self.host.grid_ui.grid
        revealer = self.suggestion_revealer
        if grid is None or revealer is None:
            return False

        available = (
            grid.get_allocated_height() + revealer.get_allocated_height()
        )
        if available <= 1:
            return False

        bar_height = self.compute_suggestion_bar_height(
            available,
            len(self.host.layouts.get_active_key_rows()),
            margin,
            margin_bottom,
        )

        # Grow the font with the strip, but keep it at or below the key label
        # size so the suggestions never overpower the keyboard itself.
        fitted_font_size = max(
            self.host.MIN_SUGGESTION_FONT_SIZE,
            int(
                round(
                    self.host.BASE_SUGGESTION_FONT_SIZE
                    * bar_height
                    / self.host.BASE_SUGGESTION_HEIGHT
                )
            ),
        )
        max_font_size = min(
            self.host.grid_ui.key_font_size,
            int(
                round(
                    self.host.BASE_SUGGESTION_FONT_SIZE * self.host.MAX_LAYOUT_SCALE
                )
            ),
        )
        suggestion_font_size = min(fitted_font_size, max_font_size)

        scale_values = (
            suggestion_font_size,
            spacing,
            margin,
            margin_bottom,
        )
        style_changed = scale_values != self._last_suggestion_scale
        height_changed = (
            self.suggestion_bar_height == 0
            or abs(bar_height - self.suggestion_bar_height) >= 2
        )
        if not style_changed and not height_changed:
            return False

        self.suggestion_bar_height = bar_height
        spacer = self.suggestion_height_spacer
        if spacer is not None:
            spacer.set_target_height(bar_height)
            # GtkRevealer does not always invalidate its parent's size cache
            # when the child's natural size changes. Queue the refresh after
            # the current allocation cycle instead of changing sizes from
            # within it. Coalesce bursts so a resize only refreshes the strip
            # layout once per idle turn.
            self.schedule_suggestion_strip_refresh()
        self._last_suggestion_scale = scale_values
        self.suggestion_font_size = suggestion_font_size
        self.suggestion_bar.set_spacing(spacing)
        if self.suggestion_list_box is not None:
            self.suggestion_list_box.set_spacing(spacing)
        self.suggestion_bar.set_margin_start(margin)
        self.suggestion_bar.set_margin_end(0)
        self.suggestion_bar.set_margin_top(margin)
        self.suggestion_bar.set_margin_bottom(margin_bottom)

        if style_changed and not self.host.grid_ui._key_font_update_pending:
            self.host.theme.apply_css()
        self._last_suggestion_layout = None
        self.schedule_suggestion_layout_update()
        return False

    def schedule_suggestion_bar_scale_update(self):
        """Coalesce scale updates until the current allocation pass is done.

        ``update_suggestion_bar_scale`` reads the grid and revealer allocations
        together.  Calling it directly from ``configure-event`` or a child
        allocation callback can observe a mix of old and new allocations and
        compute a different strip height depending on the event ordering.
        """
        if self._suggestion_scale_update_pending:
            return False
        self._suggestion_scale_update_pending = True
        GLib.idle_add(self._apply_scheduled_suggestion_bar_update)
        return True

    def _apply_scheduled_suggestion_bar_update(self):
        self._suggestion_scale_update_pending = False
        if not self._disposed:
            self.update_suggestion_bar_scale()
        return False

    def schedule_suggestion_strip_refresh(self):
        if self._suggestion_refresh_pending:
            return
        self._suggestion_refresh_pending = True
        GLib.idle_add(self.refresh_suggestion_strip_layout)

    def refresh_suggestion_strip_layout(self):
        self._suggestion_refresh_pending = False
        content = self.host.get_child()
        if content is not None:
            content.queue_resize()
        return False

    @property
    def current_word(self) -> str:
        return self.text_context.word_before_cursor

    @current_word.setter
    def current_word(self, word: str) -> None:
        self.text_context.set_word(word)

    def set_text_context(self, context: TextContext) -> None:
        if context is self.text_context:
            return
        self.text_context = context
        self.suggestion_override = None
        self.update_suggestions()

    def update_suggestions(self):
        if not self.text_prediction_enabled:
            suggestions = []
        elif self.suggestion_override is not None:
            suggestions = self.suggestion_override
        elif (
            self._dictionary_loading
            or not self.current_word
            or self.suggestion_engine is None
        ):
            # Do not block the UI on a dictionary that is still loading.
            suggestions = []
        else:
            suggestions = self.suggestion_engine.get_suggestions(
                self.current_word,
                SUGGESTION_MAX_LIMIT,
            )
        suggestions = list(suggestions)[:SUGGESTION_MAX_LIMIT]
        display_texts = []
        for suggestion in suggestions:
            if self.suggestion_override is None:
                suggestion = self.apply_suggestion_case(suggestion)
            display_texts.append(suggestion)
        self._suggestion_texts = display_texts
        self.sync_suggestion_undo_button()

        for index, button in enumerate(self.suggestion_buttons):
            style_context = button.get_style_context()
            if index < len(display_texts):
                self.set_suggestion_button_label(
                    button, display_texts[index]
                )
                button.set_sensitive(True)
                style_context.add_class("has-suggestion")
            else:
                self.set_suggestion_button_label(button, " ")
                button.set_sensitive(False)
                style_context.remove_class("has-suggestion")

        self._apply_suggestion_layout()
        self._apply_suggestion_display_state()

    def apply_suggestion_case(self, suggestion):
        if self.current_word.isupper():
            return suggestion.upper()
        if self.current_word[:1].isupper() and self.current_word[1:].islower():
            return suggestion.capitalize()
        return suggestion

    def get_suggestion_text(self, button):
        child = button.get_child()
        if isinstance(child, Gtk.Label):
            return child.get_text().strip()
        return (button.get_label() or "").strip()

    def on_suggestion_clicked(self, widget):
        suggestion = self.get_suggestion_text(widget)
        if not suggestion:
            return

        if (
            self.host.input.gesture_controller is not None
            and self.suggestion_override is not None
            and self.host.input.gesture_controller.has_committed_text()
        ):
            self._suggestion_completion_undo = None
            self.host.input.gesture_controller.replace_committed_word(suggestion)
            return

        prefix = self.current_word
        if not prefix:
            return

        completion = suggestion[len(prefix):]
        if not completion:
            return

        self.host.input.consume_modifiers()

        inserted = []
        for char in completion:
            key_event, modifiers = self.host.input.character_to_key_event(char)
            if key_event is None:
                continue
            self.host.input.backend.emit_key(key_event, modifiers)
            inserted.append(char)

        if inserted:
            self._suggestion_completion_undo = (
                prefix,
                "".join(inserted),
            )
        else:
            self._suggestion_completion_undo = None
        self.current_word = suggestion
        self.update_suggestions()

    def clear_suggestion_override(self, update=False):
        gesture_controller = self.host.input.gesture_controller
        has_gesture_commit = (
            gesture_controller is not None
            and gesture_controller.has_committed_text()
        )
        had_completion_undo = self._suggestion_completion_undo is not None
        self._suggestion_completion_undo = None
        if self.suggestion_override is None and not has_gesture_commit:
            if had_completion_undo:
                self.sync_suggestion_undo_button()
                if update:
                    self.update_suggestions()
            return

        self.suggestion_override = None
        if self.host.input.gesture_controller is not None:
            self.host.input.gesture_controller.clear_committed_text()
        self.sync_suggestion_undo_button()
        if update:
            self.update_suggestions()

    def track_current_word(self, key_event, modifiers=None):
        active_modifiers = self.host.input.modifiers if modifiers is None else modifiers
        if key_event == "Backspace":
            controller = getattr(
                self.host.input, "gesture_controller", None
            )
            if controller is not None and controller.handle_committed_backspace():
                if self.current_word:
                    self.text_context.handle_backspace()
                if not controller.has_committed_text():
                    self.suggestion_override = None
                self.update_suggestions()
                return
        self.clear_suggestion_override(update=False)

        if not self.text_prediction_enabled:
            self.text_context.reset()
            return

        if self.has_active_command_modifier(active_modifiers):
            self.text_context.reset()
            self.update_suggestions()
            return

        if key_event == "Backspace":
            self.text_context.handle_backspace()
            self.update_suggestions()
            return

        if key_event in {
            "Tab",
            "Enter",
            "Esc",
            "CapsLock",
            "←",
            "→",
            "↑",
            "↓",
        }:
            self.text_context.reset()
            self.update_suggestions()
            return

        if key_event == "Space":
            self.text_context.observe_separator(" ")
            self.update_suggestions()
            return

        typed_char = self.key_event_to_character(key_event, active_modifiers)
        if is_word_text(typed_char):
            self.text_context.append_word_characters(typed_char)
        elif is_soft_separator_text(typed_char):
            self.text_context.observe_separator(typed_char)
        else:
            self.text_context.reset()

        self.update_suggestions()

    def has_active_command_modifier(self, modifiers=None):
        active_modifiers = self.host.input.modifiers if modifiers is None else modifiers
        return any(active_modifiers[modifier] for modifier in COMMAND_MODIFIER_KEYS)

    def key_event_to_character(self, key_event, modifiers=None):
        active_modifiers = self.host.input.modifiers if modifiers is None else modifiers
        shift_active = active_modifiers["Shift_L"] or active_modifiers["Shift_R"]
        key_labels = self.host.layouts.get_active_key_labels()
        shifted_map = self.host.layouts.get_active_shifted_map()
        key_label = key_labels.get(key_event, key_event)

        if active_modifiers["Alt_R"]:
            if shift_active and key_event in self.host.layouts.altgr_shift_map:
                return self.host.layouts.altgr_shift_map[key_event]
            if key_event in self.host.layouts.altgr_map:
                return self.host.layouts.altgr_map[key_event]

        if len(key_label) == 1 and key_label.isalpha():
            uppercase_active = shift_active != self.host.input.caps_lock_active
            return key_label.upper() if uppercase_active else key_label.lower()

        if shift_active and key_event in shifted_map:
            return shifted_map[key_event]

        if len(key_label) == 1:
            return key_label

        return None
