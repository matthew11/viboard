"""Colour and CSS token helpers shared by theme styles."""

from __future__ import annotations

from collections.abc import Sequence

RGB = tuple[int, int, int]

MODIFIER_HATCH_ALPHA = 0.15


def _clamp_rgb(rgb_values: Sequence[int]) -> RGB:
    red, green, blue = (
        max(0, min(255, int(value))) for value in rgb_values
    )
    return (red, green, blue)


def mix_rgb(first: RGB, second: RGB, amount: float) -> RGB:
    amount = max(0.0, min(1.0, float(amount)))
    channels = [
        int(round(a + (b - a) * amount))
        for a, b in zip(first, second, strict=False)
    ]
    return (channels[0], channels[1], channels[2])


def _linear_channel(value: float | int) -> float:
    channel = max(0, min(255, int(value))) / 255.0
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb_values: RGB) -> float:
    red, green, blue = rgb_values
    return (
        0.2126 * _linear_channel(red)
        + 0.7152 * _linear_channel(green)
        + 0.0722 * _linear_channel(blue)
    )


def contrast_ratio(first: RGB, second: RGB) -> float:
    first_luminance = relative_luminance(first)
    second_luminance = relative_luminance(second)
    if first_luminance < second_luminance:
        first_luminance, second_luminance = second_luminance, first_luminance
    return (first_luminance + 0.05) / (second_luminance + 0.05)


def ensure_contrast(
    color: RGB, background: RGB, minimum_ratio: float = 3.0
) -> RGB:
    color = _clamp_rgb(color)
    background = _clamp_rgb(background)
    if contrast_ratio(color, background) >= minimum_ratio:
        return color
    target = (
        (255, 255, 255)
        if relative_luminance(background) < 0.179
        else (0, 0, 0)
    )
    low, high = 0.0, 1.0
    for _ in range(24):
        middle = (low + high) / 2.0
        candidate = mix_rgb(color, target, middle)
        if contrast_ratio(candidate, background) >= minimum_ratio:
            high = middle
        else:
            low = middle
    return mix_rgb(color, target, high)


def _minimum_contrast(
    color: RGB, backgrounds: Sequence[RGB]
) -> float:
    return min(contrast_ratio(color, background) for background in backgrounds)


def ensure_contrast_against(
    color: RGB,
    backgrounds: Sequence[RGB],
    minimum_ratio: float = 2.5,
) -> RGB:
    """Return a colour close to *color* with contrast against all backgrounds."""
    color = _clamp_rgb(color)
    backgrounds = [_clamp_rgb(background) for background in backgrounds]
    if not backgrounds:
        return color
    if _minimum_contrast(color, backgrounds) >= minimum_ratio:
        return color

    best_candidate = color
    best_ratio = _minimum_contrast(color, backgrounds)
    best_mix = 2.0
    for target in ((255, 255, 255), (0, 0, 0)):
        target_ratio = _minimum_contrast(target, backgrounds)
        if target_ratio < minimum_ratio:
            continue
        low, high = 0.0, 1.0
        for _ in range(24):
            middle = (low + high) / 2.0
            candidate = mix_rgb(color, target, middle)
            if _minimum_contrast(candidate, backgrounds) >= minimum_ratio:
                high = middle
            else:
                low = middle
        candidate = mix_rgb(color, target, high)
        if high < best_mix:
            best_mix = high
            best_candidate = candidate
            best_ratio = _minimum_contrast(candidate, backgrounds)
        elif best_mix > 1.0 and target_ratio > best_ratio:
            best_candidate = target
            best_ratio = target_ratio
    if best_mix > 1.0:
        # No pure target reaches the requested ratio; pick whichever of the
        # original/accent direction or plain white/black has the best minimum.
        for target in ((255, 255, 255), (0, 0, 0)):
            ratio = _minimum_contrast(target, backgrounds)
            if ratio > best_ratio:
                best_candidate = target
                best_ratio = ratio
    return best_candidate


def readable_text_rgb(
    background: RGB,
    minimum_ratio: float = 4.5,
    *additional_backgrounds: RGB,
) -> RGB:
    backgrounds = (background, *additional_backgrounds)
    candidates = ((255, 255, 255), (20, 20, 20), (0, 0, 0))

    def legibility(candidate: RGB) -> float:
        return min(
            contrast_ratio(candidate, current_background)
            for current_background in backgrounds
        )

    readable = [
        candidate
        for candidate in candidates
        if legibility(candidate) >= minimum_ratio
    ]
    return max(readable or candidates, key=legibility)


