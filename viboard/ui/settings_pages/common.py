"""Settings dialog common page builder."""

from __future__ import annotations

from ...gtk import Gtk, Pango
from ..appearance import (
    APPEARANCE_DOCKED_LANDSCAPE,
    APPEARANCE_DOCKED_PORTRAIT,
    APPEARANCE_FLOATING_LANDSCAPE,
    APPEARANCE_FLOATING_PORTRAIT,
    APPEARANCE_LOCKSCREEN_LANDSCAPE,
    APPEARANCE_LOCKSCREEN_PORTRAIT,
)

APPEARANCE_PROFILE_PAGES = (
    (APPEARANCE_FLOATING_PORTRAIT, "Floating ▯"),
    (APPEARANCE_FLOATING_LANDSCAPE, "Floating ▭"),
    (APPEARANCE_DOCKED_PORTRAIT, "Docked ▯"),
    (APPEARANCE_DOCKED_LANDSCAPE, "Docked ▭"),
    (APPEARANCE_LOCKSCREEN_PORTRAIT, "Lock screen ▯"),
    (APPEARANCE_LOCKSCREEN_LANDSCAPE, "Lock screen ▭"),
)
APPEARANCE_PROFILE_LABELS = {
    APPEARANCE_FLOATING_PORTRAIT: "Floating · Portrait",
    APPEARANCE_FLOATING_LANDSCAPE: "Floating · Landscape",
    APPEARANCE_DOCKED_PORTRAIT: "Docked · Portrait",
    APPEARANCE_DOCKED_LANDSCAPE: "Docked · Landscape",
    APPEARANCE_LOCKSCREEN_PORTRAIT: "Lock screen · Portrait",
    APPEARANCE_LOCKSCREEN_LANDSCAPE: "Lock screen · Landscape",
}
APPEARANCE_PROFILE_SHORT_LABELS = dict(APPEARANCE_PROFILE_PAGES)


class CommonPagesMixin:
    """Page-building methods for the settings dialog."""

    def create_settings_page(self):
        page = Gtk.Grid(column_spacing=12, row_spacing=10)
        page.set_border_width(12)
        return page

    def _theme_combo_entries(self, selected_id=None):
        library = self.host.theme_library
        entries = []
        seen = set()
        for theme_id in library.selector_ids():
            theme = library.get(theme_id)
            if theme is not None and theme_id not in seen:
                seen.add(theme_id)
                entries.append((theme_id, theme.name))
        if (
            selected_id is not None
            and selected_id not in seen
            and library.get(selected_id) is not None
        ):
            theme = library.get(selected_id)
            entries.append((selected_id, theme.name))
        return entries

    def _populate_theme_combo(self, combo, selected_id):
        combo.remove_all()
        entries = self._theme_combo_entries(selected_id)
        for theme_id, name in entries:
            combo.append(theme_id, name)
        if any(theme_id == selected_id for theme_id, _name in entries):
            combo.set_active_id(selected_id)
        elif entries:
            combo.set_active(0)

    @staticmethod
    def _font_family_from_button(font_button):
        font = font_button.get_font()
        if not font:
            return ""
        return Pango.FontDescription.from_string(font).get_family() or ""

    @staticmethod
    def _widget_default_font_family(widget):
        context = widget.get_pango_context()
        description = (
            context.get_font_description() if context is not None else None
        )
        return description.get_family() if description is not None else ""
