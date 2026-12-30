"""Gesture capture, overlay feedback and word commit handling.

The controller records raw pointer samples and the keyboard geometry, then
hands one immutable request to the active decoding algorithm.  Algorithms own
normalization, key routing, scoring and their caches; the controller only owns
the input interaction and the visible/committed result.
"""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Sequence
from typing import Any

from .constants import SUGGESTION_MAX_LIMIT
from .gesture_algorithms import (
    DEFAULT_GESTURE_ALGORITHM_ID,
    normalize_algorithm_id,
)
from .gesture_algorithms.base import GestureAlgorithm
from .gesture_algorithms.loader import evict_algorithm_module, load_algorithm
from .gesture_model import (
    GestureLayout,
    GestureLexicon,
    GestureMorphology,
    GestureRequest,
    LayoutKey,
    TraceSample,
)
from .gtk import GLib, Gtk
from .styles.base import DEFAULT_FEEDBACK_STYLE, FeedbackStyle

logger = logging.getLogger(__name__)

Point = tuple[float, float]
Route = tuple[str, ...]

GESTURE_FEEDBACK_CLEAR_DELAY_MS = 180
GESTURE_FEEDBACK_FRAME_DELAY_MS = 50
GESTURE_FEEDBACK_SAMPLE_DISTANCE_FACTOR = 0.3


def key_event_to_gesture_char(
    key_event: str, layout_char: str | None = None
) -> str | None:
    char = layout_char if layout_char is not None else key_event
    if isinstance(char, str) and len(char) == 1 and char.isalpha():
        normalized = unicodedata.normalize("NFC", char).lower()
        if len(normalized) == 1:
            return normalized
    if isinstance(char, str) and char in {"-", "'"}:
        return char
    return None