def parse_color_rgb(value: object) -> RGB:
    try:
        parts = [int(component.strip()) for component in str(value).split(",")]
        if len(parts) == 3:
            return _clamp_rgb(parts)
    except (AttributeError, TypeError, ValueError):
        pass
    return (0, 0, 0)


def adjust_color_rgb(rgb_values: RGB, amount: int) -> RGB:
    return _clamp_rgb(
        [component + amount for component in rgb_values]
    )


def accent_color_rgb(rgb_values: RGB) -> RGB:
    red, green, blue = rgb_values
    maximum = max(rgb_values)
    minimum = min(rgb_values)
    if maximum == 0 or (maximum - minimum) / maximum < 0.25:
        luminance = 0.299 * red + 0.587 * green + 0.114 * blue
        return (0, 0, 0) if luminance >= 128 else (255, 255, 255)

    color_range = maximum - minimum
    if maximum == red:
        hue = ((green - blue) / color_range) % 6
    elif maximum == green:
        hue = (blue - red) / color_range + 2
    else:
        hue = (red - green) / color_range + 4
    hue /= 6.0

    sector = int(hue * 6)
    fraction = hue * 6 - sector
    palette = (
        (1, fraction, 0),
        (1 - fraction, 1, 0),
        (0, 1, fraction),
        (0, 1 - fraction, 1),
        (fraction, 0, 1),
        (1, 0, 1 - fraction),
    )
    accent = palette[sector % 6]
    return (
        int(accent[0] * 255),
        int(accent[1] * 255),
        int(accent[2] * 255),
    )


def parse_rgb_value(value: object) -> RGB:
    try:
        parts = [int(component.strip()) for component in str(value).split(",")]
        if len(parts) == 3:
            return _clamp_rgb(parts)
    except (AttributeError, TypeError, ValueError):
        pass
    return (0, 0, 0)


def adjust_rgb(rgb_values: RGB, amount: int) -> RGB:
    return _clamp_rgb(
        [component + amount for component in rgb_values]
    )


def rgb_components(rgb_values: RGB) -> str:
    return f"{rgb_values[0]}, {rgb_values[1]}, {rgb_values[2]}"


def luminance(rgb_values: RGB) -> float:
    red, green, blue = rgb_values
    return 0.299 * red + 0.587 * green + 0.114 * blue


def contrast_text_rgb(rgb_values: RGB) -> RGB:
    return (28, 28, 28) if luminance(rgb_values) >= 128 else (255, 255, 255)


def shared_text_rgb(*backgrounds: RGB) -> RGB:
    """Pick one text colour that has the best worst-case contrast."""
    candidates = ((255, 255, 255), (28, 28, 28))
    return max(
        candidates,
        key=lambda candidate: min(
            contrast_ratio(candidate, background)
            for background in backgrounds
        ),
    )


def accent_color(rgb_values: RGB) -> str:
    red, green, blue = rgb_values
    maximum = max(rgb_values)
    minimum = min(rgb_values)
    if maximum == 0 or (maximum - minimum) / maximum < 0.25:
        return "#000000" if luminance(rgb_values) >= 128 else "#FFFFFF"

    color_range = maximum - minimum
    if maximum == red:
        hue = ((green - blue) / color_range) % 6
    elif maximum == green:
        hue = (blue - red) / color_range + 2
    else:
        hue = (red - green) / color_range + 4
    hue /= 6.0

    sector = int(hue * 6)
    fraction = hue * 6 - sector
    palette = (
        (1, fraction, 0),
        (1 - fraction, 1, 0),
        (0, 1, fraction),
        (0, 1 - fraction, 1),
        (fraction, 0, 1),
        (1, 0, 1 - fraction),
    )
    accent_rgb = palette[sector % 6]
    return "#{:02X}{:02X}{:02X}".format(
        int(accent_rgb[0] * 255),
        int(accent_rgb[1] * 255),
        int(accent_rgb[2] * 255),
    )


def rgba(rgb_values: RGB, opacity: float, alpha_scale: float = 1.0) -> str:
    red, green, blue = rgb_values
    alpha = max(0.0, min(1.0, opacity * alpha_scale))
    return f"rgba({red}, {green}, {blue}, {alpha:.3f})"


