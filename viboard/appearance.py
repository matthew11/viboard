"""Per-profile keyboard appearance settings.

Every combination of window mode (floating, docked or lock screen) and screen
orientation (portrait or landscape) has its own visual settings and header
configuration. The normalized six-profile object is stored under
``settings.appearance`` in ``settings.json``; legacy ``floating``/``docked``
entries and missing lock-screen profiles are migrated on read.
"""

import copy
import json

from .constants import (
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
    SHIFTED_VALUES_MODES,
    SHIFTED_VALUES_OFF,
)
from .header_layout import (
    HEADER_LAYOUT_DOCKED,
    HEADER_LAYOUT_FLOATING,
    default_header_mode_layout,
    normalize_header_mode,
)
from .panel import (
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
)


from .context import ControllerBase
from .styles import get_style
from .theme_library import DEFAULT_THEME_ID, ThemeLibraryError


# Legacy window-mode keys used by older settings.json files and migrated on
# read into the four orientation-aware profiles below.
APPEARANCE_FLOATING = HEADER_LAYOUT_FLOATING
APPEARANCE_DOCKED = HEADER_LAYOUT_DOCKED
APPEARANCE_LOCKSCREEN = "lockscreen"
APPEARANCE_LEGACY_MODES = (APPEARANCE_FLOATING, APPEARANCE_DOCKED)
APPEARANCE_PROFILE_MODES = (
    APPEARANCE_FLOATING,
    APPEARANCE_DOCKED,
    APPEARANCE_LOCKSCREEN,
)

APPEARANCE_FLOATING_PORTRAIT = "floating_portrait"
APPEARANCE_FLOATING_LANDSCAPE = "floating_landscape"
APPEARANCE_DOCKED_PORTRAIT = "docked_portrait"
APPEARANCE_DOCKED_LANDSCAPE = "docked_landscape"
APPEARANCE_LOCKSCREEN_PORTRAIT = "lockscreen_portrait"
APPEARANCE_LOCKSCREEN_LANDSCAPE = "lockscreen_landscape"
APPEARANCE_LOCKSCREEN_MODES = (
    APPEARANCE_LOCKSCREEN_PORTRAIT,
    APPEARANCE_LOCKSCREEN_LANDSCAPE,
)
APPEARANCE_MODES = (
    APPEARANCE_FLOATING_PORTRAIT,
    APPEARANCE_FLOATING_LANDSCAPE,
    APPEARANCE_DOCKED_PORTRAIT,
    APPEARANCE_DOCKED_LANDSCAPE,
    APPEARANCE_LOCKSCREEN_PORTRAIT,
    APPEARANCE_LOCKSCREEN_LANDSCAPE,
)
# Alias used by callers that think in terms of the selectable profiles.
APPEARANCE_PROFILES = APPEARANCE_MODES

APPEARANCE_VISUAL_KEYS = (
    "theme",
    "opacity",
    "show_altgr_values",
    "show_shifted_values",
    "key_font_family",
)

DEFAULT_STYLE_VARIANT = "onboard"
DEFAULT_BG_COLOR = "0,0,0"
DEFAULT_OPACITY = "0.90"
LOCKSCREEN_DEFAULT_OPACITY = "1.00"
DEFAULT_KEY_FONT_FAMILY = ""


def appearance_mode(window_mode, lockscreen=False):
    """Return the appearance-mode part of a profile key."""
    if lockscreen or str(window_mode) == APPEARANCE_LOCKSCREEN:
        return APPEARANCE_LOCKSCREEN
    if str(window_mode).startswith("dock"):
        return APPEARANCE_DOCKED
    return APPEARANCE_FLOATING


def is_lockscreen_profile(profile):
    return profile in APPEARANCE_LOCKSCREEN_MODES


def normalize_orientation(orientation):
    return (
        ORIENTATION_LANDSCAPE
        if orientation == ORIENTATION_LANDSCAPE
        else ORIENTATION_PORTRAIT
    )


def appearance_profile(window_mode, orientation=ORIENTATION_PORTRAIT):
    """Return the appearance profile for a window mode and screen orientation."""
    return (
        f"{appearance_mode(window_mode)}_"
        f"{normalize_orientation(orientation)}"
    )


