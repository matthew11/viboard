"""Key press handling, modifiers and input emission."""

from __future__ import annotations

import importlib
import time

from .constants import (
    HOLD_ACTION_ALTERNATIVES,
    HOLD_ACTION_REPEAT,
    HOLD_PRIORITY_ALTERNATIVES,
    LEGACY_MODIFIER_CLASSES,
    MODIFIER_ACTION_LABELS,
    MODIFIER_ACTION_LOCKED,
    MODIFIER_ACTION_OFF,
    MODIFIER_ACTION_ONESHOT,
    MODIFIER_ACTION_PANEL,
    MODIFIER_ACTIONS,
    MODIFIER_DIRECT,
    MODIFIER_DIRECT_LOCKED,
    MODIFIER_DOUBLE_CLICK_FALLBACK_MS,
    MODIFIER_KEYS,
    MODIFIER_LOCKED,
    MODIFIER_OFF,
    MODIFIER_ONESHOT,
    MODIFIER_STATE_CLASSES,
    MODIFIER_STATES,
)
from .context import ControllerBase, InputHost
from .gesture_algorithms import (
    DEFAULT_GESTURE_ALGORITHM_ID,
    normalize_algorithm_id,
)
from .gesture_model import TraceSample
from .gtk import Gdk, GLib, Gtk
from .layouts import KeyAlternative
from .ui.modifier_options import ModifierOptionsPanel