def paint_rgb(rgb_values: RGB, opacity: float = 1.0) -> str:
    """Paint an opaque colour as rgb() or as rgba() when translucent."""
    red, green, blue = rgb_values
    alpha = max(0.0, min(1.0, float(opacity)))
    if alpha >= 0.9995:
        return f"rgb({red}, {green}, {blue})"
    return f"rgba({red}, {green}, {blue}, {alpha:.3f})"


def shared_surface_tokens(
    header_tokens: tuple[str, str, str, str],
    menu_tokens: tuple[str, str, str, str, str, str, str],
    lock_tokens: tuple[str, str, str, str],
    popup_tokens: tuple[str, str, str, str, str, str, str, str, str],
) -> dict[str, str]:
    """Return the menu, popup and lock-key tokens shared by style resolvers."""
    (
        header_separator_subtle,
        header_separator_strong,
        header_separator_accent,
        header_text,
    ) = header_tokens
    (
        menu_background,
        menu_text,
        menu_border,
        menu_hover_background,
        menu_hover_border,
        menu_hover_text,
        menu_separator,
    ) = menu_tokens
    (
        lock_key_border,
        lock_key_background,
        lock_key_image,
        lock_key_color,
    ) = lock_tokens
    (
        popup_background,
        popup_border,
        popup_cell_background,
        popup_cell_border,
        popup_cell_text,
        popup_hover_background,
        popup_current_border,
        popup_selected_background,
        popup_selected_text,
    ) = popup_tokens
    return {
        "header_separator_subtle": header_separator_subtle,
        "header_separator_strong": header_separator_strong,
        "header_separator_accent": header_separator_accent,
        "header_text": header_text,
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
        "popup_background": popup_background,
        "popup_border": popup_border,
        "popup_cell_background": popup_cell_background,
        "popup_cell_border": popup_cell_border,
        "popup_cell_text": popup_cell_text,
        "popup_hover_background": popup_hover_background,
        "popup_current_border": popup_current_border,
        "popup_selected_background": popup_selected_background,
        "popup_selected_text": popup_selected_text,
    }


def modifier_tokens(
    key_rgb: RGB,
    accent_seed: RGB,
    opacity: float = 1.0,
    alpha_scale: float = 1.0,
) -> dict[str, str]:
    """Return CSS-ready token values for modifier key states."""
    surface_opacity = max(
        0.0, min(1.0, float(opacity) * float(alpha_scale))
    )
    accent = ensure_contrast(accent_seed, key_rgb, 3.0)
    oneshot_bg = mix_rgb(key_rgb, accent, 0.28)
    direct_hatch_bg = mix_rgb(key_rgb, accent, MODIFIER_HATCH_ALPHA)
    locked_text = readable_text_rgb(accent, 4.5)
    direct_text = readable_text_rgb(key_rgb, 4.5, direct_hatch_bg)
    tokens = {
        "modifier_oneshot_bg_rgb": paint_rgb(
            oneshot_bg, surface_opacity
        ),
        "modifier_oneshot_border_rgb": paint_rgb(
            accent, surface_opacity
        ),
        "modifier_oneshot_text_rgb": paint_rgb(
            readable_text_rgb(oneshot_bg, 4.5)
        ),
        "modifier_locked_bg_rgb": paint_rgb(accent, surface_opacity),
        "modifier_locked_text_rgb": paint_rgb(locked_text),
        "modifier_direct_border_rgb": paint_rgb(
            accent, surface_opacity
        ),
        "modifier_direct_text_rgb": paint_rgb(direct_text),
    }
    zero = f"rgba({accent[0]}, {accent[1]}, {accent[2]}, 0.000)"
    hatch_alpha = MODIFIER_HATCH_ALPHA * surface_opacity
    hatch = (
        f"rgba({accent[0]}, {accent[1]}, {accent[2]}, "
        f"{hatch_alpha:.3f})"
    )
    tokens["modifier_direct_border_rgb_zero"] = zero
    tokens["modifier_direct_border_hatch"] = hatch
    tokens["modifier_locked_text_rgba_065"] = (
        f"rgba({locked_text[0]}, {locked_text[1]}, {locked_text[2]}, "
        f"{0.65 * surface_opacity:.3f})"
    )
    return tokens
