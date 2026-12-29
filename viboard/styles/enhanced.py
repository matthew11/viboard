"""Enhanced style: derives a complete palette from one background colour."""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from .base import FeedbackStyle, ParamSpec, StyleSpec
from .colors import (
    accent_color,
    accent_color_rgb,
    adjust_rgb,
    contrast_text_rgb,
    ensure_contrast_against,
    luminance,
    modifier_tokens,
    parse_rgb_value,
    rgb_components,
    rgba,
    shared_text_rgb,
)

DEFAULT_BG_COLOR = "0,0,0"
_COLOR_RE = re.compile(r"^\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*$")


DEFAULT_COMPONENT_OPACITY = 1.0


def normalize_opacity_param(
    value: Any, default: float = DEFAULT_COMPONENT_OPACITY
) -> float:
    if isinstance(value, bool):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return round(max(0.0, min(1.0, number)), 2)


def normalize_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("1", "true", "yes", "on"):
            return True
        if normalized in ("0", "false", "no", "off"):
            return False
    return default


def normalize_bg_color(value: Any) -> str:
    if isinstance(value, str):
        match = _COLOR_RE.match(value)
        if match:
            parts = [int(part) for part in match.groups()]
            if all(0 <= part <= 255 for part in parts):
                return ",".join(str(part) for part in parts)
    return DEFAULT_BG_COLOR


def normalize_params(raw: Any) -> dict[str, Any]:
    params = dict(raw) if isinstance(raw, dict) else {}
    params["bg_color"] = normalize_bg_color(
        params.get("bg_color", DEFAULT_BG_COLOR)
    )
    params["backdrop_blur"] = normalize_bool(
        params.get("backdrop_blur", False)
    )
    for key in ("background_opacity", "key_opacity", "header_opacity"):
        params[key] = normalize_opacity_param(
            params.get(key, DEFAULT_COMPONENT_OPACITY)
        )
    return params


def resolve_effects(params: Mapping[str, Any]) -> dict[str, bool]:
    return {
        "backdrop_blur": normalize_bool(
            params.get("backdrop_blur", False)
        )
    }


def resolve_feedback(params: Mapping[str, Any]) -> FeedbackStyle:
    """Derive a gesture-trail colour visible on the theme's key surfaces."""
    base_rgb = parse_rgb_value(params.get("bg_color", DEFAULT_BG_COLOR))
    key_rgb = adjust_rgb(base_rgb, 30)
    hover_rgb = adjust_rgb(base_rgb, 48)
    pressed_rgb = adjust_rgb(base_rgb, 78)
    suggestion_rgb = adjust_rgb(base_rgb, 18)
    accent_seed = accent_color_rgb(base_rgb)
    stroke = ensure_contrast_against(
        accent_seed,
        (key_rgb, hover_rgb, pressed_rgb, suggestion_rgb),
        minimum_ratio=2.5,
    )
    halo = (0, 0, 0) if luminance(stroke) >= 128 else (255, 255, 255)
    return FeedbackStyle(
        stroke_rgb=stroke,
        stroke_alpha=0.72,
        halo_rgb=halo,
        halo_alpha=0.32,
        halo_width_scale=1.8,
    )


