"""Settings dialog typing page builder."""

from __future__ import annotations

from ...constants import HOLD_PRIORITY_ALTERNATIVES, HOLD_PRIORITY_REPEAT
from ...gtk import Gtk


class TypingPageMixin:
    """Page-building methods for the settings dialog."""

    def _build_typing_page(self):
        typing_page = self.create_settings_page()
        self._build_typing_key_repeat(typing_page)
        self._build_typing_hold_priority(typing_page)
        self._build_typing_alternatives(typing_page)
        self._build_typing_interval(typing_page)
        self._build_typing_modifiers(typing_page)
        return typing_page

    def _build_typing_key_repeat(self, typing_page):
        key_repeat_check = Gtk.CheckButton(label="Enable Key Repeat")
        key_repeat_check.set_active(self.host.key_repeat_enabled)
        key_repeat_check.set_tooltip_text(
            "Hold a key to repeat it. The repeat interval is set below."
        )
        key_repeat_check.connect(
            "toggled", self.on_settings_key_repeat_toggled
        )
        typing_page.attach(key_repeat_check, 0, 0, 2, 1)
        self.settings_key_repeat_check = key_repeat_check

    def _build_typing_hold_priority(self, typing_page):
        hold_priority_label = Gtk.Label(label="Hold priority", xalign=0)
        hold_priority_label.set_tooltip_text(
            "Only applies while key repeat is enabled."
        )
        hold_priority_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        first_priority_button = None
        for priority, priority_label in (
            (HOLD_PRIORITY_ALTERNATIVES, "Alternatives first"),
            (HOLD_PRIORITY_REPEAT, "Repeat first"),
        ):
            if first_priority_button is None:
                priority_button = Gtk.RadioButton.new_with_label(
                    None, priority_label
                )
                first_priority_button = priority_button
            else:
                priority_button = Gtk.RadioButton.new_with_label_from_widget(
                    first_priority_button, priority_label
                )
            priority_button.connect(
                "toggled", self.on_settings_hold_mode_toggled, priority
            )
            hold_priority_box.pack_start(priority_button, False, False, 0)
            self.settings_hold_priority_buttons[priority] = priority_button

        typing_page.attach(hold_priority_label, 0, 1, 1, 1)
        typing_page.attach(hold_priority_box, 1, 1, 1, 1)

    def _build_typing_alternatives(self, typing_page):
        alternatives_check = Gtk.CheckButton(
            label="Show alternatives on long press"
        )
        alternatives_check.set_active(self.host.alternatives_enabled)
        alternatives_check.set_tooltip_text(
            "Open the character alternatives popup for keys that define "
            "them. Repeat first mode takes priority while key repeat is "
            "enabled."
        )
        alternatives_check.connect(
            "toggled", self.on_settings_alternatives_toggled
        )
        typing_page.attach(alternatives_check, 0, 2, 2, 1)
        self.settings_alternatives_check = alternatives_check

    def _build_typing_interval(self, typing_page):
        key_repeat_interval_label = Gtk.Label(
            label="Repeat Interval", xalign=0
        )
        key_repeat_interval = Gtk.SpinButton.new_with_range(
            self.host.KEY_REPEAT_MIN_INTERVAL_MS,
            self.host.KEY_REPEAT_MAX_INTERVAL_MS,
            self.host.KEY_REPEAT_INTERVAL_STEP_MS,
        )
        key_repeat_interval.set_numeric(True)
        key_repeat_interval.set_value(self.host.key_repeat_interval_ms)
        key_repeat_interval.set_tooltip_text(
            "Time between repeated key events (milliseconds)"
        )
        key_repeat_interval.connect(
            "value-changed", self.on_settings_key_repeat_interval_changed
        )
        self.settings_key_repeat_interval = key_repeat_interval
        interval_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        interval_box.pack_start(key_repeat_interval, False, False, 0)
        interval_box.pack_start(Gtk.Label(label="ms"), False, False, 0)
        typing_page.attach(key_repeat_interval_label, 0, 3, 1, 1)
        typing_page.attach(interval_box, 1, 3, 1, 1)

    def _build_typing_modifiers(self, typing_page):
        modifier_section = Gtk.Label(label="Modifier keys", xalign=0)
        typing_page.attach(modifier_section, 0, 4, 2, 1)
        for row, (gesture, label) in enumerate(
            (
                ("single", "Single click"),
                ("double", "Double click"),
                ("long", "Long press"),
            ),
            start=5,
        ):
            combo = self.create_modifier_action_combo(gesture)
            typing_page.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            typing_page.attach(combo, 1, row, 1, 1)
            self.settings_modifier_action_combos[gesture] = combo

        modifier_delay_label = Gtk.Label(label="Long-press delay", xalign=0)
        modifier_delay = Gtk.SpinButton.new_with_range(
            self.host.MODIFIER_LONG_PRESS_MIN_MS,
            self.host.MODIFIER_LONG_PRESS_MAX_MS,
            self.host.MODIFIER_LONG_PRESS_STEP_MS,
        )
        modifier_delay.set_numeric(True)
        modifier_delay.set_value(self.host.modifier_long_press_delay_ms)
        modifier_delay.set_tooltip_text(
            "How long a modifier key must be held before its long-press "
            "action is triggered (milliseconds)"
        )
        modifier_delay.connect(
            "value-changed", self.on_settings_modifier_long_press_delay_changed
        )
        self.settings_modifier_long_press_delay = modifier_delay
        modifier_delay_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        modifier_delay_box.pack_start(modifier_delay, False, False, 0)
        modifier_delay_box.pack_start(Gtk.Label(label="ms"), False, False, 0)
        typing_page.attach(modifier_delay_label, 0, 8, 1, 1)
        typing_page.attach(modifier_delay_box, 1, 8, 1, 1)

