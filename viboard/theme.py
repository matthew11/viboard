"""Keyboard theme and CSS generation."""

from .constants import (
    COLOR_CHOICES,
    ENHANCED_BACKGROUND_PRESET,
)
from .gtk import GLib, Gtk


from .context import ControllerBase


MODIFIER_HATCH_ALPHA = 0.15


def mix_rgb(first, second, amount):
    amount = max(0.0, min(1.0, float(amount)))
    return tuple(
        int(round(a + (b - a) * amount))
        for a, b in zip(first, second)
    )


def _linear_channel(value):
    channel = max(0, min(255, int(value))) / 255.0
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb_values):
    red, green, blue = rgb_values
    return (
        0.2126 * _linear_channel(red)
        + 0.7152 * _linear_channel(green)
        + 0.0722 * _linear_channel(blue)
    )


def contrast_ratio(first, second):
    first_luminance = relative_luminance(first)
    second_luminance = relative_luminance(second)
    if first_luminance < second_luminance:
        first_luminance, second_luminance = second_luminance, first_luminance
    return (first_luminance + 0.05) / (second_luminance + 0.05)


def ensure_contrast(color, background, minimum_ratio=3.0):
    color = tuple(max(0, min(255, int(value))) for value in color)
    background = tuple(max(0, min(255, int(value))) for value in background)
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


def readable_text_rgb(background, minimum_ratio=4.5, *additional_backgrounds):
    backgrounds = (background, *additional_backgrounds)
    candidates = ((255, 255, 255), (20, 20, 20), (0, 0, 0))

    def legibility(candidate):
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


def parse_color_rgb(value):
    try:
        parts = [int(component.strip()) for component in str(value).split(",")]
        if len(parts) == 3:
            return tuple(max(0, min(255, component)) for component in parts)
    except (AttributeError, TypeError, ValueError):
        pass
    return (0, 0, 0)


def adjust_color_rgb(rgb_values, amount):
    return tuple(
        max(0, min(255, component + amount))
        for component in rgb_values
    )


def accent_color_rgb(rgb_values):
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
    return tuple(int(component * 255) for component in accent)


