"""Per-mode keyboard appearance settings.

Every window mode (floating or docked) has its own visual settings and its own
header configuration.  The normalized per-mode object is stored under
``settings.appearance`` in ``settings.json``.
"""

import copy
import json

from .constants import (
    COLOR_CHOICES,
    ENHANCED_BACKGROUND_PRESET,
    ONBOARD_BACKGROUND_PRESET,
    SHIFTED_VALUES_MODES,
    SHIFTED_VALUES_OFF,
)
from .header_layout import (
    HEADER_LAYOUT_DOCKED,
    HEADER_LAYOUT_FLOATING,
    default_header_mode_layout,
    normalize_header_mode,
)


from .context import ControllerBase


APPEARANCE_FLOATING = HEADER_LAYOUT_FLOATING
APPEARANCE_DOCKED = HEADER_LAYOUT_DOCKED
APPEARANCE_MODES = (APPEARANCE_FLOATING, APPEARANCE_DOCKED)

APPEARANCE_VISUAL_KEYS = (
    "style_variant",
    "bg_color",
    "opacity",
    "show_altgr_values",
    "show_shifted_values",
    "key_font_family",
)

DEFAULT_STYLE_VARIANT = "onboard"
DEFAULT_BG_COLOR = "0,0,0"
DEFAULT_OPACITY = "0.90"
DEFAULT_KEY_FONT_FAMILY = ""


def appearance_mode(window_mode):
    if str(window_mode).startswith("dock"):
        return APPEARANCE_DOCKED
    return APPEARANCE_FLOATING


def normalize_style_variant(value):
    value = str(value).strip().lower()
    return value if value in ("onboard", "enhanced") else DEFAULT_STYLE_VARIANT


def normalize_bg_color(value):
    if isinstance(value, str) and value.strip():
        return value.replace(" ", "")
    return DEFAULT_BG_COLOR


def normalize_opacity(value):
    if isinstance(value, bool):
        return DEFAULT_OPACITY
    try:
        number = float(value)
    except (TypeError, ValueError):
        return DEFAULT_OPACITY
    return f"{max(0.0, min(1.0, number)):.2f}"


def normalize_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("1", "true", "yes", "on"):
            return True
        if normalized in ("0", "false", "no", "off"):
            return False
    return default


def normalize_shifted_values(value):
    normalized = str(value).strip().lower().replace("-", "_")
    if normalized in SHIFTED_VALUES_MODES:
        return normalized
    return SHIFTED_VALUES_OFF


def normalize_font_family(value):
    if not isinstance(value, str):
        return DEFAULT_KEY_FONT_FAMILY
    return value.strip()


def default_mode_appearance():
    return {
        "style_variant": DEFAULT_STYLE_VARIANT,
        "bg_color": DEFAULT_BG_COLOR,
        "opacity": DEFAULT_OPACITY,
        "show_altgr_values": False,
        "show_shifted_values": SHIFTED_VALUES_OFF,
        "key_font_family": DEFAULT_KEY_FONT_FAMILY,
        "header": default_header_mode_layout(),
    }


def default_appearance():
    return {
        mode: default_mode_appearance() for mode in APPEARANCE_MODES
    }


def normalize_mode_appearance(raw):
    if not isinstance(raw, dict):
        raw = {}
    return {
        "style_variant": normalize_style_variant(
            raw.get("style_variant", DEFAULT_STYLE_VARIANT)
        ),
        "bg_color": normalize_bg_color(
            raw.get("bg_color", DEFAULT_BG_COLOR)
        ),
        "opacity": normalize_opacity(
            raw.get("opacity", DEFAULT_OPACITY)
        ),
        "show_altgr_values": normalize_bool(
            raw.get("show_altgr_values", False)
        ),
        "show_shifted_values": normalize_shifted_values(
            raw.get("show_shifted_values", SHIFTED_VALUES_OFF)
        ),
        "key_font_family": normalize_font_family(
            raw.get("key_font_family", DEFAULT_KEY_FONT_FAMILY)
        ),
        "header": normalize_header_mode(raw.get("header")),
    }


