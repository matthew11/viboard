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


from .context import ControllerBase


class SettingsIOController(ControllerBase):
    """Settings persistence and normalization."""


    def read_settings(self):
        try:
            os.makedirs(self.host.CONFIG_DIR, exist_ok=True)
        except PermissionError:
            print("Warning: No permission to create the config directory. Proceeding without it.")

        try:
            if os.path.exists(self.host.CONFIG_FILE):
                self.host.config.read(self.host.CONFIG_FILE)
                self.host.bg_color = self.host.config.get(
                    "DEFAULT", "bg_color", fallback="0,0,0"
                ).replace(" ", "")
                self.host.text_color = self.host.config.get("DEFAULT", "text_color", fallback="white")
                self.host.style_variant = self.host.config.get(
                    "DEFAULT", "style_variant", fallback="classic"
                )
                self.host.start_minimized = self.host.config.getboolean(
                    "DEFAULT",
                    "start_minimized",
                    fallback=False,
                )
                self.host.tray_icon_enabled = self.host.config.getboolean(
                    "DEFAULT",
                    "tray_icon_enabled",
                    fallback=True,
                )
                self.host.layout_lock = self.host.config.getboolean(
                    "DEFAULT",
                    "layout_lock",
                    fallback=False,
                )
                self.host.key_repeat_enabled = self.host.config.getboolean(
                    "DEFAULT",
                    "key_repeat_enabled",
                    fallback=True,
                )
                self.host.key_repeat_interval_ms = max(
                    self.host.KEY_REPEAT_MIN_INTERVAL_MS,
                    min(
                        self.host.KEY_REPEAT_MAX_INTERVAL_MS,
                        self.host.config.getint(
                            "DEFAULT",
                            "key_repeat_interval_ms",
                            fallback=self.host.KEY_REPEAT_DEFAULT_INTERVAL_MS,
                        ),
                    ),
                )
                self.host.lockscreen_height = self.clamp_lockscreen_height(
                    self.read_int_setting(
                        "lockscreen_height",
                        self.host.LOCKSCREEN_HEIGHT_DEFAULT,
                    )
                )
                self.host.window_mode = self.normalize_window_mode(
                    self.host.config.get(
                        "DEFAULT",
                        "window_mode",
                        fallback=WINDOW_MODE_FLOATING,
                    )
                )
                self.host.dock_height = self.clamp_dock_height(
                    self.read_int_setting(
                        "dock_height",
                        DOCK_HEIGHT_DEFAULT,
                    )
                )
                self.host.dock_monitor = self.normalize_dock_monitor(
                    self.host.config.get(
                        "DEFAULT",
                        "dock_monitor",
                        fallback=DOCK_MONITOR_BUILT_IN,
                    )
                )
                self.host.dock_last_output = self.host.config.get(
                    "DEFAULT", "dock_last_output", fallback=""
                ).strip()
                self.host.header_layout = self.host.config.get(
                    "DEFAULT", "header_layout", fallback=""
                )
                hold_priority = self.host.config.get(
                    "DEFAULT",
                    "hold_priority",
                    fallback=HOLD_PRIORITY_ALTERNATIVES,
                ).strip().lower()
                self.host.hold_priority = (
                    hold_priority
                    if hold_priority in HOLD_PRIORITIES
                    else HOLD_PRIORITY_ALTERNATIVES
                )
                self.host.alternatives_enabled = self.host.config.getboolean(
                    "DEFAULT",
                    "alternatives_enabled",
                    fallback=True,
                )
                self.host.show_altgr_values = self.host.config.getboolean(
                    "DEFAULT",
                    "show_altgr_values",
                    fallback=False,
                )
                self.host.show_shifted_values = self.host.grid_ui.normalize_shifted_values_mode(
                    self.host.config.get(
                        "DEFAULT",
                        "show_shifted_values",
                        fallback=SHIFTED_VALUES_OFF,
                    )
                )
                self.host.modifier_single_action = self.read_modifier_action(
                    "modifier_single_action",
                    MODIFIER_GESTURE_DEFAULTS["single"],
                )
                self.host.modifier_double_action = self.read_modifier_action(
                    "modifier_double_action",
                    MODIFIER_GESTURE_DEFAULTS["double"],
                )
                self.host.modifier_long_action = self.read_modifier_action(
                    "modifier_long_action",
                    MODIFIER_GESTURE_DEFAULTS["long"],
                )
                self.host.modifier_long_press_delay_ms = (
                    self.host.input.clamp_modifier_long_press_delay(
                        self.read_int_setting(
                            "modifier_long_press_delay_ms",
                            self.host.MODIFIER_LONG_PRESS_DEFAULT_MS,
                        )
                    )
                )
                self.host.language = self.host.language_detector.normalize_language(
                    self.host.config.get("DEFAULT", "language", fallback="en")
                )
                self.host.auto_layout = self.host.config.getboolean(
                    "DEFAULT", "auto_layout", fallback=True
                )
                self.host.auto_show_on_focus = self.host.config.getboolean(
                    "DEFAULT", "auto_show_on_focus", fallback=True
                )
                try:
                    self.host.auto_hide_enabled = self.host.config.getboolean(
                        "DEFAULT", "auto_hide_enabled", fallback=True
                    )
                except ValueError:
                    self.host.auto_hide_enabled = True
                self.host.layout_preferences = self.read_layout_preferences()
                self.read_window_local_settings()

        except (configparser.Error, ValueError) as exc:
            print(f"Warning: Could not read config file ({exc}). Using default values.")

    def read_window_local_settings(self):
        """Read per-window state from the already loaded configuration."""
        self.host.theme.opacity = self.host.config.get(
            "DEFAULT", "opacity", fallback="0.90"
        )
        self.host.input.gesture_enabled = self.host.config.getboolean(
            "DEFAULT", "gesture_enabled", fallback=True
        )
        self.host.input.gesture_visual_feedback_enabled = self.host.config.getboolean(
            "DEFAULT",
            "gesture_visual_feedback_enabled",
            fallback=True,
        )
        self.host.suggestions_ui.text_prediction_enabled = self.host.config.getboolean(
            "DEFAULT",
            "text_prediction_enabled",
            fallback=True,
        )
        self.host.width = self.host.config.getint("DEFAULT", "width", fallback=0)
        self.host.height = self.host.config.getint("DEFAULT", "height", fallback=0)
        pos_x_str = self.host.config.get("DEFAULT", "pos_x", fallback="0")
        pos_y_str = self.host.config.get("DEFAULT", "pos_y", fallback="0")
        try:
            self.host.pos_x = int(pos_x_str)
            self.host.pos_y = int(pos_y_str)
        except ValueError:
            self.host.pos_x = 0
            self.host.pos_y = 0
        self.host.config_pos_x = self.host.pos_x
        self.host.config_pos_y = self.host.pos_y

    def read_modifier_action(self, key, default):
        value = self.host.config.get("DEFAULT", key, fallback=default)
        value = str(value).strip().lower()
        return value if value in MODIFIER_ACTIONS else default

    def clamp_lockscreen_height(self, height):
        return max(
            self.host.LOCKSCREEN_HEIGHT_MIN,
            min(self.host.LOCKSCREEN_HEIGHT_MAX, int(round(float(height)))),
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
            return self.host.config.getint("DEFAULT", key, fallback=default)
        except ValueError:
            return default

    def read_layout_preferences(self):
        preferences = {}
        for section in self.host.config.sections():
            entry = {}
            for orientation in (ORIENTATION_PORTRAIT, ORIENTATION_LANDSCAPE):
                layout_key = self.host.config.get(
                    section, f"layout_{orientation}", fallback=None
                )
                if layout_key not in self.host.layouts.keyboard_layouts:
                    continue
                metadata = self.host.layouts.keyboard_layouts[layout_key]
                if metadata.get("language", layout_key) == section:
                    entry[orientation] = layout_key
            if entry:
                preferences[section] = entry
        return preferences

    def save_settings(self):
        if self.host.lockscreen_mode:
            return
        self.host.config["DEFAULT"] = {
            "bg_color": self.host.bg_color,
            "opacity": self.host.theme.opacity,
            "text_color": self.host.text_color,
            "style_variant": self.host.style_variant,
            "text_prediction_enabled": str(self.host.suggestions_ui.text_prediction_enabled),
            "start_minimized": str(self.host.start_minimized),
            "tray_icon_enabled": str(self.host.tray_icon_enabled),
            "layout_lock": str(self.host.layout_lock),
            "key_repeat_enabled": str(self.host.key_repeat_enabled),
            "key_repeat_interval_ms": str(self.host.key_repeat_interval_ms),
            "lockscreen_height": str(self.host.lockscreen_height),
            "window_mode": self.host.window_mode,
            "dock_height": str(self.host.dock_height),
            "dock_monitor": self.host.dock_monitor,
            "dock_last_output": self.host.dock_last_output,
            "header_layout": self.host.header_layout,
            "hold_priority": self.host.hold_priority,
            "alternatives_enabled": str(self.host.alternatives_enabled),
            "show_altgr_values": str(self.host.show_altgr_values),
            "show_shifted_values": self.host.show_shifted_values,
            "modifier_single_action": self.host.modifier_single_action,
            "modifier_double_action": self.host.modifier_double_action,
            "modifier_long_action": self.host.modifier_long_action,
            "modifier_long_press_delay_ms": str(
                self.host.modifier_long_press_delay_ms
            ),
            "gesture_enabled": str(self.host.input.gesture_enabled),
            "gesture_visual_feedback_enabled": str(
                self.host.input.gesture_visual_feedback_enabled
            ),
            "language": self.host.language,
            "auto_layout": str(self.host.auto_layout),
            "auto_show_on_focus": str(self.host.auto_show_on_focus),
            "auto_hide_enabled": str(self.host.auto_hide_enabled),
            "width": self.host.width,
            "height": self.host.height,
            "pos_x": str(self.host.pos_x),
            "pos_y": str(self.host.pos_y),
        }

        for language, preferences in self.host.layout_preferences.items():
            if not isinstance(language, str) or not language:
                continue
            if not self.host.config.has_section(language):
                self.host.config.add_section(language)
            for orientation, layout_key in preferences.items():
                self.host.config.set(language, f"layout_{orientation}", layout_key)

        try:
            with open(self.host.CONFIG_FILE, "w") as configfile:
                self.host.config.write(configfile)
        except (configparser.Error, IOError) as exc:
            print(f"Warning: Could not write to config file ({exc}). Changes will not be saved.")