class ThemeController(ControllerBase):
    """Theme CSS generation, provider registration and color controls."""

    def __init__(self, host):
        super().__init__(host)
        self.opacity = "0.90"
        self.css_provider = Gtk.CssProvider()
        self.css_screen = None
        self._css_provider_registered = False
        self._opacity_css_pending = False

    def remove_css_provider(self):
        if self._css_provider_registered and self.css_screen is not None:
            Gtk.StyleContext.remove_provider_for_screen(
                self.css_screen, self.css_provider
            )
        self._css_provider_registered = False

    def get_modifier_state_palette(self):
        """Return contrast-checked colors for the modifier button states."""
        if self.host.style_variant == "onboard":
            key_rgb = (48, 58, 76)
            accent_seed = (0, 202, 203)
        else:
            base_rgb = parse_color_rgb(self.host.bg_color)
            key_rgb = adjust_color_rgb(base_rgb, 30)
            accent_seed = accent_color_rgb(base_rgb)

        accent = ensure_contrast(accent_seed, key_rgb, 3.0)
        oneshot_bg = mix_rgb(key_rgb, accent, 0.28)
        direct_hatch_bg = mix_rgb(key_rgb, accent, MODIFIER_HATCH_ALPHA)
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

    def apply_css(self):
        gnome_specific = self.host.desktop.theme_css_fixups()
        theme_opacity = max(0.0, min(1.0, float(self.opacity)))

        def rgba(rgb_values, alpha_scale=1.0):
            red, green, blue = rgb_values
            alpha = max(0.0, min(1.0, theme_opacity * alpha_scale))
            return f"rgba({red}, {green}, {blue}, {alpha:.3f})"

        def parse_rgb_value(value):
            try:
                parts = [int(component.strip()) for component in value.split(",")]
                if len(parts) == 3:
                    return tuple(max(0, min(255, component)) for component in parts)
            except (AttributeError, ValueError):
                pass
            return (0, 0, 0)

        def adjust_rgb(rgb_values, amount):
            return tuple(max(0, min(255, component + amount)) for component in rgb_values)

        def rgb_css(rgb_values):
            return f"{rgb_values[0]}, {rgb_values[1]}, {rgb_values[2]}"

        def luminance(rgb_values):
            red, green, blue = rgb_values
            return 0.299 * red + 0.587 * green + 0.114 * blue

        def contrast_text_rgb(rgb_values):
            return (28, 28, 28) if luminance(rgb_values) >= 128 else (255, 255, 255)

        def accent_color(rgb_values):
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

        lock_key_border = "1px solid transparent"
        lock_key_background = "transparent"
        lock_key_image = "none"
        lock_key_color = "white"
        header_separator_subtle = "rgba(255, 255, 255, 0.32)"
        header_separator_strong = "rgba(255, 255, 255, 0.68)"
        header_separator_accent = "#00CACB"
        header_text = "white"
        menu_background = "black"
        menu_text = "white"
        menu_border = "transparent"
        menu_hover_background = "black"
        menu_hover_border = "transparent"
        menu_hover_text = "white"
        menu_separator = "transparent"
        # The resting (unlocked) look is deliberately flat: only the icon is
        # visible, so an inactive toggle cannot be mistaken for the filled
        # checked state. The high-specificity selector also keeps the theme's
        # header-button hover highlight from imitating the checked state.
        lock_base_background = "transparent"
        lock_base_border = "1px solid transparent"

        popup_background = "rgb(20, 24, 32)"
        popup_border = "1px solid rgba(255, 255, 255, 0.18)"
        popup_cell_background = "rgb(48, 58, 76)"
        popup_cell_border = "1px solid transparent"
        popup_cell_text = "rgba(244, 247, 251, 1.0)"
        popup_hover_background = "rgb(64, 76, 98)"
        popup_current_border = "1px solid #00CACB"
        popup_selected_background = "rgb(0, 202, 203)"
        popup_selected_text = "rgb(20, 24, 32)"

        if self.host.style_variant == "onboard":
            lock_key_border = f"1px solid {rgba((12, 20, 32), 1.0)}"
            lock_key_background = rgba((48, 58, 76), 1.0)
            lock_key_image = (
                "linear-gradient(to bottom, "
                f"{rgba((75, 86, 109), 1.0)}, {rgba((42, 51, 69), 1.0)})"
            )
            lock_key_color = rgba((244, 247, 251), 1.0)
            header_separator_subtle = rgba((239, 243, 250), 0.32)
            header_separator_strong = rgba((239, 243, 250), 0.68)
            header_separator_accent = "#00CACB"
            header_text = rgba((239, 243, 250), 1.0)
            menu_background = rgba((31, 39, 53), 1.0)
            menu_text = header_text
            menu_border = rgba((13, 21, 33), 1.0)
            menu_hover_background = rgba((49, 59, 79), 1.0)
            menu_hover_border = "#00CACB"
            menu_hover_text = header_text
            menu_separator = rgba((255, 255, 255), 0.12)
            css = f"""
            #viboard-main {{
                background-color: {rgba((18, 24, 33), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((28, 35, 46), 1.0)},
                    {rgba((18, 24, 33), 1.0)}
                );
                border: 1px solid {rgba((7, 11, 18), 0.95)};
                border-radius: 16px;
                color: {rgba((239, 243, 250), 1.0)};
            }}

            headerbar.viboard-headerbar {{
                color: {rgba((239, 243, 250), 1.0)};
                background-color: {rgba((31, 39, 53), 0.96)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((52, 61, 78), 0.96)},
                    {rgba((31, 39, 53), 0.96)}
                );
                border: 0px;
                border-bottom: 1px solid {rgba((8, 12, 19), 0.9)};
                box-shadow: none;
                padding: 0px 2px;
                min-height: 18px;
            }}

            headerbar.viboard-headerbar button {{
                min-width: 1px;
                min-height: 1px;
                padding: 0px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 8px;
                margin: 0px 2px;
                color: {rgba((239, 243, 250), 1.0)};
                background-color: {rgba((38, 49, 66), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((69, 80, 101), 1.0)},
                    {rgba((40, 50, 68), 1.0)}
                );
                box-shadow: inset 0 1px {rgba((255, 255, 255), 0.08)};
                {gnome_specific};
            }}

            headerbar.viboard-headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            headerbar.viboard-headerbar button:hover,
            #viboard-main #combobox button.combo:hover {{
                background-image: linear-gradient(
                    to bottom,
                    {rgba((81, 94, 118), 1.0)},
                    {rgba((49, 59, 79), 1.0)}
                );
            }}

            headerbar.viboard-headerbar button:active,
            #viboard-main #combobox button.combo:active {{
                background-image: linear-gradient(
                    to bottom,
                    {rgba((41, 51, 68), 1.0)},
                    {rgba((75, 87, 112), 1.0)}
                );
            }}

            headerbar.viboard-headerbar button label {{
                color: {rgba((239, 243, 250), 1.0)};
            }}

            headerbar.viboard-headerbar .title {{
                color: {rgba((239, 243, 250), 0.72)};
                font-weight: 600;
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: {rgba((239, 243, 250), 1.0)};
                background-color: transparent;
                background-image: none;
                box-shadow: none;
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: {rgba((239, 243, 250), 1.0)};
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 3px;
                background-color: {rgba((13, 21, 33), 1.0)};
                background-image: none;
                box-shadow: none;
            }}

            #viboard-main #opacity-scale highlight {{
                border-radius: 3px;
                background-color: {rgba((239, 243, 250), 0.35)};
                background-image: none;
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 12px;
                background-color: {rgba((239, 243, 250), 1.0)};
                background-image: none;
                box-shadow: none;
            }}

            #viboard-main #opacity-scale value {{
                color: {rgba((239, 243, 250), 1.0)};
                background-color: transparent;
                background-image: none;
            }}

            #viboard-main #headbar-button,
            #viboard-main #combobox button.combo {{
                background-color: {rgba((38, 49, 66), 1.0)};
            }}

            #viboard-main #grid button label {{
                color: {rgba((244, 247, 251), 1.0)};
                font-weight: 500;
            }}

            #viboard-main #grid button {{
                min-width: 1px;
                min-height: 1px;
                border: 1px solid {rgba((12, 20, 32), 1.0)};
                border-radius: 8px;
                background-color: {rgba((48, 58, 76), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((75, 86, 109), 1.0)},
                    {rgba((42, 51, 69), 1.0)}
                );
                padding: 1px;
                margin: 1px;
                box-shadow:
                    inset 0 1px {rgba((255, 255, 255), 0.09)},
                    inset 0 -1px {rgba((0, 0, 0), 0.18)},
                    0 1px 2px {rgba((0, 0, 0), 0.25)};
            }}

            #viboard-main button {{
                color: {rgba((239, 243, 250), 1.0)};
            }}

            #viboard-main #grid button:hover {{
                border: 1px solid {rgba((110, 126, 151), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((86, 98, 123), 1.0)},
                    {rgba((50, 60, 81), 1.0)}
                );
            }}

            #viboard-main #grid button:active,
            #viboard-main #grid button:active:hover {{
                border: 1px solid {rgba((141, 164, 196), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((39, 48, 63), 1.0)},
                    {rgba((70, 81, 106), 1.0)}
                );
            }}

            #viboard-main #combobox button.combo {{
                color: {rgba((239, 243, 250), 1.0)};
                padding: 5px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 8px;
                background-image: linear-gradient(
                    to bottom,
                    {rgba((69, 80, 101), 1.0)},
                    {rgba((40, 50, 68), 1.0)}
                );
            }}

            #viboard-main #suggestion-bar {{
                background-color: transparent;
            }}

            #viboard-main #suggestion-button {{
                border: 1px solid {rgba((17, 25, 37), 1.0)};
                border-radius: 8px;
                background-color: {rgba((32, 41, 56), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((51, 64, 85), 1.0)},
                    {rgba((32, 41, 56), 1.0)}
                );
                min-height: 0px;
                padding: 2px 8px;
                box-shadow: inset 0 1px {rgba((255, 255, 255), 0.06)};
            }}

            #viboard-main #suggestion-button label,
            #viboard-main #suggestion-button:disabled label {{
                color: {rgba((216, 223, 234), 1.0)};
                font-size: {self.host.suggestions_ui.suggestion_font_size}px;
            }}

            #viboard-main #suggestion-button.has-suggestion {{
                border: 1px solid {rgba((37, 49, 68), 1.0)};
            }}

            #viboard-main #suggestion-button.has-suggestion:hover {{
                border: 1px solid {rgba((115, 130, 154), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((59, 73, 96), 1.0)},
                    {rgba((38, 49, 68), 1.0)}
                );
            }}

            #viboard-main #dock-resize-handle {{
                background-color: transparent;
            }}

            #viboard-main #dock-resize-grip {{
                background-color: {rgba((239, 243, 250), 0.28)};
                border-radius: 2px;
                min-width: 48px;
                min-height: 3px;
            }}

            #viboard-main #dock-resize-handle:hover #dock-resize-grip,
            #viboard-main #dock-resize-handle.dragging #dock-resize-grip {{
                background-color: {rgba((239, 243, 250), 0.65)};
            }}

            #viboard-main #dock-resize-preview {{
                background-color: {rgba((18, 24, 33), 1.0)};
                border: 2px solid {rgba((138, 163, 200), 1.0)};
                border-radius: 12px;
                color: {rgba((244, 247, 251), 1.0)};
                min-width: 96px;
                padding: 8px 18px;
                font-size: 20px;
                font-weight: 700;
                box-shadow: 0 3px 10px {rgba((0, 0, 0), 0.45)};
            }}
            """
        elif self.host.style_variant == "enhanced":
            base_rgb = parse_rgb_value(self.host.bg_color)
            window_rgb = adjust_rgb(base_rgb, -40)
            header_rgb = adjust_rgb(base_rgb, -18)
            key_rgb = adjust_rgb(base_rgb, 30)
            hover_rgb = adjust_rgb(base_rgb, 48)
            pressed_rgb = adjust_rgb(base_rgb, 78)
            suggestion_rgb = adjust_rgb(base_rgb, 18)
            text_rgb = contrast_text_rgb(key_rgb)
            header_text_rgb = contrast_text_rgb(header_rgb)
            header_text = f"rgb({rgb_css(header_text_rgb)})"
            menu_hover_rgb = adjust_rgb(header_rgb, 24)
            menu_background = rgba(header_rgb, 1.0)
            menu_text = header_text
            accent = accent_color(base_rgb)
            menu_border = accent
            menu_hover_background = rgba(menu_hover_rgb, 1.0)
            menu_hover_border = accent
            menu_hover_text = f"rgb({rgb_css(contrast_text_rgb(menu_hover_rgb))})"
            menu_separator = rgba(adjust_rgb(header_rgb, 18), 0.6)
            lock_key_border = "1px solid transparent"
            lock_key_background = rgba(key_rgb, 1.0)
            lock_key_image = "none"
            lock_key_color = f"rgb({rgb_css(text_rgb)})"
            header_separator_subtle = rgba(header_text_rgb, 0.32)
            header_separator_strong = rgba(header_text_rgb, 0.68)
            header_separator_accent = accent
            popup_background = f"rgb({rgb_css(adjust_rgb(window_rgb, 8))})"
            popup_border = rgba(adjust_rgb(hover_rgb, 24), 0.55)
            popup_cell_background = f"rgb({rgb_css(key_rgb)})"
            popup_cell_border = "1px solid transparent"
            popup_cell_text = f"rgb({rgb_css(text_rgb)})"
            popup_hover_background = f"rgb({rgb_css(hover_rgb)})"
            popup_current_border = f"1px solid {accent}"
            popup_selected_background = f"rgb({rgb_css(pressed_rgb)})"
            popup_selected_text = f"rgb({rgb_css(text_rgb)})"
            css = f"""
            #viboard-main {{
                background-color: {rgba(window_rgb, 1.0)};
                color: rgb({rgb_css(text_rgb)});
            }}

            headerbar.viboard-headerbar {{
                color: {header_text};
                background-color: {rgba(header_rgb, 1.0)};
                background-image: none;
                border: 0px;
                box-shadow: none;
                padding: 0px 2px;
                min-height: 18px;
            }}

            headerbar.viboard-headerbar button {{
                min-width: 1px;
                min-height: 1px;
                padding: 0px;
                border: 1px solid transparent;
                border-radius: 6px;
                margin: 0px 2px;
                color: {header_text};
                background-color: transparent;
                background-image: none;
                {gnome_specific};
            }}

            headerbar.viboard-headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            headerbar.viboard-headerbar button:hover,
            #viboard-main #combobox button.combo:hover {{
                border: 1px solid {accent};
                background-color: {rgba(key_rgb, 0.85)};
                background-image: none;
            }}

            headerbar.viboard-headerbar button:active,
            #viboard-main #combobox button.combo:active {{
                border: 1px solid {header_text};
                background-color: {rgba(pressed_rgb, 1.0)};
                background-image: none;
            }}

            headerbar.viboard-headerbar button label {{
                color: {header_text};
            }}

            headerbar.viboard-headerbar .title {{
                color: {header_text};
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: {header_text};
                background-color: transparent;
                background-image: none;
                box-shadow: none;
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: {header_text};
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border: 1px solid {accent};
                border-radius: 3px;
                background-color: {rgba(key_rgb, 0.55)};
                background-image: none;
                box-shadow: none;
            }}

            #viboard-main #opacity-scale highlight {{
                border-radius: 3px;
                background-color: {accent};
                background-image: none;
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {accent};
                border-radius: 12px;
                background-color: {header_text};
                background-image: none;
                box-shadow: none;
            }}

            #viboard-main #opacity-scale value {{
                color: {header_text};
                background-color: transparent;
                background-image: none;
            }}

            #viboard-main #headbar-button,
            #viboard-main #combobox button.combo {{
                background-image: none;
            }}

            #viboard-main #grid button label {{
                color: rgb({rgb_css(text_rgb)});
                font-weight: 500;
            }}

            #viboard-main #grid button {{
                min-width: 1px;
                min-height: 1px;
                border: 1px solid transparent;
                border-radius: 7px;
                background-color: {rgba(key_rgb, 1.0)};
                background-image: none;
                padding: 1px;
                margin: 2px;
                {gnome_specific};
            }}

            #viboard-main button {{
                background-color: transparent;
                color: rgb({rgb_css(text_rgb)});
            }}

            #viboard-main #grid button:hover {{
                border: 1px solid {accent};
                background-color: {rgba(hover_rgb, 1.0)};
            }}

            #viboard-main #grid button:active,
            #viboard-main #grid button:active:hover {{
                border: 1px solid rgb({rgb_css(text_rgb)});
                background-color: {rgba(pressed_rgb, 1.0)};
            }}

            #viboard-main #combobox button.combo {{
                color: rgb({rgb_css(text_rgb)});
                padding: 5px;
                border: 1px solid transparent;
                border-radius: 6px;
                background-color: transparent;
                background-image: none;
            }}

            #viboard-main #suggestion-bar {{
                background-color: transparent;
            }}

            #viboard-main #suggestion-button {{
                border: 1px solid transparent;
                border-radius: 6px;
                background-color: {rgba(suggestion_rgb, 1.0)};
                background-image: none;
                min-height: 0px;
                padding: 2px 8px;
            }}

            #viboard-main #suggestion-button label,
            #viboard-main #suggestion-button:disabled label {{
                color: rgb({rgb_css(text_rgb)});
                font-size: {self.host.suggestions_ui.suggestion_font_size}px;
            }}

            #viboard-main #suggestion-button.has-suggestion {{
                border: 1px solid rgb({rgb_css(text_rgb)});
            }}

            #viboard-main #suggestion-button.has-suggestion:hover {{
                border: 1px solid {accent};
                background-color: {rgba(hover_rgb, 1.0)};
            }}

            #viboard-main #dock-resize-handle {{
                background-color: transparent;
            }}

            #viboard-main #dock-resize-grip {{
                background-color: {rgba(header_text_rgb, 0.28)};
                border-radius: 2px;
                min-width: 48px;
                min-height: 3px;
            }}

            #viboard-main #dock-resize-handle:hover #dock-resize-grip,
            #viboard-main #dock-resize-handle.dragging #dock-resize-grip {{
                background-color: {rgba(header_text_rgb, 0.65)};
            }}

            #viboard-main #dock-resize-preview {{
                background-color: {popup_background};
                border: 2px solid {accent};
                border-radius: 12px;
                color: {header_text};
                min-width: 96px;
                padding: 8px 18px;
                font-size: 20px;
                font-weight: 700;
                box-shadow: 0 3px 10px rgba(0, 0, 0, 0.45);
            }}
            """

        css += f"""
            #viboard-main #header-title {{
                color: {header_text};
            }}

            #viboard-main #layout-selector,
            #viboard-main #layout-selector label {{
                color: {header_text};
            }}

            tooltip {{
                background-color: {menu_background};
                border: 1px solid {menu_border};
                border-radius: 4px;
                color: {menu_text};
                background-image: none;
                box-shadow: none;
                padding: 5px;
            }}

            tooltip label {{
                color: {menu_text};
                background-color: transparent;
                background-image: none;
            }}

            menu.viboard-menu {{
                background-color: {menu_background};
                border: 1px solid {menu_border};
                color: {menu_text};
                padding: 4px;
            }}

            menu.viboard-menu menuitem {{
                color: {menu_text};
                padding: 4px 8px;
                border: 1px solid transparent;
                border-radius: 4px;
                background-image: none;
                box-shadow: none;
                outline: none;
            }}

            menu.viboard-menu menuitem label {{
                color: {menu_text};
            }}

            menu.viboard-menu menuitem image {{
                color: {menu_text};
            }}

            menu.viboard-menu menuitem:hover image,
            menu.viboard-menu menuitem:selected image {{
                color: {menu_hover_text};
            }}

            menu.viboard-menu menuitem radio {{
                min-width: 14px;
                min-height: 14px;
                border: 1px solid {menu_text};
                border-radius: 50%;
                background-color: transparent;
                background-image: none;
                box-shadow: none;
                color: {menu_text};
                -gtk-icon-source: none;
            }}

            menu.viboard-menu menuitem radio:checked {{
                border-color: {menu_hover_border};
                background-color: {menu_hover_border};
                box-shadow: inset 0 0 0 4px {menu_background};
                color: {menu_hover_text};
            }}

            menu.viboard-menu menuitem:hover radio {{
                border-color: {menu_hover_border};
            }}

            menu.viboard-menu menuitem check {{
                color: {menu_text};
                background-image: none;
                box-shadow: none;
            }}

            menu.viboard-menu menuitem:hover,
            menu.viboard-menu menuitem:selected {{
                border: 1px solid {menu_hover_border};
                background-color: {menu_hover_background};
                background-image: none;
                box-shadow: none;
                color: {menu_hover_text};
            }}

            menu.viboard-menu menuitem:hover label,
            menu.viboard-menu menuitem:selected label,
            menu.viboard-menu menuitem:hover radio,
            menu.viboard-menu menuitem:selected radio,
            menu.viboard-menu menuitem:hover check,
            menu.viboard-menu menuitem:selected check {{
                color: {menu_hover_text};
            }}

            menu.viboard-menu separator {{
                background-color: {menu_separator};
            }}
        """

        css += f"""
            #viboard-main #lockscreen-bar {{
                background-color: rgba(0, 0, 0, 0.35);
                border-bottom: 1px solid rgba(255, 255, 255, 0.12);
            }}

            #viboard-main #lockscreen-close-button {{
                border: 1px solid rgba(255, 255, 255, 0.45);
                border-radius: 4px;
                background-color: rgba(0, 0, 0, 0.55);
                background-image: none;
                color: {lock_key_color};
                font-size: 14px;
                padding: 0px;
                min-width: 28px;
                min-height: 24px;
            }}

            #viboard-main #lockscreen-close-button:hover {{
                border-color: #00CACB;
                background-color: rgba(40, 40, 40, 0.85);
            }}
        """

        css += f"""
            #viboard-main #warning-banner {{
                background-color: {rgba((255, 193, 7), 0.96)};
                border-bottom: 1px solid {rgba((120, 80, 0), 0.55)};
                padding: 4px 8px;
            }}

            #viboard-main #warning-banner label {{
                color: {rgba((32, 26, 8), 1.0)};
            }}

            #viboard-main #warning-banner .warning-banner-detail {{
                font-size: 90%;
                color: {rgba((56, 44, 10), 0.9)};
            }}

            #viboard-main #warning-banner-close {{
                border: 0px;
                background-color: transparent;
                background-image: none;
                box-shadow: none;
                color: {rgba((32, 26, 8), 1.0)};
                min-width: 20px;
                min-height: 20px;
                padding: 2px;
            }}

            #viboard-main #warning-banner-close:hover {{
                background-color: {rgba((32, 26, 8), 0.12)};
                border-radius: 4px;
            }}
        """

        css += f"""
            #viboard-main #layout-lock-button,
            #viboard-main #key-repeat-button,
            #viboard-main #auto-visibility-button,
            #viboard-main #dock-bottom-button,
            #viboard-main #dock-top-button,
            #viboard-main #close-keyboard-button {{
                min-width: 20px;
                min-height: 20px;
                padding: 3px;
                border-radius: 6px;
                border: {lock_base_border};
                background-color: {lock_base_background};
                background-image: none;
                box-shadow: none;
                outline: none;
            }}

            #viboard-main #layout-lock-button.checked,
            #viboard-main #key-repeat-button.checked,
            #viboard-main #auto-visibility-button.checked,
            #viboard-main #dock-bottom-button.checked,
            #viboard-main #dock-top-button.checked,
            #viboard-main #header-key-button.checked {{
                border: {lock_key_border};
                background-color: {lock_key_background};
                background-image: {lock_key_image};
                color: {lock_key_color};
            }}

            #viboard-main #header-key-button.checked label {{
                color: {lock_key_color};
            }}

            #viboard-main #header-separator {{
                min-height: 24px;
                margin: 0px 4px;
                border: none;
                border-radius: 1px;
                background-color: transparent;
                background-image: none;
            }}

            #viboard-main #header-separator.header-separator-subtle {{
                background-color: {header_separator_subtle};
            }}

            #viboard-main #header-separator.header-separator-strong {{
                background-color: {header_separator_strong};
            }}

            #viboard-main #header-separator.header-separator-accent {{
                background-color: {header_separator_accent};
            }}

            #viboard-main #header-separator.header-separator-dashed {{
                background-color: transparent;
                background-image: repeating-linear-gradient(
                    to bottom,
                    {header_separator_strong} 0px,
                    {header_separator_strong} 5px,
                    transparent 5px,
                    transparent 10px
                );
            }}

            #viboard-main #header-separator.header-separator-dotted {{
                background-color: transparent;
                background-image: repeating-linear-gradient(
                    to bottom,
                    {header_separator_strong} 0px,
                    {header_separator_strong} 2px,
                    transparent 2px,
                    transparent 5px
                );
            }}
        """

        css += """
            #viboard-main #grid button.join-top,
            #viboard-main #grid button.join-bottom,
            #viboard-main #grid button.join-left,
            #viboard-main #grid button.join-right {
                background-image: none;
                box-shadow: none;
            }

            #viboard-main #grid button.join-top {
                border-top-width: 0px;
            }

            #viboard-main #grid button.join-bottom {
                border-bottom-width: 0px;
            }

            #viboard-main #grid button.join-left {
                border-left-width: 0px;
                margin-left: 0px;
            }

            #viboard-main #grid button.join-right {
                border-right-width: 0px;
                margin-right: 0px;
            }

            #viboard-main #grid button.join-gap {
                min-width: 0px;
                min-height: 0px;
                margin: 0px;
                padding: 0px;
                border-top-width: 0px;
                border-bottom-width: 0px;
                border-radius: 0px;
                background-image: none;
                box-shadow: none;
            }

            #viboard-main #grid button.join-top-left {
                border-top-left-radius: 0px;
            }

            #viboard-main #grid button.join-top-right {
                border-top-right-radius: 0px;
            }

            #viboard-main #grid button.join-bottom-left {
                border-bottom-left-radius: 0px;
            }

            #viboard-main #grid button.join-bottom-right {
                border-bottom-right-radius: 0px;
            }

        """

        css += f"""
            #viboard-main #alternatives-popup {{
                background-color: {popup_background};
                border: {popup_border};
                border-radius: 10px;
                padding: 4px;
            }}

            #viboard-main #alternatives-popup .alternatives-cell {{
                border-radius: 8px;
                border: {popup_cell_border};
                background-color: {popup_cell_background};
            }}

            #viboard-main #alternatives-popup .alternatives-cell label {{
                color: {popup_cell_text};
                font-weight: 500;
            }}

            #viboard-main #alternatives-popup .alternatives-cell.current {{
                border: {popup_current_border};
            }}

            #viboard-main #alternatives-popup .alternatives-cell.selected {{
                background-color: {popup_selected_background};
            }}

            #viboard-main #alternatives-popup .alternatives-cell.selected label,
            #viboard-main #alternatives-popup .alternatives-cell.selected image {{
                color: {popup_selected_text};
            }}
        """

        css += f"""
            #modifier-options-panel {{
                background-color: {popup_background};
                border: {popup_border};
                border-radius: 10px;
                padding: 0;
                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.45);
            }}

            #modifier-options-content {{
                padding: 6px;
            }}

            #modifier-options-content button.modifier-option {{
                background-color: {popup_cell_background};
                border: {popup_cell_border};
                border-radius: 8px;
                padding: 6px 10px;
                color: {popup_cell_text};
            }}

            #modifier-options-content button.modifier-option:hover {{
                background-color: {popup_hover_background};
            }}

            #modifier-options-content button.modifier-option.current {{
                border: {popup_current_border};
                background-color: {popup_selected_background};
                color: {popup_selected_text};
            }}

            #modifier-options-content button.modifier-option label,
            #modifier-options-content button.modifier-option image {{
                color: {popup_cell_text};
            }}

            #modifier-options-content button.modifier-option.current label,
            #modifier-options-content button.modifier-option.current image {{
                color: {popup_selected_text};
            }}
        """

        # The configured header height is a minimum.  GTK adds the bar's
        # natural content height on top of it, which keeps the setting working
        # when the header items become editable.
        active_mode = self.host.appearance_ui.active_mode()
        header_layout = self.host.appearance_ui.get_header(active_mode)
        header_height = header_layout.get("height", 0)
        if header_height:
            header_height = int(header_height)
            # GTK3 CSS has no aspect-ratio property.  Reuse the configured
            # header height for the menu button width instead of hard-coding a
            # second size.  The button has a 1px border on each side, so the
            # border box becomes square when the content width is 2px smaller.
            header_button_width = max(0, header_height - 2)
            css += f"""
            headerbar.viboard-headerbar {{
                min-height: {header_height}px;
            }}

            #viboard-main #headbar-button {{
                min-width: {header_button_width}px;
            }}
            """

        palette = self.get_modifier_state_palette()

        def palette_rgb(name):
            red, green, blue = palette[name]
            return f"rgb({red}, {green}, {blue})"

        def palette_rgba(name, alpha):
            red, green, blue = palette[name]
            return f"rgba({red}, {green}, {blue}, {alpha:.3f})"

        hatch_alpha = MODIFIER_HATCH_ALPHA
        css += f"""
            #viboard-main #grid button.modifier-oneshot,
            #viboard-main #header-key-button.modifier-oneshot {{
                border: 2px solid {palette_rgb("oneshot_border")};
                background-color: {palette_rgb("oneshot_bg")};
                background-image: none;
                color: {palette_rgb("oneshot_text")};
            }}

            #viboard-main #grid button.modifier-oneshot label,
            #viboard-main #header-key-button.modifier-oneshot label {{
                color: {palette_rgb("oneshot_text")};
            }}

            #viboard-main #grid button.modifier-locked,
            #viboard-main #header-key-button.modifier-locked {{
                border: 2px solid {palette_rgb("locked_bg")};
                background-color: {palette_rgb("locked_bg")};
                background-image: none;
                color: {palette_rgb("locked_text")};
                box-shadow: inset 0 0 0 2px {palette_rgba("locked_text", 0.65)};
            }}

            #viboard-main #grid button.modifier-locked label,
            #viboard-main #header-key-button.modifier-locked label {{
                color: {palette_rgb("locked_text")};
            }}

            #viboard-main #grid button.modifier-direct-locked,
            #viboard-main #header-key-button.modifier-direct-locked {{
                border: 2px dashed {palette_rgb("direct_border")};
                background-image: repeating-linear-gradient(
                    135deg,
                    {palette_rgba("direct_border", 0.0)} 0px,
                    {palette_rgba("direct_border", 0.0)} 3px,
                    {palette_rgba("direct_border", hatch_alpha)} 3px,
                    {palette_rgba("direct_border", hatch_alpha)} 6px
                );
                color: {palette_rgb("direct_text")};
                box-shadow: none;
            }}

            #viboard-main #grid button.modifier-direct-locked label,
            #viboard-main #header-key-button.modifier-direct-locked label {{
                color: {palette_rgb("direct_text")};
            }}
        """

        if getattr(self.host, "composited_x11_transparency", False):
            # On composited X11 without _GTK_FRAME_EXTENTS support GTK uses
            # the .solid-csd style class. Desktop themes often paint an opaque
            # solid-csd decoration background behind the window content,
            # which would hide our alpha-blended #viboard-main background.
            css += """
            #viboard-main.solid-csd decoration {
                background-color: transparent;
                background-image: none;
                border: none;
                box-shadow: none;
                margin: 0;
                padding: 0;
            }
            """

        try:
            self.css_provider.load_from_data(css.encode("utf-8"))
        except GLib.GError as exc:
            print(f"CSS Error: {exc.message}")
            return

        grid_ui = getattr(self.host, "grid_ui", None)
        if grid_ui is not None and getattr(grid_ui, "join_layer", None) is not None:
            grid_ui.schedule_join_gap_layout()

        screen = self.host.get_screen()
        if screen is not None and not self._css_provider_registered:
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                self.css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )
            self._css_provider_registered = True
            self.css_screen = screen

    def set_opacity(self, value):
        try:
            opacity = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return
        self.opacity = f"{opacity:.2f}"
        if self._opacity_css_pending:
            return
        self._opacity_css_pending = True
        GLib.idle_add(self.apply_opacity_css)

    def apply_opacity_css(self):
        self._opacity_css_pending = False
        self.apply_css()
        return False

    def get_color_label_for(self, style_variant, bg_color):
        if style_variant == "onboard":
            return "Onboard Droid Theme"
        if style_variant == "enhanced":
            for label, color in COLOR_CHOICES:
                if (
                    isinstance(color, tuple)
                    and len(color) == 2
                    and color[0] == ENHANCED_BACKGROUND_PRESET
                    and color[1] == bg_color
                ):
                    return label
        return None

    def get_color_index_for(self, style_variant, bg_color):
        active_label = self.get_color_label_for(style_variant, bg_color)
        if active_label is None:
            return -1
        for index, (label, _color) in enumerate(COLOR_CHOICES):
            if label == active_label:
                return index
        return -1

    def get_color_active_label(self):
        return self.get_color_label_for(
            self.host.style_variant, self.host.bg_color
        )

    def get_color_short_label(self, label=None):
        if label is None:
            label = self.get_color_active_label()
        if label is None:
            return "Theme"
        if label == "Onboard Droid Theme":
            return "Onboard"
        return label

    def get_color_active_index(self):
        return self.get_color_index_for(
            self.host.style_variant, self.host.bg_color
        )