def split_appearance_profile(profile):
    """Return ``(window_mode, orientation)`` for a profile key."""
    try:
        mode, orientation = str(profile).rsplit("_", 1)
    except ValueError:
        return None, None
    if (
        mode not in APPEARANCE_PROFILE_MODES
        or orientation not in (ORIENTATION_PORTRAIT, ORIENTATION_LANDSCAPE)
    ):
        return None, None
    return mode, orientation


def profile_window_mode(profile, current_window_mode):
    """Return the normal-window mode implied by a profile, if any.

    Lock-screen profiles are previewed docked to the bottom edge, matching
    the real bottom-anchored lock-screen overlay.  Docked profiles preserve an
    already docked edge and otherwise dock to the bottom edge.
    """
    mode, _orientation = split_appearance_profile(profile)
    if mode == APPEARANCE_FLOATING:
        return WINDOW_MODE_FLOATING
    if mode == APPEARANCE_DOCKED:
        if str(current_window_mode) in (
            WINDOW_MODE_DOCK_TOP,
            WINDOW_MODE_DOCK_BOTTOM,
        ):
            return current_window_mode
        return WINDOW_MODE_DOCK_BOTTOM
    if mode == APPEARANCE_LOCKSCREEN:
        return WINDOW_MODE_DOCK_BOTTOM
    return current_window_mode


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


def default_mode_appearance(lockscreen=False):
    return {
        "theme": DEFAULT_THEME_ID,
        "opacity": (
            LOCKSCREEN_DEFAULT_OPACITY if lockscreen else DEFAULT_OPACITY
        ),
        "show_altgr_values": False,
        "show_shifted_values": SHIFTED_VALUES_OFF,
        "key_font_family": DEFAULT_KEY_FONT_FAMILY,
        "header": default_header_mode_layout(lockscreen=lockscreen),
    }


def default_appearance():
    return {
        mode: default_mode_appearance(lockscreen=is_lockscreen_profile(mode))
        for mode in APPEARANCE_MODES
    }


def _warn(warnings, message):
    if warnings is not None:
        warnings.append(message)


def _migrate_legacy_theme(raw, theme_library, warnings):
    raw_variant = raw.get("style_variant", DEFAULT_STYLE_VARIANT)
    variant_text = str(raw_variant).strip().lower()
    if variant_text not in ("onboard", "enhanced"):
        _warn(
            warnings,
            f'Unknown theme "{raw_variant}" in settings.json; '
            "using the default Onboard theme.",
        )
        return DEFAULT_THEME_ID
    if variant_text == "onboard":
        return DEFAULT_THEME_ID
    bg_color = normalize_bg_color(
        raw.get("bg_color", DEFAULT_BG_COLOR)
    )
    style = get_style("enhanced")
    params = style.normalize_params({"bg_color": bg_color})
    if theme_library is None:
        return DEFAULT_THEME_ID
    theme = theme_library.find_matching("enhanced", params)
    if theme is not None:
        return theme.id
    name = theme_library.suggest_name(f"Custom {params['bg_color']}")
    try:
        theme = theme_library.create_theme(name, "enhanced", params)
        return theme.id
    except ThemeLibraryError as exc:
        theme = theme_library.find_matching("enhanced", params)
        if theme is not None:
            _warn(warnings, str(exc))
            return theme.id
        _warn(warnings, str(exc))
        return DEFAULT_THEME_ID


def normalize_theme_id(raw, theme_library=None, warnings=None):
    if not isinstance(raw, dict):
        return DEFAULT_THEME_ID
    if "theme" in raw:
        value = raw.get("theme")
        if isinstance(value, str) and value.strip():
            theme_id = value.strip()
            if theme_library is None or theme_library.get(theme_id) is not None:
                return theme_id
            _warn(
                warnings,
                f'Unknown theme "{theme_id}" in settings.json; '
                "using the default Onboard theme.",
            )
            return DEFAULT_THEME_ID
        _warn(
            warnings,
            "Invalid theme reference in settings.json; "
            "using the default Onboard theme.",
        )
        return DEFAULT_THEME_ID
    if any(key in raw for key in ("style_variant", "bg_color")):
        return _migrate_legacy_theme(raw, theme_library, warnings)
    return DEFAULT_THEME_ID