def parse_appearance(raw):
    """Normalize the stored appearance object, falling back to defaults."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            return default_appearance()
    if not isinstance(raw, dict):
        return default_appearance()
    return {
        mode: normalize_mode_appearance(raw.get(mode))
        for mode in APPEARANCE_MODES
    }


def dump_appearance(appearance):
    """Serialize appearance data for ``settings.json``."""
    return parse_appearance(appearance)


class AppearanceController(ControllerBase):
    """Store and apply per-mode appearance settings."""

    def active_mode(self):
        return appearance_mode(self.host.window_mode)

    def _copy_appearance(self):
        return parse_appearance(getattr(self.host, "appearance", None))

    def _store_appearance(self, appearance):
        self.host.appearance = dump_appearance(appearance)
        self.host.settings_io.save_settings()

    def get_mode(self, mode):
        if mode not in APPEARANCE_MODES:
            return default_mode_appearance()
        return copy.deepcopy(self._copy_appearance()[mode])

    def get_visual(self, mode):
        data = self.get_mode(mode)
        return {key: data[key] for key in APPEARANCE_VISUAL_KEYS}

    def get_header(self, mode):
        return self.get_mode(mode)["header"]

    def set_header(self, mode, header):
        if mode not in APPEARANCE_MODES:
            return False
        normalized = normalize_header_mode(header)
        appearance = self._copy_appearance()
        appearance[mode]["header"] = normalized
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.header_ui.apply_header_layout()
            self.host.theme.apply_css()
        return True

    def sync_live_from_store(self):
        """Apply the active mode's visual settings to the live properties."""
        visual = self.get_visual(self.active_mode())
        self.host.style_variant = visual["style_variant"]
        self.host.bg_color = visual["bg_color"]
        self.host.show_altgr_values = visual["show_altgr_values"]
        self.host.show_shifted_values = visual["show_shifted_values"]
        self.host.key_font_family = visual["key_font_family"]
        self.host.theme.opacity = visual["opacity"]

    def _sync_controls(self):
        settings_ui = getattr(self.host, "settings_ui", None)
        if settings_ui is not None:
            settings_ui.sync_appearance_controls()
        header_ui = getattr(self.host, "header_ui", None)
        if header_ui is not None:
            header_ui.refresh_theme_selector()
            visual = self.get_visual(self.active_mode())
            header_ui.set_opacity_value(visual["opacity"])

    def set_theme(self, mode, label):
        if mode not in APPEARANCE_MODES:
            return False
        color_map = getattr(self.host, "color_map", None) or dict(COLOR_CHOICES)
        selected = color_map.get(label)
        if selected is None:
            return False
        appearance = self._copy_appearance()
        values = appearance[mode]
        if selected == ONBOARD_BACKGROUND_PRESET:
            style_variant = "onboard"
            bg_color = values["bg_color"]
        elif (
            isinstance(selected, tuple)
            and len(selected) == 2
            and selected[0] == ENHANCED_BACKGROUND_PRESET
        ):
            style_variant = "enhanced"
            bg_color = selected[1]
        else:
            return False
        if (
            values["style_variant"] == style_variant
            and values["bg_color"] == bg_color
        ):
            return False
        values["style_variant"] = style_variant
        values["bg_color"] = bg_color
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.style_variant = style_variant
            self.host.bg_color = bg_color
            self.host.theme.apply_css()
        self._sync_controls()
        return True

    def set_opacity(self, mode, value):
        if mode not in APPEARANCE_MODES:
            return False
        normalized = normalize_opacity(value)
        appearance = self._copy_appearance()
        if appearance[mode]["opacity"] == normalized:
            return False
        appearance[mode]["opacity"] = normalized
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.theme.set_opacity(normalized)
        self._sync_controls()
        return True

    def set_show_altgr_values(self, mode, enabled, sync_controls=True):
        if mode not in APPEARANCE_MODES:
            return False
        normalized = normalize_bool(enabled)
        appearance = self._copy_appearance()
        if appearance[mode]["show_altgr_values"] == normalized:
            return False
        appearance[mode]["show_altgr_values"] = normalized
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.show_altgr_values = normalized
            self.host.grid_ui.update_key_labels()
        if sync_controls:
            self.host.settings_ui.sync_appearance_controls()
        return True

    def set_show_shifted_values(self, mode, value, sync_controls=True):
        if mode not in APPEARANCE_MODES:
            return False
        normalized = normalize_shifted_values(value)
        appearance = self._copy_appearance()
        if appearance[mode]["show_shifted_values"] == normalized:
            return False
        appearance[mode]["show_shifted_values"] = normalized
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.show_shifted_values = normalized
            self.host.grid_ui.update_key_labels()
        if sync_controls:
            self.host.settings_ui.sync_appearance_controls()
        return True

    def set_key_font_family(self, mode, family, sync_controls=True):
        if mode not in APPEARANCE_MODES:
            return False
        normalized = normalize_font_family(family)
        appearance = self._copy_appearance()
        if appearance[mode]["key_font_family"] == normalized:
            return False
        appearance[mode]["key_font_family"] = normalized
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.key_font_family = normalized
            self.host.grid_ui.refresh_key_font()
            if self.host.input.alternatives_popup is not None:
                self.host.input.alternatives_popup.refresh()
        if sync_controls:
            self.host.settings_ui.sync_appearance_controls()
        return True
