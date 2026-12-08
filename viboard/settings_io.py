"""Reading and writing settings.conf."""

import configparser
import os

from .constants import (
    HOLD_PRIORITIES,
    HOLD_PRIORITY_ALTERNATIVES,
    MODIFIER_ACTIONS,
    MODIFIER_GESTURE_DEFAULTS,
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
    SHIFTED_VALUES_OFF,
)
from .panel import (
    DOCK_HEIGHT_DEFAULT,
    DOCK_HEIGHT_MAX,
    DOCK_HEIGHT_MIN,
    DOCK_MONITOR_BUILT_IN,
    DOCK_MONITOR_POLICIES,
    WINDOW_MODES,
    WINDOW_MODE_FLOATING,
)


class SettingsMixin:
    """Settings persistence and normalization."""


    def read_settings(self):
        try:
            os.makedirs(self.CONFIG_DIR, exist_ok=True)
        except PermissionError:
            print("Warning: No permission to create the config directory. Proceeding without it.")

        try:
            if os.path.exists(self.CONFIG_FILE):
                self.config.read(self.CONFIG_FILE)
                self.bg_color = self.config.get(
                    "DEFAULT", "bg_color", fallback="0,0,0"
                ).replace(" ", "")
                self.text_color = self.config.get("DEFAULT", "text_color", fallback="white")
                self.style_variant = self.config.get(
                    "DEFAULT", "style_variant", fallback="classic"
                )
                self.start_minimized = self.config.getboolean(
                    "DEFAULT",
                    "start_minimized",
                    fallback=False,
                )
                self.tray_icon_enabled = self.config.getboolean(
                    "DEFAULT",
                    "tray_icon_enabled",
                    fallback=True,
                )
                self.layout_lock = self.config.getboolean(
                    "DEFAULT",
                    "layout_lock",
                    fallback=False,
                )
                self.key_repeat_enabled = self.config.getboolean(
                    "DEFAULT",
                    "key_repeat_enabled",
                    fallback=True,
                )
                self.key_repeat_interval_ms = max(
                    self.KEY_REPEAT_MIN_INTERVAL_MS,
                    min(
                        self.KEY_REPEAT_MAX_INTERVAL_MS,
                        self.config.getint(
                            "DEFAULT",
                            "key_repeat_interval_ms",
                            fallback=self.KEY_REPEAT_DEFAULT_INTERVAL_MS,
                        ),
                    ),
                )
                self.lockscreen_height = self.clamp_lockscreen_height(
                    self.read_int_setting(
                        "lockscreen_height",
                        self.LOCKSCREEN_HEIGHT_DEFAULT,
                    )
                )
                self.window_mode = self.normalize_window_mode(
                    self.config.get(
                        "DEFAULT",
                        "window_mode",
                        fallback=WINDOW_MODE_FLOATING,
                    )
                )
                self.dock_height = self.clamp_dock_height(
                    self.read_int_setting(
                        "dock_height",
                        DOCK_HEIGHT_DEFAULT,
                    )
                )
                self.dock_monitor = self.normalize_dock_monitor(
                    self.config.get(
                        "DEFAULT",
                        "dock_monitor",
                        fallback=DOCK_MONITOR_BUILT_IN,
                    )
                )
                self.dock_last_output = self.config.get(
                    "DEFAULT", "dock_last_output", fallback=""
                ).strip()
                self.header_layout = self.config.get(
                    "DEFAULT", "header_layout", fallback=""
                )
                hold_priority = self.config.get(
                    "DEFAULT",
                    "hold_priority",
                    fallback=HOLD_PRIORITY_ALTERNATIVES,
                ).strip().lower()
                self.hold_priority = (
                    hold_priority
                    if hold_priority in HOLD_PRIORITIES
                    else HOLD_PRIORITY_ALTERNATIVES
                )
                self.alternatives_enabled = self.config.getboolean(
                    "DEFAULT",
                    "alternatives_enabled",
                    fallback=True,
                )
                self.show_altgr_values = self.config.getboolean(
                    "DEFAULT",
                    "show_altgr_values",
                    fallback=False,
                )
                self.show_shifted_values = self.normalize_shifted_values_mode(
                    self.config.get(
                        "DEFAULT",
                        "show_shifted_values",
                        fallback=SHIFTED_VALUES_OFF,
                    )
                )
                self.modifier_single_action = self.read_modifier_action(
                    "modifier_single_action",
                    MODIFIER_GESTURE_DEFAULTS["single"],
                )
                self.modifier_double_action = self.read_modifier_action(
                    "modifier_double_action",
                    MODIFIER_GESTURE_DEFAULTS["double"],
                )
                self.modifier_long_action = self.read_modifier_action(
                    "modifier_long_action",
                    MODIFIER_GESTURE_DEFAULTS["long"],
                )
                self.modifier_long_press_delay_ms = (
                    self.clamp_modifier_long_press_delay(
                        self.read_int_setting(
                            "modifier_long_press_delay_ms",
                            self.MODIFIER_LONG_PRESS_DEFAULT_MS,
                        )
                    )
                )
                self.language = self.normalize_language(
                    self.config.get("DEFAULT", "language", fallback="en")
                )
                self.auto_layout = self.config.getboolean(
                    "DEFAULT", "auto_layout", fallback=True
                )
                self.layout_preferences = self.read_layout_preferences()
                self.read_window_local_settings()

        except (configparser.Error, ValueError) as exc:
            print(f"Warning: Could not read config file ({exc}). Using default values.")

    def read_window_local_settings(self):
        """Read per-window state from the already loaded configuration."""
        self.opacity = self.config.get("DEFAULT", "opacity", fallback="0.90")
        self.gesture_enabled = self.config.getboolean(
            "DEFAULT", "gesture_enabled", fallback=True
        )
        self.gesture_visual_feedback_enabled = self.config.getboolean(
            "DEFAULT",
            "gesture_visual_feedback_enabled",
            fallback=True,
        )
        self.text_prediction_enabled = self.config.getboolean(
            "DEFAULT",
            "text_prediction_enabled",
            fallback=True,
        )
        self.width = self.config.getint("DEFAULT", "width", fallback=0)
        self.height = self.config.getint("DEFAULT", "height", fallback=0)
        pos_x_str = self.config.get("DEFAULT", "pos_x", fallback="0")
        pos_y_str = self.config.get("DEFAULT", "pos_y", fallback="0")
        try:
            self.pos_x = int(pos_x_str)
            self.pos_y = int(pos_y_str)
        except ValueError:
            self.pos_x = 0
            self.pos_y = 0
        self.config_pos_x = self.pos_x
        self.config_pos_y = self.pos_y

    def read_modifier_action(self, key, default):
        value = self.config.get("DEFAULT", key, fallback=default)
        value = str(value).strip().lower()
        return value if value in MODIFIER_ACTIONS else default

    def clamp_lockscreen_height(self, height):
        return max(
            self.LOCKSCREEN_HEIGHT_MIN,
            min(self.LOCKSCREEN_HEIGHT_MAX, int(round(float(height)))),
        )

    def normalize_window_mode(self, value):
        value = str(value).strip().lower().replace("-", "_")
        return value if value in WINDOW_MODES else WINDOW_MODE_FLOATING

    def normalize_dock_monitor(self, value):
        value = str(value).strip().lower().replace("-", "_")
        return (
            value
            if value in DOCK_MONITOR_POLICIES
            else DOCK_MONITOR_BUILT_IN
        )

    def clamp_dock_height(self, height):
        return max(
            DOCK_HEIGHT_MIN,
            min(DOCK_HEIGHT_MAX, int(round(float(height)))),
        )

    def read_int_setting(self, key, default):
        try:
            return self.config.getint("DEFAULT", key, fallback=default)
        except ValueError:
            return default

    def read_layout_preferences(self):
        preferences = {}
        for section in self.config.sections():
            entry = {}
            for orientation in (ORIENTATION_PORTRAIT, ORIENTATION_LANDSCAPE):
                layout_key = self.config.get(
                    section, f"layout_{orientation}", fallback=None
                )
                if layout_key not in self.keyboard_layouts:
                    continue
                metadata = self.keyboard_layouts[layout_key]
                if metadata.get("language", layout_key) == section:
                    entry[orientation] = layout_key
            if entry:
                preferences[section] = entry
        return preferences

    def save_settings(self):
        if self.lockscreen_mode:
            return
        self.config["DEFAULT"] = {
            "bg_color": self.bg_color,
            "opacity": self.opacity,
            "text_color": self.text_color,
            "style_variant": self.style_variant,
            "text_prediction_enabled": str(self.text_prediction_enabled),
            "start_minimized": str(self.start_minimized),
            "tray_icon_enabled": str(self.tray_icon_enabled),
            "layout_lock": str(self.layout_lock),
            "key_repeat_enabled": str(self.key_repeat_enabled),
            "key_repeat_interval_ms": str(self.key_repeat_interval_ms),
            "lockscreen_height": str(self.lockscreen_height),
            "window_mode": self.window_mode,
            "dock_height": str(self.dock_height),
            "dock_monitor": self.dock_monitor,
            "dock_last_output": self.dock_last_output,
            "header_layout": self.header_layout,
            "hold_priority": self.hold_priority,
            "alternatives_enabled": str(self.alternatives_enabled),
            "show_altgr_values": str(self.show_altgr_values),
            "show_shifted_values": self.show_shifted_values,
            "modifier_single_action": self.modifier_single_action,
            "modifier_double_action": self.modifier_double_action,
            "modifier_long_action": self.modifier_long_action,
            "modifier_long_press_delay_ms": str(
                self.modifier_long_press_delay_ms
            ),
            "gesture_enabled": str(self.gesture_enabled),
            "gesture_visual_feedback_enabled": str(
                self.gesture_visual_feedback_enabled
            ),
            "language": self.language,
            "auto_layout": str(self.auto_layout),
            "width": self.width,
            "height": self.height,
            "pos_x": str(self.pos_x),
            "pos_y": str(self.pos_y),
        }

        for language, preferences in self.layout_preferences.items():
            if not isinstance(language, str) or not language:
                continue
            if not self.config.has_section(language):
                self.config.add_section(language)
            for orientation, layout_key in preferences.items():
                self.config.set(language, f"layout_{orientation}", layout_key)

        try:
            with open(self.CONFIG_FILE, "w") as configfile:
                self.config.write(configfile)
        except (configparser.Error, IOError) as exc:
            print(f"Warning: Could not write to config file ({exc}). Changes will not be saved.")
