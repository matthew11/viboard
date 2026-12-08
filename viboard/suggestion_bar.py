"""Suggestion strip UI and current-word tracking."""

from .constants import COMMAND_MODIFIER_KEYS, SUGGESTION_LIMIT
from .gtk import GLib, Gtk
from .widgets import ShrinkableLabel, SuggestionHeightSpacer


from .context import ControllerBase


class SuggestionBarController(ControllerBase):
    """Suggestion buttons, sizing, visibility and word tracking."""

    def __init__(self, host):
        super().__init__(host)
        self.text_prediction_enabled = True
        self.current_word = ""
        self.suggestion_engine = None
        self.suggestion_buttons = []
        self.suggestion_override = None
        self.suggestion_revealer = None
        self.suggestion_bar = None
        self.suggestion_height_spacer = None
        self.suggestion_font_size = host.BASE_SUGGESTION_FONT_SIZE
        self.suggestion_bar_height = 0
        self._last_suggestion_scale = None
        self._suggestion_refresh_pending = False
        # Imported lazily to keep the controller module independent of the
        # optional Hunspell dependency at import time.
        from .suggestions import HunspellSuggestionEngine

        self.suggestion_engine = HunspellSuggestionEngine()

    def create_suggestion_buttons(self):
        self.suggestion_height_spacer = SuggestionHeightSpacer()
        self.suggestion_bar.pack_start(
            self.suggestion_height_spacer, False, False, 0
        )
        for _ in range(SUGGESTION_LIMIT):
            button = Gtk.Button()
            button.set_name("suggestion-button")
            button.add(self.host.make_shrinkable(ShrinkableLabel(label=" ")))
            button.set_sensitive(False)
            button.connect("clicked", self.on_suggestion_clicked)
            self.host.make_shrinkable(button)
            self.suggestion_bar.pack_start(button, True, True, 0)
            self.suggestion_buttons.append(button)

    def set_suggestion_button_label(self, button, text):
        child = button.get_child()
        if isinstance(child, ShrinkableLabel):
            child.set_text(text)
        else:
            button.set_label(text)

    def update_suggestion_bar_visibility(self):
        self.suggestion_revealer.set_reveal_child(self.text_prediction_enabled)
        if self.text_prediction_enabled:
            self.suggestion_revealer.show()
            self.suggestion_bar.show_all()
        else:
            self.suggestion_revealer.hide()
        self._last_suggestion_scale = None
        self.suggestion_bar_height = 0
        self.update_suggestion_bar_scale()

    def set_text_prediction_enabled(self, enabled):
        if self.host.lockscreen_mode:
            return
        enabled = bool(enabled)
        if enabled == self.text_prediction_enabled:
            return

        self.text_prediction_enabled = enabled
        self.current_word = ""
        self.clear_suggestion_override(update=False)
        self.update_suggestion_bar_visibility()
        self.update_suggestions()
        if self.text_prediction_enabled:
            GLib.idle_add(self.preload_suggestions)
        self.host.tray.sync_tray_items()

        self.host.settings_io.save_settings()

    def preload_suggestions(self):
        self.suggestion_engine.start_loading()
        return False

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

    def update_suggestion_bar_scale(self):
        if not self.text_prediction_enabled:
            return False

        scale = self.host.grid_ui.get_layout_scale()
        spacing = max(1, int(round(self.host.BASE_SUGGESTION_SPACING * scale)))
        margin = max(1, int(round(self.host.BASE_SUGGESTION_MARGIN * scale)))
        margin_bottom = max(0, int(round(self.host.BASE_SUGGESTION_MARGIN_BOTTOM * scale)))

        grid = self.host.grid_ui.grid
        revealer = getattr(self, "suggestion_revealer", None)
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
        spacer = getattr(self, "suggestion_height_spacer", None)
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
        self.suggestion_bar.set_margin_start(margin)
        self.suggestion_bar.set_margin_end(margin)
        self.suggestion_bar.set_margin_top(margin)
        self.suggestion_bar.set_margin_bottom(margin_bottom)

        if style_changed and not self.host.grid_ui._key_font_update_pending:
            self.host.theme.apply_css()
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

    def update_suggestions(self):
        if not self.text_prediction_enabled:
            suggestions = []
        elif self.suggestion_override is not None:
            suggestions = self.suggestion_override
        elif not self.current_word:
            # No input yet: don't touch the (possibly still loading) dictionary
            # just because the layout was (re)built during startup.
            suggestions = []
        else:
            suggestions = self.suggestion_engine.get_suggestions(
                self.current_word,
                SUGGESTION_LIMIT,
            )

        for index, button in enumerate(self.suggestion_buttons):
            style_context = button.get_style_context()
            if index < len(suggestions):
                label = suggestions[index]
                if self.suggestion_override is None:
                    label = self.apply_suggestion_case(label)
                self.set_suggestion_button_label(button, label)
                button.set_sensitive(True)
                style_context.add_class("has-suggestion")
            else:
                self.set_suggestion_button_label(button, " ")
                button.set_sensitive(False)
                style_context.remove_class("has-suggestion")
            button.show()

        self.suggestion_revealer.set_reveal_child(self.text_prediction_enabled)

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
            self.host.input.gesture_controller.replace_committed_word(suggestion)
            return

        if not self.current_word:
            return

        completion = suggestion[len(self.current_word):]
        if not completion:
            return

        self.host.input.consume_modifiers()

        for char in completion:
            key_event, modifiers = self.host.input.character_to_key_event(char)
            if key_event is None:
                continue
            self.host.input.backend.emit_key(key_event, modifiers)

        self.current_word = suggestion
        self.update_suggestions()

    def clear_suggestion_override(self, update=False):
        has_gesture_commit = (
            self.host.input.gesture_controller is not None and self.host.input.gesture_controller.has_committed_text()
        )
        if self.suggestion_override is None and not has_gesture_commit:
            return

        self.suggestion_override = None
        if self.host.input.gesture_controller is not None:
            self.host.input.gesture_controller.clear_committed_text()
        if update:
            self.update_suggestions()

    def track_current_word(self, key_event, modifiers=None):
        active_modifiers = self.host.input.modifiers if modifiers is None else modifiers
        self.clear_suggestion_override(update=False)

        if not self.text_prediction_enabled:
            self.current_word = ""
            return

        if self.has_active_command_modifier(active_modifiers):
            self.current_word = ""
            self.update_suggestions()
            return

        if key_event == "Backspace":
            self.current_word = self.current_word[:-1]
            self.update_suggestions()
            return

        if key_event in {"Space", "Tab", "Enter", "Esc", "CapsLock", "←", "→", "↑", "↓"}:
            self.current_word = ""
            self.update_suggestions()
            return

        typed_char = self.key_event_to_character(key_event, active_modifiers)
        if typed_char and all(char.isalpha() or char in {"'", "-"} for char in typed_char):
            self.current_word += typed_char
        else:
            self.current_word = ""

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