def normalize_mode_appearance(
    raw, lockscreen=False, theme_library=None, warnings=None
):
    if not isinstance(raw, dict):
        raw = {}
    default_opacity = (
        LOCKSCREEN_DEFAULT_OPACITY if lockscreen else DEFAULT_OPACITY
    )
    return {
        "theme": normalize_theme_id(raw, theme_library, warnings),
        "opacity": normalize_opacity(
            raw.get("opacity", default_opacity)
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
        "header": normalize_header_mode(
            raw.get("header"), lockscreen=lockscreen
        ),
    }


def parse_appearance(
    raw,
    lockscreen_source_mode=None,
    theme_library=None,
    warnings=None,
):
    """Normalize stored appearance, migrating legacy and missing profiles."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            return default_appearance()
    if not isinstance(raw, dict):
        return default_appearance()

    normalized = {}
    for profile in APPEARANCE_MODES:
        if is_lockscreen_profile(profile):
            continue
        if profile in raw:
            entry = raw[profile]
        else:
            # Older configs stored one entry per window mode.  Carry it over
            # to both orientations so an upgrade keeps the current look.
            window_mode, _orientation = split_appearance_profile(profile)
            entry = raw.get(window_mode)
        normalized[profile] = normalize_mode_appearance(
            entry, theme_library=theme_library, warnings=warnings
        )

    source_mode = appearance_mode(
        lockscreen_source_mode or APPEARANCE_FLOATING
    )
    for profile in APPEARANCE_LOCKSCREEN_MODES:
        if profile in raw:
            normalized[profile] = normalize_mode_appearance(
                raw[profile],
                lockscreen=True,
                theme_library=theme_library,
                warnings=warnings,
            )
            continue
        _mode, orientation = split_appearance_profile(profile)
        source_profile = f"{source_mode}_{orientation}"
        migrated = copy.deepcopy(normalized[source_profile])
        # The lock-screen keyboard was always shown fully opaque.  Keep that
        # visible result on migration while allowing the value to be edited.
        migrated["opacity"] = LOCKSCREEN_DEFAULT_OPACITY
        migrated["header"] = normalize_header_mode(
            migrated["header"], lockscreen=True
        )
        normalized[profile] = migrated
    return {profile: normalized[profile] for profile in APPEARANCE_MODES}

def dump_appearance(appearance):
    """Serialize appearance data for ``settings.json``."""
    return parse_appearance(appearance)


class AppearanceController(ControllerBase):
    """Store and apply per-mode appearance settings."""

    def active_profile(self):
        override = getattr(
            self.host, "appearance_profile_override", None
        )
        if override in APPEARANCE_MODES:
            return override
        layouts = getattr(self.host, "layouts", None)
        orientation = getattr(
            layouts, "current_orientation", ORIENTATION_PORTRAIT
        )
        window_mode = (
            APPEARANCE_LOCKSCREEN
            if getattr(self.host, "lockscreen_mode", False)
            else self.host.window_mode
        )
        return appearance_profile(window_mode, orientation)

    def active_mode(self):
        """Return the active profile key."""
        return self.active_profile()

    def preview_active(self):
        override = getattr(self.host, "appearance_profile_override", None)
        return override in APPEARANCE_MODES

    def clear_profile_override(self, apply=True):
        override = getattr(self.host, "appearance_profile_override", None)
        original_mode = getattr(
            self.host, "appearance_preview_original_mode", None
        )
        if override is None and original_mode is None:
            return False
        self.host.appearance_profile_override = None
        self.host.appearance_preview_original_mode = None
        if apply:
            self.apply_active_profile()
        return True

    def _automatic_profile_for_mode(self, window_mode):
        layouts = getattr(self.host, "layouts", None)
        orientation = getattr(
            layouts, "current_orientation", ORIENTATION_PORTRAIT
        )
        return appearance_profile(window_mode, orientation)

    def preview_profile(self, profile):
        """Follow a selected profile as the active one-off preview."""
        if profile not in APPEARANCE_MODES:
            return False
        current_override = getattr(
            self.host, "appearance_profile_override", None
        )
        if current_override == profile:
            return True
        original_mode = getattr(
            self.host, "appearance_preview_original_mode", None
        )
        valid_modes = (
            WINDOW_MODE_FLOATING,
            WINDOW_MODE_DOCK_TOP,
            WINDOW_MODE_DOCK_BOTTOM,
        )
        if current_override in APPEARANCE_MODES and original_mode in valid_modes:
            if profile == self._automatic_profile_for_mode(original_mode):
                return self.end_preview(
                    restore_mode=True,
                    show=False,
                )
        else:
            original_mode = self.host.window_mode
            if profile == self._automatic_profile_for_mode(original_mode):
                return True
        if not getattr(self.host, "lockscreen_mode", False):
            target_mode = profile_window_mode(
                profile, self.host.window_mode
            )
            if target_mode != self.host.window_mode:
                return self._rebuild_for_preview(
                    target_mode,
                    profile,
                    original_mode,
                    force_show=True,
                )
        self.host.appearance_profile_override = profile
        self.host.appearance_preview_original_mode = original_mode
        self._ensure_visible_for_preview()
        self.apply_active_profile()
        return True

    def show_profile(self, profile):
        """Backward-compatible alias for :meth:`preview_profile`."""
        return self.preview_profile(profile)

    def end_preview(self, restore_mode=True, show=False):
        current_override = getattr(
            self.host, "appearance_profile_override", None
        )
        original_mode = getattr(
            self.host, "appearance_preview_original_mode", None
        )
        if (
            current_override not in APPEARANCE_MODES
            and original_mode is None
        ):
            return False
        target_mode = self.host.window_mode
        if restore_mode and original_mode in (
            WINDOW_MODE_FLOATING,
            WINDOW_MODE_DOCK_TOP,
            WINDOW_MODE_DOCK_BOTTOM,
        ):
            target_mode = original_mode
        if (
            not getattr(self.host, "lockscreen_mode", False)
            and target_mode != self.host.window_mode
        ):
            return self._rebuild_for_preview(
                target_mode,
                None,
                None,
                force_show=show,
            )
        self.host.appearance_profile_override = None
        self.host.appearance_preview_original_mode = None
        if show:
            self._ensure_visible_for_preview()
        self.apply_active_profile()
        return True

    def _rebuild_for_preview(
        self,
        target_mode,
        profile_override,
        preview_original_mode,
        force_show,
    ):
        application = self.host.get_application()
        can_rebuild = application is not None and hasattr(
            application, "rebuild_normal_window"
        )
        self.host.window_mode = target_mode
        self.host.appearance_profile_override = profile_override
        self.host.appearance_preview_original_mode = preview_original_mode
        self.host.settings_io.save_settings()
        if can_rebuild:
            application.rebuild_normal_window(
                profile_override=profile_override,
                preview_original_mode=preview_original_mode,
                force_show=force_show,
            )
            return True
        if force_show:
            self._ensure_visible_for_preview()
        self.apply_active_profile()
        return True

    def _ensure_visible_for_preview(self):
        application = self.host.get_application()
        if application is not None and hasattr(
            application, "show_normal_window"
        ):
            application.show_normal_window(force=True)
            return
        self.host.show_all()
        if not self.host.panel_mode.is_docked:
            self.host.present()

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
        normalized = normalize_header_mode(
            header, lockscreen=is_lockscreen_profile(mode)
        )
        appearance = self._copy_appearance()
        appearance[mode]["header"] = normalized
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.header_ui.apply_header_layout()
            self.host.theme.apply_css()
        return True

    def _apply_visual_to_host(self, visual):
        self.host.theme_id = visual["theme"]
        self.host.show_altgr_values = visual["show_altgr_values"]
        self.host.show_shifted_values = visual["show_shifted_values"]
        self.host.key_font_family = visual["key_font_family"]
        self.host.theme.opacity = visual["opacity"]

    def sync_live_from_store(self):
        """Apply the active profile's visual settings to live properties."""
        self._apply_visual_to_host(
            self.get_visual(self.active_mode())
        )

    def apply_active_profile(self, sync_controls=True):
        """Re-apply the active profile after an orientation or mode change."""
        self._apply_visual_to_host(
            self.get_visual(self.active_mode())
        )
        grid_ui = getattr(self.host, "grid_ui", None)
        if grid_ui is not None:
            grid_ui.update_key_labels()
            grid_ui.refresh_key_font()
        input_ui = getattr(self.host, "input", None)
        popup = getattr(input_ui, "alternatives_popup", None)
        if popup is not None:
            popup.refresh()
        header_ui = getattr(self.host, "header_ui", None)
        if header_ui is not None:
            header_ui.apply_header_layout()
        self.host.theme.apply_css()
        if sync_controls:
            self._sync_controls()

    def _sync_controls(self):
        settings_ui = getattr(self.host, "settings_ui", None)
        if settings_ui is not None:
            settings_ui.sync_appearance_controls()
        header_ui = getattr(self.host, "header_ui", None)
        if header_ui is not None:
            header_ui.refresh_theme_selector()
            visual = self.get_visual(self.active_mode())
            header_ui.set_opacity_value(visual["opacity"])
        if settings_ui is not None and hasattr(
            settings_ui, "sync_preview_controls"
        ):
            settings_ui.sync_preview_controls()

    def set_theme(self, mode, theme_id):
        if mode not in APPEARANCE_MODES:
            return False
        theme = self.host.theme_library.get(theme_id)
        if theme is None:
            return False
        appearance = self._copy_appearance()
        values = appearance[mode]
        if values["theme"] == theme.id:
            return False
        values["theme"] = theme.id
        self._store_appearance(appearance)
        if mode == self.active_mode():
            self.host.theme_id = theme.id
            self.host.theme.apply_css()
        self._sync_controls()
        return True

    def theme_usage_count(self, theme_id):
        return sum(
            1
            for mode in APPEARANCE_MODES
            if self.get_mode(mode).get("theme") == theme_id
        )

    def replace_theme_references(
        self, old_theme_id, new_theme_id=DEFAULT_THEME_ID
    ):
        """Reassign profiles using *old_theme_id* to *new_theme_id*."""
        if self.host.theme_library.get(new_theme_id) is None:
            new_theme_id = DEFAULT_THEME_ID
        appearance = self._copy_appearance()
        changed = 0
        for mode in APPEARANCE_MODES:
            if appearance[mode].get("theme") == old_theme_id:
                appearance[mode]["theme"] = new_theme_id
                changed += 1
        if not changed:
            return 0
        self._store_appearance(appearance)
        if self.host.theme_library.get(
            getattr(self.host, "theme_id", None)
        ) is None:
            self.host.theme_id = appearance[self.active_mode()]["theme"]
            self.host.theme.apply_css()
        else:
            self.host.theme_id = appearance[self.active_mode()]["theme"]
        self._sync_controls()
        return changed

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

    def copy_appearance(self, source, target):
        """Copy only the visual appearance settings between profiles."""
        if (
            source not in APPEARANCE_MODES
            or target not in APPEARANCE_MODES
            or source == target
        ):
            return False
        appearance = self._copy_appearance()
        source_data = appearance[source]
        target_data = appearance[target]
        for key in APPEARANCE_VISUAL_KEYS:
            target_data[key] = copy.deepcopy(source_data[key])
        self._store_appearance(appearance)
        if target == self.active_mode():
            self._apply_visual_to_host(self.get_visual(target))
            grid_ui = getattr(self.host, "grid_ui", None)
            if grid_ui is not None:
                grid_ui.update_key_labels()
                grid_ui.refresh_key_font()
            input_ui = getattr(self.host, "input", None)
            popup = getattr(input_ui, "alternatives_popup", None)
            if popup is not None:
                popup.refresh()
            self.host.theme.apply_css()
        self._sync_controls()
        return True

    def copy_header(self, source, target):
        """Copy only the header configuration between profiles."""
        if (
            source not in APPEARANCE_MODES
            or target not in APPEARANCE_MODES
            or source == target
        ):
            return False
        appearance = self._copy_appearance()
        appearance[target]["header"] = normalize_header_mode(
            copy.deepcopy(appearance[source]["header"]),
            lockscreen=is_lockscreen_profile(target),
        )
        self._store_appearance(appearance)
        if target == self.active_mode():
            header_ui = getattr(self.host, "header_ui", None)
            if header_ui is not None:
                header_ui.apply_header_layout()
            self.host.theme.apply_css()
            self._sync_controls()
        settings_ui = getattr(self.host, "settings_ui", None)
        if settings_ui is not None:
            settings_ui.sync_header_controls()
            settings_ui.refresh_header_editor()
        return True
