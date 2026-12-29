"""Reading and writing settings.json."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Mapping
from typing import Any

from .coercion import normalize_bool
from .constants import (
    HOLD_PRIORITIES,
    HOLD_PRIORITY_ALTERNATIVES,
    MODIFIER_ACTIONS,
    MODIFIER_GESTURE_DEFAULTS,
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
)
from .context import ControllerBase, SettingsHost
from .dictionary.dictionaries import normalize_dictionary_config
from .gesture_algorithms import (
    DEFAULT_GESTURE_ALGORITHM_ID,
    normalize_algorithm_id,
)
from .key_templates import DEFAULT_ARRANGEMENT, normalize_arrangement
from .platform.panel import (
    DOCK_HEIGHT_DEFAULT,
    DOCK_HEIGHT_MAX,
    DOCK_HEIGHT_MIN,
    DOCK_MONITOR_BUILT_IN,
    DOCK_MONITOR_POLICIES,
    DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT,
    DOCK_RESIZE_HANDLE_HEIGHT_MAX,
    DOCK_RESIZE_HANDLE_HEIGHT_MIN,
    WINDOW_MODE_FLOATING,
    WINDOW_MODES,
)
from .ui.appearance import appearance_mode, dump_appearance, parse_appearance

logger = logging.getLogger(__name__)

CONFIG_VERSION = 1


class SettingsIOController(ControllerBase[SettingsHost]):
    """Settings persistence and normalization."""

    def _empty_config(self) -> dict[str, Any]:
        return {"version": CONFIG_VERSION, "settings": {}, "languages": {}}

    def read_settings(self) -> None:
        try:
            os.makedirs(self.host.CONFIG_DIR, exist_ok=True)
        except PermissionError:
            logger.warning(
                "No permission to create the config directory. "
                "Proceeding without it."
            )

        data = None
        if os.path.exists(self.host.CONFIG_FILE):
            try:
                with open(self.host.CONFIG_FILE, "r", encoding="utf-8") as config_file:
                    data = json.load(config_file)
                if not isinstance(data, dict):
                    raise ValueError("config root must be an object")
            except (OSError, ValueError, TypeError) as exc:
                logger.warning(
                    "Could not read config file (%s). Using default values.",
                    exc,
                )
                data = None

        if data is None:
            data = self._empty_config()
        self.host.config.clear()
        self.host.config.update(data)

        try:
            self._apply_config_data(data)
        except (TypeError, ValueError, KeyError) as exc:
            logger.warning(
                "Could not apply config file (%s). Using default values.",
                exc,
            )

    def _apply_config_data(self, data: Mapping[str, Any]) -> None:
        settings = data.get("settings", {})
        if not isinstance(settings, dict):
            settings = {}
        languages = data.get("languages", {})
        if not isinstance(languages, dict):
            languages = {}

        self.host.theme_warning = None
        self._apply_window_settings(settings)
        self._apply_appearance_settings(settings)
        self._apply_keyboard_settings(settings)
        self._apply_language_settings(languages)
        self.read_window_local_settings()

    def _apply_window_settings(self, settings: Mapping[str, Any]) -> None:
        self.host.start_minimized = self._read_bool(
            settings, "start_minimized", False
        )
        self.host.tray_icon_enabled = self._read_bool(
            settings, "tray_icon_enabled", True
        )
        self.host.gnome_indicator_enabled = self._read_bool(
            settings, "gnome_indicator_enabled", True
        )
        self.host.layout_lock = self._read_bool(
            settings, "layout_lock", False
        )
        self.host.sandbox_kwin_rule_notice_seen = self._read_bool(
            settings, "sandbox_kwin_rule_notice_seen", False
        )
        self.host.key_repeat_enabled = self._read_bool(
            settings, "key_repeat_enabled", True
        )
        self.host.key_repeat_interval_ms = max(
            self.host.KEY_REPEAT_MIN_INTERVAL_MS,
            min(
                self.host.KEY_REPEAT_MAX_INTERVAL_MS,
                self._read_int(
                    settings,
                    "key_repeat_interval_ms",
                    self.host.KEY_REPEAT_DEFAULT_INTERVAL_MS,
                ),
            ),
        )
        self.host.lockscreen_height = self.clamp_lockscreen_height(
            self._read_int(
                settings,
                "lockscreen_height",
                self.host.LOCKSCREEN_HEIGHT_DEFAULT,
            )
        )
        self.host.window_mode = self.normalize_window_mode(
            self._read_str(settings, "window_mode", WINDOW_MODE_FLOATING)
        )
        self.host.dock_height = self.clamp_dock_height(
            self._read_int(settings, "dock_height", DOCK_HEIGHT_DEFAULT)
        )
        self.host.dock_resize_handle_height = (
            self.clamp_dock_resize_handle_height(
                self._read_int(
                    settings,
                    "dock_resize_handle_height",
                    DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT,
                )
            )
        )
        self.host.dock_monitor = self.normalize_dock_monitor(
            self._read_str(
                settings, "dock_monitor", DOCK_MONITOR_BUILT_IN
            )
        )
        self.host.dock_last_output = self._read_str(
            settings, "dock_last_output", ""
        ).strip()

    def _apply_appearance_settings(self, settings: Mapping[str, Any]) -> None:
        appearance_raw = settings.get("appearance", {})
        if isinstance(appearance_raw, str):
            try:
                appearance_raw = json.loads(appearance_raw)
            except (TypeError, ValueError):
                appearance_raw = {}
        library = self.host.theme_library
        warnings = list(getattr(library, "warnings", [])) if library else []
        appearance = parse_appearance(
            appearance_raw,
            lockscreen_source_mode=appearance_mode(
                self.host.window_mode
            ),
            theme_library=library,
            warnings=warnings,
        )
        self.host.appearance = dump_appearance(appearance)
        if warnings:
            # Keep the first occurrence order while avoiding duplicates.
            seen = []
            for message in warnings:
                if message and message not in seen:
                    seen.append(message)
            self.host.theme_warning = "\n".join(seen)

    def _apply_keyboard_settings(self, settings: Mapping[str, Any]) -> None:
        hold_priority = self._read_str(
            settings, "hold_priority", HOLD_PRIORITY_ALTERNATIVES
        ).strip().lower()
        self.host.hold_priority = (
            hold_priority
            if hold_priority in HOLD_PRIORITIES
            else HOLD_PRIORITY_ALTERNATIVES
        )
        self.host.alternatives_enabled = self._read_bool(
            settings, "alternatives_enabled", True
        )
        self.host.modifier_single_action = self.read_modifier_action(
            settings,
            "modifier_single_action",
            MODIFIER_GESTURE_DEFAULTS["single"],
        )
        self.host.modifier_double_action = self.read_modifier_action(
            settings,
            "modifier_double_action",
            MODIFIER_GESTURE_DEFAULTS["double"],
        )
        self.host.modifier_long_action = self.read_modifier_action(
            settings,
            "modifier_long_action",
            MODIFIER_GESTURE_DEFAULTS["long"],
        )
        self.host.modifier_long_press_delay_ms = (
            self.host.input.clamp_modifier_long_press_delay(
                self._read_int(
                    settings,
                    "modifier_long_press_delay_ms",
                    self.host.MODIFIER_LONG_PRESS_DEFAULT_MS,
                )
            )
        )
        self.host.language = self.host.language_detector.normalize_language(
            self._read_str(settings, "language", "en")
        )
        self.host.auto_layout = self._read_bool(settings, "auto_layout", True)
        self.host.xkb_arrangement = normalize_arrangement(
            settings.get("xkb_arrangement", DEFAULT_ARRANGEMENT)
        )
        self.host.auto_show_on_focus = self._read_bool(
            settings, "auto_show_on_focus", True
        )
        self.host.auto_hide_enabled = self._read_bool(
            settings, "auto_hide_enabled", True
        )
        self.host.auto_visibility_enabled = self._read_bool(
            settings, "auto_visibility_enabled", True
        )

    def _apply_language_settings(self, languages: Mapping[str, Any]) -> None:
        self.host.layout_preferences = self._read_layout_preferences(languages)
        self.host.layout_states = self._read_layout_states(languages)
        self.host.dictionary_settings = self._read_dictionary_settings(
            languages
        )

    def _read_dictionary_settings(
        self, languages: Mapping[str, Any]
    ) -> dict[str, dict[str, Any]]:
        settings = {}
        for language, entry in languages.items():
            if (
                not isinstance(language, str)
                or not language
                or not isinstance(entry, dict)
            ):
                continue
            raw = entry.get("dictionary")
            if isinstance(raw, dict):
                settings[language] = normalize_dictionary_config(raw)
        return settings

    def _read_str(
        self, settings: Mapping[str, Any], key: str, default: str
    ) -> str:
        value = settings.get(key, default)
        if isinstance(value, str):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
        return default

    def _read_bool(
        self, settings: Mapping[str, Any], key: str, default: bool
    ) -> bool:
        return normalize_bool(settings.get(key, default), default)

    def _read_int(
        self, settings: Mapping[str, Any], key: str, default: int
    ) -> int:
        value = settings.get(key, default)
        if isinstance(value, bool):
            return default
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def _read_layout_preferences(
        self, languages: Mapping[str, Any]
    ) -> dict[str, Any]:
        preferences = {}
        for language, entry in languages.items():
            if (
                not isinstance(language, str)
                or not language
                or not isinstance(entry, dict)
            ):
                continue
            raw_preferences = entry.get("layout_preferences")
            if not isinstance(raw_preferences, dict):
                continue

            layout_preferences = {}
            for orientation in (ORIENTATION_PORTRAIT, ORIENTATION_LANDSCAPE):
                layout_key = raw_preferences.get(orientation)
                if layout_key not in self.host.layouts.keyboard_layouts:
                    continue
                metadata = self.host.layouts.keyboard_layouts[layout_key]
                if metadata.get("language", layout_key) == language:
                    layout_preferences[orientation] = layout_key
            if layout_preferences:
                preferences[language] = layout_preferences
        return preferences

    def _read_layout_row_states(self, raw_rows: Any) -> dict[str, Any]:
        rows: dict[str, Any] = {}
        if not isinstance(raw_rows, dict):
            return rows
        for row_id, raw_row in raw_rows.items():
            if (
                not isinstance(row_id, str)
                or not row_id
                or not isinstance(raw_row, dict)
            ):
                continue
            row_state = {
                key: value
                for key, value in raw_row.items()
                if key != "hidden"
            }
            if raw_row.get("hidden") is True:
                row_state["hidden"] = True
            if row_state:
                rows[row_id] = row_state
        return rows

    def _read_layout_state(self, raw_state: Mapping[str, Any]) -> dict[str, Any]:
        state = {
            key: value
            for key, value in raw_state.items()
            if key != "rows"
        }
        rows = self._read_layout_row_states(raw_state.get("rows"))
        if rows:
            state["rows"] = rows
        return state

    def _read_layout_states(
        self, languages: Mapping[str, Any]
    ) -> dict[str, Any]:
        states = {}
        for language, entry in languages.items():
            if (
                not isinstance(language, str)
                or not language
                or not isinstance(entry, dict)
            ):
                continue
            raw_states = entry.get("layout_states")
            if not isinstance(raw_states, dict):
                continue
            language_states = {}
            for layout_id, raw_state in raw_states.items():
                if (
                    not isinstance(layout_id, str)
                    or not layout_id
                    or not isinstance(raw_state, dict)
                ):
                    continue
                state = self._read_layout_state(raw_state)
                if state:
                    language_states[layout_id] = state
            if language_states:
                states[language] = language_states
        return states

    def read_window_local_settings(self) -> None:
        """Read per-window state from the already loaded configuration."""
        settings = self.host.config.get("settings", {})
        if not isinstance(settings, dict):
            settings = {}

        self.host.input.gesture_enabled = self._read_bool(
            settings, "gesture_enabled", True
        )
        self.host.input.gesture_visual_feedback_enabled = self._read_bool(
            settings,
            "gesture_visual_feedback_enabled",
            True,
        )
        self.host.input.gesture_algorithm_id = normalize_algorithm_id(
            self._read_str(
                settings,
                "gesture_algorithm",
                DEFAULT_GESTURE_ALGORITHM_ID,
            )
        )
        self.host.suggestions_ui.text_prediction_enabled = self._read_bool(
            settings,
            "text_prediction_enabled",
            True,
        )
        if not self.host.suggestions_ui.text_prediction_enabled:
            # Text Prediction is the master switch for dictionary-based
            # assistive features, including Touch Typing (swipe typing).
            self.host.input.gesture_enabled = False
        self.host.width = self._read_int(settings, "width", 0)
        self.host.height = self._read_int(settings, "height", 0)
        self.host.pos_x = self._read_int(settings, "pos_x", 0)
        self.host.pos_y = self._read_int(settings, "pos_y", 0)
        has_position = bool(self.host.pos_x or self.host.pos_y)
        self.host.position_saved = bool(
            has_position
            or self._read_bool(settings, "position_saved", False)
        )
        self.host.config_pos_x = self.host.pos_x
        self.host.config_pos_y = self.host.pos_y

    def read_modifier_action(
        self, settings: Mapping[str, Any], key: str, default: str
    ) -> str:
        value = self._read_str(settings, key, default).strip().lower()
        return value if value in MODIFIER_ACTIONS else default

    def clamp_lockscreen_height(self, height: Any) -> int:
        return max(
            self.host.LOCKSCREEN_HEIGHT_MIN,
            min(self.host.LOCKSCREEN_HEIGHT_MAX, int(round(float(height)))),
        )

    def normalize_window_mode(self, value: Any) -> str:
        value = str(value).strip().lower().replace("-", "_")
        return value if value in WINDOW_MODES else WINDOW_MODE_FLOATING

    def normalize_dock_monitor(self, value: Any) -> str:
        value = str(value).strip().lower().replace("-", "_")
        return (
            value
            if value in DOCK_MONITOR_POLICIES
            else DOCK_MONITOR_BUILT_IN
        )

    def clamp_dock_height(self, height: Any) -> int:
        return max(
            DOCK_HEIGHT_MIN,
            min(DOCK_HEIGHT_MAX, int(round(float(height)))),
        )

    def clamp_dock_resize_handle_height(self, height: Any) -> int:
        return max(
            DOCK_RESIZE_HANDLE_HEIGHT_MIN,
            min(
                DOCK_RESIZE_HANDLE_HEIGHT_MAX,
                int(round(float(height))),
            ),
        )

    def _build_settings_data(self) -> dict[str, Any]:
        return {
            "appearance": dump_appearance(self.host.appearance),
            "text_prediction_enabled": self.host.suggestions_ui.text_prediction_enabled,
            "start_minimized": self.host.start_minimized,
            "tray_icon_enabled": self.host.tray_icon_enabled,
            "gnome_indicator_enabled": self.host.gnome_indicator_enabled,
            "layout_lock": self.host.layout_lock,
            "sandbox_kwin_rule_notice_seen": (
                self.host.sandbox_kwin_rule_notice_seen
            ),
            "key_repeat_enabled": self.host.key_repeat_enabled,
            "key_repeat_interval_ms": self.host.key_repeat_interval_ms,
            "lockscreen_height": self.host.lockscreen_height,
            "window_mode": self.host.window_mode,
            "dock_height": self.host.dock_height,
            "dock_resize_handle_height": self.host.dock_resize_handle_height,
            "dock_monitor": self.host.dock_monitor,
            "dock_last_output": self.host.dock_last_output,
            "hold_priority": self.host.hold_priority,
            "alternatives_enabled": self.host.alternatives_enabled,
            "modifier_single_action": self.host.modifier_single_action,
            "modifier_double_action": self.host.modifier_double_action,
            "modifier_long_action": self.host.modifier_long_action,
            "modifier_long_press_delay_ms": self.host.modifier_long_press_delay_ms,
            "gesture_enabled": self.host.input.gesture_enabled,
            "gesture_visual_feedback_enabled": (
                self.host.input.gesture_visual_feedback_enabled
            ),
            "gesture_algorithm": self.host.input.gesture_algorithm_id,
            "language": self.host.language,
            "auto_layout": self.host.auto_layout,
            "xkb_arrangement": self.host.xkb_arrangement,
            "auto_show_on_focus": self.host.auto_show_on_focus,
            "auto_hide_enabled": self.host.auto_hide_enabled,
            "auto_visibility_enabled": self.host.auto_visibility_enabled,
            "width": self.host.width,
            "height": self.host.height,
            "pos_x": self.host.pos_x,
            "pos_y": self.host.pos_y,
            "position_saved": bool(
                self.host.position_saved
                or self.host.pos_x
                or self.host.pos_y
            ),
        }

    def _build_layout_preferences_data(
        self, languages: dict[str, Any]
    ) -> None:
        for language, preferences in self.host.layout_preferences.items():
            if not isinstance(language, str) or not language:
                continue
            if not isinstance(preferences, dict):
                continue
            clean = {}
            for orientation in (ORIENTATION_PORTRAIT, ORIENTATION_LANDSCAPE):
                layout_key = preferences.get(orientation)
                if isinstance(layout_key, str) and layout_key:
                    clean[orientation] = layout_key
            if clean:
                languages.setdefault(language, {})[
                    "layout_preferences"
                ] = clean

    def _clean_saved_state(self, state: Mapping[str, Any]) -> dict[str, Any]:
        clean_state = {
            key: value
            for key, value in state.items()
            if key != "rows"
        }
        raw_rows = state.get("rows")
        rows: dict[str, Any] = {}
        if isinstance(raw_rows, dict):
            for row_id, row_state in raw_rows.items():
                if (
                    not isinstance(row_id, str)
                    or not row_id
                    or not isinstance(row_state, dict)
                ):
                    continue
                clean_row = {
                    key: value
                    for key, value in row_state.items()
                    if key != "hidden"
                }
                if row_state.get("hidden") is True:
                    clean_row["hidden"] = True
                if clean_row:
                    rows[row_id] = clean_row
        if rows:
            clean_state["rows"] = rows
        return clean_state

    def _build_layout_states_data(self, languages: dict[str, Any]) -> None:
        for language, states in self.host.layout_states.items():
            if (
                not isinstance(language, str)
                or not language
                or not isinstance(states, dict)
            ):
                continue
            clean_states = {}
            for layout_id, state in states.items():
                if (
                    not isinstance(layout_id, str)
                    or not layout_id
                    or not isinstance(state, dict)
                ):
                    continue
                clean_state = self._clean_saved_state(state)
                if clean_state:
                    clean_states[layout_id] = clean_state
            if clean_states:
                languages.setdefault(language, {})[
                    "layout_states"
                ] = clean_states

    def _build_dictionary_settings_data(
        self, languages: dict[str, Any]
    ) -> None:
        dictionary_settings = getattr(
            self.host, "dictionary_settings", {}
        )
        if not isinstance(dictionary_settings, dict):
            return
        for language, config in dictionary_settings.items():
            if not isinstance(language, str) or not language:
                continue
            languages.setdefault(language, {})["dictionary"] = (
                normalize_dictionary_config(config)
            )

    def _build_languages_data(self) -> dict[str, Any]:
        languages: dict[str, Any] = {}
        self._build_layout_preferences_data(languages)
        self._build_layout_states_data(languages)
        self._build_dictionary_settings_data(languages)
        return languages

    def save_settings(self) -> None:
        if self.host.lockscreen_mode:
            # The overlay shares live settings with the normal window but
            # must not persist its own full-screen height/position as the
            # normal window geometry.  Delegate persistence to that window.
            application = self.host.get_application()
            normal_window = getattr(application, "window", None)
            if (
                normal_window is not None
                and not getattr(normal_window, "lockscreen_mode", False)
                and normal_window is not self.host
            ):
                normal_window.settings_io.save_settings()
            return

        data = {
            "version": CONFIG_VERSION,
            "settings": self._build_settings_data(),
            "languages": self._build_languages_data(),
        }
        self.host.config.clear()
        self.host.config.update(data)

        temp_path = f"{self.host.CONFIG_FILE}.tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as config_file:
                json.dump(data, config_file, indent=2, ensure_ascii=False)
                config_file.write("\n")
            os.replace(temp_path, self.host.CONFIG_FILE)
        except (OSError, TypeError, ValueError) as exc:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            logger.warning(
                "Could not write to config file (%s). "
                "Changes will not be saved.",
                exc,
            )