class KeyboardInputController(ControllerBase[InputHost]):
    """Press sessions, modifiers, repeat and key emission."""

    def __init__(self, host):
        super().__init__(host)
        self.backend = None
        self.modifiers = {mod_key: False for mod_key in MODIFIER_KEYS}
        self.modifier_states = {
            mod_key: MODIFIER_OFF for mod_key in MODIFIER_KEYS
        }
        self.caps_lock_active = False
        self.gesture_controller = None
        self.gesture_enabled = True
        self.gesture_visual_feedback_enabled = True
        self.gesture_algorithm_id = DEFAULT_GESTURE_ALGORITHM_ID
        self.alternatives_popup = None
        self.modifier_options_popover = None
        self._modifier_options_panel = None
        self._repeat_key_event = None
        self._press_widget = None
        self._press_key_event = None
        self._press_anchor = None
        self._press_started_at = None
        self._press_pending_samples = []
        self._press_state = None
        self._press_hold_action = None
        self._press_can_gesture = False
        self._press_primary_emitted = False
        self._press_modifier_reset_pending = False
        self._press_custom = False
        self._press_alternatives = ()
        self._modifier_press_key = None
        self._modifier_press_widget = None
        self._modifier_delay_source = None
        self._modifier_long_press_triggered = False
        self._modifier_double_press = False
        self._modifier_double_key = None
        self._modifier_last_single = {}

    @property
    def press_state(self):
        """Current key press session state (pending/alternatives/swipe/repeat)."""
        return self._press_state

    @property
    def press_pending_samples(self):
        """Raw pointer samples captured for a pending gesture."""
        return tuple(self._press_pending_samples)

    def sync_caps_lock_from_system(self, keymap=None, connect=False):
        try:
            keymap = keymap or Gdk.Keymap.get_default()
            if keymap is None or not hasattr(keymap, "get_caps_lock_state"):
                return
            self.set_caps_lock_active(
                bool(keymap.get_caps_lock_state()),
                update_system=False,
            )
            if connect:
                keymap.connect("state-changed", self.sync_caps_lock_from_system)
        except (AttributeError, TypeError, RuntimeError):
            return

    def get_input_warning(self) -> tuple[str, str | None] | None:
        """Return ``(message, detail)`` when the keyboard cannot emit keys."""
        backend = self.backend

        if not backend.available:
            reason = (
                backend.status_message
                or "the input backend is unavailable"
            )
            detail = backend.hint
            return f"Key output is disabled: {reason}", detail

        # A layout error already replaces the grid with its own message; do
        # not stack a second, less specific warning on top of it.
        if (
            self.host.layouts.current_layout_error is None
            and backend.key_map == {}
        ):
            return (
                "Key output is disabled: no key symbols could be resolved "
                "for this layout.",
                "Check the layout key names and the uinput installation, "
                "then restart viboard.",
            )

        return None

    def update_input_warning(self):
        # The banner widget is created after the input controller.
        banner = getattr(self.host, "warning_banner", None)
        if banner is None:
            return

        warning = self.get_input_warning()
        if warning is None:
            banner.hide_warning()
            return

        message, detail = warning
        banner.show_warning(message, detail=detail, dismissible=False)

    def set_gesture_visual_feedback_enabled(
        self, enabled: bool, sync_controls: bool = True
    ) -> None:
        self.gesture_visual_feedback_enabled = bool(enabled)
        if self.gesture_controller is not None:
            self.gesture_controller.set_visual_feedback_enabled(
                self.gesture_visual_feedback_enabled
            )
        if sync_controls:
            self.host.settings_ui.sync_visual_feedback_controls()
        self.host.settings_io.save_settings()

    def enable_gesture_typing(
        self, sync_controls: bool = True, save: bool = True
    ) -> None:
        if self.host.lockscreen_mode:
            return
        if not self.host.suggestions_ui.text_prediction_enabled:
            if self.gesture_enabled or self.gesture_controller is not None:
                self.disable_gesture_typing(
                    sync_controls=sync_controls, save=save
                )
            elif sync_controls:
                self.host.settings_ui.sync_gesture_controls()
                self.host.settings_ui.sync_visual_feedback_controls()
            return
        if self.gesture_controller is None:
            gesture_module = importlib.import_module(f"{__package__}.gesture")
            self.gesture_controller = gesture_module.GestureTypingController(
                self.host,
                self.host.grid_ui.grid_overlay,
            )
            if self.gesture_controller.algorithm_id is not None:
                self.gesture_algorithm_id = (
                    self.gesture_controller.algorithm_id
                )
            self.gesture_controller.refresh_layout_cache()
            self.gesture_controller.queue_overlay_draw()
        self.gesture_controller.set_visual_feedback_enabled(
            self.gesture_visual_feedback_enabled
        )

        self.gesture_enabled = True
        self.host.suggestions_ui.refresh_dictionary_needs()
        if sync_controls:
            self.host.settings_ui.sync_gesture_controls()
            self.host.settings_ui.sync_visual_feedback_controls()
        if save:
            self.host.settings_io.save_settings()

    def disable_gesture_typing(
        self, sync_controls: bool = True, save: bool = True
    ) -> None:
        had_gesture_commit = (
            self.gesture_controller is not None
            and self.gesture_controller.has_committed_text()
        )

        if self.gesture_controller is not None:
            self.gesture_controller.destroy()
            self.gesture_controller = None

        self.gesture_enabled = False
        if had_gesture_commit:
            self.host.suggestions_ui.suggestion_override = None
            self.host.suggestions_ui.update_suggestions()
        self.host.suggestions_ui.refresh_dictionary_needs()

        if sync_controls:
            self.host.settings_ui.sync_gesture_controls()
            self.host.settings_ui.sync_visual_feedback_controls()
        if save:
            self.host.settings_io.save_settings()

    def set_gesture_algorithm(
        self,
        algorithm_id: str,
        sync_controls: bool = True,
        save: bool = True,
    ) -> bool:
        normalized_id = normalize_algorithm_id(algorithm_id)
        if self.gesture_controller is not None:
            if not self.gesture_controller.set_algorithm(normalized_id):
                if sync_controls:
                    self.host.settings_ui.sync_gesture_controls()
                return False
            self.gesture_algorithm_id = self.gesture_controller.algorithm_id
        else:
            self.gesture_algorithm_id = normalized_id
        if sync_controls:
            self.host.settings_ui.sync_gesture_controls()
        if save:
            self.host.settings_io.save_settings()
        return True

    def modifier_action_attribute(self, gesture):
        return {
            "single": "modifier_single_action",
            "double": "modifier_double_action",
            "long": "modifier_long_action",
        }[gesture]

    def get_modifier_action(self, gesture):
        return getattr(self.host, self.modifier_action_attribute(gesture))

    def set_modifier_action(self, gesture, action, sync_controls=True):
        if action not in MODIFIER_ACTIONS:
            return
        attribute = self.modifier_action_attribute(gesture)
        if getattr(self.host, attribute) == action:
            return

        setattr(self.host, attribute, action)
        for modifier in self.modifiers:
            self._update_modifier_button(modifier)
        if sync_controls:
            self.host.settings_ui.sync_modifier_action_controls()
        self.host.settings_io.save_settings()

    def clamp_modifier_long_press_delay(self, delay_ms):
        return max(
            self.host.MODIFIER_LONG_PRESS_MIN_MS,
            min(
                self.host.MODIFIER_LONG_PRESS_MAX_MS,
                int(round(float(delay_ms))),
            ),
        )

    def set_modifier_long_press_delay(self, delay_ms, sync_controls=True):
        delay_ms = self.clamp_modifier_long_press_delay(delay_ms)
        if delay_ms == self.host.modifier_long_press_delay_ms:
            return

        self.host.modifier_long_press_delay_ms = delay_ms
        if sync_controls:
            self.host.settings_ui.sync_modifier_action_controls()
        self.host.settings_io.save_settings()

    def get_hold_mode(self):
        return self.host.hold_priority

    def set_alternatives_enabled(self, enabled, sync_controls=True):
        enabled = bool(enabled)
        if enabled == self.host.alternatives_enabled:
            return

        self.host.alternatives_enabled = enabled
        if sync_controls:
            self.host.settings_ui.sync_hold_controls()
        self.host.settings_io.save_settings()

    def get_hold_action(self, key_event):
        if (
            self.host.alternatives_enabled
            and self.host.layouts.has_key_alternatives(key_event)
            and (
                not self.host.key_repeat_enabled
                or self.host.hold_priority == HOLD_PRIORITY_ALTERNATIVES
            )
        ):
            return HOLD_ACTION_ALTERNATIVES
        if self.host.key_repeat_enabled:
            return HOLD_ACTION_REPEAT
        return None

    def set_key_repeat_interval(self, interval_ms, sync_controls=True):
        interval_ms = max(
            self.host.KEY_REPEAT_MIN_INTERVAL_MS,
            min(
                self.host.KEY_REPEAT_MAX_INTERVAL_MS,
                int(round(float(interval_ms))),
            ),
        )
        if interval_ms == self.host.key_repeat_interval_ms:
            return

        self.host.key_repeat_interval_ms = interval_ms
        if hasattr(self, "repeat_source") and self._repeat_key_event is not None:
            GLib.source_remove(self.repeat_source)
            del self.repeat_source
            self.repeat_source = GLib.timeout_add(
                self.host.key_repeat_interval_ms,
                self.repeat_key,
                self._repeat_key_event,
            )
        if sync_controls:
            self.host.settings_ui.sync_hold_controls()
        self.host.settings_io.save_settings()

    def update_modifier(self, key_event, value):
        self.set_modifier_state(
            key_event, MODIFIER_ONESHOT if value else MODIFIER_OFF
        )

    def set_modifier_state(self, key_event, state, update_labels=True):
        if key_event not in self.modifier_states or state not in MODIFIER_STATES:
            return

        self.modifier_states[key_event] = state
        self.modifiers[key_event] = state in (
            MODIFIER_ONESHOT,
            MODIFIER_LOCKED,
        )
        self._update_modifier_button(key_event)
        if update_labels:
            self.host.grid_ui.update_key_labels()

    def _key_part_buttons(self, key_event):
        grid_ui = self.host.grid_ui
        buttons = list(getattr(grid_ui, "key_parts", {}).get(key_event, ()))
        for button in getattr(grid_ui, "key_join_gaps", {}).get(key_event, ()):
            if button not in buttons:
                buttons.append(button)
        if not buttons:
            primary = grid_ui.modifier_buttons.get(
                key_event
            ) or grid_ui.key_buttons.get(key_event)
            if primary is not None:
                buttons.append(primary)
        return buttons

    def _apply_modifier_classes(self, key_event, state_class):
        for button in self._key_part_buttons(key_event):
            style_context = button.get_style_context()
            for css_class in (
                *LEGACY_MODIFIER_CLASSES,
                *MODIFIER_STATE_CLASSES,
            ):
                style_context.remove_class(css_class)
            if state_class is not None:
                style_context.add_class(state_class)

    def _update_modifier_button(self, key_event):
        state = self.modifier_states[key_event]
        button = self.host.grid_ui.modifier_buttons.get(key_event)
        if button is not None:
            if state == MODIFIER_ONESHOT:
                state_class = "modifier-oneshot"
            elif state == MODIFIER_LOCKED:
                state_class = "modifier-locked"
            elif state == MODIFIER_DIRECT_LOCKED:
                state_class = "modifier-direct-locked"
            else:
                state_class = None
            self._apply_modifier_classes(key_event, state_class)
            button.set_tooltip_text(self.get_modifier_tooltip(key_event))

        header_ui = self.host.header_ui
        if header_ui is not None:
            update_header = getattr(
                header_ui, "update_header_key_modifier_state", None
            )
            if update_header is not None:
                update_header(key_event)

    def get_modifier_tooltip(self, key_event):
        state = self.modifier_states.get(key_event, MODIFIER_OFF)
        single = MODIFIER_ACTION_LABELS[self.host.modifier_single_action].lower()
        double = MODIFIER_ACTION_LABELS[self.host.modifier_double_action].lower()
        long = MODIFIER_ACTION_LABELS[self.host.modifier_long_action].lower()

        if state == MODIFIER_DIRECT_LOCKED:
            if self.host.modifier_single_action == MODIFIER_ACTION_OFF:
                tap_hint = "tap: off"
            elif self.host.modifier_single_action == MODIFIER_ACTION_PANEL:
                tap_hint = "tap: options panel"
            else:
                tap_hint = "tap: send the key"
            return f"Emit locked. {tap_hint}; double: {double}; hold: {long}."

        if state == MODIFIER_LOCKED:
            single_hint = (
                "options panel"
                if self.host.modifier_single_action == MODIFIER_ACTION_PANEL
                else "off"
            )
        elif (
            state == MODIFIER_ONESHOT
            and self.host.modifier_single_action == MODIFIER_ACTION_ONESHOT
        ):
            single_hint = "off"
        else:
            single_hint = single

        prefix = {
            MODIFIER_ONESHOT: "One key. ",
            MODIFIER_LOCKED: "Locked. ",
        }.get(state, "")
        return f"{prefix}Tap: {single_hint}; double: {double}; hold: {long}."

    def consume_modifiers(self):
        changed = False
        for mod_key, state in self.modifier_states.items():
            if state != MODIFIER_ONESHOT:
                continue
            self.modifier_states[mod_key] = MODIFIER_OFF
            self.modifiers[mod_key] = False
            self._update_modifier_button(mod_key)
            changed = True

        if changed:
            self.host.grid_ui.update_key_labels()

    def set_caps_lock_active(self, active, update_system=True):
        active = bool(active)
        if update_system and active != self.caps_lock_active:
            empty_modifiers = {modifier: False for modifier in MODIFIER_KEYS}
            if self.gesture_controller is not None:
                self.gesture_controller.note_non_gesture_key()
            self.backend.emit_key("CapsLock", empty_modifiers)

        if active == self.caps_lock_active:
            return

        self.caps_lock_active = active
        button = self.host.grid_ui.key_buttons.get("CapsLock")
        if button is not None:
            self._apply_modifier_classes(
                "CapsLock", "modifier-locked" if active else None
            )
        self.host.grid_ui.update_key_labels()

    def toggle_caps_lock(self):
        self.set_caps_lock_active(not self.caps_lock_active)
        self.host.suggestions_ui.current_word = ""
        self.host.suggestions_ui.update_suggestions()

    def on_key_button_press_event(self, widget, event, key_event):
        if event.type in (
            Gdk.EventType._2BUTTON_PRESS,
            Gdk.EventType._3BUTTON_PRESS,
        ):
            if (
                event.type == Gdk.EventType._2BUTTON_PRESS
                and key_event in self.modifiers
            ):
                self.start_modifier_press(widget, event, key_event)
            return True

        self.cancel_press_session()
        if key_event != "Backspace":
            self.host.suggestions_ui.clear_suggestion_override(update=False)

        if event.button == 3:
            if key_event not in self.modifiers:
                self.emit_shifted_key(key_event)
            return True

        if event.button != 1:
            return False

        if key_event == "CapsLock":
            self.toggle_caps_lock()
            self.consume_modifiers()
            return False

        if key_event in self.modifiers:
            self.start_modifier_press(widget, event, key_event)
            return False

        self.start_press_session(widget, event, key_event)
        return False

    def on_header_key_press_event(self, widget, event, spec):
        """Handle a configured header key with optional alternatives."""
        key_event = spec.get("key", "Esc")
        if event.type in (
            Gdk.EventType._2BUTTON_PRESS,
            Gdk.EventType._3BUTTON_PRESS,
        ):
            if (
                event.type == Gdk.EventType._2BUTTON_PRESS
                and key_event in self.modifiers
            ):
                self.start_modifier_press(widget, event, key_event)
            return True

        self.cancel_press_session()
        if key_event != "Backspace":
            self.host.suggestions_ui.clear_suggestion_override(update=False)

        if event.button == 3:
            if key_event not in self.modifiers:
                self.emit_configured_key(key_event, force_shift=True)
            return True

        if event.button != 1:
            return False

        if key_event == "CapsLock":
            self.toggle_caps_lock()
            self.consume_modifiers()
            return False

        if key_event in self.modifiers:
            self.start_modifier_press(widget, event, key_event)
            return False

        options = []
        for alternative in spec.get("alternatives", ()):
            key = alternative.get("key")
            if not key:
                continue
            label = alternative.get("label") or spec.get(
                "attribute_labels", {}
            ).get(key, key)
            options.append((label, KeyAlternative(key, label)))

        self.start_press_session(
            widget,
            event,
            key_event,
            alternatives=tuple(options),
            custom=True,
            allow_gesture=False,
        )
        return False

    def start_modifier_press(self, widget, event, key_event):
        if self._modifier_double_press and self._modifier_double_key == key_event:
            # Some backends may send both a normal press and a _2BUTTON_PRESS
            # for the same physical click; only handle the second press once.
            return

        self.cancel_press_session()
        self.host.suggestions_ui.clear_suggestion_override(update=False)

        self._modifier_press_key = key_event
        self._modifier_press_widget = widget
        self._modifier_long_press_triggered = False

        if self.is_modifier_double_click(key_event, event):
            self._modifier_double_press = True
            self._modifier_double_key = key_event
            self.cancel_modifier_delay()
            self.restore_modifier_before_single(key_event)
            return

        self._modifier_double_press = False
        self._modifier_double_key = None
        self._modifier_last_single.pop(key_event, None)

        self._modifier_delay_source = GLib.timeout_add(
            self.host.modifier_long_press_delay_ms,
            self.on_modifier_long_press,
            key_event,
        )

    def is_modifier_double_click(self, key_event, event):
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            return True
        record = self._modifier_last_single.get(key_event)
        if record is None:
            return False
        timestamp, _state = record
        elapsed_ms = (time.monotonic() - timestamp) * 1000.0
        return elapsed_ms <= self.get_modifier_double_click_ms()

    def get_modifier_double_click_ms(self):
        settings = Gtk.Settings.get_default()
        if settings is not None:
            try:
                return int(settings.get_property("gtk-double-click-time"))
            except (TypeError, ValueError):
                pass
        return MODIFIER_DOUBLE_CLICK_FALLBACK_MS

    def restore_modifier_before_single(self, key_event):
        record = self._modifier_last_single.pop(key_event, None)
        if record is None:
            return
        _timestamp, state = record
        self.set_modifier_state(key_event, state)

    def on_modifier_long_press(self, key_event):
        self._modifier_delay_source = None
        if (
            self._modifier_press_key != key_event
            or self._modifier_double_press
        ):
            return False

        self._modifier_long_press_triggered = True
        # Panel actions open as soon as the hold threshold is reached, just
        # like the state-changing actions. The panel is pinned, so it survives
        # the release.
        self.apply_modifier_action(key_event, self.host.modifier_long_action)
        return False

    def ensure_modifier_options_panel(self):
        if self._modifier_options_panel is None:
            self._modifier_options_panel = ModifierOptionsPanel(
                self.apply_modifier_choice,
                self.host.grid_ui.grid_overlay,
                tooltips=not self.host.lockscreen_mode,
            )
        return self._modifier_options_panel

    def ensure_modifier_options_popover(self):
        if self.modifier_options_popover is None:
            self.modifier_options_popover = self.ensure_modifier_options_panel()
        return self.modifier_options_popover

    def show_modifier_options(self, key_event):
        if self._modifier_press_widget is None:
            return

        popover = self.ensure_modifier_options_popover()
        popover.show(
            key_event,
            self._modifier_press_widget,
            [
                ("Off", MODIFIER_OFF, "action-unavailable-symbolic", False),
                ("1 key", MODIFIER_ONESHOT, "input-keyboard-symbolic", False),
                ("Locked", MODIFIER_LOCKED, "changes-prevent-symbolic", False),
                ("Emit once", MODIFIER_DIRECT, "document-send-symbolic", True),
                (
                    "Emit locked",
                    MODIFIER_DIRECT_LOCKED,
                    "document-send-symbolic",
                    True,
                ),
            ],
            current_value=self.modifier_states.get(key_event),
        )

    def finish_modifier_press(self, event):
        key_event = self._modifier_press_key
        if key_event is None:
            return

        self.cancel_modifier_delay()

        if self._modifier_double_press:
            self._modifier_double_press = False
            self._modifier_double_key = None
            action = self.host.modifier_double_action
            if action == MODIFIER_ACTION_PANEL:
                self.show_modifier_options(key_event)
            else:
                self.apply_modifier_action(key_event, action)
            self.cancel_modifier_session()
            return

        if self._modifier_long_press_triggered:
            # The long-press action already ran when the threshold was
            # reached; showing it again here would rebuild and reposition an
            # open panel.
            self.cancel_modifier_session()
            return

        previous_state = self.modifier_states.get(key_event, MODIFIER_OFF)
        action = self.host.modifier_single_action
        if action == MODIFIER_ACTION_PANEL:
            self.show_modifier_options(key_event)
        elif previous_state == MODIFIER_DIRECT_LOCKED and action in (
            MODIFIER_ACTION_ONESHOT,
            MODIFIER_ACTION_LOCKED,
        ):
            # Direct-locked remains useful: a single tap sends the modifier
            # key itself instead of silently changing to another mode.
            self.emit_modifier_direct(key_event)
        elif previous_state == MODIFIER_LOCKED:
            # A single tap on a locked modifier disarms it, even when the
            # configured single-click action is One key.
            self.apply_modifier_action(key_event, MODIFIER_ACTION_OFF)
        else:
            self.apply_modifier_action(key_event, action)

        self._modifier_last_single[key_event] = (
            time.monotonic(),
            previous_state,
        )
        self.cancel_modifier_session()

    def apply_modifier_action(self, key_event, action):
        if action == MODIFIER_ACTION_PANEL:
            self.show_modifier_options(key_event)
            return

        state = self.modifier_states.get(key_event, MODIFIER_OFF)
        if action == MODIFIER_ACTION_ONESHOT:
            self.set_modifier_state(
                key_event,
                (
                    MODIFIER_OFF
                    if state == MODIFIER_ONESHOT
                    else MODIFIER_ONESHOT
                ),
            )
            return
        if action == MODIFIER_ACTION_LOCKED:
            self.set_modifier_state(
                key_event,
                (
                    MODIFIER_OFF
                    if state == MODIFIER_LOCKED
                    else MODIFIER_LOCKED
                ),
            )
            return
        self.set_modifier_state(key_event, MODIFIER_OFF)

    def apply_modifier_choice(self, key_event, choice):
        if choice not in MODIFIER_STATES:
            return

        if choice == MODIFIER_DIRECT:
            self.emit_modifier_direct(key_event)
            self.set_modifier_state(key_event, MODIFIER_OFF)
            return

        if choice == MODIFIER_DIRECT_LOCKED:
            self.set_modifier_state(key_event, MODIFIER_DIRECT_LOCKED)
            return

        self.set_modifier_state(key_event, choice)

    def emit_modifier_direct(self, key_event):
        modifiers = {
            modifier: self.modifiers[modifier] for modifier in MODIFIER_KEYS
        }
        modifiers[key_event] = False

        if self.gesture_controller is not None:
            self.gesture_controller.note_non_gesture_key()
        self.host.suggestions_ui.track_current_word(key_event, modifiers)
        self.backend.emit_key(key_event, modifiers)
        self.consume_modifiers()

    def cancel_modifier_delay(self):
        if self._modifier_delay_source is not None:
            GLib.source_remove(self._modifier_delay_source)
            self._modifier_delay_source = None

    def cancel_modifier_session(self):
        self.cancel_modifier_delay()
        self._modifier_press_key = None
        self._modifier_press_widget = None
        self._modifier_long_press_triggered = False
        self._modifier_double_press = False
        self._modifier_double_key = None

    def start_press_session(
        self,
        widget,
        event,
        key_event,
        alternatives=(),
        custom=False,
        allow_gesture=True,
    ):
        self.cancel_press_session()

        if custom:
            hold_action = None
            if (
                self.host.alternatives_enabled
                and alternatives
                and (
                    not self.host.key_repeat_enabled
                    or self.host.hold_priority == HOLD_PRIORITY_ALTERNATIVES
                )
            ):
                hold_action = HOLD_ACTION_ALTERNATIVES
            elif self.host.key_repeat_enabled:
                hold_action = HOLD_ACTION_REPEAT
        else:
            hold_action = self.get_hold_action(key_event)
        if self.host.suggestions_ui.has_active_command_modifier():
            # Shortcuts must be emitted immediately; neither long-press
            # alternatives nor key repeat should take over a modified key.
            hold_action = None
        can_gesture = allow_gesture and self.can_start_gesture(key_event)

        self._press_widget = widget
        self._press_key_event = key_event
        self._press_anchor = self.get_overlay_point(widget, event)
        self._press_started_at = time.monotonic() if can_gesture else None
        self._press_pending_samples = []
        if can_gesture:
            anchor_x, anchor_y = self._press_anchor
            self._press_pending_samples.append(
                TraceSample(anchor_x, anchor_y, 0.0)
            )
        self._press_state = "pending"
        self._press_hold_action = hold_action
        self._press_can_gesture = can_gesture
        self._press_primary_emitted = False
        self._press_modifier_reset_pending = False
        self._press_custom = custom
        self._press_alternatives = tuple(alternatives)

        # Gesture-capable keys and keys with an alternatives popup must wait:
        # their primary character is emitted on release, or by the hold action.
        # A repeat keeps one-shot modifiers alive until the key is released,
        # because the whole hold is one logical key event.
        if not can_gesture and hold_action != HOLD_ACTION_ALTERNATIVES:
            keep_modifiers = hold_action == HOLD_ACTION_REPEAT
            self.emit_press_key(key_event, keep_modifiers=keep_modifiers)
            if keep_modifiers:
                self._press_modifier_reset_pending = True
            self._press_primary_emitted = True

        if hold_action == HOLD_ACTION_ALTERNATIVES:
            self.delay_source = GLib.timeout_add(
                self.host.KEY_REPEAT_DELAY_MS,
                self.show_alternatives_for_press,
                key_event,
            )
        elif hold_action == HOLD_ACTION_REPEAT:
            self.delay_source = GLib.timeout_add(
                self.host.KEY_REPEAT_DELAY_MS, self.start_repeat, key_event
            )

    def cancel_press_session(self):
        self.cancel_modifier_session()
        self.stop_key_repeat()
        if self.modifier_options_popover is not None:
            self.modifier_options_popover.hide()
        if self.alternatives_popup is not None:
            self.alternatives_popup.hide()
        if self._press_modifier_reset_pending:
            self._press_modifier_reset_pending = False
            self.consume_modifiers()
        self._press_widget = None
        self._press_key_event = None
        self._press_anchor = None
        self._press_started_at = None
        self._press_pending_samples = []
        self._press_state = None
        self._press_hold_action = None
        self._press_can_gesture = False
        self._press_primary_emitted = False
        self._press_custom = False
        self._press_alternatives = ()

    def can_start_gesture(self, key_event: str) -> bool:
        return (
            self.gesture_controller is not None
            and self.host.suggestions_ui.text_prediction_enabled
            and self.gesture_controller.can_start_gesture(key_event)
        )

    def get_overlay_point(self, widget, event):
        translated = widget.translate_coordinates(self.host.grid_ui.grid_overlay, 0, 0)
        if translated is None:
            allocation = widget.get_allocation()
            translated = (allocation.x, allocation.y)
        return (translated[0] + event.x, translated[1] + event.y)

    def get_gesture_elapsed_ms(
        self, now: float | None = None
    ) -> float | None:
        if self._press_started_at is None:
            return None
        if now is None:
            now = time.monotonic()
        return max(0.0, (now - self._press_started_at) * 1000.0)

    def get_gesture_start_distance(self) -> float:
        if self.gesture_controller is not None:
            pitch = self.gesture_controller.get_reference_key_pitch()
        else:
            pitch = self.host.BASE_KEY_HEIGHT
        return max(
            self.host.GESTURE_START_MIN_DISTANCE,
            pitch * self.host.GESTURE_START_DISTANCE_FACTOR,
        )

    def ensure_alternatives_popup(self):
        if self.alternatives_popup is None:
            module = importlib.import_module(f"{__package__}.ui.alternatives")
            self.alternatives_popup = module.AlternativesPopup(
                self.host, self.host.grid_ui.grid_overlay
            )
        return self.alternatives_popup

    def show_alternatives_for_press(self, key_event):
        if hasattr(self, "delay_source"):
            del self.delay_source
        if (
            self._press_state != "pending"
            or self._press_key_event != key_event
            or self._press_hold_action != HOLD_ACTION_ALTERNATIVES
            or self._press_widget is None
        ):
            return False

        if self._press_custom:
            options = self._press_alternatives
        else:
            options = self.host.layouts.get_alternatives_for_press(key_event)
        if not options:
            return False

        self._press_state = "alternatives"
        self._press_started_at = None
        self._press_pending_samples = []
        popup = self.ensure_alternatives_popup()
        popup.show_options(
            self._press_widget,
            key_event,
            options,
            char_mode=True,
        )
        return False

    def on_key_button_motion_event(self, widget, event, key_event):
        if self._press_widget is not widget or self._press_state is None:
            return False

        if self._press_state == "alternatives":
            if self.alternatives_popup is not None:
                self.alternatives_popup.update_selection(
                    self.get_overlay_point(widget, event)
                )
            return False

        if self._press_state == "swipe":
            if self.gesture_controller is not None:
                self.gesture_controller.handle_key_motion(
                    widget,
                    event,
                    elapsed_ms=self.get_gesture_elapsed_ms(),
                )
            return False

        if self._press_state != "pending" or not self._press_can_gesture:
            return False

        point = self.get_overlay_point(widget, event)
        anchor = self._press_anchor
        if anchor is None:
            return False

        self._press_pending_samples.append(
            TraceSample(
                point[0],
                point[1],
                self.get_gesture_elapsed_ms(),
            )
        )
        delta_x = point[0] - anchor[0]
        delta_y = point[1] - anchor[1]
        threshold = self.get_gesture_start_distance()
        if delta_x * delta_x + delta_y * delta_y < threshold * threshold:
            return False

        self._press_state = "swipe"
        self.stop_key_repeat()
        samples = self._press_pending_samples
        self._press_pending_samples = []
        if self.gesture_controller is not None:
            self.gesture_controller.begin_gesture_with_samples(
                widget, self._press_key_event, samples
            )
        return False

    def clear_button_state(self, widget):
        widget.set_state_flags(
            widget.get_state_flags()
            & ~(
                Gtk.StateFlags.ACTIVE
                | Gtk.StateFlags.PRELIGHT
                | Gtk.StateFlags.FOCUSED
            ),
            True,
        )
        return False

    def on_key_button_release_event(self, widget, event, key_event):
        if event.button != 1:
            return False

        GLib.idle_add(self.clear_button_state, widget)

        if (
            self._modifier_press_key is not None
            and self._modifier_press_key == key_event
            and self._modifier_press_widget is widget
        ):
            self.finish_modifier_press(event)
            return False

        if self._press_widget is not widget or self._press_state is None:
            self.stop_key_repeat()
            return False

        state = self._press_state
        press_key_event = self._press_key_event

        if state == "alternatives":
            selected = None
            if self.alternatives_popup is not None:
                selected = self.alternatives_popup.get_selected_value()

            emitted = False
            if isinstance(selected, KeyAlternative):
                if self._press_custom:
                    self.emit_configured_key(selected.key_event)
                else:
                    self.emit_key(selected.key_event)
                emitted = True
            elif selected is not None:
                emitted = self.emit_character(selected)

            if not emitted and not self._press_primary_emitted:
                self.emit_press_key(press_key_event)
            self.cancel_press_session()
            return False

        if state == "swipe":
            handled = False
            if self.gesture_controller is not None:
                handled = self.gesture_controller.handle_key_release(
                    widget,
                    event,
                    press_key_event,
                    elapsed_ms=self.get_gesture_elapsed_ms(),
                )
            if not handled and not self._press_primary_emitted:
                self.emit_press_key(press_key_event)
            self.cancel_press_session()
            return False

        if state == "repeat":
            self.cancel_press_session()
            return False

        if not self._press_primary_emitted:
            self.emit_press_key(press_key_event)
        self.cancel_press_session()
        return False

    def on_key_button_clicked(self, widget, key_event):
        """Fallback for backends where the release event is not delivered.

        The normal path finishes the press session in the release handler. If a
        synthetic/touch backend still reports a completed click, emit the
        deferred primary character instead of losing the keystroke entirely.
        """
        if self._press_widget is not widget or self._press_state != "pending":
            return False
        if not self._press_primary_emitted:
            self.emit_press_key(key_event)
        self.cancel_press_session()
        return False

    def stop_key_repeat(self):
        for attribute in ("delay_source", "repeat_source"):
            source = getattr(self, attribute, None)
            if source is not None:
                GLib.source_remove(source)
                delattr(self, attribute)
        self._repeat_key_event = None

    def start_repeat(self, key_event):
        if hasattr(self, "delay_source"):
            del self.delay_source

        if self._press_state is not None:
            if (
                self._press_state != "pending"
                or self._press_key_event != key_event
                or self._press_hold_action != HOLD_ACTION_REPEAT
            ):
                return False
            self._press_state = "repeat"
            self._press_started_at = None
            self._press_pending_samples = []
            if not self._press_primary_emitted:
                self.emit_press_key(key_event, keep_modifiers=True)
                self._press_modifier_reset_pending = True
                self._press_primary_emitted = True

        self._repeat_key_event = key_event
        self.repeat_source = GLib.timeout_add(
            self.host.key_repeat_interval_ms, self.repeat_key, key_event
        )
        return False

    def repeat_key(self, key_event):
        if self._repeat_key_event != key_event:
            return False
        self.emit_press_key(key_event, keep_modifiers=True)
        return True

    def emit_shifted_key(self, key_event):
        modifiers = dict(self.modifiers)
        modifiers["Shift_L"] = True
        self.emit_key(key_event, modifiers)

    def emit_press_key(self, key_event, keep_modifiers=False):
        if self._press_custom:
            self.emit_configured_key(
                key_event, keep_modifiers=keep_modifiers
            )
        else:
            self.emit_key(key_event, keep_modifiers=keep_modifiers)

    def emit_configured_key(
        self, key, keep_modifiers=False, force_shift=False
    ):
        """Emit a configured key name or layout character."""
        if isinstance(key, str) and len(key) == 1:
            key_event, layout_modifiers = self.character_to_key_event(key)
            if key_event is not None:
                modifiers = dict(self.modifiers)
                for modifier, active in layout_modifiers.items():
                    if active:
                        modifiers[modifier] = True
                if force_shift:
                    modifiers["Shift_L"] = True
                if self.gesture_controller is not None:
                    self.gesture_controller.note_non_gesture_key()
                self.host.suggestions_ui.track_current_word(
                    key_event, modifiers
                )
                self.backend.emit_key(key_event, modifiers)
                if not keep_modifiers:
                    self.consume_modifiers()
                return True

        modifiers = None
        if force_shift:
            modifiers = dict(self.modifiers)
            modifiers["Shift_L"] = True
        self.emit_key(key, modifiers=modifiers, keep_modifiers=keep_modifiers)
        return True

    def emit_key(self, key_event, modifiers=None, keep_modifiers=False):
        active_modifiers = self.modifiers if modifiers is None else modifiers
        if self.gesture_controller is not None:
            self.gesture_controller.note_non_gesture_key()
        self.host.suggestions_ui.track_current_word(key_event, active_modifiers)
        self.backend.emit_key(key_event, active_modifiers)
        if not keep_modifiers:
            self.consume_modifiers()

    def emit_text(self, text):
        for char in text:
            key_event, modifiers = self.character_to_key_event(char)
            if key_event is None:
                continue
            self.backend.emit_key(key_event, modifiers)

    def emit_character(self, char):
        key_event, modifiers = self.character_to_key_event(char)
        if key_event is None:
            return False

        if self.gesture_controller is not None:
            self.gesture_controller.note_non_gesture_key()
        self.host.suggestions_ui.track_current_word(key_event, modifiers)
        self.backend.emit_key(key_event, modifiers)
        self.consume_modifiers()
        return True

    def character_to_key_event(self, char):
        modifiers = {modifier: False for modifier in MODIFIER_KEYS}

        if char == " ":
            return "Space", modifiers

        key_event_with_shift = self.host.layouts.layout_character_lookup.get(char)
        if key_event_with_shift is not None:
            key_event, needs_shift, needs_altgr = key_event_with_shift
            if self.caps_lock_active and char.isalpha():
                needs_shift = not needs_shift
            if needs_altgr:
                modifiers["Alt_R"] = True
            if needs_shift:
                modifiers["Shift_L"] = True
            return key_event, modifiers

        return None, modifiers
