"""Layout selection, orientation handling and key-map helpers."""

import os
import unicodedata

from .constants import (
    DEFAULT_KEYBOARD_LAYOUT,
    MODIFIER_KEYS,
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
)
from .gtk import Gdk, GLib, Gtk
from .keymaps import merge_key_map
from .layouts import (
    KeyAlternative,
    discover_language_metadata,
    discover_layouts,
    get_default_layout_key,
    get_layout_choices,
    load_keyboard_layout,
)


from .context import ControllerBase


class LayoutController(ControllerBase):
    """Layout resolution, orientation, AltGr maps and alternatives."""

    def __init__(self, host):
        super().__init__(host)
        layout_dir = os.path.join(host.CONFIG_DIR, "languages")
        self.keyboard_layouts = discover_layouts(layout_dir)
        self.language_metadata = discover_language_metadata(layout_dir)
        self.keyboard_layout_choices = get_layout_choices(self.keyboard_layouts)
        self.key_alternatives = {}
        self.row_key_alternatives = {}
        self.keyboard_layout = DEFAULT_KEYBOARD_LAYOUT
        self.layout_variant = "default"
        self.current_orientation = ORIENTATION_PORTRAIT
        self._syncing_layout_items = False
        self._active_layout_config = None
        self.current_layout_error = None
        self.layout_character_lookup = {}
        self.altgr_map = {}
        self.altgr_shift_map = {}
        self.discovered_shifted_map = {}
        self.hidden_row_ids = set()

    def normalize_keyboard_layout(self, layout_key):
        if layout_key in self.keyboard_layouts:
            return layout_key
        return get_default_layout_key(self.keyboard_layouts)

    def get_layouts_for_language(self, language):
        layouts = [
            (layout_key, metadata)
            for layout_key, metadata in self.keyboard_layouts.items()
            if metadata.get("language", layout_key) == language
        ]

        def sort_key(item):
            layout_key, metadata = item
            order = metadata.get("order")
            if isinstance(order, int):
                return (0, order, layout_key)
            return (1, 0, layout_key)

        return sorted(layouts, key=sort_key)

    def get_layout_choices_for_language(self, language):
        labels = dict(self.keyboard_layout_choices)
        return [
            (
                layout_key,
                labels.get(layout_key, metadata.get("label", layout_key)),
            )
            for layout_key, metadata in self.get_layouts_for_language(language)
        ]

    def get_preferred_layout(self, language, orientation):
        preference = self.host.layout_preferences.get(language, {}).get(orientation)
        if preference in self.keyboard_layouts:
            metadata = self.keyboard_layouts[preference]
            if metadata.get("language", preference) == language:
                return preference
        return None

    def get_default_variant_layout(self, language, variant):
        if not isinstance(variant, str) or not variant:
            return None
        for layout_key, metadata in self.get_layouts_for_language(language):
            if metadata.get("variant", "default") == variant:
                return layout_key
        return None

    def resolve_layout_for_orientation(self, language, orientation):
        language = self.host.language_detector.normalize_language(language)
        other_orientation = (
            ORIENTATION_LANDSCAPE
            if orientation == ORIENTATION_PORTRAIT
            else ORIENTATION_PORTRAIT
        )

        preferred = self.get_preferred_layout(language, orientation)
        if preferred is not None:
            return preferred

        defaults = getattr(self, "language_metadata", {}).get(language, {})
        for key in (
            f"default_{orientation}",
            f"default_{other_orientation}",
        ):
            layout_key = self.get_default_variant_layout(language, defaults.get(key))
            if layout_key is not None:
                return layout_key

        fallback = self.get_preferred_layout(language, other_orientation)
        if fallback is not None:
            return fallback

        layouts = self.get_layouts_for_language(language)
        if layouts:
            return layouts[0][0]

        return get_default_layout_key(self.keyboard_layouts)

    def apply_language(self, language):
        language = self.host.language_detector.normalize_language(language)
        self.host.language = language
        target = self.resolve_layout_for_orientation(language, self.current_orientation)
        if target != self.keyboard_layout:
            self._apply_layout(target)
        else:
            self.host.settings_io.save_settings()
            self.host.suggestions_ui.set_language(self.host.language)
        self.host.settings_ui.refresh_settings_comboboxes()
        self.refresh_header_layout_selector()

    def get_screen_orientation(self):
        display = Gdk.Display.get_default()
        monitor = None
        if display is not None:
            window = self.host.get_window()
            if window is not None:
                try:
                    monitor = display.get_monitor_at_window(window)
                except Exception:
                    monitor = None
            if monitor is None:
                try:
                    monitor = display.get_primary_monitor()
                except Exception:
                    monitor = None
            if monitor is None:
                try:
                    if display.get_n_monitors() > 0:
                        monitor = display.get_monitor(0)
                except Exception:
                    monitor = None

        if monitor is not None:
            geometry = monitor.get_geometry()
            if geometry.width > 0 and geometry.height > 0:
                return (
                    ORIENTATION_LANDSCAPE
                    if geometry.width > geometry.height
                    else ORIENTATION_PORTRAIT
                )

        width, height = self.host.get_size()
        if width > 1 and height > 1:
            return (
                ORIENTATION_LANDSCAPE
                if width > height
                else ORIENTATION_PORTRAIT
            )
        return ORIENTATION_PORTRAIT

    def connect_orientation_monitoring(self):
        display = Gdk.Display.get_default()
        if display is not None:
            try:
                display.connect("monitor-changed", self.on_display_monitor_changed)
            except (TypeError, AttributeError):
                pass

        try:
            screen = Gdk.Screen.get_default()
        except AttributeError:
            screen = None
        if screen is not None:
            try:
                screen.connect("size-changed", self.on_screen_size_changed)
            except TypeError:
                pass

    def on_display_monitor_changed(self, display, monitor=None):
        GLib.idle_add(self.refresh_orientation)
        return False

    def on_screen_size_changed(self, screen):
        GLib.idle_add(self.refresh_orientation)
        return False

    def refresh_orientation(self):
        orientation = self.get_screen_orientation()
        if orientation == self.current_orientation:
            return False

        self.current_orientation = orientation
        if self.host.layout_lock:
            return False
        self.apply_orientation_layout()
        return False

    def apply_orientation_layout(self):
        target = self.resolve_layout_for_orientation(
            self.host.language, self.current_orientation
        )
        if target != self.keyboard_layout:
            self._apply_layout(target)
        self.refresh_header_layout_selector()
        self.host.settings_ui.refresh_settings_comboboxes()

    def get_layout_config(self):
        if getattr(self, "_active_layout_config", None) is None:
            self.current_layout_error = None
            metadata = self.keyboard_layouts[self.keyboard_layout]
            try:
                self._active_layout_config = load_keyboard_layout(metadata["path"])
            except (OSError, ValueError) as exc:
                self.current_layout_error = {
                    "path": metadata["path"],
                    "error": str(exc),
                }
                return None
        return self._active_layout_config

    def get_active_key_rows(self):
        config = self.get_layout_config()
        if config is None:
            return []

        rows = config["rows"]
        if not self.hidden_row_ids:
            return rows

        row_settings = config.get("row_settings") or ()
        if len(row_settings) != len(rows):
            return rows

        return [
            row
            for row, setting in zip(rows, row_settings)
            if setting.get("id") not in self.hidden_row_ids
        ]

    def get_active_row_settings(self):
        config = self.get_layout_config()
        return config.get("row_settings", ()) if config is not None else ()

    def get_row_visibility_options(self):
        """Return the rows that the active layout allows hiding."""
        return tuple(
            {
                "id": setting["id"],
                "label": setting["label"],
                "hidden": setting["id"] in self.hidden_row_ids,
            }
            for setting in self.get_active_row_settings()
            if setting.get("hideable")
        )

    def set_row_hidden(self, row_id, hidden):
        """Hide or show a row at runtime.

        The state is intentionally kept in memory only; it is not written to
        the user configuration.
        """
        setting = next(
            (
                setting
                for setting in self.get_active_row_settings()
                if setting["id"] == row_id
            ),
            None,
        )
        if setting is None or not setting.get("hideable"):
            return False

        hidden = bool(hidden)
        changed = (row_id in self.hidden_row_ids) != hidden
        if hidden:
            self.hidden_row_ids.add(row_id)
        else:
            self.hidden_row_ids.discard(row_id)

        if changed:
            self._refresh_after_row_visibility_change()
        return True

    def _refresh_after_row_visibility_change(self):
        self.host.input.cancel_press_session()
        self.refresh_layout_character_lookup()
        rebuilt = self.host.grid_ui.rebuild_keyboard_grid()
        if rebuilt:
            self.current_layout_error = None
        self.host.suggestions_ui.update_suggestions()
        if rebuilt and self.host.input.gesture_controller is not None:
            self.host.input.gesture_controller.refresh_layout_cache()
            self.host.input.gesture_controller.queue_overlay_draw()

    def get_active_key_labels(self):
        config = self.get_layout_config()
        return config["labels"] if config is not None else {}

    def get_active_shifted_map(self):
        shifted = dict(getattr(self, "discovered_shifted_map", {}))
        config = self.get_layout_config()
        if config is not None:
            shifted.update(config.get("shifted", {}))
        return shifted

    def _discover_altgr_maps(self):
        """Discover AltGr and Shift+AltGr characters using the Gdk keymap."""
        altgr_map = {}
        altgr_shift_map = {}
        shifted_map = {}
        self.altgr_map = altgr_map
        self.altgr_shift_map = altgr_shift_map
        self.discovered_shifted_map = shifted_map

        try:
            display = Gdk.Display.get_default()
            if not display:
                return altgr_map, altgr_shift_map
            keymap = Gdk.Keymap.get_for_display(display)
        except Exception:
            return altgr_map, altgr_shift_map

        try:
            import uinput
        except ImportError:
            return altgr_map, altgr_shift_map

        config = self.get_layout_config()
        if config is None:
            return altgr_map, altgr_shift_map

        def evdev_code(sym):
            if isinstance(sym, (list, tuple)):
                candidates = sym
            else:
                candidates = (sym,)
            for candidate in candidates:
                if not isinstance(candidate, str):
                    continue
                v = getattr(uinput, candidate, None)
                if isinstance(v, (tuple, list)) and len(v) >= 1:
                    return v[-1]
            return None

        key_map = merge_key_map(config)

        key_events = []
        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event not in key_events:
                    key_events.append(key_event)

        for key_event in key_events:
            if key_event in MODIFIER_KEYS:
                continue
            try:
                symbol = key_map.get(key_event, key_event)
                code = evdev_code(symbol)
                if code is None:
                    continue
                hw = code + 8

                ok, kv, _, level, _ = keymap.translate_keyboard_state(hw, 0, 0)
                primary = Gdk.keyval_to_unicode(kv) if ok else None

                ok, kv, _, level, _ = keymap.translate_keyboard_state(
                    hw, Gdk.ModifierType.SHIFT_MASK, 0
                )
                shifted = Gdk.keyval_to_unicode(kv) if ok else None

                if shifted and shifted != primary:
                    ch = chr(shifted)
                    if len(ch) == 1 and ch.isprintable():
                        shifted_map[key_event] = ch

                ok, kv, _, level, _ = keymap.translate_keyboard_state(
                    hw, Gdk.ModifierType.MOD5_MASK, 0
                )
                altgr = Gdk.keyval_to_unicode(kv) if ok else None

                ok, kv, _, level, _ = keymap.translate_keyboard_state(
                    hw,
                    Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.MOD5_MASK,
                    0,
                )
                altgr_shift = Gdk.keyval_to_unicode(kv) if ok else None

                if altgr and altgr not in (primary, shifted):
                    ch = chr(altgr)
                    if len(ch) == 1 and ch.isprintable():
                        altgr_map[key_event] = ch

                if altgr_shift and altgr_shift not in (primary, shifted, altgr):
                    ch = chr(altgr_shift)
                    if len(ch) == 1 and ch.isprintable():
                        altgr_shift_map[key_event] = ch
            except Exception:
                continue

        # Overlay explicit "altgr" values from the layout JSON.
        for key_event, altgr_char in self.get_layout_config().get("altgr", {}).items():
            altgr_map[key_event] = altgr_char

        self.altgr_map = altgr_map
        self.altgr_shift_map = altgr_shift_map
        self.discovered_shifted_map = shifted_map
        return altgr_map, altgr_shift_map

    def refresh_layout_character_lookup(self):
        self._discover_altgr_maps()
        lookup = {}
        key_labels = self.get_active_key_labels()
        shifted_map = self.get_active_shifted_map()

        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event in MODIFIER_KEYS:
                    continue

                key_label = key_labels.get(key_event, key_event)
                if len(key_label) == 1:
                    if key_label.isalpha():
                        lookup[key_label.lower()] = (key_event, False, False)
                        lookup[key_label.upper()] = (key_event, True, False)
                    else:
                        lookup[key_label] = (key_event, False, False)

                shifted_label = shifted_map.get(key_event)
                if shifted_label is not None:
                    lookup[shifted_label] = (key_event, True, False)

        for key_event, altgr_char in self.altgr_map.items():
            lookup[altgr_char] = (key_event, False, True)

        for key_event, char in self.altgr_shift_map.items():
            if char not in lookup:
                lookup[char] = (key_event, True, True)

        # Layouts may define characters in key_map that are not present as
        # visible keys. This is what makes it possible to keep a compact
        # layout while still reaching accented characters through long-press
        # alternatives. Only explicit layout entries are considered here, so
        # the default A-Z key map cannot leak characters into unrelated
        # (for example non-Latin) layouts.
        layout_key_map = (self.get_layout_config() or {}).get("key_map", {})
        for key_label in layout_key_map:
            if len(key_label) != 1 or not key_label.isalpha():
                continue
            lower = key_label.lower()
            upper = key_label.upper()
            if len(lower) == 1 and lower not in lookup:
                lookup[lower] = (key_label, False, False)
            if len(upper) == 1 and upper not in lookup:
                lookup[upper] = (key_label, True, False)

        self.layout_character_lookup = lookup
        self.refresh_key_alternatives()
        self.refresh_row_key_alternatives()

    def _visible_key_events(self):
        events = []
        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event in MODIFIER_KEYS or key_event in events:
                    continue
                events.append(key_event)
        return events

    def collect_key_alternatives(self, config):
        """Collect explicit and generated alternatives for the active layout."""
        alternatives = {}

        def add(key_event, char):
            if (
                key_event is None
                or not isinstance(char, str)
                or len(char) != 1
                or not char.isprintable()
            ):
                return
            alternatives.setdefault(key_event, []).append(char)

        raw = (config or {}).get("alternatives", {})
        if isinstance(raw, dict):
            for key_event, chars in raw.items():
                for char in chars:
                    add(key_event, char)

        key_events = self._visible_key_events()
        visible = set(key_events)
        labels = self.get_active_key_labels()
        visible_labels = {
            labels.get(key_event, key_event) for key_event in key_events
        }

        for group in (config or {}).get("alternative_include", ()):
            if group == "accents":
                base_keys = {}
                for key_event in key_events:
                    label = labels.get(key_event, key_event)
                    if len(label) == 1 and label.isalpha():
                        base_keys.setdefault(label.upper(), key_event)

                for label in (config or {}).get("key_map", {}):
                    if len(label) != 1 or not label.isalpha():
                        continue
                    if label in visible_labels:
                        continue
                    decomposed = unicodedata.normalize("NFD", label)
                    if len(decomposed) <= 1:
                        continue
                    base = decomposed[0].upper()
                    key_event = base_keys.get(base)
                    if key_event is not None:
                        add(key_event, label)
            elif group == "digit_shift":
                shifted = self.get_active_shifted_map()
                for key_event in key_events:
                    label = labels.get(key_event, key_event)
                    if len(label) == 1 and label.isdigit():
                        char = shifted.get(key_event)
                        if char:
                            add(key_event, char)
            elif group == "altgr":
                for key_event, char in self.altgr_map.items():
                    if key_event in visible and not char.isalpha():
                        add(key_event, char)
            elif group == "altgr_shift":
                for key_event, char in self.altgr_shift_map.items():
                    if key_event in visible and not char.isalpha():
                        add(key_event, char)
            elif group == "rare_letters":
                for source in (self.altgr_map, self.altgr_shift_map):
                    for key_event, char in source.items():
                        if key_event in visible and char.isalpha():
                            add(key_event, char)
            elif group == "shift":
                for key_event, char in self.get_active_shifted_map().items():
                    if key_event in visible:
                        add(key_event, char)
            else:
                print(f"Warning: Unknown alternative_include group: {group}")

        auto_sources = (config or {}).get("auto_alternatives", ())
        if "altgr" in auto_sources:
            for key_event, char in (config or {}).get("altgr", {}).items():
                add(key_event, char)
        if "shifted" in auto_sources:
            for key_event, char in (config or {}).get("shifted", {}).items():
                add(key_event, char)

        return alternatives

    def refresh_key_alternatives(self):
        config = self.get_layout_config()
        raw_alternatives = self.collect_key_alternatives(config)

        resolved = {}
        skipped = []
        for key_event, chars in raw_alternatives.items():
            usable = []
            seen = set()
            for char in chars:
                if (
                    not isinstance(char, str)
                    or len(char) != 1
                    or not char.isprintable()
                ):
                    skipped.append(char)
                    continue

                normalized = char.lower()
                if normalized in seen:
                    continue
                if (
                    len(key_event) == 1
                    and key_event.isalpha()
                    and normalized == key_event.lower()
                ):
                    continue
                if char not in self.layout_character_lookup:
                    skipped.append(char)
                    continue

                seen.add(normalized)
                usable.append(char)

            if usable:
                resolved[key_event] = tuple(usable)

        self.key_alternatives = resolved
        if skipped:
            formatted = ", ".join(repr(char) for char in skipped)
            print(
                "Warning: Unreachable alternatives in layout "
                f"'{self.keyboard_layout}': {formatted}"
            )

    def _collect_hidden_row_keys(
        self,
        key_index,
        source_id,
        offset,
        row_keys,
        settings_by_id,
        labels,
        visited,
    ):
        """Yield the effective hidden keys of one takeover source.

        A source contributes its own key at the offset position and, when it is
        hidden too, the keys it takes over from other hidden rows. A visible
        source contributes nothing, so a chain always stops at the first
        visible row. Spacers are already removed from ``row_keys`` so they do
        not consume alternative positions.
        """
        if source_id in visited or source_id not in self.hidden_row_ids:
            return
        source = settings_by_id.get(source_id)
        if source is None:
            return

        source_index, source_setting = source
        hidden_index = key_index + offset
        source_keys = row_keys[source_index]
        if 0 <= hidden_index < len(source_keys):
            hidden_key = source_keys[hidden_index]
            yield KeyAlternative(
                hidden_key, labels.get(hidden_key, hidden_key)
            )

        next_visited = visited | {source_id}
        for reference in source_setting.get("takeover_rows", ()):
            yield from self._collect_hidden_row_keys(
                key_index,
                reference["id"],
                offset + reference["offset"],
                row_keys,
                settings_by_id,
                labels,
                next_visited,
            )

    def refresh_row_key_alternatives(self):
        config = self.get_layout_config()
        alternatives = {}
        if config is not None and self.hidden_row_ids:
            rows = config["rows"]
            settings = config.get("row_settings") or ()
            if len(settings) == len(rows):
                settings_by_id = {
                    setting["id"]: (index, setting)
                    for index, setting in enumerate(settings)
                }
                row_keys = [
                    [key for key in row if not key.isspace()]
                    for row in rows
                ]
                labels = self.get_active_key_labels()

                for row_index, setting in enumerate(settings):
                    if setting["id"] in self.hidden_row_ids:
                        continue
                    references = setting.get("takeover_rows") or ()
                    if not references:
                        continue

                    for key_index, visible_key in enumerate(
                        row_keys[row_index]
                    ):
                        seen = {visible_key}
                        collected = []
                        for reference in references:
                            for alternative in self._collect_hidden_row_keys(
                                key_index,
                                reference["id"],
                                reference["offset"],
                                row_keys,
                                settings_by_id,
                                labels,
                                frozenset(),
                            ):
                                if alternative.key_event in seen:
                                    continue
                                seen.add(alternative.key_event)
                                collected.append(alternative)

                        if collected:
                            alternatives[visible_key] = tuple(collected)

        self.row_key_alternatives = alternatives

    def apply_backend_key_map(self):
        config = self.get_layout_config()
        if config is not None:
            self.host.input.backend.set_key_map(merge_key_map(config))
        self.host.input.update_input_warning()

    def get_key_alternatives(self, key_event):
        """Return the alternatives defined for a key in the active layout."""
        return tuple(self.key_alternatives.get(key_event, ()))

    def get_row_key_alternatives(self, key_event):
        """Return keys taken over from hidden rows for a key."""
        return tuple(self.row_key_alternatives.get(key_event, ()))

    def get_alternatives_for_press(self, key_event):
        """Return character and key alternatives in popup option form."""
        options = [
            (char, char)
            for char in self.get_key_alternatives_for_display(key_event)
        ]
        options.extend(
            (alternative.label, alternative)
            for alternative in self.get_row_key_alternatives(key_event)
        )
        return tuple(options)

    def get_key_alternatives_for_display(self, key_event):
        """Return alternatives with the same case as the key currently shows."""
        chars = self.get_key_alternatives(key_event)
        shift_active = self.host.input.modifiers["Shift_L"] or self.host.input.modifiers["Shift_R"]
        uppercase_active = shift_active != self.host.input.caps_lock_active

        display = []
        for char in chars:
            if char.isalpha():
                adjusted = char.upper() if uppercase_active else char.lower()
                if len(adjusted) == 1 and adjusted in self.layout_character_lookup:
                    char = adjusted
            display.append(char)
        return tuple(display)

    def has_key_alternatives(self, key_event):
        return bool(
            self.get_key_alternatives(key_event)
            or self.get_row_key_alternatives(key_event)
        )

    def set_keyboard_layout(self, layout_key):
        if layout_key == "auto":
            if not self.host.auto_layout:
                self.host.auto_layout = True
                self.host.language_detector._detect_and_apply_language()
                self.host.settings_io.save_settings()
            return

        normalized_layout = self.normalize_keyboard_layout(layout_key)
        metadata = self.keyboard_layouts[normalized_layout]
        language = metadata.get("language", normalized_layout)
        self.host.language = language
        self.host.layout_preferences.setdefault(language, {})[
            self.current_orientation
        ] = normalized_layout
        self._apply_layout(normalized_layout)
        self.host.settings_ui.refresh_settings_comboboxes()

    def _apply_layout(self, layout_key):
        self.host.input.cancel_press_session()
        normalized_layout = self.normalize_keyboard_layout(layout_key)
        if normalized_layout != self.keyboard_layout:
            self.hidden_row_ids = set()
        self.keyboard_layout = normalized_layout
        self._active_layout_config = None
        metadata = self.keyboard_layouts[normalized_layout]
        self.host.language = metadata.get("language", normalized_layout)
        self.layout_variant = metadata.get("variant", "default")
        self.refresh_layout_character_lookup()
        self.apply_backend_key_map()
        self.host.suggestions_ui.set_language(self.host.language)
        self.host.suggestions_ui.clear_suggestion_override(update=False)
        self.host.suggestions_ui.current_word = ""
        rebuilt = self.host.grid_ui.rebuild_keyboard_grid()
        if rebuilt:
            self.current_layout_error = None
        self.host.suggestions_ui.current_word = ""
        self.host.suggestions_ui.update_suggestions()
        self.host.tray.sync_tray_items()
        self.host.settings_io.save_settings()
        self.refresh_header_layout_selector()
        self.host.settings_ui.refresh_row_visibility_controls()
        if rebuilt and self.host.input.gesture_controller is not None:
            self.host.input.gesture_controller.refresh_layout_cache()
            self.host.input.gesture_controller.queue_overlay_draw()

    def refresh_header_layout_selector(self):
        self.host.tray.populate_tray_layout_menu()
        if getattr(self.host.header_ui, "layout_selector", None) is None:
            return
        self._syncing_layout_items = True
        try:
            if self.host.header_ui.layout_selector.get_model() is None:
                self.host.header_ui.layout_selector.set_model(Gtk.ListStore(str, str))
            self.host.header_ui.layout_selector.remove_all()
            choices = self.get_layout_choices_for_language(self.host.language)
            if not choices:
                choices = self.keyboard_layout_choices
            for layout_key, layout_name in choices:
                self.host.header_ui.layout_selector.append(layout_key, layout_name)
            self.host.header_ui.layout_selector.set_active_id(self.keyboard_layout)
        finally:
            self._syncing_layout_items = False

    def on_configure_event_orientation(self, widget, event):
        self.refresh_orientation()
        return False
