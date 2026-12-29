"""Settings dialog layout page builder."""

from __future__ import annotations

from ...constants import ORIENTATION_LANDSCAPE, ORIENTATION_PORTRAIT
from ...gtk import Gtk
from ...key_templates import ARRANGEMENTS, normalize_arrangement
from ...platform.xkb_layouts import DEFAULT_ARRANGEMENT, DEFAULT_STYLE, STYLES


class LayoutPageMixin:
    """Page-building methods for the settings dialog."""

    def _build_layout_page(self):
        layout_page = self.create_settings_page()

        language_label = Gtk.Label(label="Language", xalign=0)
        language_combo = Gtk.ComboBoxText()
        language_combo.connect("changed", self.on_settings_language_changed)
        self.language_combo = language_combo
        self.populate_language_combo(language_combo)
        layout_page.attach(language_label, 0, 0, 1, 1)
        layout_page.attach(language_combo, 1, 0, 1, 1)

        self.detection_label = Gtk.Label(label="", xalign=0)
        self.detection_label.set_tooltip_text("Currently detected system language")
        layout_page.attach(self.detection_label, 0, 1, 2, 1)
        detected = self.host.language_detector.detect_system_layout()
        self.host.language_detector.update_detection_label(detected)

        portrait_label = Gtk.Label(label="Portrait Layout", xalign=0)
        portrait_combo = self.create_orientation_layout_combo(ORIENTATION_PORTRAIT)
        self.portrait_layout_combo = portrait_combo
        layout_page.attach(portrait_label, 0, 2, 1, 1)
        layout_page.attach(portrait_combo, 1, 2, 1, 1)

        landscape_label = Gtk.Label(label="Landscape Layout", xalign=0)
        landscape_combo = self.create_orientation_layout_combo(ORIENTATION_LANDSCAPE)
        self.landscape_layout_combo = landscape_combo
        layout_page.attach(landscape_label, 0, 3, 1, 1)
        layout_page.attach(landscape_combo, 1, 3, 1, 1)

        layout_lock_check = Gtk.CheckButton(label="Lock Layout")
        layout_lock_check.set_active(self.host.layout_lock)
        layout_lock_check.set_tooltip_text(
            "Keep the current layout when the screen orientation changes."
        )
        layout_lock_check.connect(
            "toggled", self.on_settings_layout_lock_toggled
        )
        layout_page.attach(layout_lock_check, 0, 4, 2, 1)
        self.settings_layout_lock_check = layout_lock_check

        row_visibility_frame = Gtk.Frame(label="Hide rows")
        row_visibility_frame.set_tooltip_text(
            "Hide or show rows that the active layout marks as hideable."
        )
        row_visibility_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        row_visibility_box.set_border_width(6)
        row_visibility_frame.add(row_visibility_box)
        layout_page.attach(row_visibility_frame, 0, 5, 2, 1)
        self.settings_row_visibility_frame = row_visibility_frame
        self.settings_row_visibility_box = row_visibility_box

        generated_frame = Gtk.Frame(label="Generated layouts")
        generated_frame.set_tooltip_text(
            "Layouts imported from the system XKB configuration."
        )
        generated_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        generated_box.set_border_width(6)
        generated_hint = Gtk.Label(
            label=(
                "Regenerate the selected XKB-derived layouts for the "
                "current language. Existing generated files are overwritten "
                "after confirmation; built-in layouts are not affected."
            ),
            xalign=0,
        )
        generated_hint.set_line_wrap(True)
        generated_box.pack_start(generated_hint, False, False, 0)
        arrangement_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8
        )
        arrangement_label = Gtk.Label(label="Arrangement", xalign=0)
        arrangement_combo = Gtk.ComboBoxText()
        for arrangement_id, arrangement_label_text in ARRANGEMENTS:
            arrangement_combo.append(
                arrangement_id, arrangement_label_text
            )
        arrangement_combo.set_active_id(
            normalize_arrangement(
                getattr(
                    self.host,
                    "xkb_arrangement",
                    DEFAULT_ARRANGEMENT,
                )
            )
        )
        arrangement_combo.set_tooltip_text(
            "Physical keyboard arrangement used by generated layouts. "
            "ANSI 104 omits the extra key next to the left Shift; ISO 105 "
            "includes it and uses an L-shaped Enter. Half-key-width "
            "approximations apply."
        )
        arrangement_combo.connect(
            "changed",
            self.on_settings_generated_arrangement_changed,
        )
        arrangement_row.pack_start(arrangement_label, False, False, 0)
        arrangement_row.pack_start(arrangement_combo, False, False, 0)
        generated_box.pack_start(arrangement_row, False, False, 0)
        self.settings_generated_arrangement_combo = arrangement_combo
        generated_variants = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=12
        )
        for style, style_label in STYLES:
            check = Gtk.CheckButton(label=style_label)
            check.set_active(style == DEFAULT_STYLE)
            generated_variants.pack_start(check, False, False, 0)
            self.settings_generated_layout_checks[style] = check
        generated_box.pack_start(generated_variants, False, False, 0)
        regenerate_button = Gtk.Button(label="Regenerate selected layouts")
        regenerate_button.set_tooltip_text(
            "Rebuild the selected full, compact and/or mini layouts generated "
            "from the system XKB layout for the current language using the "
            "selected arrangement."
        )
        regenerate_button.connect(
            "clicked", self.on_settings_regenerate_xkb_clicked
        )
        generated_box.pack_start(regenerate_button, False, False, 0)
        generated_status = Gtk.Label(label="", xalign=0)
        generated_status.set_line_wrap(True)
        generated_box.pack_start(generated_status, False, False, 0)
        generated_frame.add(generated_box)
        layout_page.attach(generated_frame, 0, 6, 2, 1)
        self.settings_generated_layout_frame = generated_frame
        self.settings_regenerate_xkb_button = regenerate_button
        self.settings_generated_layout_status = generated_status
        return layout_page
