"""Layout selection, orientation handling and key-map helpers."""
import logging
import os
from typing import Any

from .constants import (
    DEFAULT_KEYBOARD_LAYOUT,
    MODIFIER_KEYS,
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
)
from .context import ControllerBase, LayoutHost
from .gtk import Gdk, GLib
from .key_alternatives import KeyAlternativeContext
from .key_alternatives import collect_key_alternatives as collect_alternatives
from .key_templates import (
    ARRANGEMENTS,
    DEFAULT_ARRANGEMENT,
    normalize_arrangement,
    validate_arrangement,
)
from .keymaps import F_KEYS, merge_key_map
from .layouts import (
    KeyAlternative,
    build_effective_layout,
    discover_language_metadata,
    discover_layouts,
    get_default_layout_key,
    get_layout_choices,
    load_keyboard_layout,
)

logger = logging.getLogger(__name__)

KEY_ALTERNATIVE_NAMES = frozenset(F_KEYS) | {
    "Esc",
    "Escape",
    "Home",
    "End",
    "Del",
    "Delete",
}


class LayoutController(ControllerBase[LayoutHost]):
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
        self._active_layout_config = None
        self._effective_layout = None
        self._effective_layout_source = None
        self._effective_layout_hidden = None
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
            self.apply_layout(target)
        else:
            self.host.settings_io.save_settings()
            self.host.suggestions_ui.set_language(self.host.language)
        self.host.settings_ui.refresh_settings_comboboxes()
        self.refresh_header_layout_selector()

    def language_label(self, language=None):
        language = language or self.host.language
        metadata = self.language_metadata.get(language, {})
        return metadata.get("label", language)

    def find_packaged_layout(self, language, xkb_layout, xkb_variant):
        """Return the packaged layout that mirrors this exact XKB source."""
        metadata = self.language_metadata.get(language)
        if not metadata:
            return None
        if not self.get_layouts_for_language(language):
            return None
        packaged_layout = metadata.get("xkb_layout")
        if not packaged_layout:
            # User-provided language packages are treated as the default
            # layout.  They cannot describe a non-default XKB variant.
            if xkb_variant:
                return None
            return self.resolve_layout_for_orientation(
                language, self.current_orientation
            )
        if packaged_layout != xkb_layout:
            return None
        packaged_variant = metadata.get("xkb_variant") or ""
        if packaged_variant != (xkb_variant or ""):
            return None
        return self.resolve_layout_for_orientation(
            language, self.current_orientation
        )

    def ensure_generated_layouts(
        self,
        language,
        xkb_layout,
        xkb_variant=None,
        options=(),
        model="pc105",
        styles=("compact",),
        arrangement=None,
    ):
        """Generate the requested XKB styles for a language when missing.

        Returns ``(ids, generated)`` where ``ids`` maps style names to layout
        keys and ``generated`` is true when files had to be written.
        """
        from .platform import xkb_layouts

        styles = xkb_layouts.normalize_styles(styles)
        arrangement = self.resolve_xkb_arrangement(arrangement)
        all_ids = xkb_layouts.generated_layout_ids(xkb_layout, xkb_variant)
        ids = {style: all_ids[style] for style in styles}
        if all(layout_id in self.keyboard_layouts for layout_id in ids.values()):
            return ids, False

        layouts = xkb_layouts.generate_layouts(
            language,
            xkb_layout,
            xkb_variant or None,
            options=options,
            model=model,
            styles=styles,
            arrangement=arrangement,
        )
        description = xkb_layouts.description_for(
            xkb_layout, xkb_variant, language
        )
        user_dir = os.path.join(self.host.CONFIG_DIR, "languages")
        xkb_layouts.write_generated_layouts(
            user_dir,
            language,
            xkb_layout,
            xkb_variant or "",
            layouts,
            description=description,
            write_metadata=language not in self.language_metadata,
        )
        self.refresh_layout_discovery()
        return ids, True

    def refresh_layout_discovery(self):
        """Re-read layout and language metadata from disk."""
        layout_dir = os.path.join(self.host.CONFIG_DIR, "languages")
        self.keyboard_layouts = discover_layouts(layout_dir)
        self.language_metadata = discover_language_metadata(layout_dir)
        self.keyboard_layout_choices = get_layout_choices(
            self.keyboard_layouts
        )
        if self.keyboard_layout not in self.keyboard_layouts:
            self.keyboard_layout = get_default_layout_key(
                self.keyboard_layouts
            )
        self._active_layout_config = None
        self.invalidate_effective_layout()

    def reload_current_layout(self, rediscover=False):
        """Reload the active layout file from disk.

        When ``rediscover`` is true, the language layout directories are
        rescanned first so new or removed layout files are picked up as well.
        """
        if rediscover:
            self.refresh_layout_discovery()
        target = self.normalize_keyboard_layout(self.keyboard_layout)
        self.apply_layout(target)
        self.host.settings_ui.refresh_settings_comboboxes()

    def reload_layouts(self):
        """Reload discovered layouts and rebuild the active keyboard."""
        self.reload_current_layout(rediscover=True)

    def resolve_xkb_arrangement(self, arrangement=None):
        if arrangement is None:
            return normalize_arrangement(
                getattr(
                    self.host,
                    "xkb_arrangement",
                    DEFAULT_ARRANGEMENT,
                )
            )
        return validate_arrangement(arrangement)

    def regenerate_current_language(
        self,
        styles=("compact",),
        options=(),
        model="pc105",
        arrangement=None,
    ):
        """Regenerate selected XKB layouts for the active language only."""
        from .platform import xkb_layouts

        try:
            styles = xkb_layouts.normalize_styles(styles)
            arrangement = self.resolve_xkb_arrangement(arrangement)
        except ValueError as exc:
            return str(exc)

        language = self.host.language
        sources = set()
        for metadata in self.keyboard_layouts.values():
            if metadata.get("language", metadata.get("id")) != language:
                continue
            generated = metadata.get("generated")
            if not isinstance(generated, dict):
                continue
            if generated.get("source") != "xkb":
                continue
            key = (
                generated.get("layout"),
                generated.get("variant") or "",
            )
            if key[0]:
                sources.add(key)

        metadata = self.language_metadata.get(language, {})
        if metadata.get("xkb_layout"):
            sources.add(
                (
                    metadata["xkb_layout"],
                    metadata.get("xkb_variant") or "",
                )
            )

        if not sources:
            return (
                f"No XKB layout is known for {self.language_label(language)}."
            )

        existing = set(self.keyboard_layouts)
        generated_count = 0
        new_count = 0
        for xkb_layout, xkb_variant in sorted(sources):
            all_ids = xkb_layouts.generated_layout_ids(
                xkb_layout, xkb_variant
            )
            new_count += sum(
                1
                for style in styles
                if all_ids[style] not in existing
            )
            layouts = xkb_layouts.generate_layouts(
                language,
                xkb_layout,
                xkb_variant or None,
                options=options,
                model=model,
                styles=styles,
                arrangement=arrangement,
            )
            description = xkb_layouts.description_for(
                xkb_layout, xkb_variant, language
            )
            user_dir = os.path.join(self.host.CONFIG_DIR, "languages")
            xkb_layouts.write_generated_layouts(
                user_dir,
                language,
                xkb_layout,
                xkb_variant,
                layouts,
                description=description,
                write_metadata=language not in self.language_metadata,
            )
            generated_count += len(layouts)

        self.reload_layouts()
        noun = "layout" if generated_count == 1 else "layouts"
        arrangement_label = dict(ARRANGEMENTS).get(
            arrangement, arrangement
        )
        return (
            f"Regenerated {generated_count} {noun} for "
            f"{self.language_label(language)} ({arrangement_label}, "
            f"{new_count} new)."
        )


    def get_screen_orientation(self):
        display = Gdk.Display.get_default()
        monitor = None
        if display is not None:
            window = self.host.get_window()
            if window is not None:
                try:
                    monitor = display.get_monitor_at_window(window)
                except Exception:
                    logger.debug("Recovered from error in LayoutController.get_screen_orientation", exc_info=True)
                    monitor = None
            if monitor is None:
                try:
                    monitor = display.get_primary_monitor()
                except Exception:
                    logger.debug("Recovered from error in LayoutController.get_screen_orientation", exc_info=True)
                    monitor = None
            if monitor is None:
                try:
                    if display.get_n_monitors() > 0:
                        monitor = display.get_monitor(0)
                except Exception:
                    logger.debug("Recovered from error in LayoutController.get_screen_orientation", exc_info=True)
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
        # The appearance profile follows the physical screen orientation even
        # when the layout itself is locked.
        appearance_ui = getattr(self.host, "appearance_ui", None)
        if appearance_ui is not None:
            appearance_ui.clear_profile_override(apply=False)
            appearance_ui.apply_active_profile()
        if self.host.layout_lock:
            return False
        self.apply_orientation_layout()
        return False

    def apply_orientation_layout(self):
        target = self.resolve_layout_for_orientation(
            self.host.language, self.current_orientation
        )
        if target != self.keyboard_layout:
            self.apply_layout(target)
        self.refresh_header_layout_selector()
        self.host.settings_ui.refresh_settings_comboboxes()

    def get_layout_config(self):
        if getattr(self, "_active_layout_config", None) is None:
            self.current_layout_error = None
            metadata = self.keyboard_layouts[self.keyboard_layout]
            try:
                self._active_layout_config = load_keyboard_layout(metadata["path"])
            except (OSError, ValueError) as exc:
                self._active_layout_config = None
                self.current_layout_error = {
                    "path": metadata["path"],
                    "error": str(exc),
                }
                return None
        return self._active_layout_config

    def set_layout_config(self, config):
        """Replace the active layout configuration and invalidate derived data."""
        self._active_layout_config = config
        self.invalidate_effective_layout()

    def invalidate_effective_layout(self):
        self._effective_layout = None
        self._effective_layout_source = None
        self._effective_layout_hidden = None

    def get_effective_layout(self):
        config = self.get_layout_config()
        if config is None:
            self.invalidate_effective_layout()
            return None
        hidden = frozenset(self.hidden_row_ids)
        if (
            self._effective_layout is None
            or self._effective_layout_source is not config
            or self._effective_layout_hidden != hidden
        ):
            self._effective_layout = build_effective_layout(config, hidden)
            self._effective_layout_source = config
            self._effective_layout_hidden = hidden
        return self._effective_layout

    def get_active_key_rows(self):
        effective = self.get_effective_layout()
        if effective is None:
            return []
        return [list(row) for row in effective.rows]

    def get_active_key_shapes(self):
        effective = self.get_effective_layout()
        if effective is None:
            return {}
        return effective.key_shapes

    def get_active_row_settings(self):
        config = self.get_layout_config()
        return config.get("row_settings", ()) if config is not None else ()

    def get_visible_row_settings(self):
        """Return row settings aligned with the visible key rows."""
        effective = self.get_effective_layout()
        if effective is None:
            return ()
        return tuple(effective.row_settings)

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

    def _layout_state(self, layout_id=None, language=None):
        language = language if language is not None else self.host.language
        layout_id = layout_id or self.keyboard_layout
        states = getattr(self.host, "layout_states", {})
        if not isinstance(states, dict):
            return {}
        language_states = states.get(language, {})
        if not isinstance(language_states, dict):
            return {}
        state = language_states.get(layout_id, {})
        return state if isinstance(state, dict) else {}

    def sync_hidden_rows_from_state(self, layout_id=None):
        """Load the persisted hidden rows for the active layout."""
        state = self._layout_state(layout_id)
        raw_rows = state.get("rows", {})
        if not isinstance(raw_rows, dict):
            raw_rows = {}
        persisted = {
            row_id
            for row_id, row_state in raw_rows.items()
            if isinstance(row_state, dict) and row_state.get("hidden") is True
        }
        valid = {
            setting["id"]
            for setting in self.get_active_row_settings()
            if setting.get("hideable")
        }
        self.hidden_row_ids = persisted & valid
        self.invalidate_effective_layout()

    def _set_row_state_hidden(self, row_id, hidden):
        language = self.host.language
        layout_id = self.keyboard_layout
        states = getattr(self.host, "layout_states", None)
        if not isinstance(states, dict):
            return

        if hidden:
            language_states = states.setdefault(language, {})
            if not isinstance(language_states, dict):
                language_states = {}
                states[language] = language_states
            state = language_states.setdefault(layout_id, {})
            if not isinstance(state, dict):
                state = {}
                language_states[layout_id] = state
            rows = state.setdefault("rows", {})
            if not isinstance(rows, dict):
                rows = {}
                state["rows"] = rows
            row_state = rows.setdefault(row_id, {})
            if not isinstance(row_state, dict):
                row_state = {}
                rows[row_id] = row_state
            row_state["hidden"] = True
            return

        language_states = states.get(language)
        if not isinstance(language_states, dict):
            return
        state = language_states.get(layout_id)
        if not isinstance(state, dict):
            return
        rows = state.get("rows")
        if not isinstance(rows, dict):
            return
        row_state = rows.get(row_id)
        if isinstance(row_state, dict):
            row_state.pop("hidden", None)
            if not row_state:
                rows.pop(row_id, None)
        if not rows:
            state.pop("rows", None)
        if not state:
            language_states.pop(layout_id, None)
        if not language_states:
            states.pop(language, None)

    def set_row_hidden(self, row_id, hidden):
        """Hide or show a row and persist the layout state."""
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
            self.invalidate_effective_layout()
            self._set_row_state_hidden(row_id, hidden)
            self._refresh_after_row_visibility_change()
            self.host.settings_io.save_settings()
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

    @staticmethod
    def _gdk_keymap() -> Any:
        try:
            display = Gdk.Display.get_default()
            return (
                Gdk.Keymap.get_for_display(display)
                if display is not None
                else None
            )
        except Exception:
            logger.debug(
                "Recovered from error in LayoutController._discover_altgr_maps",
                exc_info=True,
            )
            return None

    @staticmethod
    def _load_uinput() -> Any:
        try:
            import uinput

            return uinput
        except ImportError:
            return None

    @staticmethod
    def _evdev_code(symbol: Any, uinput: Any) -> Any:
        if isinstance(symbol, (list, tuple)):
            candidates = symbol
        else:
            candidates = (symbol,)
        for candidate in candidates:
            if not isinstance(candidate, str):
                continue
            value = getattr(uinput, candidate, None)
            if isinstance(value, (tuple, list)) and len(value) >= 1:
                return value[-1]
        return None

    @staticmethod
    def _printable_char(code: Any) -> str | None:
        if not code:
            return None
        char = chr(code)
        if len(char) == 1 and char.isprintable():
            return char
        return None

    @staticmethod
    def _translate_unicode(keymap: Any, hardware_code: int, modifiers: int = 0) -> Any:
        ok, keyval, _, _level, _ = keymap.translate_keyboard_state(
            hardware_code, modifiers, 0
        )
        return Gdk.keyval_to_unicode(keyval) if ok else None

    def _apply_keymap_translation(
        self,
        keymap: Any,
        key_event: str,
        symbol: Any,
        uinput: Any,
        shifted_map: dict[str, str],
        altgr_map: dict[str, str],
        altgr_shift_map: dict[str, str],
    ) -> None:
        code = self._evdev_code(symbol, uinput)
        if code is None:
            return
        hardware_code = code + 8
        primary = self._translate_unicode(keymap, hardware_code)
        shifted = self._translate_unicode(
            keymap, hardware_code, Gdk.ModifierType.SHIFT_MASK
        )
        shifted_char = self._printable_char(shifted)
        if shifted_char is not None and shifted != primary:
            shifted_map[key_event] = shifted_char
        altgr = self._translate_unicode(
            keymap, hardware_code, Gdk.ModifierType.MOD5_MASK
        )
        altgr_char = self._printable_char(altgr)
        if altgr_char is not None and altgr not in (primary, shifted):
            altgr_map[key_event] = altgr_char
        altgr_shift = self._translate_unicode(
            keymap,
            hardware_code,
            Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.MOD5_MASK,
        )
        altgr_shift_char = self._printable_char(altgr_shift)
        if altgr_shift_char is not None and altgr_shift not in (
            primary,
            shifted,
            altgr,
        ):
            altgr_shift_map[key_event] = altgr_shift_char

    def _discovery_key_events(self) -> list[str]:
        key_events = []
        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event not in key_events:
                    key_events.append(key_event)
        return key_events

    def _discover_keymap_maps(
        self, keymap: Any, uinput: Any, config: Any
    ) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
        shifted_map: dict[str, str] = {}
        altgr_map: dict[str, str] = {}
        altgr_shift_map: dict[str, str] = {}
        key_map = merge_key_map(config)
        for key_event in self._discovery_key_events():
            if key_event in MODIFIER_KEYS:
                continue
            try:
                symbol = key_map.get(key_event, key_event)
                self._apply_keymap_translation(
                    keymap,
                    key_event,
                    symbol,
                    uinput,
                    shifted_map,
                    altgr_map,
                    altgr_shift_map,
                )
            except Exception:
                logger.debug(
                    "Recovered from error in LayoutController._discover_altgr_maps",
                    exc_info=True,
                )
                continue
        return shifted_map, altgr_map, altgr_shift_map

    def _discover_altgr_maps(self) -> Any:
        """Discover AltGr characters from the layout and the Gdk keymap."""
        config = self.get_layout_config() or {}
        layout_altgr = dict(config.get("altgr", {}))
        layout_altgr_shift = dict(config.get("altgr_shift", {}))
        shifted_map: dict[str, str] = {}
        altgr_map: dict[str, str] = {}
        altgr_shift_map: dict[str, str] = {}
        if not config.get("generated"):
            keymap = self._gdk_keymap()
            uinput = self._load_uinput() if keymap is not None else None
            if keymap is not None and uinput is not None:
                shifted_map, altgr_map, altgr_shift_map = (
                    self._discover_keymap_maps(keymap, uinput, config)
                )
        altgr_map.update(layout_altgr)
        altgr_shift_map.update(layout_altgr_shift)
        self.altgr_map = altgr_map
        self.altgr_shift_map = altgr_shift_map
        self.discovered_shifted_map = shifted_map
        return altgr_map, altgr_shift_map



    def _layout_lookup_key_events(
        self,
        key_labels: Any,
        shifted_map: Any,
        config: Any,
    ) -> list[str]:
        key_events = []
        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event not in key_events:
                    key_events.append(key_event)
        for mapping in (
            key_labels,
            shifted_map,
            self.altgr_map,
            self.altgr_shift_map,
        ):
            for key_event in mapping:
                if key_event not in key_events:
                    key_events.append(key_event)
        hidden_map = config.get("hidden_alternatives") or {}
        if isinstance(hidden_map, dict):
            for hidden_list in hidden_map.values():
                if not isinstance(hidden_list, (list, tuple)):
                    continue
                for hidden_key in hidden_list:
                    if (
                        isinstance(hidden_key, str)
                        and hidden_key not in key_events
                    ):
                        key_events.append(hidden_key)
        return key_events

    @staticmethod
    def _add_key_label_lookup(
        lookup: dict[str, tuple[str, bool, bool]],
        key_event: str,
        key_label: str,
        shifted_map: Any,
    ) -> None:
        if len(key_label) == 1 and key_label.isprintable():
            if key_label.isalpha():
                lookup[key_label.lower()] = (key_event, False, False)
                lookup[key_label.upper()] = (key_event, True, False)
            else:
                lookup[key_label] = (key_event, False, False)
        shifted_label = shifted_map.get(key_event)
        if (
            isinstance(shifted_label, str)
            and len(shifted_label) == 1
            and shifted_label.isprintable()
        ):
            lookup[shifted_label] = (key_event, True, False)

    @staticmethod
    def _add_altgr_lookup(
        lookup: dict[str, tuple[str, bool, bool]],
        mapping: Any,
        shifted: bool,
    ) -> None:
        for key_event, char in mapping.items():
            if (
                len(char) == 1
                and char.isprintable()
                and char not in lookup
            ):
                lookup[char] = (key_event, shifted, True)

    @staticmethod
    def _add_layout_key_map_lookup(
        lookup: dict[str, tuple[str, bool, bool]],
        layout_key_map: Any,
    ) -> None:
        for key_label in layout_key_map:
            if len(key_label) != 1 or not key_label.isalpha():
                continue
            lower = key_label.lower()
            upper = key_label.upper()
            if len(lower) == 1 and lower not in lookup:
                lookup[lower] = (key_label, False, False)
            if len(upper) == 1 and upper not in lookup:
                lookup[upper] = (key_label, True, False)

    def refresh_layout_character_lookup(self) -> None:
        self._discover_altgr_maps()
        lookup: dict[str, tuple[str, bool, bool]] = {}
        key_labels = self.get_active_key_labels()
        shifted_map = self.get_active_shifted_map()
        config = self.get_layout_config() or {}
        key_events = self._layout_lookup_key_events(
            key_labels, shifted_map, config
        )
        for key_event in key_events:
            if key_event in MODIFIER_KEYS:
                continue
            self._add_key_label_lookup(
                lookup,
                key_event,
                key_labels.get(key_event, key_event),
                shifted_map,
            )
        self._add_altgr_lookup(lookup, self.altgr_map, False)
        self._add_altgr_lookup(lookup, self.altgr_shift_map, True)
        layout_key_map = (self.get_layout_config() or {}).get("key_map", {})
        self._add_layout_key_map_lookup(lookup, layout_key_map)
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
        context = KeyAlternativeContext(
            key_events=tuple(self._visible_key_events()),
            rows=tuple(tuple(row) for row in self.get_active_key_rows()),
            labels=self.get_active_key_labels(),
            shifted_map=self.get_active_shifted_map(),
            altgr_map=self.altgr_map,
            altgr_shift_map=self.altgr_shift_map,
        )
        return collect_alternatives(config, context)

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
            logger.warning(
                "Unreachable alternatives in layout '%s': %s",
                self.keyboard_layout,
                formatted,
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
        if config is None:
            self.row_key_alternatives = alternatives
            return

        labels = self.get_active_key_labels()
        hidden_key_extras = {}
        if "hidden" in (config.get("alternative_include") or ()):
            hidden_map = config.get("hidden_alternatives") or {}
            visible = set(self._visible_key_events())
            if isinstance(hidden_map, dict):
                for host, hidden_list in hidden_map.items():
                    if not isinstance(hidden_list, (list, tuple)):
                        continue
                    collected = []
                    seen = {host}
                    for hidden_key in hidden_list:
                        if (
                            hidden_key not in KEY_ALTERNATIVE_NAMES
                            or hidden_key in seen
                        ):
                            continue
                        seen.add(hidden_key)
                        collected.append(
                            KeyAlternative(
                                hidden_key,
                                labels.get(hidden_key, hidden_key),
                            )
                        )
                    if collected:
                        hidden_key_extras[host] = tuple(collected)
                        if host in visible:
                            alternatives[host] = collected

        effective = self.get_effective_layout()
        if self.hidden_row_ids and effective is not None:
            rows = effective.all_rows
            settings = effective.all_row_settings
            if len(settings) == len(rows):
                settings_by_id = {
                    setting["id"]: (index, setting)
                    for index, setting in enumerate(settings)
                }
                row_keys = [
                    [key for key in row if not key.isspace()]
                    for row in rows
                ]

                for row_index, setting in enumerate(settings):
                    if setting["id"] in self.hidden_row_ids:
                        continue
                    references = setting.get("takeover_rows") or ()
                    if not references:
                        continue

                    for key_index, visible_key in enumerate(
                        row_keys[row_index]
                    ):
                        existing = list(alternatives.get(visible_key, ()))
                        seen = {visible_key}
                        seen.update(item.key_event for item in existing)
                        collected = existing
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
                                for extra in hidden_key_extras.get(
                                    alternative.key_event, ()
                                ):
                                    if extra.key_event in seen:
                                        continue
                                    seen.add(extra.key_event)
                                    collected.append(extra)

                        if collected:
                            alternatives[visible_key] = collected

        self.row_key_alternatives = {
            host: tuple(values)
            for host, values in alternatives.items()
            if values
        }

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
        shift_active = (
            self.host.input.modifiers["Shift_L"]
            or self.host.input.modifiers["Shift_R"]
        )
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
        self.apply_layout(normalized_layout)
        self.host.settings_ui.refresh_settings_comboboxes()

    def apply_layout(self, layout_key):
        """Apply a layout by key and refresh all dependent UI state."""
        self.host.input.cancel_press_session()
        normalized_layout = self.normalize_keyboard_layout(layout_key)
        self.keyboard_layout = normalized_layout
        self._active_layout_config = None
        self.invalidate_effective_layout()
        metadata = self.keyboard_layouts[normalized_layout]
        self.host.language = metadata.get("language", normalized_layout)
        self.layout_variant = metadata.get("variant", "default")
        self.sync_hidden_rows_from_state()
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
        refresh_header_keys = getattr(
            self.host.header_ui, "refresh_header_key_labels", None
        )
        if refresh_header_keys is not None:
            refresh_header_keys()
        self.host.settings_ui.refresh_row_visibility_controls()
        if rebuilt and self.host.input.gesture_controller is not None:
            self.host.input.gesture_controller.refresh_layout_cache()
            self.host.input.gesture_controller.queue_overlay_draw()

    def refresh_header_layout_selector(self):
        self.host.tray.populate_tray_layout_menu()
        selector = getattr(self.host.header_ui, "layout_selector", None)
        if selector is None:
            return
        choices = self.get_layout_choices_for_language(self.host.language)
        if not choices:
            choices = self.keyboard_layout_choices
        self.host.header_ui.set_layout_choices(choices, self.keyboard_layout)

    def on_configure_event_orientation(self, widget, event):
        self.refresh_orientation()
        return False
