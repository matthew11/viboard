"""CSS renderer for resolved theme style tokens."""
import logging
from pathlib import Path
from string import Template
from typing import Any

from ...gtk import GLib, Gtk
from ...styles.colors import rgba

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = Path(__file__).resolve().parent
_STYLE_DIR = _TEMPLATE_DIR.parent.parent / "styles"


def _read_template(path: Any) -> Any:
    return path.read_text(encoding="utf-8")


class CssRenderer:
    """Own the CSS provider and turn style tokens into GTK CSS."""

    def __init__(self, host: Any) -> None:
        self.host = host
        self.css_provider = Gtk.CssProvider()
        self.css_screen = None
        self._css_provider_registered = False
        self._templates: dict[str, Template] = {}

    def template(self, name: Any, style_template: Any = False) -> Any:
        path = (
            _STYLE_DIR / name
            if style_template
            else _TEMPLATE_DIR / name
        )
        key = str(path)
        if key not in self._templates:
            self._templates[key] = Template(_read_template(path))
        return self._templates[key]

    def remove(self) -> None:
        if self._css_provider_registered and self.css_screen is not None:
            Gtk.StyleContext.remove_provider_for_screen(
                self.css_screen, self.css_provider
            )
        self._css_provider_registered = False

    def _context_tokens(self, opacity: Any) -> Any:
        tokens = {
            "gnome_specific": self.host.desktop.theme_css_fixups(),
            "suggestion_font_size": getattr(
                getattr(self.host, "suggestions_ui", None),
                "suggestion_font_size",
                "",
            ),
            "c_120_80_0_a55": rgba((120, 80, 0), opacity, 0.55),
            "c_255_193_7_a96": rgba((255, 193, 7), opacity, 0.96),
            "c_32_26_8": rgba((32, 26, 8), opacity, 1.0),
            "c_32_26_8_a12": rgba((32, 26, 8), opacity, 0.12),
            "c_56_44_10_a9": rgba((56, 44, 10), opacity, 0.9),
        }
        return tokens

    def build_css(self, style: Any, tokens: Any, context: Any) -> Any:
        values = dict(tokens)
        values.update(self._context_tokens(context["opacity"]))
        parts = [
            self.template(
                f"{style.id}.css", style_template=True
            ).substitute(values),
            self.template("common.css").substitute(values),
        ]
        header_height = context.get("header_height", 0)
        if header_height:
            header_values = dict(values)
            header_values["header_height"] = str(header_height)
            header_values["header_button_width"] = str(
                max(0, int(header_height) - 2)
            )
            parts.append(
                self.template("header-height.css").substitute(header_values)
            )
        parts.append(self.template("collapsible.css").substitute(values))
        parts.append(self.template("modifier.css").substitute(values))
        if context.get("composited_x11_transparency"):
            parts.append(self.template("solid-csd.css").substitute(values))
        return "\n".join(parts)

    def render(self, style: Any, params: Any, opacity: Any, tokens: Any = None) -> bool:
        if tokens is None:
            tokens = style.resolve_tokens(params, opacity)
        header_height = 0
        appearance_ui = getattr(self.host, "appearance_ui", None)
        if appearance_ui is not None:
            try:
                header_layout = appearance_ui.get_header(
                    appearance_ui.active_mode()
                )
                header_height = header_layout.get("height", 0)
            except (AttributeError, KeyError, TypeError):
                header_height = 0
        context = {
            "opacity": max(0.0, min(1.0, float(opacity))),
            "header_height": header_height,
            "composited_x11_transparency": getattr(
                self.host, "composited_x11_transparency", False
            ),
        }
        try:
            css = self.build_css(style, tokens, context)
        except (KeyError, ValueError) as exc:
            logger.warning("CSS template error: %s", exc)
            return False
        try:
            self.css_provider.load_from_data(css.encode("utf-8"))
        except GLib.GError as exc:
            logger.warning("CSS Error: %s", exc.message)
            return False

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
        return True
