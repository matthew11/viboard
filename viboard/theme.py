"""Keyboard theme and CSS generation."""

from .constants import (
    COLOR_CHOICES,
    ENHANCED_BACKGROUND_PRESET,
    LIGHT_BACKGROUND_COLORS,
    ONBOARD_BACKGROUND_PRESET,
)
from .environment import DESKTOP_ENV
from .gtk import GLib, Gtk


from .context import ControllerBase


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

    def apply_css(self):
        gnome_specific = ""
        if "GNOME" in DESKTOP_ENV:
            gnome_specific = "background-image: none;"
        theme_opacity = max(0.0, min(1.0, float(self.opacity)))
        command_modifier_rgb = (
            (0, 0, 0)
            if self.host.style_variant == "classic" and self.host.bg_color == "255,0,0"
            else (194, 40, 40)
        )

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
        lock_key_color = self.host.text_color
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

            #viboard-main headerbar {{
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

            #viboard-main headerbar button {{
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

            #viboard-main headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            #viboard-main headerbar button:hover,
            #viboard-main #combobox button.combo:hover {{
                background-image: linear-gradient(
                    to bottom,
                    {rgba((81, 94, 118), 1.0)},
                    {rgba((49, 59, 79), 1.0)}
                );
            }}

            #viboard-main headerbar button:active,
            #viboard-main #combobox button.combo:active {{
                background-image: linear-gradient(
                    to bottom,
                    {rgba((41, 51, 68), 1.0)},
                    {rgba((75, 87, 112), 1.0)}
                );
            }}

            #viboard-main headerbar button label {{
                color: {rgba((239, 243, 250), 1.0)};
            }}

            #viboard-main headerbar .title {{
                color: {rgba((239, 243, 250), 0.72)};
                font-weight: 600;
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: {rgba((239, 243, 250), 1.0)};
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: {rgba((239, 243, 250), 1.0)};
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border-radius: 3px;
                background-color: {rgba((13, 21, 33), 1.0)};
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 12px;
                background-color: {rgba((239, 243, 250), 1.0)};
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

            #viboard-main #grid button.active-modifier {{
                border: 1px solid {rgba((138, 163, 200), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((96, 112, 141), 1.0)},
                    {rgba((55, 69, 90), 1.0)}
                );
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier {{
                border: 1px solid {rgba(command_modifier_rgb, 1.0)};
                color: {rgba((247, 248, 251), 1.0)};
                background-color: {rgba(command_modifier_rgb, 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba(command_modifier_rgb, 0.92)},
                    {rgba(command_modifier_rgb, 0.72)}
                );
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier label {{
                color: {rgba((247, 248, 251), 1.0)};
            }}

            #viboard-main tooltip {{
                color: white;
                padding: 5px;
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
            accent = accent_color(base_rgb)
            lock_key_border = "1px solid transparent"
            lock_key_background = rgba(key_rgb, 1.0)
            lock_key_image = "none"
            lock_key_color = f"rgb({rgb_css(text_rgb)})"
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

            #viboard-main headerbar {{
                background-color: {rgba(header_rgb, 1.0)};
                border: 0px;
                box-shadow: none;
                padding: 0px 2px;
                min-height: 18px;
            }}

            #viboard-main headerbar button {{
                min-width: 1px;
                min-height: 1px;
                padding: 0px;
                border: 1px solid transparent;
                border-radius: 6px;
                margin: 0px 2px;
                color: rgb({rgb_css(text_rgb)});
                background-color: transparent;
                background-image: none;
                {gnome_specific};
            }}

            #viboard-main headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            #viboard-main headerbar button:hover,
            #viboard-main #combobox button.combo:hover {{
                border: 1px solid {accent};
                background-color: {rgba(key_rgb, 0.85)};
                background-image: none;
            }}

            #viboard-main headerbar button:active,
            #viboard-main #combobox button.combo:active {{
                border: 1px solid rgb({rgb_css(text_rgb)});
                background-color: {rgba(pressed_rgb, 1.0)};
                background-image: none;
            }}

            #viboard-main headerbar button label,
            #viboard-main headerbar .title {{
                color: rgb({rgb_css(text_rgb)});
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: rgb({rgb_css(text_rgb)});
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: rgb({rgb_css(text_rgb)});
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border: 1px solid {accent};
                border-radius: 3px;
                background-color: {rgba(key_rgb, 0.55)};
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {accent};
                border-radius: 12px;
                background-color: rgb({rgb_css(text_rgb)});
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

            #viboard-main #grid button.active-modifier {{
                border: 1px solid {accent};
                background-color: {rgba(pressed_rgb, 1.0)};
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier {{
                border: 1px solid {rgba(command_modifier_rgb, 1.0)};
                color: white;
                background-color: {rgba(command_modifier_rgb, 1.0)};
                background-image: none;
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier label {{
                color: white;
            }}

            #viboard-main tooltip {{
                color: white;
                padding: 5px;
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
            """
        else:
            lock_key_border = f"1px solid {self.host.text_color}"
            lock_key_background = f"alpha({self.host.text_color}, 0.16)"
            lock_key_image = "none"
            lock_key_color = self.host.text_color
            popup_background = f"rgb({self.host.bg_color})"
            popup_border = f"1px solid {self.host.text_color}"
            popup_cell_background = "transparent"
            popup_cell_border = f"1px solid {self.host.text_color}"
            popup_cell_text = self.host.text_color
            popup_hover_background = f"alpha({self.host.text_color}, 0.16)"
            popup_current_border = "1px solid #00CACB"
            popup_selected_background = f"alpha({self.host.text_color}, 0.25)"
            popup_selected_text = self.host.text_color
            css = f"""
            #viboard-main {{
                background-color: rgba({self.host.bg_color}, {self.opacity});
            }}

            #viboard-main headerbar {{
                background-color: rgba({self.host.bg_color}, {self.opacity});
                border: 0px;
                box-shadow: none;
                padding: 0px 2px;
                min-height: 18px;
            }}

            #viboard-main headerbar button {{
                min-width: 1px;
                padding: 0px;
                border: 0px;
                margin: 0px;
                {gnome_specific}
            }}

            #viboard-main headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            #viboard-main headerbar button label {{
                color: {self.host.text_color};
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: {self.host.text_color};
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: {self.host.text_color};
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border: 1px solid {self.host.text_color};
                border-radius: 3px;
                background-color: transparent;
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {self.host.text_color};
                border-radius: 12px;
                background-color: {self.host.text_color};
            }}

            #viboard-main #headbar-button,
            #viboard-main #combobox button.combo {{
                background-image: none;
            }}

            #viboard-main #grid button label {{
                color: {self.host.text_color};
            }}

            #viboard-main #grid button {{
                min-width: 1px;
                border: 1px solid {self.host.text_color};
                background-image: none;
                padding: 1px;
                margin: 1px;
            }}

            #viboard-main button {{
                background-color: transparent;
                color: {self.host.text_color};
            }}

            #viboard-main #grid button:hover {{
                border: 1px solid #00CACB;
            }}

            #viboard-main #grid button.pressed,
            #viboard-main #grid button.pressed:hover {{
                border: 1px solid {self.host.text_color};
            }}

            #viboard-main #grid button.active-modifier {{
                border: 1px solid #00CACB;
                {gnome_specific}
            }}

            #viboard-main #grid button.active-command-modifier {{
                border: 1px solid rgb{command_modifier_rgb};
                color: white;
                background-color: {rgba(command_modifier_rgb, 1.0)};
                background-image: none;
                {gnome_specific}
            }}

            #viboard-main #grid button.active-command-modifier label {{
                color: white;
            }}

            #viboard-main tooltip {{
                color: white;
                padding: 5px;
            }}

            #viboard-main #combobox button.combo {{
                color: {self.host.text_color};
                padding: 5px;
            }}

            #viboard-main #suggestion-bar {{
                background-color: transparent;
            }}

            #viboard-main #suggestion-button {{
                border: 1px solid transparent;
                background-image: none;
                min-height: 0px;
                padding: 2px 8px;
            }}

            #viboard-main #suggestion-button label,
            #viboard-main #suggestion-button:disabled label {{
                color: {self.host.text_color};
                font-size: {self.host.suggestions_ui.suggestion_font_size}px;
            }}

            #viboard-main #suggestion-button.has-suggestion {{
                border: 1px solid {self.host.text_color};
            }}

            #viboard-main #suggestion-button.has-suggestion:hover {{
                border: 1px solid #00CACB;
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
                color: {self.host.text_color};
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
                background-color: rgba(255, 193, 7, 0.96);
                border-bottom: 1px solid rgba(120, 80, 0, 0.55);
                padding: 4px 8px;
            }}

            #viboard-main #warning-banner label {{
                color: rgba(32, 26, 8, 1.0);
            }}

            #viboard-main #warning-banner .warning-banner-detail {{
                font-size: 90%;
                color: rgba(56, 44, 10, 0.9);
            }}

            #viboard-main #warning-banner-close {{
                border: 0px;
                background-color: transparent;
                background-image: none;
                box-shadow: none;
                color: rgba(32, 26, 8, 1.0);
                min-width: 20px;
                min-height: 20px;
                padding: 2px;
            }}

            #viboard-main #warning-banner-close:hover {{
                background-color: rgba(32, 26, 8, 0.12);
                border-radius: 4px;
            }}
        """

        css += f"""
            #viboard-main #layout-lock-button,
            #viboard-main #key-repeat-button {{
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
            #viboard-main #key-repeat-button.checked {{
                border: {lock_key_border};
                background-color: {lock_key_background};
                background-image: {lock_key_image};
                color: {lock_key_color};
            }}
        """

        css += """
            #viboard-main #grid button.locked-modifier {
                box-shadow: inset 0 0 0 2px #00CACB;
            }

            #viboard-main #grid button.direct-modifier {
                border: 2px dashed #00CACB;
            }

            #viboard-main #grid button.direct-modifier label {
                color: #00CACB;
            }

            #viboard-main #grid button.join-top {
                border-top-width: 0px;
                margin-top: 0px;
                border-top-left-radius: 0px;
                border-top-right-radius: 0px;
            }

            #viboard-main #grid button.join-bottom {
                border-bottom-width: 0px;
                margin-bottom: 0px;
                border-bottom-left-radius: 0px;
                border-bottom-right-radius: 0px;
            }

            #viboard-main #grid button.join-left {
                border-left-width: 0px;
                margin-left: 0px;
                border-top-left-radius: 0px;
                border-bottom-left-radius: 0px;
            }

            #viboard-main #grid button.join-right {
                border-right-width: 0px;
                margin-right: 0px;
                border-top-right-radius: 0px;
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

        try:
            self.css_provider.load_from_data(css.encode("utf-8"))
        except GLib.GError as exc:
            print(f"CSS Error: {exc.message}")
            return

        screen = self.host.get_screen()
        if screen is not None and not self._css_provider_registered:
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                self.css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )
            self._css_provider_registered = True
            self.css_screen = screen

    def on_opacity_changed(self, widget):
        self.opacity = f"{widget.get_value():.2f}"
        if self._opacity_css_pending:
            return
        self._opacity_css_pending = True
        GLib.idle_add(self.apply_opacity_css)

    def apply_opacity_css(self):
        self._opacity_css_pending = False
        self.apply_css()
        return False

    def change_color(self, widget):
        selected_label = self.host.settings_ui.color_combobox.get_active_text()
        selected_color = self.host.color_map.get(selected_label)
        if selected_color is not None:
            if selected_color == ONBOARD_BACKGROUND_PRESET:
                self.host.style_variant = "onboard"
            elif (
                isinstance(selected_color, tuple)
                and len(selected_color) == 2
                and selected_color[0] == ENHANCED_BACKGROUND_PRESET
            ):
                self.host.style_variant = "enhanced"
                self.host.bg_color = selected_color[1]
            else:
                self.host.style_variant = "classic"
                self.host.bg_color = selected_color

        if self.host.bg_color in LIGHT_BACKGROUND_COLORS:
            self.host.text_color = "#1C1C1C"
        else:
            self.host.text_color = "white"
        self.apply_css()

    def get_color_active_index(self):
        active_label = None
        if self.host.style_variant == "onboard":
            active_label = "Onboard Droid Theme"
        elif self.host.style_variant == "enhanced":
            for label, color in COLOR_CHOICES:
                if (
                    isinstance(color, tuple)
                    and len(color) == 2
                    and color[0] == ENHANCED_BACKGROUND_PRESET
                    and color[1] == self.host.bg_color
                ):
                    active_label = label
                    break
        else:
            for label, color in COLOR_CHOICES:
                if color == self.host.bg_color:
                    active_label = label
                    break

        active_index = 0
        if active_label is not None:
            for index, (label, _color) in enumerate(COLOR_CHOICES, start=1):
                if label == active_label:
                    active_index = index
                    break
        return active_index