def resolve_tokens(
    params: Mapping[str, Any], opacity: float = 0.90
) -> dict[str, str]:
    opacity = max(0.0, min(1.0, float(opacity)))
    background_opacity = normalize_opacity_param(
        params.get("background_opacity", DEFAULT_COMPONENT_OPACITY)
    )
    key_opacity = normalize_opacity_param(
        params.get("key_opacity", DEFAULT_COMPONENT_OPACITY)
    )
    header_opacity = normalize_opacity_param(
        params.get("header_opacity", DEFAULT_COMPONENT_OPACITY)
    )
    base_rgb = parse_rgb_value(params.get("bg_color", DEFAULT_BG_COLOR))
    window_rgb = adjust_rgb(base_rgb, -40)
    header_rgb = adjust_rgb(base_rgb, -18)
    key_rgb = adjust_rgb(base_rgb, 30)
    hover_rgb = adjust_rgb(base_rgb, 48)
    pressed_rgb = adjust_rgb(base_rgb, 78)
    suggestion_rgb = adjust_rgb(base_rgb, 18)
    text_rgb = contrast_text_rgb(key_rgb)
    header_text_rgb = contrast_text_rgb(header_rgb)
    if text_rgb != header_text_rgb:
        shared_text = shared_text_rgb(header_rgb, key_rgb)
        text_rgb = shared_text
        header_text_rgb = shared_text
    header_text = f"rgb({rgb_components(header_text_rgb)})"
    menu_hover_rgb = adjust_rgb(header_rgb, 24)
    menu_background = rgba(header_rgb, opacity, 1.0)
    menu_text = header_text
    accent = accent_color(base_rgb)
    menu_border = accent
    menu_hover_background = rgba(menu_hover_rgb, opacity, 1.0)
    menu_hover_border = accent
    menu_hover_text = f"rgb({rgb_components(contrast_text_rgb(menu_hover_rgb))})"
    menu_separator = rgba(adjust_rgb(header_rgb, 18), opacity, 0.6)
    lock_key_border = "1px solid transparent"
    lock_key_background = rgba(key_rgb, opacity * header_opacity, 1.0)
    lock_key_image = "none"
    lock_key_color = f"rgb({rgb_components(text_rgb)})"
    header_separator_subtle = rgba(
        header_text_rgb, opacity * header_opacity, 0.32
    )
    header_separator_strong = rgba(
        header_text_rgb, opacity * header_opacity, 0.68
    )
    header_separator_accent = accent
    popup_background = f"rgb({rgb_components(adjust_rgb(window_rgb, 8))})"
    popup_border = rgba(adjust_rgb(hover_rgb, 24), opacity, 0.55)
    popup_cell_background = f"rgb({rgb_components(key_rgb)})"
    popup_cell_border = "1px solid transparent"
    popup_cell_text = f"rgb({rgb_components(text_rgb)})"
    popup_hover_background = f"rgb({rgb_components(hover_rgb)})"
    popup_current_border = f"1px solid {accent}"
    popup_selected_background = f"rgb({rgb_components(pressed_rgb)})"
    popup_selected_text = f"rgb({rgb_components(text_rgb)})"

    key_alpha = opacity * key_opacity
    header_alpha = opacity * header_opacity
    background_alpha = opacity * background_opacity
    tokens = {
        "accent": accent,
        "header_rgb_css": rgba(header_rgb, header_alpha, 1.0),
        "header_pressed_rgb_css": rgba(
            pressed_rgb, header_alpha, 1.0
        ),
        "header_text": header_text,
        "header_text_rgb_a28": rgba(header_text_rgb, opacity, 0.28),
        "header_text_rgb_a65": rgba(header_text_rgb, opacity, 0.65),
        "hover_rgb_css": rgba(hover_rgb, key_alpha, 1.0),
        "key_rgb_a55": rgba(key_rgb, header_alpha, 0.55),
        "key_rgb_a85": rgba(key_rgb, header_alpha, 0.85),
        "key_rgb_css": rgba(key_rgb, key_alpha, 1.0),
        "popup_background": popup_background,
        "pressed_rgb_css": rgba(pressed_rgb, key_alpha, 1.0),
        "suggestion_rgb_css": rgba(suggestion_rgb, key_alpha, 1.0),
        "text_rgb_css": rgb_components(text_rgb),
        "window_rgb_css": rgba(window_rgb, background_alpha, 1.0),
        "header_separator_subtle": header_separator_subtle,
        "header_separator_strong": header_separator_strong,
        "header_separator_accent": header_separator_accent,
        "menu_background": menu_background,
        "menu_text": menu_text,
        "menu_border": menu_border,
        "menu_hover_background": menu_hover_background,
        "menu_hover_border": menu_hover_border,
        "menu_hover_text": menu_hover_text,
        "menu_separator": menu_separator,
        "lock_key_border": lock_key_border,
        "lock_key_background": lock_key_background,
        "lock_key_image": lock_key_image,
        "lock_key_color": lock_key_color,
        "lock_base_background": "transparent",
        "lock_base_border": "1px solid transparent",
        "popup_border": popup_border,
        "popup_cell_background": popup_cell_background,
        "popup_cell_border": popup_cell_border,
        "popup_cell_text": popup_cell_text,
        "popup_hover_background": popup_hover_background,
        "popup_current_border": popup_current_border,
        "popup_selected_background": popup_selected_background,
        "popup_selected_text": popup_selected_text,
    }
    tokens.update(
        modifier_tokens(
            key_rgb,
            accent_color_rgb(base_rgb),
            opacity=opacity,
            alpha_scale=key_opacity,
        )
    )
    return tokens


STYLE = StyleSpec(
    id="enhanced",
    name="Enhanced",
    description="Colour palette derived from a background colour.",
    params_schema=(
        ParamSpec(
            key="bg_color",
            kind="color",
            label="Background colour",
            default=DEFAULT_BG_COLOR,
            help="Base RGB colour (r,g,b) used to derive the keyboard palette.",
        ),
        ParamSpec(
            key="backdrop_blur",
            kind="bool",
            label="Blur window background",
            default=False,
            help="Ask the compositor to blur the desktop behind the window. "
            "Requires KWin compositor support; the theme still works without it. "
            "Also requires profile opacity 1.00.",
        ),
        ParamSpec(
            key="background_opacity",
            kind="number",
            label="Background opacity",
            default=DEFAULT_COMPONENT_OPACITY,
            minimum=0.0,
            maximum=1.0,
            step=0.05,
            help="Opacity of the keyboard window background. Lower values "
            "reveal the blurred desktop behind the window.",
        ),
        ParamSpec(
            key="key_opacity",
            kind="number",
            label="Key opacity",
            default=DEFAULT_COMPONENT_OPACITY,
            minimum=0.0,
            maximum=1.0,
            step=0.05,
            help="Opacity of key button surfaces; key labels stay opaque.",
        ),
        ParamSpec(
            key="header_opacity",
            kind="number",
            label="Header opacity",
            default=DEFAULT_COMPONENT_OPACITY,
            minimum=0.0,
            maximum=1.0,
            step=0.05,
            help="Opacity of the header background; header text and icons "
            "stay opaque.",
        ),
    ),
    normalize_params=normalize_params,
    resolve_tokens=resolve_tokens,
    resolve_effects=resolve_effects,
    resolve_feedback=resolve_feedback,
)