class GestureTypingController:
    def __init__(self, keyboard: Any, grid_overlay: Any) -> None:
        self.keyboard = keyboard
        self.grid_overlay = grid_overlay
        self.algorithm: GestureAlgorithm | None = None
        self.algorithm_id: str | None = None
        self.lexicon = getattr(
            keyboard.suggestions_ui, "suggestion_engine", None
        )
        self.active_gesture: dict[str, Any] | None = None
        self.visible_gesture_points: list[Point] = []
        self._layout_snapshot: GestureLayout | None = None
        self._layout_dirty = True
        self._layout_revision = 0
        self.gesture_key_pitch = float(
            getattr(keyboard, "BASE_KEY_HEIGHT", 40.0)
        )
        self._gesture_feedback_clear_source = None
        self._feedback_draw_source = None
        self._pending_gesture_points: list[Point] = []
        self.gesture_committed_text = ""
        self.auto_space_pending = False
        self._committed_leading_space = False
        self._auto_space_pending_before_commit = False
        self.visual_feedback_enabled = bool(
            keyboard.input.gesture_visual_feedback_enabled
        )
        self._load_initial_algorithm()
        self.gesture_overlay = self.build_overlay()

    def _load_initial_algorithm(self) -> None:
        requested_id = normalize_algorithm_id(
            getattr(
                self.keyboard.input,
                "gesture_algorithm_id",
                DEFAULT_GESTURE_ALGORITHM_ID,
            )
        )
        try:
            algorithm_id, algorithm = load_algorithm(requested_id)
        except Exception as exc:
            logger.warning(
                "Could not load gesture algorithm '%s' (%s).",
                requested_id,
                exc,
            )
            if requested_id == DEFAULT_GESTURE_ALGORITHM_ID:
                return
            try:
                algorithm_id, algorithm = load_algorithm(
                    DEFAULT_GESTURE_ALGORITHM_ID
                )
            except Exception as fallback_exc:
                logger.warning(
                    "Could not load default gesture algorithm (%s).",
                    fallback_exc,
                )
                return
        self.algorithm = algorithm
        self.algorithm_id = algorithm_id

    def set_algorithm(self, algorithm_id: str) -> bool:
        """Load and activate another algorithm, keeping the current on failure."""
        normalized_id = normalize_algorithm_id(algorithm_id)
        if self.algorithm is not None and normalized_id == self.algorithm_id:
            return True

        try:
            new_id, new_algorithm = load_algorithm(normalized_id)
        except Exception as exc:
            logger.warning(
                "Could not load gesture algorithm '%s' (%s).",
                normalized_id,
                exc,
            )
            return False

        old_algorithm = self.algorithm
        old_id = self.algorithm_id
        self.algorithm = new_algorithm
        self.algorithm_id = new_id
        if old_algorithm is not None and old_id is not None:
            self._close_algorithm(old_algorithm)
            evict_algorithm_module(old_id)
        return True

    def _close_algorithm(self, algorithm: GestureAlgorithm | None) -> None:
        if algorithm is None:
            return
        try:
            algorithm.close()
        except Exception as exc:
            logger.warning(
                "Could not close gesture algorithm (%s).", exc
            )

    def _reset_algorithm(self) -> None:
        if self.algorithm is None:
            return
        try:
            self.algorithm.reset()
        except Exception as exc:
            logger.warning(
                "Could not reset gesture algorithm (%s).", exc
            )

    def set_lexicon(self, engine: Any) -> None:
        """Switch the dictionary used by future gestures."""
        if engine is self.lexicon:
            return
        self.lexicon = engine
        self._reset_algorithm()

    def _current_lexicon_engine(self) -> Any:
        engine = getattr(
            self.keyboard.suggestions_ui, "suggestion_engine", None
        )
        if engine is not self.lexicon:
            self.set_lexicon(engine)
        return engine

    def build_overlay(self) -> Any:
        gesture_overlay = Gtk.DrawingArea()
        gesture_overlay.set_halign(Gtk.Align.FILL)
        gesture_overlay.set_valign(Gtk.Align.FILL)
        gesture_overlay.set_hexpand(True)
        gesture_overlay.set_vexpand(True)
        gesture_overlay.set_sensitive(False)
        gesture_overlay.set_can_focus(False)
        if hasattr(gesture_overlay, "set_has_window"):
            gesture_overlay.set_has_window(False)
        gesture_overlay.connect("draw", self.on_gesture_overlay_draw)
        self.grid_overlay.add_overlay(gesture_overlay)
        if hasattr(self.grid_overlay, "set_overlay_pass_through"):
            self.grid_overlay.set_overlay_pass_through(gesture_overlay, True)
        # The overlay can be recreated after the window is already mapped
        # (for example after toggling Touch Typing off and on), so ``show()``
        # it explicitly instead of relying on a later window ``show_all()``.
        gesture_overlay.show()
        return gesture_overlay

    def destroy(self) -> None:
        self.cancel_gesture_feedback_clear()
        self.cancel_feedback_draw()
        self.active_gesture = None
        self.clear_committed_text()
        self._pending_gesture_points = []
        self.visible_gesture_points = []
        algorithm = self.algorithm
        algorithm_id = self.algorithm_id
        self.algorithm = None
        self.algorithm_id = None
        if algorithm is not None and algorithm_id is not None:
            self._close_algorithm(algorithm)
            evict_algorithm_module(algorithm_id)
        if self.gesture_overlay is not None:
            self.gesture_overlay.destroy()
            self.gesture_overlay = None

    def has_committed_text(self) -> bool:
        return bool(self.gesture_committed_text)

    def clear_committed_text(self) -> None:
        self.gesture_committed_text = ""
        self._committed_leading_space = False
        self._auto_space_pending_before_commit = False

    def set_visual_feedback_enabled(self, enabled: bool) -> None:
        self.visual_feedback_enabled = bool(enabled)
        if not self.visual_feedback_enabled:
            self.cancel_gesture_feedback_clear()
            self.cancel_feedback_draw()
            self._pending_gesture_points = []
            self.visible_gesture_points = []
            self.queue_overlay_draw()
            return

        if self.active_gesture is not None:
            samples = self.active_gesture["samples"]
            if samples:
                self.show_gesture_feedback(
                    self._sample_points(samples), immediate=True
                )

    def note_non_gesture_key(self) -> None:
        self.auto_space_pending = False

    def layout_character_for_key(
        self, key_event: str
    ) -> str | None:
        layouts = self.keyboard.layouts
        labels = layouts.get_active_key_labels() or {}
        label = labels.get(key_event)
        if isinstance(label, str):
            stripped = label.strip()
            if len(stripped) == 1 and stripped.isprintable():
                return stripped
        return key_event

    def gesture_char_for_key(self, key_event: str) -> str | None:
        return key_event_to_gesture_char(
            key_event,
            self.layout_character_for_key(key_event),
        )

    def can_start_gesture(self, key_event: str) -> bool:
        if self.gesture_char_for_key(key_event) is None:
            return False
        if self.keyboard.suggestions_ui.has_active_command_modifier():
            return False
        return True

    def handle_key_motion(
        self, widget: Any, event: Any, elapsed_ms: float | None = None
    ) -> bool:
        if self.active_gesture is None or self.active_gesture["widget"] is not widget:
            return False

        self.record_gesture_motion(widget, event, elapsed_ms=elapsed_ms)
        return True

    def handle_key_release(
        self,
        widget: Any,
        event: Any,
        key_event: str,
        elapsed_ms: float | None = None,
    ) -> bool:
        if self.active_gesture is None or self.active_gesture["widget"] is not widget:
            return False

        self.record_gesture_motion(widget, event, elapsed_ms=elapsed_ms)
        self.finish_gesture(key_event)
        return True

    @property
    def layout_dirty(self) -> bool:
        """Whether the cached gesture layout snapshot must be rebuilt."""
        return self._layout_dirty

    @property
    def layout_snapshot(self) -> GestureLayout | None:
        """The last built gesture layout snapshot, if any."""
        return self._layout_snapshot

    def refresh_layout_cache(self) -> None:
        """Mark the geometry snapshot stale; it is rebuilt lazily on demand."""
        self._layout_dirty = True

    def _build_layout_snapshot(self) -> GestureLayout:
        keys = []
        gesture_key_sizes = []
        for key_event, button in self.keyboard.grid_ui.key_buttons.items():
            allocation = button.get_allocation()
            if allocation.width <= 0 or allocation.height <= 0:
                continue

            origin_x, origin_y = self.translate_widget_point_to_overlay(button)
            rect = (
                float(origin_x),
                float(origin_y),
                float(allocation.width),
                float(allocation.height),
            )
            gesture_char = self.gesture_char_for_key(key_event)
            keys.append(LayoutKey(key_event, gesture_char, rect))
            if gesture_char is not None:
                gesture_key_sizes.append(
                    min(allocation.width, allocation.height)
                )

        overlay_allocation = self.grid_overlay.get_allocation()
        width = float(max(0, overlay_allocation.width))
        height = float(max(0, overlay_allocation.height))
        self._layout_revision += 1
        layout = GestureLayout(
            revision=self._layout_revision,
            keys=tuple(keys),
            width=width,
            height=height,
        )
        if gesture_key_sizes:
            self.gesture_key_pitch = sum(gesture_key_sizes) / len(
                gesture_key_sizes
            )
        self._layout_snapshot = layout
        self._layout_dirty = False
        return layout

    def ensure_layout_snapshot(self) -> GestureLayout:
        """Return the current layout snapshot, rebuilding it if stale."""
        if self._layout_dirty or self._layout_snapshot is None:
            return self._build_layout_snapshot()
        return self._layout_snapshot

    def get_reference_key_pitch(self) -> float:
        self.ensure_layout_snapshot()
        return self.gesture_key_pitch

    def queue_overlay_draw(self) -> None:
        if self.gesture_overlay is not None:
            self.gesture_overlay.queue_draw()

    def begin_gesture(
        self, widget: Any, event: Any, key_event: str
    ) -> None:
        point = self.get_gesture_point(widget, event)
        if point is None:
            return
        self.begin_gesture_at(widget, key_event, point)

    def begin_gesture_at(
        self, widget: Any, key_event: str, start_point: Point
    ) -> None:
        sample = TraceSample(start_point[0], start_point[1], 0.0)
        self.begin_gesture_with_samples(widget, key_event, [sample])

    def begin_gesture_with_samples(
        self,
        widget: Any,
        key_event: str,
        samples: Sequence[TraceSample],
    ) -> None:
        if not samples:
            return
        self.cancel_gesture_feedback_clear()
        layout = self.ensure_layout_snapshot()
        sample_list = list(samples)
        self.active_gesture = {
            "widget": widget,
            "samples": sample_list,
            "start_char": self.gesture_char_for_key(key_event),
            "layout": layout,
        }
        self.show_gesture_feedback(
            self._sample_points(sample_list),
            immediate=True,
        )

    def record_gesture_motion(
        self,
        widget: Any,
        event: Any,
        elapsed_ms: float | None = None,
        fallback_key_event: str | None = None,
    ) -> None:
        if self.active_gesture is None:
            return

        point = self.get_gesture_point(widget, event)
        if point is None:
            return

        self.record_gesture_point(
            point,
            elapsed_ms=elapsed_ms,
            fallback_key_event=fallback_key_event,
        )

    def record_gesture_point(
        self,
        point: Point | None,
        elapsed_ms: float | None = None,
        fallback_key_event: str | None = None,
    ) -> None:
        if self.active_gesture is None or point is None:
            return

        samples = self.active_gesture["samples"]
        samples.append(TraceSample(point[0], point[1], elapsed_ms))
        self.show_gesture_feedback(self._sample_points(samples))

    def _sample_points(
        self, samples: Sequence[TraceSample]
    ) -> list[tuple[float, float]]:
        return [(sample.x, sample.y) for sample in samples]

    def get_gesture_point(self, widget: Any, event: Any) -> Point:
        origin_x, origin_y = self.translate_widget_point_to_overlay(widget)
        return (origin_x + event.x, origin_y + event.y)

    def translate_widget_point_to_overlay(
        self, widget: Any
    ) -> tuple[float, float]:
        translated = widget.translate_coordinates(self.gesture_overlay, 0, 0)
        if translated is not None:
            return translated

        allocation = widget.get_allocation()
        return (allocation.x, allocation.y)

    def gesture_ended_outside_keyboard(
        self, layout: GestureLayout, point: TraceSample
    ) -> bool:
        if layout.width <= 1.0 or layout.height <= 1.0:
            return False
        return (
            point.x < 0.0
            or point.y < 0.0
            or point.x > layout.width
            or point.y > layout.height
        )

    def finish_gesture(self, fallback_key_event: str) -> None:
        active_gesture = self.active_gesture
        self.active_gesture = None
        self.keyboard.input.stop_key_repeat()

        if active_gesture is None:
            return

        samples = active_gesture["samples"]
        self.show_gesture_feedback(
            self._sample_points(samples), immediate=True
        )
        if samples and self.gesture_ended_outside_keyboard(
            active_gesture["layout"], samples[-1]
        ):
            self._clear_discarded_gesture_suggestions()
            self.schedule_gesture_feedback_clear()
            return
        suggestions = self._decode_gesture(
            samples,
            active_gesture["layout"],
            active_gesture["start_char"],
        )
        if not suggestions:
            self.keyboard.input.emit_key(fallback_key_event)
            self.schedule_gesture_feedback_clear()
            return

        formatted_suggestions = [self.apply_word_case(word) for word in suggestions]
        committed_text = formatted_suggestions[0]
        text_to_emit = committed_text
        leading_space = self.auto_space_pending
        if leading_space:
            text_to_emit = f" {committed_text}"

        self.keyboard.input.emit_text(text_to_emit)
        self.keyboard.suggestions_ui.current_word = committed_text
        self.keyboard.suggestions_ui.suggestion_override = formatted_suggestions
        self.gesture_committed_text = committed_text
        self._committed_leading_space = leading_space
        self._auto_space_pending_before_commit = leading_space
        self.auto_space_pending = True
        self.keyboard.suggestions_ui.update_suggestions()
        self.keyboard.input.consume_modifiers()
        self.schedule_gesture_feedback_clear()

    def _clear_discarded_gesture_suggestions(self) -> None:
        suggestions_ui = self.keyboard.suggestions_ui
        suggestions_ui.suggestion_override = None
        suggestions_ui.current_word = ""
        self.clear_committed_text()
        suggestions_ui.update_suggestions()

    def _decode_gesture(
        self,
        samples: Sequence[TraceSample],
        layout: GestureLayout,
        start_char: str | None,
    ) -> list[str]:
        algorithm = self.algorithm
        if algorithm is None or not samples:
            return []

        engine = self._current_lexicon_engine()
        if engine is None or not engine.loaded:
            return []
        words = engine.words
        if not words:
            return []

        lexicon = GestureLexicon(
            words,
            engine.language,
            morphology=(
                engine
                if isinstance(engine, GestureMorphology)
                else None
            ),
        )
        request = GestureRequest(
            trace=tuple(samples),
            layout=layout,
            lexicon=lexicon,
            start_char=start_char,
            limit=SUGGESTION_MAX_LIMIT,
        )
        try:
            result = algorithm.decode(request)
        except Exception as exc:
            logger.warning(
                "Gesture algorithm failed during decoding (%s).", exc
            )
            return []
        if not result:
            return []
        return [word for word in result if isinstance(word, str)]

    def apply_word_case(self, word: str) -> str:
        modifiers = self.keyboard.input.modifiers
        if modifiers["Shift_L"] or modifiers["Shift_R"]:
            return word[:1].upper() + word[1:]
        return word

    def handle_committed_backspace(self) -> bool:
        if self.gesture_committed_text:
            self.gesture_committed_text = self.gesture_committed_text[:-1]
            if self.gesture_committed_text:
                self.auto_space_pending = True
            elif self._committed_leading_space:
                self.auto_space_pending = False
            else:
                self.auto_space_pending = (
                    self._auto_space_pending_before_commit
                )
            return True
        if self._committed_leading_space:
            self._committed_leading_space = False
            self.auto_space_pending = self._auto_space_pending_before_commit
            return True
        return False

    def undo_committed_gesture(self) -> bool:
        if not self.gesture_committed_text:
            return False
        empty_modifiers = {
            modifier: False for modifier in self.keyboard.input.modifiers
        }
        for _ in self.gesture_committed_text:
            self.keyboard.input.backend.emit_key(
                "Backspace", empty_modifiers
            )
        if self._committed_leading_space:
            self.keyboard.input.backend.emit_key(
                "Backspace", empty_modifiers
            )
        self.auto_space_pending = self._auto_space_pending_before_commit
        self.gesture_committed_text = ""
        self._committed_leading_space = False
        self._auto_space_pending_before_commit = False
        self.keyboard.suggestions_ui.suggestion_override = None
        self.keyboard.suggestions_ui.current_word = ""
        self.keyboard.suggestions_ui.update_suggestions()
        return True

    def replace_committed_word(self, suggestion: str) -> bool:
        suggestion = suggestion.strip()
        if not suggestion or not self.gesture_committed_text:
            return False

        if suggestion == self.gesture_committed_text:
            return True

        empty_modifiers = {
            modifier: False for modifier in self.keyboard.input.modifiers
        }
        for _ in self.gesture_committed_text:
            self.keyboard.input.backend.emit_key("Backspace", empty_modifiers)

        self.keyboard.input.emit_text(suggestion)
        self.keyboard.suggestions_ui.current_word = suggestion
        self.gesture_committed_text = suggestion
        if self.keyboard.suggestions_ui.suggestion_override is not None:
            remaining = [
                word
                for word in self.keyboard.suggestions_ui.suggestion_override
                if word != suggestion
            ]
            self.keyboard.suggestions_ui.suggestion_override = [suggestion] + remaining
        self.keyboard.suggestions_ui.update_suggestions()
        return True

    def cancel_gesture_feedback_clear(self) -> None:
        if self._gesture_feedback_clear_source is None:
            return
        GLib.source_remove(self._gesture_feedback_clear_source)
        self._gesture_feedback_clear_source = None

    def cancel_feedback_draw(self) -> None:
        if self._feedback_draw_source is None:
            return
        GLib.source_remove(self._feedback_draw_source)
        self._feedback_draw_source = None

    def build_feedback_points(
        self, points: Sequence[Point]
    ) -> list[Point]:
        if not points:
            return []

        first_point: Point = (points[0][0], points[0][1])
        feedback_points: list[Point] = [first_point]
        min_distance = max(
            6.0,
            self.gesture_key_pitch * GESTURE_FEEDBACK_SAMPLE_DISTANCE_FACTOR,
        )
        min_distance_sq = min_distance * min_distance
        for point in points[1:]:
            current_point: Point = (point[0], point[1])
            if (
                self.distance_squared(feedback_points[-1], current_point)
                >= min_distance_sq
            ):
                feedback_points.append(current_point)

        last_point: Point = (points[-1][0], points[-1][1])
        if feedback_points[-1] != last_point:
            feedback_points.append(last_point)
        return feedback_points

    def flush_feedback_draw(self) -> bool:
        self._feedback_draw_source = None
        self.visible_gesture_points = self.build_feedback_points(
            self._pending_gesture_points
        )
        self.queue_overlay_draw()
        return False

    def show_gesture_feedback(
        self, points: Sequence[Point], immediate: bool = False
    ) -> None:
        if not self.visual_feedback_enabled:
            return

        self._pending_gesture_points = list(points)
        if immediate:
            self.cancel_feedback_draw()
            self.flush_feedback_draw()
            return

        if self._feedback_draw_source is None:
            self._feedback_draw_source = GLib.timeout_add(
                GESTURE_FEEDBACK_FRAME_DELAY_MS,
                self.flush_feedback_draw,
            )

    def schedule_gesture_feedback_clear(self) -> None:
        self.cancel_gesture_feedback_clear()
        self._gesture_feedback_clear_source = GLib.timeout_add(
            GESTURE_FEEDBACK_CLEAR_DELAY_MS,
            self.clear_gesture_feedback,
        )

    def clear_gesture_feedback(self) -> bool:
        self._gesture_feedback_clear_source = None
        self.cancel_feedback_draw()
        self._pending_gesture_points = []
        self.visible_gesture_points = []
        self.queue_overlay_draw()
        return False

    def _feedback_style(self) -> FeedbackStyle:
        try:
            feedback = self.keyboard.theme.get_feedback_style()
        except Exception:
            logger.debug("Recovered from error in GestureTypingController._feedback_style", exc_info=True)
            feedback = None
        if isinstance(feedback, FeedbackStyle):
            return feedback
        return DEFAULT_FEEDBACK_STYLE

    def on_gesture_overlay_draw(self, widget: Any, cr: Any) -> bool:
        if not self.visual_feedback_enabled or not self.visible_gesture_points:
            return False

        feedback = self._feedback_style()
        line_width = max(3.0, self.gesture_key_pitch * 0.12)
        start_x, start_y = self.visible_gesture_points[0]
        cr.set_line_cap(1)
        cr.set_line_join(1)

        def stroke_path(
            rgb: tuple[int, int, int], alpha: float, width: float
        ) -> None:
            cr.move_to(start_x, start_y)
            for point_x, point_y in self.visible_gesture_points[1:]:
                cr.line_to(point_x, point_y)
            red, green, blue = rgb
            cr.set_source_rgba(
                max(0.0, min(1.0, float(red) / 255.0)),
                max(0.0, min(1.0, float(green) / 255.0)),
                max(0.0, min(1.0, float(blue) / 255.0)),
                max(0.0, min(1.0, float(alpha))),
            )
            cr.set_line_width(width)
            cr.stroke()

        if feedback.halo_rgb is not None and feedback.halo_alpha > 0.0:
            stroke_path(
                feedback.halo_rgb,
                feedback.halo_alpha,
                line_width * max(1.0, float(feedback.halo_width_scale)),
            )
        stroke_path(
            feedback.stroke_rgb,
            feedback.stroke_alpha,
            line_width,
        )
        return False

    def distance_between(
        self, first_point: Point, second_point: Point
    ) -> float:
        return (
            (first_point[0] - second_point[0]) ** 2
            + (first_point[1] - second_point[1]) ** 2
        ) ** 0.5

    def distance_squared(
        self, first_point: Point, second_point: Point
    ) -> float:
        return ((first_point[0] - second_point[0]) ** 2) + (
            (first_point[1] - second_point[1]) ** 2
        )
