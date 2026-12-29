"""Keyboard theme controller: resolve active theme and render it."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from ..gtk import GLib
from ..renderers import CssRenderer
from ..styles import DEFAULT_STYLE_ID, get_style
from ..styles.base import DEFAULT_FEEDBACK_STYLE, FeedbackStyle, StyleSpec
from ..styles.colors import (
    MODIFIER_HATCH_ALPHA,
    accent_color_rgb,
    adjust_color_rgb,
    contrast_ratio,
    ensure_contrast,
    mix_rgb,
    parse_color_rgb,
    readable_text_rgb,
    relative_luminance,
)
from .theme_library import DEFAULT_THEME_ID, Theme, ThemeLibrary

logger = logging.getLogger(__name__)


class ThemeController:
    """Own the theme library, active theme resolution and CSS lifecycle."""

    def __init__(self, host: Any) -> None:
        self.host = host
        self.opacity: str = "0.90"
        self._opacity_css_pending: bool = False
        self._preview: tuple[StyleSpec, dict[str, Any]] | None = None
        # ThemeController is constructed before VirtualKeyboard assigns its
        # shared KeyboardSettings bag during window initialization.
        keyboard_settings = getattr(host, "keyboard_settings", None)
        shared_library = getattr(
            keyboard_settings, "theme_library", None
        )
        themes_file = getattr(host, "THEMES_FILE", None)
        if shared_library is not None and (
            themes_file is None or shared_library.user_path == themes_file
        ):
            self.library = shared_library
        else:
            self.library = ThemeLibrary(user_path=themes_file)
            if keyboard_settings is not None:
                keyboard_settings.theme_library = self.library
        self.host.theme_library = self.library
        self.renderer = CssRenderer(host)
        self.css_provider = self.renderer.css_provider

    def remove_css_provider(self) -> None:
        self.renderer.remove()

    def active_theme(self) -> Theme | None:
        theme_id = self.host.theme_id or DEFAULT_THEME_ID
        theme = self.library.get(theme_id)
        if theme is not None:
            return theme
        fallback = self.library.get(DEFAULT_THEME_ID)
        if fallback is None:
            themes = self.library.all_themes()
            fallback = themes[0] if themes else None
        return fallback

    def get_feedback_style(self) -> FeedbackStyle:
        """Return theme-derived Cairo feedback colours for the current theme."""
        if self._preview is not None:
            style, params = self._preview
        else:
            theme = self.active_theme()
            if theme is None:
                return DEFAULT_FEEDBACK_STYLE
            style = get_style(theme.style) or get_style(DEFAULT_STYLE_ID)
            params = theme.params
        if style is None:
            return DEFAULT_FEEDBACK_STYLE
        try:
            feedback = style.resolve_feedback(params)
        except Exception:
            logger.debug("Recovered from error in ThemeController.get_feedback_style", exc_info=True)
            return DEFAULT_FEEDBACK_STYLE
        if isinstance(feedback, FeedbackStyle):
            return feedback
        return DEFAULT_FEEDBACK_STYLE

    def _fallback_theme(self, exclude_id: str | None = None) -> Theme | None:
        theme = self.library.get(DEFAULT_THEME_ID)
        if theme is not None and theme.id != exclude_id:
            return theme
        for candidate in self.library.all_themes():
            if candidate.id != exclude_id:
                return candidate
        return None

    def preview_theme(
        self, style_id: str, params: Mapping[str, Any]
    ) -> bool:
        """Render unsaved theme parameters without changing the library."""
        style = get_style(style_id)
        if style is None:
            return False
        try:
            normalized = style.normalize_params(dict(params))
        except Exception:
            logger.debug("Recovered from error in ThemeController.preview_theme", exc_info=True)
            return False
        self._preview = (style, normalized)
        return self.apply_css()

    def clear_preview(self) -> bool:
        """Drop an unsaved theme-editor preview and restore the active theme."""
        if self._preview is None:
            return False
        self._preview = None
        self.apply_css()
        return True

    def apply_css(self) -> bool:
        try:
            opacity = float(self.opacity)
        except (TypeError, ValueError):
            opacity = 0.90
        if self._preview is not None:
            preview_style, preview_params = self._preview
            rendered = self.renderer.render(
                preview_style, preview_params, opacity
            )
            if rendered:
                self._notify_backdrop(
                    preview_style, preview_params, opacity
                )
                return True
        theme = self.active_theme()
        if theme is None:
            return False
        style = get_style(theme.style)
        if style is None:
            fallback = self._fallback_theme(theme.id)
            if fallback is None:
                return False
            theme = fallback
            style = get_style(theme.style) or get_style(DEFAULT_STYLE_ID)
        rendered = self.renderer.render(style, theme.params, opacity)
        if rendered:
            self._notify_backdrop(style, theme.params, opacity)
            return True
        fallback = self._fallback_theme(theme.id)
        if fallback is None:
            return False
        fallback_style = get_style(fallback.style) or get_style(
            DEFAULT_STYLE_ID
        )
        rendered = self.renderer.render(
            fallback_style, fallback.params, opacity
        )
        if rendered:
            self._notify_backdrop(
                fallback_style, fallback.params, opacity
            )
        return rendered

    def _notify_backdrop(
        self, style: StyleSpec, params: Mapping[str, Any], opacity: float
    ) -> None:
        backdrop = self.host.backdrop_ui
        if backdrop is not None:
            backdrop.update(style, params, opacity)

    def set_opacity(self, value: Any) -> None:
        try:
            opacity = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return
        self.opacity = f"{opacity:.2f}"
        if self._opacity_css_pending:
            return
        self._opacity_css_pending = True
        GLib.idle_add(self.apply_opacity_css)

    def apply_opacity_css(self) -> bool:
        self._opacity_css_pending = False
        self.apply_css()
        return False

    # -- Legacy palette inspection helpers ------------------------------

    def get_modifier_state_palette(self) -> dict[str, tuple[int, int, int]]:
        """Return contrast-checked colors for the modifier button states."""
        theme = self.active_theme()
        style_id = theme.style if theme is not None else DEFAULT_STYLE_ID
        if style_id == "onboard":
            key_rgb = (48, 58, 76)
            accent_seed = (0, 202, 203)
        else:
            params = theme.params if theme is not None else {}
            base_rgb = parse_color_rgb(params.get("bg_color", "0,0,0"))
            key_rgb = adjust_color_rgb(base_rgb, 30)
            accent_seed = accent_color_rgb(base_rgb)

        accent = ensure_contrast(accent_seed, key_rgb, 3.0)
        oneshot_bg = mix_rgb(key_rgb, accent, 0.28)
        direct_hatch_bg = mix_rgb(
            key_rgb, accent, MODIFIER_HATCH_ALPHA
        )
        return {
            "key_rgb": key_rgb,
            "oneshot_bg": oneshot_bg,
            "oneshot_border": accent,
            "oneshot_text": readable_text_rgb(oneshot_bg, 4.5),
            "locked_bg": accent,
            "locked_text": readable_text_rgb(accent, 4.5),
            "direct_border": accent,
            "direct_hatch_bg": direct_hatch_bg,
            "direct_text": readable_text_rgb(
                key_rgb, 4.5, direct_hatch_bg
            ),
        }

    def get_color_label_for(
        self, style_variant: str, bg_color: str
    ) -> str | None:
        if style_variant == "onboard":
            theme = self.library.get(DEFAULT_THEME_ID)
            return theme.name if theme is not None else "Onboard Droid Theme"
        if style_variant == "enhanced":
            theme = self.library.find_matching(
                "enhanced", {"bg_color": bg_color}
            )
            return theme.name if theme is not None else None
        return None

    def get_color_index_for(
        self, style_variant: str, bg_color: str
    ) -> int:
        theme_id: str | None
        if style_variant == "onboard":
            theme_id = DEFAULT_THEME_ID
        elif style_variant == "enhanced":
            theme = self.library.find_matching(
                "enhanced", {"bg_color": bg_color}
            )
            theme_id = theme.id if theme is not None else None
        else:
            theme_id = None
        if theme_id is None:
            return -1
        try:
            return self.library.selector_ids().index(theme_id)
        except ValueError:
            return -1

    def get_active_theme_name(self) -> str | None:
        theme = self.active_theme()
        return theme.name if theme is not None else None

    def get_active_theme_short_label(
        self, name: str | None = None
    ) -> str:
        if name is None:
            name = self.get_active_theme_name()
        if name is None:
            return "Theme"
        if name == "Onboard Droid Theme":
            return "Onboard"
        return name

    # Backward-compatible aliases for callers using the old color wording.
    def get_color_active_label(self) -> str | None:
        return self.get_active_theme_name()

    def get_color_short_label(self, label: str | None = None) -> str:
        return self.get_active_theme_short_label(label)

    def get_color_active_index(self) -> int:
        theme_id = self.host.theme_id or DEFAULT_THEME_ID
        try:
            return self.library.selector_ids().index(theme_id)
        except ValueError:
            return -1


__all__ = [
    "MODIFIER_HATCH_ALPHA",
    "ThemeController",
    "accent_color_rgb",
    "adjust_color_rgb",
    "contrast_ratio",
    "ensure_contrast",
    "mix_rgb",
    "parse_color_rgb",
    "readable_text_rgb",
    "relative_luminance",
]
