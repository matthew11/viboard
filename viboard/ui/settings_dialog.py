"""Settings dialog UI, handlers and control synchronization."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from typing import Any

from ..constants import (
    APP_DISPLAY_NAME,
    HOLD_PRIORITY_ALTERNATIVES,
    HOLD_PRIORITY_REPEAT,
    MODIFIER_ACTION_LABELS,
    MODIFIER_ACTIONS,
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
    SHIFTED_VALUES_LABELS,
    SHIFTED_VALUES_MODES,
)
from ..context import ControllerBase, SettingsDialogHost
from ..dictionary.dictionaries import (
    DICTIONARY_GENERATION_NEVER,
    DICTIONARY_GENERATION_ON_DEMAND,
    DICTIONARY_GENERATION_PRE_GENERATE,
    DICTIONARY_SOURCE_AUTO,
    DICTIONARY_SOURCE_CUSTOM,
    GENERATION_LIMIT_RANGES,
    GESTURE_LIMIT_RANGES,
    PRE_GENERATE_MIN_LIMIT,
    PRE_GENERATE_SPINBOX_MAX_THOUSANDS,
    SUGGESTION_LIMIT_RANGES,
    clamp_pre_generate_limit,
    default_generation_limits,
    default_gesture_limits,
    default_suggestion_limits,
    normalize_dictionary_config,
)
from ..gesture_algorithms import algorithm_specs, get_algorithm_spec, has_algorithm
from ..gtk import GLib, Gtk, Pango
from ..key_templates import ARRANGEMENTS, normalize_arrangement
from ..keymaps import DEFAULT_KEY_MAP
from ..platform.panel import (
    DOCK_HEIGHT_MAX,
    DOCK_HEIGHT_MIN,
    DOCK_HEIGHT_STEP,
    DOCK_MONITOR_LABELS,
    DOCK_MONITOR_POLICIES,
    DOCK_RESIZE_HANDLE_HEIGHT_MAX,
    DOCK_RESIZE_HANDLE_HEIGHT_MIN,
    DOCK_RESIZE_HANDLE_HEIGHT_STEP,
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
    WINDOW_MODES,
)
from ..platform.xkb_layouts import DEFAULT_ARRANGEMENT, DEFAULT_STYLE, STYLES
from .appearance import (
    APPEARANCE_DOCKED_LANDSCAPE,
    APPEARANCE_DOCKED_PORTRAIT,
    APPEARANCE_FLOATING_LANDSCAPE,
    APPEARANCE_FLOATING_PORTRAIT,
    APPEARANCE_LOCKSCREEN_LANDSCAPE,
    APPEARANCE_LOCKSCREEN_PORTRAIT,
    APPEARANCE_MODES,
    is_lockscreen_profile,
)
from .header_layout import (
    HEADER_HEIGHT_MAX,
    HEADER_HEIGHT_MIN,
    HEADER_HEIGHT_STEP,
    HEADER_ITEM_REGISTRY,
    HEADER_SECTION_LEFT,
    HEADER_SECTION_RIGHT,
    HEADER_SECTIONS,
    get_item_option,
    header_item_lockscreen_allowed,
)
from .ui_availability import (
    AUTO_HIDE_TOOLTIP,
    AUTO_SHOW_TOOLTIP,
    AUTO_VISIBILITY_TOOLTIP,
    AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP,
    DOCKING_TOOLTIP,
    DOCKING_UNAVAILABLE_TOOLTIP,
    GNOME_INDICATOR_TOOLTIP,
    GNOME_INDICATOR_UNAVAILABLE_TOOLTIP,
    LOCKSCREEN_HEIGHT_TOOLTIP,
    LOCKSCREEN_HEIGHT_UNAVAILABLE_TOOLTIP,
    SUPPORT_EXPORT_TOOLTIP,
    SUPPORT_INSTALL_TOOLTIP,
    SUPPORT_UNAVAILABLE_TOOLTIP,
    VISUAL_FEEDBACK_TOOLTIP,
    VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP,
    docking_available,
)

logger = logging.getLogger(__name__)

GENERATION_LIMITS_RESET_RESPONSE = 101

GENERATION_LIMIT_DEFAULTS = {
    "generation_limits": default_generation_limits,
    "gesture_limits": default_gesture_limits,
    "suggestion_limits": default_suggestion_limits,
}

GENERATION_LIMIT_SECTIONS = (
    (
        "generation_limits",
        "Affix expansion",
        "Shared limits for affix expansion used by pre-generation and "
        "dictionary expansion.",
        (
            (
                "max_depth",
                "Maximum affix chain depth",
                "Maximum number of continuation steps when chaining "
                "prefix and suffix rules.",
                "Higher allows deeper chains and more inflected forms, but "
                "increases generation time and combinatorial growth. Lower "
                "is faster, but multiple-suffix forms may be omitted.",
            ),
            (
                "max_forms_per_stem",
                "Maximum forms per stem",
                "Maximum number of generated forms produced from one base "
                "word.",
                "Higher gives more complete coverage for heavily inflected "
                "stems, but a single stem can consume much more time and "
                "memory. Lower is faster, but stems exceeding the limit can "
                "be skipped or stop pre-generation with a limit error.",
            ),
            (
                "max_word_length",
                "Maximum word length",
                "Maximum length in characters of a generated word.",
                "Higher keeps very long agglutinated words but increases "
                "cache size and processing cost. Lower drops long words "
                "sooner.",
            ),
        ),
    ),
    (
        "gesture_limits",
        "Touch typing / swipe morphology",
        "Budgets applied while deriving inflected words for a swipe "
        "gesture. These affect response time and recall, not the cache "
        "contents.",
        (
            (
                "max_words",
                "Maximum derived words per swipe",
                "Maximum number of derived candidates returned to gesture "
                "scoring for a single swipe.",
                "Higher may improve recognition by scoring more candidates, "
                "but costs more CPU and memory per swipe. Lower is faster, "
                "but the intended word may be cut off.",
            ),
            (
                "max_stems",
                "Maximum suffix stems per swipe",
                "Maximum number of suffix-capable stems expanded for one "
                "swipe.",
                "Higher improves recall for heavily inflected words, but "
                "increases swipe latency. Lower reacts faster, but expands "
                "fewer possible stems.",
            ),
            (
                "max_prefix_stems",
                "Maximum prefix stems per swipe",
                "Maximum number of prefix-capable stems expanded for one "
                "swipe.",
                "Higher covers more prefixed verbs and derived words, but "
                "costs more time. Lower is faster, but may miss prefixed "
                "forms.",
            ),
            (
                "max_forms_per_stem",
                "Maximum forms per swipe stem",
                "Maximum number of forms generated from one stem during a "
                "swipe.",
                "Higher avoids cutting off the right inflected form, but "
                "increases latency and candidate count. Lower is faster, "
                "but may miss forms for rich stems.",
            ),
        ),
    ),
    (
        "suggestion_limits",
        "Suggestion morphology",
        "Budgets for deriving inflected completions in the suggestion "
        "strip while typing. These affect typing response time and the "
        "variety of completions.",
        (
            (
                "max_stems",
                "Maximum suffix stems per suggestion update",
                "Maximum number of suffix stems expanded for the current "
                "typed prefix.",
                "Higher can suggest completions from more stems, but slows "
                "key updates. Lower keeps typing responsive, but may omit "
                "derived completions.",
            ),
            (
                "max_prefix_stems",
                "Maximum prefix stems per suggestion update",
                "Maximum number of prefix-rule stems expanded to find "
                "prefixed completions.",
                "Higher offers more prefixed suggestions, but costs more "
                "CPU per keystroke. Lower is faster, but can miss prefixed "
                "words.",
            ),
            (
                "max_forms_per_stem",
                "Maximum suggestion forms per stem",
                "Form budget per stem when deriving suggestion "
                "completions; extra forms are truncated.",
                "Higher finds more long or rare completions, but slows "
                "typing updates. Lower is faster, but fewer forms are "
                "available.",
            ),
            (
                "max_steps",
                "Maximum affix steps per suggestion stem",
                "Maximum number of affix rule evaluations per stem while "
                "deriving suggestions.",
                "Higher produces more complete suggestions, but can make "
                "the UI less responsive. Lower protects responsiveness, "
                "but may miss completions.",
            ),
            (
                "min_prefix_length",
                "Minimum prefix length for suffix suggestions",
                "Minimum typed length before on-demand suffix completions "
                "are derived.",
                "Higher avoids work on very short prefixes, but shows only "
                "base-word suggestions longer. Lower derives completions "
                "earlier, at the cost of more work per keystroke.",
            ),
            (
                "max_results",
                "Maximum retained derived suggestions",
                "Maximum number of derived candidates retained before "
                "sorting and limiting the suggestion list.",
                "Higher gives better ordering among candidates, but uses "
                "more memory and sorting time. Lower is faster, but some "
                "candidates may never be considered.",
            ),
        ),
    ),
)


# The stack switcher labels use compact orientation glyphs so the six profile
# tabs fit comfortably.  Dropdowns and confirmation dialogs use the full
# descriptive names where there is enough room.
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


def header_key_suggestion_display(value, label=None):
    """Format a key suggestion with an optional layout label."""
    if isinstance(label, str):
        label = " ".join(label.split())
    else:
        label = ""
    if label and label != value:
        return f"{value} — {label}"
    return value


def header_key_completion_match(
    completion, key, tree_iter, _user_data=None
):
    """Match a typed fragment against a key value or its display label."""
    model = completion.get_model()
    if model is None:
        return False
    query = (key or "").strip().casefold()
    if not query:
        return True
    value = str(model.get_value(tree_iter, 0) or "")
    display = str(model.get_value(tree_iter, 1) or "")
    return query in value.casefold() or query in display.casefold()


class SettingsDialogController(ControllerBase[SettingsDialogHost]):
    """Builds and synchronizes the settings dialog."""

    PROFILE_PREVIEW_RETURN_RESPONSE = 100

    def __init__(self, host):
        super().__init__(host)
        self.settings_dialog = None
        self.settings_prediction_check = None
        self.settings_gesture_check = None
        self.settings_gesture_algorithm_combo = None
        self.settings_gesture_algorithm_label = None
        self.settings_visual_feedback_check = None
        self.settings_dictionary_language_combo = None
        self.settings_dictionary_source_combo = None
        self.settings_dictionary_path_label = None
        self.settings_dictionary_choose_button = None
        self.settings_dictionary_status_label = None
        self.settings_dictionary_generation_combo = None
        self.settings_dictionary_generation_hint = None
        self.settings_dictionary_limit_label = None
        self.settings_dictionary_limit_box = None
        self.settings_dictionary_limit_unit = None
        self.settings_dictionary_limit_spin = None
        self.settings_dictionary_progress_box = None
        self.settings_dictionary_progress_bar = None
        self.settings_dictionary_progress_label = None
        self.settings_dictionary_generate_button = None
        self.settings_dictionary_progress_cancel_button = None
        self.settings_dictionary_advanced_limits_button = None
        self.settings_dictionary_forms_frame = None
        self.generation_limits_dialog = None
        self.generation_limits_language = None
        self.generation_limits_spins = {}
        self.generation_limits_apply_button = None
        self.generation_limits_warning_label = None
        self.settings_dictionary_form_checks = {}
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_auto_visibility_group = None
        self.settings_auto_visibility_check = None
        self.settings_auto_show_check = None
        self.settings_auto_hide_check = None
        self.settings_hold_priority_buttons = {}
        self.settings_key_repeat_check = None
        self.settings_alternatives_check = None
        self.settings_altgr_values_check = None
        self.settings_shifted_values_combo = None
        self.settings_key_repeat_interval = None
        self.settings_lockscreen_height = None
        self.settings_window_mode_combo = None
        self.settings_dock_height = None
        self.settings_dock_resize_handle_height = None
        self.settings_dock_monitor_combo = None
        self.settings_header_height_spins = {}
        self.settings_header_show_close_checks = {}
        self.settings_header_enabled_checks = {}
        self.settings_header_title_checks = {}
        self.settings_header_title_entries = {}
        self.settings_header_mode_stack = None
        self.settings_header_mode_switcher = None
        self.settings_header_item_lists = {}
        self.settings_header_add_buttons = {}
        self.settings_header_options_boxes = {}
        self.settings_header_option_controls = {}
        self.settings_header_alternative_editors = {}
        self.header_copy_combo = None
        self.header_copy_button = None
        self.header_preview_revealer = None
        self.header_preview_bar = None
        self.header_preview_label = None
        self.settings_modifier_action_combos = {}
        self.settings_modifier_long_press_delay = None
        self.settings_notebook = None
        self.settings_layout_lock_check = None
        self.settings_row_visibility_frame = None
        self.settings_row_visibility_box = None
        self.settings_row_visibility_checks = {}
        self.settings_generated_layout_frame = None
        self.settings_generated_layout_checks = {}
        self.settings_generated_layout_status = None
        self.settings_generated_arrangement_combo = None
        self.settings_regenerate_xkb_button = None
        self.settings_opacity_scale = None
        self.support_button = None
        self.support_status_label = None
        self.settings_gnome_indicator_check = None
        self.window_rule_button = None
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None
        self.color_combobox = None
        self.appearance_theme_combos = {}
        self.theme_manager_dialog = None
        self.appearance_opacity_adjustments = {}
        self.appearance_opacity_scales = {}
        self.appearance_altgr_checks = {}
        self.appearance_shifted_combos = {}
        self.appearance_font_buttons = {}
        self.appearance_font_reset_buttons = {}
        self.appearance_copy_combo = None
        self.appearance_copy_button = None
        self.appearance_preview_revealer = None
        self.appearance_preview_bar = None
        self.appearance_preview_label = None
        self.settings_appearance_mode_stack = None
        self.settings_appearance_mode_switcher = None
        self._syncing_hold_controls = False
        self._syncing_display_controls = False
        self._syncing_layout_items = False
        self._syncing_row_visibility = False
        self._syncing_header_controls = False
        self._syncing_header_options = False
        self._syncing_preview_controls = False
        self._syncing_dictionary_controls = False
        self._dictionary_progress_source = None
        self._suppress_auto_preview = False
        self._disposing = False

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

    def create_appearance_mode_page(self, mode):
        page = self.create_settings_page()
        active_mode = self.host.appearance_ui.active_mode()
        visual = self.host.appearance_ui.get_visual(mode)

        theme_label = Gtk.Label(label="Theme", xalign=0)
        theme_combo = Gtk.ComboBoxText()
        self._populate_theme_combo(theme_combo, visual["theme"])
        theme_combo.connect(
            "changed", self.on_settings_appearance_theme_changed, mode
        )
        theme_combo.set_name("combobox")
        for cell in theme_combo.get_cells():
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            cell.set_property("width_chars", 3)
        manage_button = Gtk.Button(label="Manage themes…")
        manage_button.set_tooltip_text(
            "Create custom themes or choose which themes appear in the selector."
        )
        manage_button.connect(
            "clicked", self.on_manage_themes_clicked, mode
        )
        theme_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        theme_row.pack_start(theme_combo, True, True, 0)
        theme_row.pack_start(manage_button, False, False, 0)
        page.attach(theme_label, 0, 0, 1, 1)
        page.attach(theme_row, 1, 0, 1, 1)
        self.appearance_theme_combos[mode] = theme_combo
        if mode == active_mode:
            self.color_combobox = theme_combo

        opacity_label = Gtk.Label(label="Opacity", xalign=0)
        adjustment = Gtk.Adjustment.new(
            float(visual["opacity"]), 0.0, 1.0, 0.05, 0.05, 0.0
        )
        opacity_scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL,
            adjustment=adjustment,
        )
        opacity_scale.set_digits(2)
        opacity_scale.set_draw_value(True)
        opacity_scale.set_value_pos(Gtk.PositionType.RIGHT)
        opacity_scale.set_tooltip_text("opacity")
        opacity_scale.set_size_request(120, -1)
        opacity_scale.connect(
            "value-changed",
            self.on_settings_appearance_opacity_changed,
            mode,
        )
        page.attach(opacity_label, 0, 1, 1, 1)
        page.attach(opacity_scale, 1, 1, 1, 1)
        self.appearance_opacity_adjustments[mode] = adjustment
        self.appearance_opacity_scales[mode] = opacity_scale
        if mode == active_mode:
            self.settings_opacity_scale = opacity_scale

        altgr_values_check = Gtk.CheckButton(label="Show Alt Gr values")
        altgr_values_check.set_active(visual["show_altgr_values"])
        altgr_values_check.set_tooltip_text(
            "Show the Alt Gr character in the lower right corner of each key."
        )
        altgr_values_check.connect(
            "toggled", self.on_settings_appearance_altgr_toggled, mode
        )
        page.attach(altgr_values_check, 0, 2, 2, 1)
        self.appearance_altgr_checks[mode] = altgr_values_check
        if mode == active_mode:
            self.settings_altgr_values_check = altgr_values_check

        shifted_values_label = Gtk.Label(label="Shifted values", xalign=0)
        shifted_values_combo = Gtk.ComboBoxText()
        for shifted_mode in SHIFTED_VALUES_MODES:
            shifted_values_combo.append(
                shifted_mode, SHIFTED_VALUES_LABELS[shifted_mode]
            )
        shifted_values_combo.set_active_id(visual["show_shifted_values"])
        shifted_values_combo.set_tooltip_text(
            "Show the Shift character in the upper right corner of each key. "
            "Only non-letters hides shifted alphabetic characters."
        )
        shifted_values_combo.connect(
            "changed",
            self.on_settings_appearance_shifted_changed,
            mode,
        )
        page.attach(shifted_values_label, 0, 3, 1, 1)
        page.attach(shifted_values_combo, 1, 3, 1, 1)
        self.appearance_shifted_combos[mode] = shifted_values_combo
        if mode == active_mode:
            self.settings_shifted_values_combo = shifted_values_combo

        font_label = Gtk.Label(label="Keyboard font", xalign=0)
        font_button = Gtk.FontButton()
        font_button.set_title("Select keyboard font")
        font_button.set_tooltip_text(
            "Font used for key labels and long-press alternatives. "
            "Leave at the system default to follow the GTK theme."
        )
        default_family = self._widget_default_font_family(font_button)
        display_family = visual["key_font_family"] or default_family
        if display_family:
            font_button.set_font(display_family)
        font_button.connect(
            "font-set", self.on_settings_appearance_font_set, mode
        )
        reset_font_button = Gtk.Button(label="Default")
        reset_font_button.set_tooltip_text("Use the system default font.")
        reset_font_button.connect(
            "clicked", self.on_settings_appearance_font_reset_clicked, mode
        )
        font_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        font_row.pack_start(font_button, True, True, 0)
        font_row.pack_start(reset_font_button, False, False, 0)
        page.attach(font_label, 0, 4, 1, 1)
        page.attach(font_row, 1, 4, 1, 1)
        self.appearance_font_buttons[mode] = font_button
        self.appearance_font_reset_buttons[mode] = reset_font_button
        return page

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

    def create_header_mode_page(self, mode):
        page = self.create_settings_page()
        height_label = Gtk.Label(label="Height", xalign=0)
        height_spin = Gtk.SpinButton.new_with_range(
            HEADER_HEIGHT_MIN,
            HEADER_HEIGHT_MAX,
            HEADER_HEIGHT_STEP,
        )
        height_spin.set_numeric(True)
        height_spin.set_value(self.host.header_ui.get_header_height(mode))
        height_spin.set_tooltip_text(
            "Minimum height of the header in pixels. The header grows "
            "when its controls need more room."
        )
        height_spin.connect(
            "value-changed",
            self.on_settings_header_height_changed,
            mode,
        )
        self.settings_header_height_spins[mode] = height_spin
        height_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        height_box.pack_start(height_spin, False, False, 0)
        height_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        lockscreen_profile = is_lockscreen_profile(mode)
        show_header_check = Gtk.CheckButton(label="Show header")
        show_header_check.set_active(
            True
            if lockscreen_profile
            else self.host.header_ui.get_header_enabled(mode)
        )
        show_header_check.set_tooltip_text(
            "The lock screen header cannot be disabled."
            if lockscreen_profile
            else "Show the header in this mode. When disabled, the header "
            "and its controls are hidden."
        )
        show_header_check.set_sensitive(not lockscreen_profile)
        show_header_check.connect(
            "toggled",
            self.on_settings_header_enabled_toggled,
            mode,
        )
        self.settings_header_enabled_checks[mode] = show_header_check
        page.attach(show_header_check, 0, 0, 2, 1)
        page.attach(height_label, 0, 1, 1, 1)
        page.attach(height_box, 1, 1, 1, 1)
        show_close_check = Gtk.CheckButton(label="Show close button")
        show_close_check.set_active(
            True
            if lockscreen_profile
            else self.host.header_ui.get_header_show_close(mode)
        )
        show_close_check.set_tooltip_text(
            "The lock screen close button cannot be hidden."
            if lockscreen_profile
            else "Show the window close button in this mode's header."
        )
        show_close_check.set_sensitive(not lockscreen_profile)
        show_close_check.connect(
            "toggled",
            self.on_settings_header_show_close_toggled,
            mode,
        )
        self.settings_header_show_close_checks[mode] = show_close_check
        page.attach(show_close_check, 0, 2, 2, 1)
        title_check = Gtk.CheckButton(label="Show title")
        title_check.set_active(
            self.host.header_ui.get_header_title_visible(mode)
        )
        title_check.set_tooltip_text(
            "Show the title in the centre of this mode's header."
        )
        title_check.connect(
            "toggled",
            self.on_settings_header_title_toggled,
            mode,
        )
        self.settings_header_title_checks[mode] = title_check
        page.attach(title_check, 0, 3, 2, 1)
        title_label = Gtk.Label(label="Title text", xalign=0)
        title_entry = Gtk.Entry()
        title_entry.set_hexpand(True)
        title_entry.set_placeholder_text(APP_DISPLAY_NAME)
        title_entry.set_text(self.host.header_ui.get_header_title_text(mode))
        title_entry.set_tooltip_text(
            "Pango markup is supported, for example <b>bold</b> or "
            f"<i>italic</i>. Leave empty to use {APP_DISPLAY_NAME}."
        )
        title_entry.connect(
            "changed",
            self.on_settings_header_title_text_changed,
            mode,
        )
        self.settings_header_title_entries[mode] = title_entry
        page.attach(title_label, 0, 4, 1, 1)
        page.attach(title_entry, 1, 4, 1, 1)
        sides_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=10
        )
        sides_box.set_homogeneous(True)
        sides_box.pack_start(
            self.create_header_side_editor(
                mode, HEADER_SECTION_LEFT, "Left side"
            ),
            True,
            True,
            0,
        )
        sides_box.pack_start(
            self.create_header_side_editor(
                mode, HEADER_SECTION_RIGHT, "Right side"
            ),
            True,
            True,
            0,
        )
        page.attach(sides_box, 0, 5, 2, 1)
        page.attach(self.create_header_options_panel(mode), 0, 6, 2, 1)
        return page

    def create_header_options_panel(self, mode):
        frame = Gtk.Frame(label="Options")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(6)
        frame.add(box)
        self.settings_header_options_boxes[mode] = box
        self.clear_header_options_panel(mode)
        return frame

    def create_header_side_editor(self, mode, section, label):
        frame = Gtk.Frame(label=label)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(6)
        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        listbox.set_activate_on_single_click(False)
        listbox.connect(
            "row-selected",
            self.on_settings_header_item_selected,
            mode,
            section,
        )
        placeholder = Gtk.Label(label="No items on this side.", xalign=0)
        placeholder.set_sensitive(False)
        placeholder.set_margin_start(6)
        placeholder.set_margin_end(6)
        placeholder.set_margin_top(4)
        placeholder.set_margin_bottom(4)
        listbox.set_placeholder(placeholder)
        placeholder.show()
        box.pack_start(listbox, True, True, 0)
        add_button = Gtk.MenuButton()
        add_button.set_label("Add widget")
        add_button.set_tooltip_text(
            "Add a widget to this side of the header"
        )
        add_button.set_halign(Gtk.Align.START)
        add_button.set_popup(Gtk.Menu())
        box.pack_start(add_button, False, False, 0)
        frame.add(box)
        self.settings_header_item_lists[(mode, section)] = listbox
        self.settings_header_add_buttons[(mode, section)] = add_button
        return frame

    def _header_item_display_label(self, item_id, item):
        spec = HEADER_ITEM_REGISTRY.get(item_id, {})
        default_label = spec.get("label", item_id)
        if item_id != "key":
            return default_label
        key = get_item_option(item, "key") or "Esc"
        label = get_item_option(item, "label")
        if label and label != key:
            return f"Key: {label} ({key})"
        return f"Key: {key}"

    def create_header_item_row(self, mode, section, index, item, count):
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        row.set_selectable(True)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        box.set_border_width(4)
        item_id = item.get("id", "")
        spec = HEADER_ITEM_REGISTRY.get(item_id, {})
        label = Gtk.Label(
            label=self._header_item_display_label(item_id, item), xalign=0
        )
        label.set_hexpand(True)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        description = spec.get("description")
        if description:
            label.set_tooltip_text(description)
        box.pack_start(label, True, True, 0)
        box.pack_start(
            self.create_header_row_button(
                "↑",
                "Move up",
                self.on_settings_header_item_up,
                mode,
                section,
                index,
                sensitive=index > 0,
            ),
            False,
            False,
            0,
        )
        box.pack_start(
            self.create_header_row_button(
                "↓",
                "Move down",
                self.on_settings_header_item_down,
                mode,
                section,
                index,
                sensitive=index < count - 1,
            ),
            False,
            False,
            0,
        )
        other_section = (
            HEADER_SECTION_RIGHT
            if section == HEADER_SECTION_LEFT
            else HEADER_SECTION_LEFT
        )
        box.pack_start(
            self.create_header_row_button(
                "↔",
                "Move to the other side",
                self.on_settings_header_item_move_side,
                mode,
                section,
                index,
                sensitive=other_section in spec.get("sections", set()),
            ),
            False,
            False,
            0,
        )
        box.pack_start(
            self.create_header_row_button(
                "✕",
                "Remove",
                self.on_settings_header_item_remove,
                mode,
                section,
                index,
            ),
            False,
            False,
            0,
        )
        row.add(box)
        return row

    def create_header_row_button(
        self, label, tooltip, callback, *args, sensitive=True
    ):
        button = Gtk.Button(label=label)
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_tooltip_text(tooltip)
        button.set_sensitive(sensitive)
        button.connect("clicked", callback, *args)
        return button

    def _build_general_page(self):
        general_page = self.create_settings_page()

        tray_icon_check = Gtk.CheckButton(label="Show Tray Icon")
        tray_icon_check.set_active(self.host.tray_icon_enabled)
        tray_icon_check.set_tooltip_text(
            "Keep the tray icon visible. Closing the window always hides "
            "Viboard; without a tray icon, launch Viboard again or run "
            "`viboard --toggle` to show it."
        )
        tray_icon_check.connect(
            "toggled", self.on_settings_tray_icon_toggled
        )
        general_page.attach(tray_icon_check, 0, 0, 2, 1)
        self.settings_tray_icon_check = tray_icon_check

        start_minimized_check = Gtk.CheckButton(label="Start Minimized")
        start_minimized_check.set_active(self.host.start_minimized)
        start_minimized_check.set_tooltip_text(
            "Start with a hidden window. Without a tray icon, launch "
            "Viboard again or run `viboard --toggle` to show it."
        )
        start_minimized_check.connect(
            "toggled", self.on_settings_start_minimized_toggled
        )
        general_page.attach(start_minimized_check, 0, 1, 2, 1)
        self.settings_start_minimized_check = start_minimized_check

        auto_visibility_group = Gtk.Frame(label="Automatic visibility")
        self.settings_auto_visibility_group = auto_visibility_group
        auto_visibility_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        auto_visibility_box.set_border_width(6)

        auto_visibility_check = Gtk.CheckButton(
            label="Follow text input focus"
        )
        capabilities = self.host.desktop.capabilities
        auto_visibility_check.set_active(self.host.auto_visibility_enabled)
        auto_visibility_check.set_sensitive(capabilities.focus_reporting)
        auto_visibility_check.set_tooltip_text(AUTO_VISIBILITY_TOOLTIP)
        auto_visibility_check.connect(
            "toggled", self.on_settings_auto_visibility_toggled
        )
        auto_visibility_box.pack_start(
            auto_visibility_check, False, False, 0
        )
        self.settings_auto_visibility_check = auto_visibility_check

        auto_show_check = Gtk.CheckButton(
            label="Show automatically when a text field is focused"
        )
        auto_show_check.set_active(self.host.auto_show_on_focus)
        auto_show_check.set_margin_start(18)
        auto_show_check.set_tooltip_text(AUTO_SHOW_TOOLTIP)
        auto_show_check.connect(
            "toggled", self.on_settings_auto_show_toggled
        )
        auto_visibility_box.pack_start(auto_show_check, False, False, 0)
        self.settings_auto_show_check = auto_show_check

        auto_hide_check = Gtk.CheckButton(label="Hide automatically")
        auto_hide_check.set_active(self.host.auto_hide_enabled)
        auto_hide_check.set_margin_start(18)
        auto_hide_check.set_tooltip_text(AUTO_HIDE_TOOLTIP)
        auto_hide_check.connect(
            "toggled", self.on_settings_auto_hide_toggled
        )
        auto_visibility_box.pack_start(auto_hide_check, False, False, 0)
        self.settings_auto_hide_check = auto_hide_check

        auto_visibility_group.add(auto_visibility_box)
        general_page.attach(auto_visibility_group, 0, 2, 2, 1)
        self.update_auto_visibility_sensitivity()
        return general_page

    def _build_typing_page(self):
        typing_page = self.create_settings_page()

        key_repeat_check = Gtk.CheckButton(label="Enable Key Repeat")
        key_repeat_check.set_active(self.host.key_repeat_enabled)
        key_repeat_check.set_tooltip_text(
            "Hold a key to repeat it. The repeat interval is set below."
        )
        key_repeat_check.connect(
            "toggled", self.on_settings_key_repeat_toggled
        )
        typing_page.attach(key_repeat_check, 0, 0, 2, 1)
        self.settings_key_repeat_check = key_repeat_check

        hold_priority_label = Gtk.Label(label="Hold priority", xalign=0)
        hold_priority_label.set_tooltip_text(
            "Only applies while key repeat is enabled."
        )
        hold_priority_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        first_priority_button = None
        for priority, priority_label in (
            (HOLD_PRIORITY_ALTERNATIVES, "Alternatives first"),
            (HOLD_PRIORITY_REPEAT, "Repeat first"),
        ):
            if first_priority_button is None:
                priority_button = Gtk.RadioButton.new_with_label(
                    None, priority_label
                )
                first_priority_button = priority_button
            else:
                priority_button = Gtk.RadioButton.new_with_label_from_widget(
                    first_priority_button, priority_label
                )
            priority_button.connect(
                "toggled", self.on_settings_hold_mode_toggled, priority
            )
            hold_priority_box.pack_start(priority_button, False, False, 0)
            self.settings_hold_priority_buttons[priority] = priority_button

        typing_page.attach(hold_priority_label, 0, 1, 1, 1)
        typing_page.attach(hold_priority_box, 1, 1, 1, 1)

        alternatives_check = Gtk.CheckButton(
            label="Show alternatives on long press"
        )
        alternatives_check.set_active(self.host.alternatives_enabled)
        alternatives_check.set_tooltip_text(
            "Open the character alternatives popup for keys that define "
            "them. Repeat first mode takes priority while key repeat is "
            "enabled."
        )
        alternatives_check.connect(
            "toggled", self.on_settings_alternatives_toggled
        )
        typing_page.attach(alternatives_check, 0, 2, 2, 1)
        self.settings_alternatives_check = alternatives_check

        key_repeat_interval_label = Gtk.Label(
            label="Repeat Interval", xalign=0
        )
        key_repeat_interval = Gtk.SpinButton.new_with_range(
            self.host.KEY_REPEAT_MIN_INTERVAL_MS,
            self.host.KEY_REPEAT_MAX_INTERVAL_MS,
            self.host.KEY_REPEAT_INTERVAL_STEP_MS,
        )
        key_repeat_interval.set_numeric(True)
        key_repeat_interval.set_value(self.host.key_repeat_interval_ms)
        key_repeat_interval.set_tooltip_text(
            "Time between repeated key events (milliseconds)"
        )
        key_repeat_interval.connect(
            "value-changed", self.on_settings_key_repeat_interval_changed
        )
        self.settings_key_repeat_interval = key_repeat_interval
        interval_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        interval_box.pack_start(key_repeat_interval, False, False, 0)
        interval_box.pack_start(Gtk.Label(label="ms"), False, False, 0)
        typing_page.attach(key_repeat_interval_label, 0, 3, 1, 1)
        typing_page.attach(interval_box, 1, 3, 1, 1)

        modifier_section = Gtk.Label(label="Modifier keys", xalign=0)
        typing_page.attach(modifier_section, 0, 4, 2, 1)
        for row, (gesture, label) in enumerate(
            (
                ("single", "Single click"),
                ("double", "Double click"),
                ("long", "Long press"),
            ),
            start=5,
        ):
            combo = self.create_modifier_action_combo(gesture)
            typing_page.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            typing_page.attach(combo, 1, row, 1, 1)
            self.settings_modifier_action_combos[gesture] = combo

        modifier_delay_label = Gtk.Label(label="Long-press delay", xalign=0)
        modifier_delay = Gtk.SpinButton.new_with_range(
            self.host.MODIFIER_LONG_PRESS_MIN_MS,
            self.host.MODIFIER_LONG_PRESS_MAX_MS,
            self.host.MODIFIER_LONG_PRESS_STEP_MS,
        )
        modifier_delay.set_numeric(True)
        modifier_delay.set_value(self.host.modifier_long_press_delay_ms)
        modifier_delay.set_tooltip_text(
            "How long a modifier key must be held before its long-press "
            "action is triggered (milliseconds)"
        )
        modifier_delay.connect(
            "value-changed", self.on_settings_modifier_long_press_delay_changed
        )
        self.settings_modifier_long_press_delay = modifier_delay
        modifier_delay_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        modifier_delay_box.pack_start(modifier_delay, False, False, 0)
        modifier_delay_box.pack_start(Gtk.Label(label="ms"), False, False, 0)
        typing_page.attach(modifier_delay_label, 0, 8, 1, 1)
        typing_page.attach(modifier_delay_box, 1, 8, 1, 1)
        return typing_page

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

    def _build_appearance_page(self):
        appearance_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=10
        )
        appearance_page.set_border_width(12)

        appearance_mode_stack = Gtk.Stack()
        appearance_mode_stack.set_transition_type(
            Gtk.StackTransitionType.CROSSFADE
        )
        appearance_mode_stack.set_transition_duration(120)
        appearance_mode_stack.set_hexpand(True)
        for mode, mode_label in APPEARANCE_PROFILE_PAGES:
            appearance_mode_stack.add_titled(
                self.create_appearance_mode_page(mode), mode, mode_label
            )
        appearance_mode_switcher = Gtk.StackSwitcher()
        appearance_mode_switcher.set_stack(appearance_mode_stack)
        appearance_mode_switcher.set_halign(Gtk.Align.START)
        self.set_profile_switcher_tooltips(appearance_mode_switcher)
        (
            self.appearance_preview_revealer,
            self.appearance_preview_bar,
            self.appearance_preview_label,
        ) = self.create_preview_banner()
        appearance_page.pack_start(
            appearance_mode_switcher, False, False, 0
        )
        appearance_page.pack_start(
            self.appearance_preview_revealer, False, False, 0
        )
        appearance_page.pack_start(
            appearance_mode_stack, True, True, 0
        )
        self.settings_appearance_mode_stack = appearance_mode_stack
        self.settings_appearance_mode_switcher = appearance_mode_switcher
        (
            appearance_copy_bar,
            self.appearance_copy_combo,
            self.appearance_copy_button,
        ) = self.create_copy_bar(
            "Copy appearance",
            "Source profile for copying the appearance settings. "
            "The header settings are copied separately.",
            "Copy the selected profile's appearance settings here. "
            "Header settings are not changed.",
            self.on_settings_appearance_copy_clicked,
        )
        self.appearance_copy_combo.connect(
            "changed", self.on_appearance_copy_combo_changed
        )
        appearance_mode_stack.connect(
            "notify::visible-child",
            self.on_appearance_mode_stack_changed,
        )
        appearance_page.pack_end(
            appearance_copy_bar, False, False, 0
        )
        return appearance_page

    def _build_header_page(self):
        header_page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=10
        )
        header_page.set_border_width(12)

        header_mode_stack = Gtk.Stack()
        header_mode_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        header_mode_stack.set_transition_duration(120)
        header_mode_stack.set_hexpand(True)
        for mode, mode_label in APPEARANCE_PROFILE_PAGES:
            header_mode_stack.add_titled(
                self.create_header_mode_page(mode), mode, mode_label
            )

        header_mode_switcher = Gtk.StackSwitcher()
        header_mode_switcher.set_stack(header_mode_stack)
        header_mode_switcher.set_halign(Gtk.Align.START)
        self.set_profile_switcher_tooltips(header_mode_switcher)

        header_scroller = Gtk.ScrolledWindow()
        header_scroller.set_policy(
            Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC
        )
        header_scroller.set_hexpand(True)
        header_scroller.set_vexpand(True)
        header_scroller.add(header_mode_stack)

        header_hint = Gtk.Label(
            label=(
                "The header height is a minimum. Items are applied "
                "immediately, and both lists show the left-to-right order."
            ),
            xalign=0,
        )
        header_hint.set_line_wrap(True)
        header_hint.set_sensitive(False)

        (
            self.header_preview_revealer,
            self.header_preview_bar,
            self.header_preview_label,
        ) = self.create_preview_banner()
        header_page.pack_start(header_mode_switcher, False, False, 0)
        header_page.pack_start(
            self.header_preview_revealer, False, False, 0
        )
        header_page.pack_start(header_scroller, True, True, 0)
        header_page.pack_start(header_hint, False, False, 0)

        self.settings_header_mode_stack = header_mode_stack
        self.settings_header_mode_switcher = header_mode_switcher
        (
            header_copy_bar,
            self.header_copy_combo,
            self.header_copy_button,
        ) = self.create_copy_bar(
            "Copy header",
            "Source profile for copying the header configuration. "
            "Appearance settings are copied separately.",
            "Copy the selected profile's header here. "
            "Appearance settings are not changed.",
            self.on_settings_header_copy_clicked,
        )
        self.header_copy_combo.connect(
            "changed", self.on_header_copy_combo_changed
        )
        header_mode_stack.connect(
            "notify::visible-child",
            self.on_header_mode_stack_changed,
        )
        header_page.pack_end(header_copy_bar, False, False, 0)
        return header_page

    def _build_system_page(self):
        system_page = self.create_settings_page()
        capabilities = self.host.desktop.capabilities

        support_label = Gtk.Label(label="Desktop support", xalign=0)
        if capabilities.support_install:
            support_button_text = "Install / Repair Desktop Support"
            support_tooltip = SUPPORT_INSTALL_TOOLTIP
        elif capabilities.support_export:
            support_button_text = "Export Desktop Support…"
            support_tooltip = SUPPORT_EXPORT_TOOLTIP
        else:
            support_button_text = "Install / Repair Desktop Support"
            support_tooltip = SUPPORT_UNAVAILABLE_TOOLTIP
        support_label.set_tooltip_text(support_tooltip)
        support_button = Gtk.Button(label=support_button_text)
        support_button.set_tooltip_text(support_tooltip)
        support_button.set_sensitive(
            capabilities.support_install
            or capabilities.support_export
        )
        support_button.connect(
            "clicked", self.on_settings_install_support_clicked
        )
        self.support_button = support_button
        self.window_rule_button = support_button
        system_page.attach(support_label, 0, 0, 1, 1)
        system_page.attach(support_button, 1, 0, 1, 1)

        support_status_label = Gtk.Label(xalign=0)
        support_status_label.set_line_wrap(True)
        support_status_label.set_sensitive(False)
        support_status_label.set_no_show_all(True)
        self.support_status_label = support_status_label
        system_page.attach(support_status_label, 0, 1, 2, 1)
        self.sync_support_status()

        lockscreen_height_label = Gtk.Label(
            label="Lock screen height", xalign=0
        )
        lockscreen_height = Gtk.SpinButton.new_with_range(
            self.host.LOCKSCREEN_HEIGHT_MIN,
            self.host.LOCKSCREEN_HEIGHT_MAX,
            self.host.LOCKSCREEN_HEIGHT_STEP,
        )
        lockscreen_height.set_numeric(True)
        lockscreen_height.set_value(self.host.lockscreen_height)
        lockscreen_available = capabilities.lockscreen_overlay
        lockscreen_tooltip = (
            LOCKSCREEN_HEIGHT_TOOLTIP
            if lockscreen_available
            else LOCKSCREEN_HEIGHT_UNAVAILABLE_TOOLTIP
        )
        lockscreen_height.set_sensitive(lockscreen_available)
        lockscreen_height.set_tooltip_text(lockscreen_tooltip)
        lockscreen_height_label.set_tooltip_text(lockscreen_tooltip)
        lockscreen_height.connect(
            "value-changed", self.on_settings_lockscreen_height_changed
        )
        self.settings_lockscreen_height = lockscreen_height
        lockscreen_height_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        lockscreen_height_box.set_tooltip_text(lockscreen_tooltip)
        lockscreen_height_box.pack_start(lockscreen_height, False, False, 0)
        lockscreen_height_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(lockscreen_height_label, 0, 2, 1, 1)
        system_page.attach(lockscreen_height_box, 1, 2, 1, 1)

        placement_label = Gtk.Label(label="Window placement", xalign=0)
        placement_combo = Gtk.ComboBoxText()
        placement_combo.append(WINDOW_MODE_FLOATING, "Floating window")
        placement_combo.append(WINDOW_MODE_DOCK_TOP, "Docked at top")
        placement_combo.append(WINDOW_MODE_DOCK_BOTTOM, "Docked at bottom")
        placement_combo.set_active_id(self.host.window_mode)
        dock_available = docking_available(self.host)
        placement_combo.set_tooltip_text(
            DOCKING_TOOLTIP if dock_available else DOCKING_UNAVAILABLE_TOOLTIP
        )
        placement_combo.connect(
            "changed", self.on_settings_window_mode_changed
        )
        self.settings_window_mode_combo = placement_combo
        system_page.attach(placement_label, 0, 3, 1, 1)
        system_page.attach(placement_combo, 1, 3, 1, 1)

        dock_height_label = Gtk.Label(label="Docked height", xalign=0)
        dock_height = Gtk.SpinButton.new_with_range(
            DOCK_HEIGHT_MIN,
            DOCK_HEIGHT_MAX,
            DOCK_HEIGHT_STEP,
        )
        dock_height.set_numeric(True)
        dock_height.set_value(self.host.dock_height)
        dock_height.set_tooltip_text(
            "Height of the docked keyboard panel in pixels. This value is "
            "always editable; it applies when the window is docked."
        )
        dock_height.connect(
            "value-changed", self.on_settings_dock_height_changed
        )
        self.settings_dock_height = dock_height
        dock_height_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        dock_height_box.pack_start(dock_height, False, False, 0)
        dock_height_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(dock_height_label, 0, 4, 1, 1)
        system_page.attach(dock_height_box, 1, 4, 1, 1)

        dock_monitor_label = Gtk.Label(label="Docked monitor", xalign=0)
        dock_monitor_combo = Gtk.ComboBoxText()
        for policy in DOCK_MONITOR_POLICIES:
            dock_monitor_combo.append(policy, DOCK_MONITOR_LABELS[policy])
        dock_monitor_combo.set_active_id(self.host.dock_monitor)
        dock_monitor_combo.set_tooltip_text(
            "Built-in keeps the keyboard on the internal panel. Active "
            "follows the focused window (useful on touch screens). Last used "
            "restores the monitor where the panel was last placed."
        )
        dock_monitor_combo.connect(
            "changed", self.on_settings_dock_monitor_changed
        )
        self.settings_dock_monitor_combo = dock_monitor_combo
        system_page.attach(dock_monitor_label, 0, 6, 1, 1)
        system_page.attach(dock_monitor_combo, 1, 6, 1, 1)

        handle_size_label = Gtk.Label(
            label="Resize handle height", xalign=0
        )
        handle_size = Gtk.SpinButton.new_with_range(
            DOCK_RESIZE_HANDLE_HEIGHT_MIN,
            DOCK_RESIZE_HANDLE_HEIGHT_MAX,
            DOCK_RESIZE_HANDLE_HEIGHT_STEP,
        )
        handle_size.set_numeric(True)
        handle_size.set_value(self.host.dock_resize_handle_height)
        handle_size.set_tooltip_text(
            "Height of the docked resize handle in pixels. A larger value "
            "makes the handle easier to grab with a finger and applies "
            "immediately."
        )
        handle_size.connect(
            "value-changed",
            self.on_settings_dock_resize_handle_height_changed,
        )
        self.settings_dock_resize_handle_height = handle_size
        handle_size_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        handle_size_box.pack_start(handle_size, False, False, 0)
        handle_size_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(handle_size_label, 0, 5, 1, 1)
        system_page.attach(handle_size_box, 1, 5, 1, 1)

        if not dock_available:
            dock_hint = Gtk.Label(
                label=DOCKING_UNAVAILABLE_TOOLTIP,
                xalign=0,
            )
            dock_hint.set_line_wrap(True)
            dock_hint.set_sensitive(False)
            system_page.attach(dock_hint, 0, 7, 2, 1)

        gnome_indicator_check = Gtk.CheckButton(
            label="Show GNOME Quick Settings indicator"
        )
        gnome_indicator_check.set_active(
            bool(self.host.gnome_indicator_enabled)
        )
        self.settings_gnome_indicator_check = gnome_indicator_check
        gnome_indicator_check.connect(
            "toggled", self.on_settings_gnome_indicator_toggled
        )
        self.update_gnome_indicator_sensitivity()
        system_page.attach(gnome_indicator_check, 0, 8, 2, 1)
        return system_page

    def _build_prediction_page(self):
        prediction_page = self.create_settings_page()

        prediction_check = Gtk.CheckButton(label="Text Prediction")
        prediction_check.set_active(
            self.host.suggestions_ui.text_prediction_enabled
        )
        prediction_check.connect(
            "toggled", self.on_settings_prediction_toggled
        )
        prediction_page.attach(prediction_check, 0, 0, 2, 1)
        self.settings_prediction_check = prediction_check

        gesture_check = Gtk.CheckButton(label="Touch Typing")
        gesture_check.set_active(self.host.input.gesture_enabled)
        gesture_check.connect("toggled", self.on_settings_gesture_toggled)
        prediction_page.attach(gesture_check, 0, 1, 2, 1)
        self.settings_gesture_check = gesture_check

        visual_feedback_check = Gtk.CheckButton(label="Visual Feedback")
        visual_feedback_check.set_active(
            self.host.input.gesture_visual_feedback_enabled
        )
        visual_feedback_check.set_sensitive(
            self.host.input.gesture_enabled
        )
        visual_feedback_check.set_tooltip_text(
            VISUAL_FEEDBACK_TOOLTIP
            if self.host.input.gesture_enabled
            else VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP
        )
        visual_feedback_check.connect(
            "toggled", self.on_settings_visual_feedback_toggled
        )
        prediction_page.attach(visual_feedback_check, 0, 2, 2, 1)
        self.settings_visual_feedback_check = visual_feedback_check

        gesture_algorithm_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8
        )
        gesture_algorithm_label = Gtk.Label(
            label="Gesture Algorithm", xalign=0
        )
        gesture_algorithm_box.pack_start(
            gesture_algorithm_label, False, False, 0
        )
        gesture_algorithm_combo = Gtk.ComboBoxText()
        for spec in algorithm_specs():
            gesture_algorithm_combo.append(spec.id, spec.display_name)
        gesture_algorithm_combo.set_active_id(
            self.host.input.gesture_algorithm_id
        )
        gesture_algorithm_combo.connect(
            "changed", self.on_settings_gesture_algorithm_changed
        )
        gesture_algorithm_box.pack_start(
            gesture_algorithm_combo, True, True, 0
        )
        prediction_page.attach(gesture_algorithm_box, 0, 3, 2, 1)
        self.settings_gesture_algorithm_label = gesture_algorithm_label
        self.settings_gesture_algorithm_combo = gesture_algorithm_combo
        self.update_gesture_algorithm_controls()

        dictionary_header = Gtk.Label(label="Dictionary", xalign=0)
        dictionary_header.set_margin_top(8)
        prediction_page.attach(dictionary_header, 0, 4, 2, 1)

        dictionary_language_label = Gtk.Label(
            label="Language", xalign=0
        )
        dictionary_language_combo = Gtk.ComboBoxText()
        self.populate_dictionary_language_combo(
            dictionary_language_combo
        )
        dictionary_language_combo.connect(
            "changed",
            self.on_settings_dictionary_language_changed,
        )
        prediction_page.attach(dictionary_language_label, 0, 5, 1, 1)
        prediction_page.attach(dictionary_language_combo, 1, 5, 1, 1)
        self.settings_dictionary_language_combo = (
            dictionary_language_combo
        )

        dictionary_source_label = Gtk.Label(
            label="Source", xalign=0
        )
        dictionary_source_combo = Gtk.ComboBoxText()
        dictionary_source_combo.append(
            DICTIONARY_SOURCE_AUTO, "Automatic (system Hunspell)"
        )
        dictionary_source_combo.append(
            DICTIONARY_SOURCE_CUSTOM, "Custom Hunspell file"
        )
        dictionary_source_combo.connect(
            "changed",
            self.on_settings_dictionary_source_changed,
        )
        prediction_page.attach(dictionary_source_label, 0, 6, 1, 1)
        prediction_page.attach(dictionary_source_combo, 1, 6, 1, 1)
        self.settings_dictionary_source_combo = dictionary_source_combo

        dictionary_path_label_title = Gtk.Label(
            label="Dictionary file", xalign=0
        )
        dictionary_path_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        dictionary_path_label = Gtk.Label(
            label="", xalign=0, hexpand=True
        )
        dictionary_path_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        dictionary_path_label.set_selectable(False)
        dictionary_choose_button = Gtk.Button(label="Choose…")
        dictionary_choose_button.connect(
            "clicked", self.on_settings_dictionary_choose_clicked
        )
        dictionary_path_box.pack_start(
            dictionary_path_label, True, True, 0
        )
        dictionary_path_box.pack_start(
            dictionary_choose_button, False, False, 0
        )
        prediction_page.attach(
            dictionary_path_label_title, 0, 7, 1, 1
        )
        prediction_page.attach(dictionary_path_box, 1, 7, 1, 1)
        self.settings_dictionary_path_label = dictionary_path_label
        self.settings_dictionary_choose_button = (
            dictionary_choose_button
        )

        dictionary_status_label = Gtk.Label(
            label="", xalign=0, wrap=True
        )
        dictionary_status_label.set_max_width_chars(48)
        prediction_page.attach(
            dictionary_status_label, 0, 8, 2, 1
        )
        self.settings_dictionary_status_label = dictionary_status_label

        dictionary_generation_label = Gtk.Label(
            label="Inflected forms", xalign=0
        )
        dictionary_generation_combo = Gtk.ComboBoxText()
        dictionary_generation_combo.append(
            DICTIONARY_GENERATION_NEVER, "Never (base words only)"
        )
        dictionary_generation_combo.append(
            DICTIONARY_GENERATION_ON_DEMAND, "On demand"
        )
        dictionary_generation_combo.append(
            DICTIONARY_GENERATION_PRE_GENERATE, "Pre-generate"
        )
        dictionary_generation_combo.connect(
            "changed",
            self.on_settings_dictionary_generation_changed,
        )
        prediction_page.attach(
            dictionary_generation_label, 0, 9, 1, 1
        )
        prediction_page.attach(
            dictionary_generation_combo, 1, 9, 1, 1
        )
        self.settings_dictionary_generation_combo = (
            dictionary_generation_combo
        )

        dictionary_generation_hint = Gtk.Label(
            label="", xalign=0, wrap=True
        )
        dictionary_generation_hint.set_max_width_chars(48)
        prediction_page.attach(
            dictionary_generation_hint, 0, 10, 2, 1
        )
        self.settings_dictionary_generation_hint = (
            dictionary_generation_hint
        )

        dictionary_limit_label = Gtk.Label(
            label="Pre-generation limit", xalign=0
        )
        dictionary_limit_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        dictionary_limit_spin = Gtk.SpinButton.new_with_range(
            PRE_GENERATE_MIN_LIMIT / 1000.0,
            float(PRE_GENERATE_SPINBOX_MAX_THOUSANDS),
            10.0,
        )
        dictionary_limit_spin.set_numeric(True)
        dictionary_limit_spin.set_digits(0)
        dictionary_limit_spin.set_tooltip_text(
            "Maximum number of generated words, in thousands. If exceeded, "
            "Viboard falls back to On demand and does not write a cache. "
            "Larger limits use more memory and disk space."
        )
        dictionary_limit_spin.connect(
            "value-changed",
            self.on_settings_dictionary_limit_changed,
        )
        dictionary_limit_box.pack_start(
            dictionary_limit_spin, False, False, 0
        )
        dictionary_limit_unit = Gtk.Label(label="×1000 words")
        dictionary_limit_box.pack_start(
            dictionary_limit_unit, False, False, 0
        )
        dictionary_advanced_limits_button = Gtk.Button(
            label="Advanced limits…"
        )
        dictionary_advanced_limits_button.set_tooltip_text(
            "View and edit generation limits and their implications for "
            "the selected language."
        )
        dictionary_advanced_limits_button.connect(
            "clicked",
            self.on_settings_dictionary_advanced_limits_clicked,
        )
        dictionary_limit_box.pack_start(
            dictionary_advanced_limits_button, False, False, 0
        )
        prediction_page.attach(
            dictionary_limit_label, 0, 11, 1, 1
        )
        prediction_page.attach(
            dictionary_limit_box, 1, 11, 1, 1
        )
        self.settings_dictionary_limit_label = dictionary_limit_label
        self.settings_dictionary_limit_box = dictionary_limit_box
        self.settings_dictionary_limit_unit = dictionary_limit_unit
        self.settings_dictionary_limit_spin = dictionary_limit_spin
        self.settings_dictionary_advanced_limits_button = (
            dictionary_advanced_limits_button
        )

        dictionary_forms_frame = Gtk.Frame(label="Generated forms")
        dictionary_forms_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4
        )
        dictionary_forms_box.set_border_width(6)
        form_check_options = (
            ("prefixes", "Prefixes (PFX)"),
            ("suffixes", "Suffixes (SFX)"),
            (
                "suffix_chains",
                "Multiple suffixes (continuation chains)",
            ),
            (
                "cross_product",
                "Prefix + suffix combinations",
            ),
        )
        for form_key, form_label in form_check_options:
            form_check = Gtk.CheckButton(label=form_label)
            form_check.connect(
                "toggled",
                self.on_settings_dictionary_form_toggled,
                form_key,
            )
            dictionary_forms_box.pack_start(
                form_check, False, False, 0
            )
            self.settings_dictionary_form_checks[form_key] = form_check
        dictionary_forms_frame.add(dictionary_forms_box)
        prediction_page.attach(
            dictionary_forms_frame, 0, 12, 2, 1
        )
        self.settings_dictionary_forms_frame = dictionary_forms_frame

        dictionary_progress_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=2
        )
        dictionary_progress_box.set_no_show_all(True)
        dictionary_progress_bar = Gtk.ProgressBar()
        dictionary_progress_bar.set_show_text(True)
        dictionary_progress_bar.set_hexpand(True)
        dictionary_progress_label = Gtk.Label(
            label="", xalign=0, wrap=True
        )
        dictionary_progress_label.set_max_width_chars(48)
        dictionary_progress_box.pack_start(
            dictionary_progress_bar, False, False, 0
        )
        dictionary_progress_box.pack_start(
            dictionary_progress_label, False, False, 0
        )
        prediction_page.attach(
            dictionary_progress_box, 0, 13, 2, 1
        )
        self.settings_dictionary_progress_box = (
            dictionary_progress_box
        )
        self.settings_dictionary_progress_bar = (
            dictionary_progress_bar
        )
        self.settings_dictionary_progress_label = (
            dictionary_progress_label
        )

        dictionary_generate_button = Gtk.Button(label="Generate")
        dictionary_generate_button.connect(
            "clicked",
            self.on_settings_dictionary_generate_clicked,
        )
        prediction_page.attach(
            dictionary_generate_button, 0, 14, 2, 1
        )
        self.settings_dictionary_generate_button = (
            dictionary_generate_button
        )
        # Compatibility alias for the always-visible Generate/Cancel action.
        self.settings_dictionary_progress_cancel_button = (
            dictionary_generate_button
        )
        self.update_dictionary_controls()
        return prediction_page

    def open_settings_dialog(self, widget=None):
        if self.settings_dialog is not None:
            self.settings_dialog.present()
            return
        self._suppress_auto_preview = True

        dialog = Gtk.Dialog(
            title=f"Options for {APP_DISPLAY_NAME}",
            # The Settings window is owned by the application, not the
            # keyboard window, so it keeps its state and stays visible across
            # floating/docked window rebuilds.  Keep it non-modal so preview
            # remains interactive.
            modal=False,
        )
        dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        dialog.connect("response", self.on_settings_dialog_response)
        dialog.connect("destroy", self.on_settings_dialog_destroy)

        content = dialog.get_content_area()
        content.set_border_width(0)
        notebook = Gtk.Notebook()
        notebook.set_tab_pos(Gtk.PositionType.TOP)
        notebook.set_scrollable(False)
        self.settings_notebook = notebook

        general_page = self._build_general_page()
        typing_page = self._build_typing_page()
        layout_page = self._build_layout_page()
        appearance_page = self._build_appearance_page()
        header_page = self._build_header_page()
        system_page = self._build_system_page()
        prediction_page = self._build_prediction_page()

        notebook.append_page(general_page, Gtk.Label(label="General"))
        notebook.append_page(typing_page, Gtk.Label(label="Typing"))
        notebook.append_page(
            prediction_page, Gtk.Label(label="Prediction")
        )
        notebook.append_page(layout_page, Gtk.Label(label="Layout"))
        notebook.append_page(
            appearance_page, Gtk.Label(label="Appearance")
        )
        notebook.append_page(header_page, Gtk.Label(label="Header"))
        notebook.append_page(system_page, Gtk.Label(label="System"))
        content.add(notebook)
        dialog.set_default_size(640, 520)

        self.settings_dialog = dialog
        self.host.tray.sync_tray_icon_controls()
        self.sync_hold_controls()
        self.sync_modifier_action_controls()
        self.host.header_ui.sync_layout_lock_controls()
        self.sync_display_controls()
        self.sync_gesture_controls()
        self.sync_dictionary_controls()
        self.sync_header_controls()
        self.refresh_header_editor()
        self.refresh_row_visibility_controls()
        dialog.show_all()
        # Gtk.Stack does not keep a pre-realize visible-child override once the
        # dialog is shown, so select the active mode after realization. Use a
        # zero-duration first switch to avoid a visible cross-fade on open.
        self._suppress_auto_preview = True
        try:
            active_profile = self.host.appearance_ui.active_mode()
            if self.settings_header_mode_stack is not None:
                self.settings_header_mode_stack.set_transition_duration(0)
                self.settings_header_mode_stack.set_visible_child_name(
                    active_profile
                )
                self.settings_header_mode_stack.set_transition_duration(120)
            if self.settings_appearance_mode_stack is not None:
                self.settings_appearance_mode_stack.set_transition_duration(0)
                self.settings_appearance_mode_stack.set_visible_child_name(
                    active_profile
                )
                self.settings_appearance_mode_stack.set_transition_duration(120)
            self.refresh_copy_controls()
        finally:
            self._suppress_auto_preview = False
        self.set_profile_switcher_tooltips(
            self.settings_header_mode_switcher
        )
        self.set_profile_switcher_tooltips(
            self.settings_appearance_mode_switcher
        )
        self.sync_preview_controls()

    def _close_theme_manager(self):
        manager = getattr(self, "theme_manager_dialog", None)
        if manager is not None:
            manager.dialog.destroy()
            self.theme_manager_dialog = None

    def on_settings_dialog_response(self, dialog, response_id):
        self._close_theme_manager()
        dialog.destroy()

    def dispose(self):
        """Destroy the dialog without restoring a preview during app shutdown."""
        self._disposing = True
        self._close_generation_limits_dialog()
        self._close_theme_manager()
        dialog = self.settings_dialog
        if dialog is not None:
            dialog.destroy()
        self._disposing = False

    def on_settings_dialog_destroy(self, dialog):
        disposing = self._disposing
        if self._dictionary_progress_source is not None:
            GLib.source_remove(self._dictionary_progress_source)
            self._dictionary_progress_source = None
        self.settings_dialog = None
        self.settings_prediction_check = None
        self.settings_gesture_check = None
        self.settings_gesture_algorithm_combo = None
        self.settings_gesture_algorithm_label = None
        self.settings_visual_feedback_check = None
        self.settings_dictionary_language_combo = None
        self.settings_dictionary_source_combo = None
        self.settings_dictionary_path_label = None
        self.settings_dictionary_choose_button = None
        self.settings_dictionary_status_label = None
        self.settings_dictionary_generation_combo = None
        self.settings_dictionary_generation_hint = None
        self.settings_dictionary_limit_label = None
        self.settings_dictionary_limit_box = None
        self.settings_dictionary_limit_unit = None
        self.settings_dictionary_limit_spin = None
        self.settings_dictionary_progress_box = None
        self.settings_dictionary_progress_bar = None
        self.settings_dictionary_progress_label = None
        self.settings_dictionary_generate_button = None
        self.settings_dictionary_progress_cancel_button = None
        self.settings_dictionary_advanced_limits_button = None
        self.settings_dictionary_forms_frame = None
        self._close_generation_limits_dialog()
        self.settings_dictionary_form_checks = {}
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_auto_visibility_group = None
        self.settings_auto_visibility_check = None
        self.settings_auto_show_check = None
        self.settings_auto_hide_check = None
        self.settings_hold_priority_buttons = {}
        self.settings_key_repeat_check = None
        self.settings_alternatives_check = None
        self.settings_altgr_values_check = None
        self.settings_shifted_values_combo = None
        self.settings_key_repeat_interval = None
        self.settings_lockscreen_height = None
        self.settings_window_mode_combo = None
        self.settings_dock_height = None
        self.settings_dock_resize_handle_height = None
        self.settings_dock_monitor_combo = None
        self.settings_header_height_spins = {}
        self.settings_header_show_close_checks = {}
        self.settings_header_enabled_checks = {}
        self.settings_header_title_checks = {}
        self.settings_header_title_entries = {}
        self.settings_header_mode_stack = None
        self.settings_header_mode_switcher = None
        self.settings_header_item_lists = {}
        self.settings_header_add_buttons = {}
        self.settings_header_options_boxes = {}
        self.settings_header_option_controls = {}
        self.settings_header_alternative_editors = {}
        self.header_copy_combo = None
        self.header_copy_button = None
        self.header_preview_revealer = None
        self.header_preview_bar = None
        self.header_preview_label = None
        self.settings_modifier_action_combos = {}
        self.settings_modifier_long_press_delay = None
        self.settings_notebook = None
        self.settings_layout_lock_check = None
        self.settings_row_visibility_frame = None
        self.settings_row_visibility_box = None
        self.settings_row_visibility_checks = {}
        self.settings_generated_layout_frame = None
        self.settings_generated_layout_checks = {}
        self.settings_generated_layout_status = None
        self.settings_generated_arrangement_combo = None
        self.settings_regenerate_xkb_button = None
        self._syncing_row_visibility = False
        self._syncing_header_controls = False
        self._syncing_header_options = False
        self.settings_opacity_scale = None
        self.support_button = None
        self.support_status_label = None
        self.settings_gnome_indicator_check = None
        self.window_rule_button = None
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None
        self.color_combobox = None
        self.appearance_theme_combos = {}
        self.appearance_opacity_adjustments = {}
        self.appearance_opacity_scales = {}
        self.appearance_altgr_checks = {}
        self.appearance_shifted_combos = {}
        self.appearance_font_buttons = {}
        self.appearance_font_reset_buttons = {}
        self.appearance_copy_combo = None
        self.appearance_copy_button = None
        self.appearance_preview_revealer = None
        self.appearance_preview_bar = None
        self.appearance_preview_label = None
        self.settings_appearance_mode_stack = None
        self.settings_appearance_mode_switcher = None
        self._syncing_preview_controls = False
        self._suppress_auto_preview = False
        if (
            not disposing
            and not self.host.exiting
            and self.host.appearance_ui.preview_active()
        ):
            self.host.appearance_ui.end_preview(
                restore_mode=True,
                show=False,
            )

    def sync_support_status(self):
        label = self.support_status_label
        if label is None:
            return
        try:
            status = self.host.desktop.get_support_status()
        except Exception:
            logger.debug("Recovered from error in SettingsDialogController.sync_support_status", exc_info=True)
            status = None
        if status is None:
            label.set_text("")
            label.set_tooltip_text(None)
            label.hide()
            return
        label_text = status.label or ""
        if status.detail:
            label_text = (
                f"{label_text} — {status.detail}"
                if label_text
                else status.detail
            )
        label.set_text(label_text)
        label.set_tooltip_text(status.detail or None)
        label.show()

    def sync_capability_controls(self):
        self.update_auto_visibility_sensitivity()
        self.update_gnome_indicator_sensitivity()
        self.sync_support_status()

    def update_gnome_indicator_sensitivity(self):
        check = self.settings_gnome_indicator_check
        if check is None:
            return
        available = bool(
            self.host.desktop.capabilities.shell_indicator
        )
        check.set_sensitive(available)
        tooltip = (
            GNOME_INDICATOR_TOOLTIP
            if available
            else GNOME_INDICATOR_UNAVAILABLE_TOOLTIP
        )
        check.set_tooltip_text(tooltip)

    def _support_dialog_parent(self):
        return self.settings_dialog

    def choose_support_export_path(self):
        info = self.host.desktop.get_support_export_info()
        dialog = Gtk.FileChooserNative.new(
            info.dialog_title,
            self._support_dialog_parent(),
            Gtk.FileChooserAction.SAVE,
            "_Save",
            "_Cancel",
        )
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name(info.default_filename)
        support_filter = Gtk.FileFilter()
        support_filter.set_name(info.filter_name)
        support_filter.add_pattern(info.pattern)
        dialog.add_filter(support_filter)
        response = dialog.run()
        path = (
            dialog.get_filename()
            if response == Gtk.ResponseType.ACCEPT
            else None
        )
        dialog.destroy()
        if not path:
            return None
        if info.suffix and not os.path.splitext(path)[1]:
            path += info.suffix
        return path

    def show_support_export_help(self, path):
        info = self.host.desktop.get_support_export_info()
        dialog = Gtk.MessageDialog(
            transient_for=self._support_dialog_parent(),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=info.help_title,
        )
        dialog.format_secondary_text(
            info.help_text.format(filename=os.path.basename(path))
        )
        dialog.run()
        dialog.destroy()

    def export_support(self):
        path = self.choose_support_export_path()
        if not path:
            return False
        exported = self.host.desktop.export_support_script(path)
        if exported:
            self.show_support_export_help(path)
        else:
            dialog = Gtk.MessageDialog(
                transient_for=self._support_dialog_parent(),
                modal=True,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text="Could not export desktop support",
            )
            dialog.format_secondary_text(
                "Viboard could not write the selected desktop support file."
            )
            dialog.run()
            dialog.destroy()
        return exported

    def on_settings_install_support_clicked(self, widget):
        capabilities = self.host.desktop.capabilities
        if not capabilities.support_install and capabilities.support_export:
            self.export_support()
            return
        changed = self.host.desktop.install_support_script(force=True)
        status = self.host.desktop.get_support_status()
        if status is not None and (status.label or status.detail):
            title = status.label or "Desktop support updated"
            detail = status.detail or (
                "The desktop integration was updated."
                if changed
                else "No changes were needed."
            )
        else:
            title = (
                "Desktop support installed"
                if changed
                else "Desktop support not changed"
            )
            detail = (
                "The desktop integration was updated and the desktop was "
                "asked to reload it."
                if changed
                else "Viboard could not write the desktop integration for "
                "this session."
            )
        dialog = Gtk.MessageDialog(
            transient_for=self._support_dialog_parent(),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=title,
        )
        dialog.format_secondary_text(detail)
        dialog.run()
        dialog.destroy()
        self.sync_support_status()

    def rebind_host(self, host):
        """Point the persistent Settings dialog at a rebuilt keyboard window."""
        self.host = host
        if self.settings_dialog is None:
            return
        self.sync_support_status()
        self.sync_capability_controls()
        self.sync_display_controls()
        self.sync_gesture_controls()
        self.sync_visual_feedback_controls()
        self.sync_dictionary_controls()
        self.sync_hold_controls()
        self.sync_modifier_action_controls()
        self.sync_appearance_controls()
        self.sync_header_controls()
        self.refresh_header_editor()
        self.refresh_settings_comboboxes()
        self.refresh_row_visibility_controls()
        self.host.tray.sync_tray_icon_controls()
        self.host.header_ui.sync_layout_lock_controls()
        self.refresh_copy_controls()
        self.sync_preview_controls()

    def on_settings_tray_icon_toggled(self, widget):
        self.host.tray.on_settings_tray_icon_toggled(widget)

    def on_settings_prediction_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.suggestions_ui.set_text_prediction_enabled(
            widget.get_active()
        )
        self.sync_gesture_controls()
        self.sync_visual_feedback_controls()

    def _prediction_enabled(self) -> bool:
        return bool(
            getattr(
                self.host.suggestions_ui,
                "text_prediction_enabled",
                True,
            )
        )

    def update_visual_feedback_availability(self):
        check = self.settings_visual_feedback_check
        if check is not None:
            enabled = (
                self._prediction_enabled()
                and self.host.input.gesture_enabled
            )
            check.set_sensitive(enabled)
            check.set_tooltip_text(
                VISUAL_FEEDBACK_TOOLTIP
                if enabled
                else VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP
            )
        self.update_gesture_algorithm_controls()

    def update_gesture_algorithm_controls(self) -> None:
        combo = self.settings_gesture_algorithm_combo
        if combo is None:
            return
        prediction_enabled = self._prediction_enabled()
        enabled = prediction_enabled and self.host.input.gesture_enabled
        combo.set_sensitive(enabled)
        label = self.settings_gesture_algorithm_label
        if label is not None:
            label.set_sensitive(enabled)
        algorithm_id = combo.get_active_id()
        if not has_algorithm(algorithm_id):
            algorithm_id = self.host.input.gesture_algorithm_id
        if has_algorithm(algorithm_id):
            description = get_algorithm_spec(algorithm_id).description
            if not enabled:
                if not prediction_enabled:
                    description += (
                        " Enable Touch Typing (requires Text Prediction) "
                        "to switch algorithms."
                    )
                else:
                    description += (
                        " Enable Touch Typing to switch algorithms."
                    )
            combo.set_tooltip_text(description)

    def on_settings_gesture_algorithm_changed(self, combo: Any) -> None:
        if self._syncing_display_controls:
            return
        algorithm_id = combo.get_active_id()
        if not algorithm_id:
            return
        if not self.host.input.set_gesture_algorithm(algorithm_id):
            self._syncing_display_controls = True
            try:
                combo.set_active_id(self.host.input.gesture_algorithm_id)
            finally:
                self._syncing_display_controls = False
        self.update_gesture_algorithm_controls()

    def populate_dictionary_language_combo(self, combo: Any) -> None:
        language_names = {}
        metadata_map = getattr(
            self.host.layouts, "language_metadata", {}
        ) or {}
        for language_id, metadata in metadata_map.items():
            if not isinstance(language_id, str) or not language_id:
                continue
            if not isinstance(metadata, dict):
                metadata = {}
            language_names[language_id] = (
                metadata.get("label")
                or metadata.get("id")
                or language_id
            )
        current_language = self.host.language
        if current_language:
            metadata = metadata_map.get(current_language, {})
            language_names.setdefault(
                current_language,
                metadata.get("label") or current_language,
            )
        for language_id, language_name in sorted(
            language_names.items(), key=lambda item: str(item[1]).lower()
        ):
            combo.append(language_id, str(language_name))
        if current_language in language_names:
            combo.set_active_id(current_language)
        elif language_names:
            combo.set_active_id(next(iter(language_names)))

    def _selected_dictionary_language(self) -> str:
        combo = self.settings_dictionary_language_combo
        if combo is not None:
            language = combo.get_active_id()
            if language:
                return language
        return self.host.language or "en"

    def _dictionary_config_for(self, language: str) -> dict[str, Any]:
        settings = self.host.dictionary_settings
        raw = settings.get(language) if isinstance(settings, dict) else None
        return normalize_dictionary_config(raw)

    def _dictionary_engine_for(
        self,
        language: str,
        config: Mapping[str, Any],
        create: bool = False,
    ) -> Any:
        dictionaries = self.host.dictionaries
        current = self.host.suggestions_ui.suggestion_engine
        if current is not None and current.language == language:
            current_config = current.dictionary_config
            if current_config is None or (
                normalize_dictionary_config(current_config) == config
            ):
                return current
        if dictionaries is not None:
            engine = dictionaries.peek(
                language, dictionary_config=config
            )
            if engine is not None:
                return engine
        if create and dictionaries is not None:
            metadata_map = getattr(
                self.host.layouts, "language_metadata", {}
            ) or {}
            metadata = metadata_map.get(language, {})
            if not isinstance(metadata, dict):
                metadata = {}
            return dictionaries.get(
                language,
                metadata.get("system_codes", ()),
                dictionary_config=config,
            )
        return None

    def _pre_generation_running(self, engine: Any) -> bool:
        if engine is None:
            return False
        return bool(engine.pre_generation_running)

    def _update_dictionary_action_button(
        self, language: str, config: Mapping[str, Any]
    ) -> None:
        button = self.settings_dictionary_generate_button
        if button is None:
            return
        engine = self._dictionary_engine_for(language, config)
        if self._pre_generation_running(engine):
            button.set_label("Cancel")
            button.set_sensitive(True)
            button.set_tooltip_text(
                "Stop the running pre-generation worker."
            )
            return
        button.set_label("Generate")
        if config["generation"] != DICTIONARY_GENERATION_PRE_GENERATE:
            button.set_sensitive(False)
            button.set_tooltip_text(
                "Select Pre-generate mode to build a pre-generated cache."
            )
        elif (
            engine is not None
            and engine.pre_generate_status == "complete"
        ):
            button.set_sensitive(False)
            button.set_tooltip_text(
                "The pre-generated dictionary cache is already up to date."
            )
        elif (
            engine is not None
            and engine.loaded
            and not engine.affix_available
        ):
            button.set_sensitive(False)
            button.set_tooltip_text(
                "No Hunspell affix data is available for pre-generation."
            )
        else:
            button.set_sensitive(True)
            button.set_tooltip_text(
                "Build the pre-generated dictionary cache now."
            )

    def _clear_generation_limits_state(self) -> None:
        self.generation_limits_language = None
        self.generation_limits_spins = {}
        self.generation_limits_apply_button = None
        self.generation_limits_warning_label = None

    def _close_generation_limits_dialog(self) -> None:
        dialog = getattr(self, "generation_limits_dialog", None)
        if dialog is None:
            self._clear_generation_limits_state()
            return
        self.generation_limits_dialog = None
        try:
            dialog.destroy()
        except Exception:
            logger.debug(
                "Could not destroy generation limits dialog", exc_info=True
            )
        self._clear_generation_limits_state()

    def on_generation_limits_dialog_destroy(self, dialog: Any) -> None:
        if dialog is self.generation_limits_dialog:
            self.generation_limits_dialog = None
            self._clear_generation_limits_state()

    @staticmethod
    def _limit_spin_step(
        minimum: int, maximum: int
    ) -> float:
        span = maximum - minimum
        if span <= 100:
            return 1.0
        if span <= 10_000:
            return 10.0
        if span <= 1_000_000:
            return 100.0
        return 1000.0

    def on_settings_dictionary_advanced_limits_clicked(
        self, widget: Any
    ) -> None:
        self.open_generation_limits_dialog()

    def open_generation_limits_dialog(self) -> None:
        self._close_generation_limits_dialog()
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        dialog = Gtk.Dialog(
            title=f"Generation limits – {language}",
            transient_for=self.settings_dialog,
            modal=False,
        )
        dialog.add_button(
            "_Reset to defaults", GENERATION_LIMITS_RESET_RESPONSE
        )
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        apply_button = dialog.add_button(
            "_Apply", Gtk.ResponseType.APPLY
        )
        content = dialog.get_content_area()
        content.set_spacing(8)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC
        )
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        scrolled.set_size_request(-1, 520)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_margin_start(10)
        outer.set_margin_end(10)
        outer.set_margin_top(10)
        outer.set_margin_bottom(10)
        scrolled.add(outer)
        content.pack_start(scrolled, True, True, 0)

        warning_label = Gtk.Label(label="", xalign=0, wrap=True)
        warning_label.set_no_show_all(True)
        warning_label.set_max_width_chars(70)
        warning_label.get_style_context().add_class(
            "warning-banner-detail"
        )
        content.pack_start(warning_label, False, False, 6)

        spins = {}
        ranges_by_group = {
            "generation_limits": GENERATION_LIMIT_RANGES,
            "gesture_limits": GESTURE_LIMIT_RANGES,
            "suggestion_limits": SUGGESTION_LIMIT_RANGES,
        }
        for (
            group_key,
            section_title,
            section_description,
            rows,
        ) in GENERATION_LIMIT_SECTIONS:
            frame = Gtk.Frame(label=section_title)
            box = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL, spacing=10
            )
            box.set_border_width(8)
            section_label = Gtk.Label(
                label=section_description, xalign=0, wrap=True
            )
            section_label.set_max_width_chars(70)
            section_label.get_style_context().add_class(
                "dim-label"
            )
            box.pack_start(section_label, False, False, 0)
            for key, label_text, description, implication in rows:
                if label_text is None:
                    continue
                row_box = Gtk.Box(
                    orientation=Gtk.Orientation.VERTICAL, spacing=3
                )
                top_row = Gtk.Box(
                    orientation=Gtk.Orientation.HORIZONTAL, spacing=8
                )
                name_label = Gtk.Label(xalign=0)
                name_label.set_markup(f"<b>{label_text}</b>")
                name_label.set_hexpand(True)
                default = GENERATION_LIMIT_DEFAULTS[group_key]()[key]
                minimum, maximum = ranges_by_group[group_key][key]
                spin = Gtk.SpinButton.new_with_range(
                    float(minimum),
                    float(maximum),
                    self._limit_spin_step(minimum, maximum),
                )
                spin.set_numeric(True)
                spin.set_digits(0)
                spin.set_value(float(config[group_key][key]))
                spin.set_tooltip_text(
                    f"{description}\n\nImplications: {implication}"
                )
                top_row.pack_start(name_label, True, True, 0)
                top_row.pack_start(spin, False, False, 0)
                meta_label = Gtk.Label(
                    label=(
                        f"Default: {default} · Range: {minimum}–{maximum}"
                    ),
                    xalign=0,
                )
                meta_label.get_style_context().add_class("dim-label")
                description_label = Gtk.Label(
                    label=description, xalign=0, wrap=True
                )
                description_label.set_max_width_chars(70)
                implication_label = Gtk.Label(
                    label=f"Implications: {implication}",
                    xalign=0,
                    wrap=True,
                )
                implication_label.set_max_width_chars(70)
                implication_label.get_style_context().add_class(
                    "dim-label"
                )
                row_box.pack_start(top_row, False, False, 0)
                row_box.pack_start(meta_label, False, False, 0)
                row_box.pack_start(description_label, False, False, 0)
                row_box.pack_start(implication_label, False, False, 0)
                box.pack_start(row_box, False, False, 0)
                spins[(group_key, key)] = spin
            frame.add(box)
            outer.pack_start(frame, False, False, 0)

        engine = self._dictionary_engine_for(language, config)
        if self._pre_generation_running(engine):
            apply_button.set_sensitive(False)
            warning_label.set_text(
                "Pre-generation is running. Cancel it in the Prediction "
                "tab before applying new limits."
            )

        dialog.connect(
            "response", self.on_generation_limits_dialog_response
        )
        dialog.connect(
            "destroy", self.on_generation_limits_dialog_destroy
        )
        dialog.set_default_size(720, 760)
        self.generation_limits_dialog = dialog
        self.generation_limits_language = language
        self.generation_limits_spins = spins
        self.generation_limits_apply_button = apply_button
        self.generation_limits_warning_label = warning_label
        dialog.show_all()
        if warning_label.get_text():
            warning_label.show()
        else:
            warning_label.hide()

    def on_generation_limits_dialog_response(
        self, dialog: Any, response: int
    ) -> None:
        if dialog is not self.generation_limits_dialog:
            return
        if response == GENERATION_LIMITS_RESET_RESPONSE:
            for (group_key, key), spin in self.generation_limits_spins.items():
                default = GENERATION_LIMIT_DEFAULTS[group_key]()[key]
                spin.set_value(float(default))
            dialog.show()
            return
        if response != Gtk.ResponseType.APPLY:
            self._close_generation_limits_dialog()
            return

        language = self.generation_limits_language
        config = self._dictionary_config_for(language)
        engine = self._dictionary_engine_for(language, config)
        if self._pre_generation_running(engine):
            apply_button = self.generation_limits_apply_button
            if apply_button is not None:
                apply_button.set_sensitive(False)
            warning = self.generation_limits_warning_label
            if warning is not None:
                warning.set_text(
                    "Pre-generation is running. Cancel it in the Prediction "
                    "tab before applying new limits."
                )
                warning.show()
            return

        new_config = normalize_dictionary_config(config)
        for (group_key, key), spin in self.generation_limits_spins.items():
            new_config[group_key][key] = int(round(spin.get_value()))
        self._close_generation_limits_dialog()
        self._apply_dictionary_config(language, new_config)

    def _apply_dictionary_config(
        self, language: str, config: Mapping[str, Any]
    ) -> None:
        normalized = normalize_dictionary_config(config)
        settings = self.host.dictionary_settings
        if not isinstance(settings, dict):
            settings = {}
            self.host.dictionary_settings = settings
        settings[language] = normalized
        dictionaries = self.host.dictionaries
        if dictionaries is not None:
            dictionaries.invalidate(language)
        if language == self.host.language:
            self.host.suggestions_ui.set_language(language, preload=True)
        self.host.settings_io.save_settings()
        self.update_dictionary_controls()

    def update_dictionary_controls(self) -> None:
        source_combo = self.settings_dictionary_source_combo
        generation_combo = self.settings_dictionary_generation_combo
        if source_combo is None or generation_combo is None:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        limit_spin = self.settings_dictionary_limit_spin
        limit_enabled = (
            config["generation"] == DICTIONARY_GENERATION_PRE_GENERATE
        )
        self._syncing_dictionary_controls = True
        try:
            source_combo.set_active_id(config["source"])
            generation_combo.set_active_id(config["generation"])
            if limit_spin is not None:
                limit_spin.set_value(
                    config["pre_generate_limit"] / 1000.0
                )
                limit_spin.set_sensitive(limit_enabled)
            limit_label = self.settings_dictionary_limit_label
            if limit_label is not None:
                limit_label.set_sensitive(limit_enabled)
            limit_unit = self.settings_dictionary_limit_unit
            if limit_unit is not None:
                limit_unit.set_sensitive(limit_enabled)
        finally:
            self._syncing_dictionary_controls = False

        path_label = self.settings_dictionary_path_label
        choose_button = self.settings_dictionary_choose_button
        if path_label is not None:
            if config["source"] == DICTIONARY_SOURCE_CUSTOM:
                display_path = config.get("dic_path") or (
                    "No custom .dic file selected"
                )
                path_label.set_text(os.path.basename(display_path))
                path_label.set_tooltip_text(display_path)
            else:
                path_label.set_text("System search paths")
                path_label.set_tooltip_text(
                    "Search the standard Hunspell dictionary locations."
                )
        if choose_button is not None:
            choose_button.set_sensitive(
                config["source"] == DICTIONARY_SOURCE_CUSTOM
            )

        generation = config["generation"]
        if generation == DICTIONARY_GENERATION_NEVER:
            hint = (
                "Only base dictionary words are used. No affixed forms are "
                "generated."
            )
        elif generation == DICTIONARY_GENERATION_PRE_GENERATE:
            hint = (
                "Affixed forms are generated only when you press Generate. "
                "The ready cache is loaded on later starts; until then, or "
                "if generation fails, On demand is used."
            )
        else:
            hint = (
                "Affixed forms are derived while swiping. Low memory use, "
                "with some CPU cost per swipe."
            )
        hint_label = self.settings_dictionary_generation_hint
        if hint_label is not None:
            hint_label.set_text(hint)

        forms_enabled = generation != DICTIONARY_GENERATION_NEVER
        forms = config["forms"]
        self._syncing_dictionary_controls = True
        try:
            for key, check in self.settings_dictionary_form_checks.items():
                check.set_active(bool(forms.get(key, True)))
                check.set_sensitive(forms_enabled)
            suffix_chains_check = self.settings_dictionary_form_checks.get(
                "suffix_chains"
            )
            if suffix_chains_check is not None:
                suffix_chains_check.set_sensitive(
                    forms_enabled and bool(forms.get("suffixes", True))
                )
            cross_check = self.settings_dictionary_form_checks.get(
                "cross_product"
            )
            if cross_check is not None:
                cross_check.set_sensitive(
                    forms_enabled
                    and bool(forms.get("prefixes", True))
                    and bool(forms.get("suffixes", True))
                )
            frame = self.settings_dictionary_forms_frame
            if frame is not None:
                frame.set_sensitive(forms_enabled)
        finally:
            self._syncing_dictionary_controls = False

        status_label = self.settings_dictionary_status_label
        if status_label is not None:
            status_text = self._dictionary_status_text(language, config)
            status_label.set_text(status_text)
            status_label.set_tooltip_text(status_text)
        self._update_dictionary_action_button(language, config)
        self._ensure_dictionary_progress_poll(
            self._refresh_dictionary_progress(language, config)
        )

    def _refresh_dictionary_progress(
        self,
        language: str | None = None,
        config: Mapping[str, Any] | None = None,
    ) -> bool:
        box = self.settings_dictionary_progress_box
        if box is None:
            return False
        if language is None:
            language = self._selected_dictionary_language()
        if config is None:
            config = self._dictionary_config_for(language)
        engine = self._dictionary_engine_for(language, config)
        if not (
            config["generation"]
            == DICTIONARY_GENERATION_PRE_GENERATE
            and self._pre_generation_running(engine)
        ):
            box.hide()
            return False
        progress = engine.pre_generate_progress
        preparing = not isinstance(progress, dict)
        if preparing:
            progress = {}

        fraction = progress.get("fraction", 0.0)
        try:
            fraction = max(0.0, min(1.0, float(fraction)))
        except (TypeError, ValueError):
            fraction = 0.0
        bar = self.settings_dictionary_progress_bar
        label = self.settings_dictionary_progress_label
        if bar is not None:
            bar.set_fraction(fraction)
            if preparing:
                bar.set_text("Preparing…")
            else:
                bar.set_text(f"{int(round(fraction * 100))}%")
            bar.show()
        if preparing:
            if label is not None:
                label.set_text("Preparing pre-generation…")
                label.show()
            box.show()
            return True
        processed = int(progress.get("processed", 0))
        total = int(progress.get("total", 0))
        words = int(progress.get("words", 0))
        eta = progress.get("eta")
        if isinstance(eta, (int, float)):
            if eta < 1:
                remaining = "almost done"
            elif eta < 60:
                remaining = f"about {eta:.0f} s remaining"
            else:
                remaining = f"about {eta / 60:.1f} min remaining"
        else:
            remaining = "estimating remaining time…"
        if label is not None:
            label.set_text(
                "Generating inflected forms: "
                f"{processed} / {total} stems, {words} words — {remaining}"
            )
            label.show()
        box.show()
        return True

    def on_settings_dictionary_generate_clicked(
        self, widget: Any
    ) -> None:
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        engine = self._dictionary_engine_for(language, config, create=True)
        if engine is None:
            return
        if self._pre_generation_running(engine):
            if engine.cancel_pre_generation():
                engine.pre_generate_progress = None
        else:
            if config["generation"] != DICTIONARY_GENERATION_PRE_GENERATE:
                return
            engine.start_pre_generation()
        self.update_dictionary_controls()

    def on_settings_dictionary_progress_cancel_clicked(
        self, widget: Any
    ) -> None:
        self.on_settings_dictionary_generate_clicked(widget)

    def _ensure_dictionary_progress_poll(self, visible: bool) -> None:
        if visible:
            if self._dictionary_progress_source is None:
                self._dictionary_progress_source = GLib.timeout_add(
                    250,
                    self._on_dictionary_progress_tick,
                )
        elif self._dictionary_progress_source is not None:
            GLib.source_remove(self._dictionary_progress_source)
            self._dictionary_progress_source = None

    def _on_dictionary_progress_tick(self) -> bool:
        self._dictionary_progress_source = None
        if self.settings_dialog is None:
            return False
        self.update_dictionary_controls()
        return False

    def _dictionary_status_text(
        self, language: str, config: Mapping[str, Any]
    ) -> str:
        engine = self._dictionary_engine_for(language, config)
        if engine is not None and engine.language == language:
            if not engine.loaded:
                return "Loading dictionary…"
            if not engine.dictionary_path:
                if config["source"] == DICTIONARY_SOURCE_CUSTOM:
                    return "Custom dictionary file not found."
                return "No Hunspell dictionary found for this language."
            name = os.path.basename(engine.dictionary_path)
            words = engine.words
            message = f"{name} — {len(words)} words"
            pregen_status = engine.pre_generate_status
            if pregen_status == "complete":
                if engine.pre_generate_from_cache:
                    message += " (pre-generated, cached)"
                else:
                    message += " (pre-generated)"
            elif pregen_status == "missing":
                message += (
                    " (pre-generated cache missing; using on demand — "
                    "press Generate)"
                )
            elif pregen_status == "running":
                message += " (generating pre-generated forms…)"
            elif pregen_status == "limit":
                message += (
                    " (pre-generation limit "
                    f"{config['pre_generate_limit']} words; using on "
                    "demand, no cache)"
                )
            elif pregen_status == "cancelled":
                message += (
                    " (pre-generation cancelled; using on demand, no cache)"
                )
            elif pregen_status == "failed":
                detail = engine.pre_generate_error
                if detail:
                    message += (
                        f" (pre-generation failed: {detail}; "
                        "using on demand, no cache)"
                    )
                else:
                    message += (
                        " (pre-generation failed; using on demand, no cache)"
                    )
            elif pregen_status == "no_affix":
                message += " (no affix generation)"
            elif config["generation"] == DICTIONARY_GENERATION_NEVER:
                message += " (affix generation disabled)"
            elif not engine.affix_available:
                message += " (no affix rules)"
            return message
        if config["source"] == DICTIONARY_SOURCE_CUSTOM:
            path = config.get("dic_path")
            if not path:
                return "No custom .dic file selected."
            if not os.path.isfile(path):
                return f"Custom dictionary not found: {path}"
            return (
                f"{os.path.basename(path)} will load when {language} is "
                "active."
            )
        return (
            "Automatic system dictionary will load when this language is "
            "active."
        )

    def sync_dictionary_controls(self) -> None:
        if self.settings_dictionary_language_combo is None:
            return
        current = self._selected_dictionary_language()
        combo = self.settings_dictionary_language_combo
        if not combo.get_active_id():
            if current == self.host.language:
                self.populate_dictionary_language_combo(combo)
        self.update_dictionary_controls()

    def on_settings_dictionary_language_changed(
        self, combo: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        self.update_dictionary_controls()

    def on_settings_dictionary_source_changed(
        self, combo: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        source = combo.get_active_id()
        if not source:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["source"] = source
        self._apply_dictionary_config(language, config)

    def choose_dictionary_file(self) -> str | None:
        dialog = Gtk.FileChooserNative.new(
            "Choose Hunspell dictionary",
            self.settings_dialog,
            Gtk.FileChooserAction.OPEN,
            "_Open",
            "_Cancel",
        )
        dictionary_filter = Gtk.FileFilter()
        dictionary_filter.set_name("Hunspell dictionary (*.dic)")
        dictionary_filter.add_pattern("*.dic")
        dialog.add_filter(dictionary_filter)
        all_filter = Gtk.FileFilter()
        all_filter.set_name("All files")
        all_filter.add_pattern("*")
        dialog.add_filter(all_filter)
        response = dialog.run()
        path = (
            dialog.get_filename()
            if response == Gtk.ResponseType.ACCEPT
            else None
        )
        dialog.destroy()
        return path

    def on_settings_dictionary_choose_clicked(
        self, widget: Any
    ) -> None:
        path = self.choose_dictionary_file()
        if not path:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["source"] = DICTIONARY_SOURCE_CUSTOM
        config["dic_path"] = path
        stem, _extension = os.path.splitext(path)
        affix_path = stem + ".aff"
        config["aff_path"] = (
            affix_path if os.path.isfile(affix_path) else ""
        )
        self._apply_dictionary_config(language, config)

    def on_settings_dictionary_generation_changed(
        self, combo: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        generation = combo.get_active_id()
        if not generation:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["generation"] = generation
        self._apply_dictionary_config(language, config)

    def on_settings_dictionary_form_toggled(
        self, check: Any, form_key: str
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["forms"][form_key] = bool(check.get_active())
        self._apply_dictionary_config(language, config)

    def on_settings_dictionary_limit_changed(
        self, spin: Any
    ) -> None:
        if self._syncing_dictionary_controls:
            return
        language = self._selected_dictionary_language()
        config = self._dictionary_config_for(language)
        config["pre_generate_limit"] = clamp_pre_generate_limit(
            round(spin.get_value() * 1000)
        )
        self._apply_dictionary_config(language, config)

    def on_settings_gesture_toggled(self, widget):
        if self._syncing_display_controls:
            return
        if widget.get_active() and not self._prediction_enabled():
            self.sync_gesture_controls()
            return
        if widget.get_active():
            self.host.input.enable_gesture_typing()
        else:
            self.host.input.disable_gesture_typing()
        self.update_visual_feedback_availability()

    def on_settings_visual_feedback_toggled(self, widget):
        self.host.input.set_gesture_visual_feedback_enabled(widget.get_active())

    def on_settings_start_minimized_toggled(self, widget):
        self.host.set_start_minimized(widget.get_active())

    def on_settings_auto_visibility_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.header_ui.set_auto_visibility_enabled(widget.get_active())
        self.update_auto_visibility_sensitivity()

    def update_auto_visibility_sensitivity(self):
        available = self.host.desktop.capabilities.focus_reporting
        unavailable_tooltip = (
            None if available else AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP
        )
        group = self.settings_auto_visibility_group
        if group is not None:
            group.set_tooltip_text(unavailable_tooltip)
        master = self.settings_auto_visibility_check
        if master is not None:
            master.set_sensitive(available)
            master.set_tooltip_text(
                AUTO_VISIBILITY_TOOLTIP if available else (
                    AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP
                )
            )
        enabled = available and bool(
            master is not None and master.get_active()
        )
        for check, tooltip in (
            (self.settings_auto_show_check, AUTO_SHOW_TOOLTIP),
            (self.settings_auto_hide_check, AUTO_HIDE_TOOLTIP),
        ):
            if check is not None:
                check.set_sensitive(enabled)
                check.set_tooltip_text(
                    tooltip if available else AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP
                )

    def on_settings_auto_show_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.auto_show_on_focus = widget.get_active()
        self.host.settings_io.save_settings()
        app = self.host.get_application()
        if hasattr(app, "refresh_auto_show"):
            app.refresh_auto_show()

    def on_settings_auto_hide_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.auto_hide_enabled = widget.get_active()
        self.host.settings_io.save_settings()

    def on_settings_layout_lock_toggled(self, widget):
        self.host.header_ui.set_layout_lock(widget.get_active())

    def on_settings_row_visibility_toggled(self, widget, row_id):
        if self._syncing_row_visibility:
            return
        self.host.layouts.set_row_hidden(row_id, widget.get_active())

    def on_settings_hold_mode_toggled(self, widget, mode):
        if self._syncing_hold_controls or not widget.get_active():
            return
        self.host.header_ui.set_hold_mode(mode)

    def on_settings_key_repeat_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.host.header_ui.set_key_repeat_enabled(widget.get_active())

    def on_settings_alternatives_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.host.input.set_alternatives_enabled(widget.get_active())

    def on_settings_appearance_theme_changed(self, widget, mode):
        if self._syncing_display_controls:
            return
        theme_id = widget.get_active_id()
        if theme_id is not None:
            self.host.appearance_ui.set_theme(mode, theme_id)

    def on_manage_themes_clicked(self, widget, mode=None):
        from .theme_manager import ThemeManagerDialog

        if getattr(self, "theme_manager_dialog", None) is not None:
            self.theme_manager_dialog.present()
            return
        self.theme_manager_dialog = ThemeManagerDialog(
            self.host, self, on_changed=self.on_themes_changed
        )
        self.theme_manager_dialog.present()

    def on_themes_changed(self):
        header_ui = self.host.header_ui
        if header_ui is not None:
            header_ui.populate_theme_menu()
            header_ui.refresh_theme_selector()
        self.host.theme.apply_css()
        self.sync_appearance_controls()

    def on_settings_appearance_opacity_changed(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_opacity(mode, widget.get_value())

    def on_settings_appearance_altgr_toggled(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_show_altgr_values(
            mode, widget.get_active()
        )

    def on_settings_appearance_shifted_changed(self, widget, mode):
        if self._syncing_display_controls:
            return
        value = widget.get_active_id()
        if value is not None:
            self.host.appearance_ui.set_show_shifted_values(mode, value)

    def on_settings_appearance_font_set(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_key_font_family(
            mode, self._font_family_from_button(widget)
        )

    def on_settings_appearance_font_reset_clicked(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_key_font_family(mode, "")

    def set_profile_switcher_tooltips(self, switcher):
        if switcher is None:
            return
        buttons = switcher.get_children()
        for button, (profile, _label) in zip(
            buttons, APPEARANCE_PROFILE_PAGES, strict=False
        ):
            button.set_tooltip_text(APPEARANCE_PROFILE_LABELS[profile])

    def create_preview_banner(self):
        revealer = Gtk.Revealer()
        revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_DOWN
        )
        revealer.set_reveal_child(False)
        bar = Gtk.InfoBar()
        bar.set_message_type(Gtk.MessageType.INFO)
        bar.set_show_close_button(False)
        label = Gtk.Label(xalign=0)
        label.set_line_wrap(True)
        content = bar.get_content_area()
        content.pack_start(label, True, True, 0)
        bar.add_button(
            "Return to current profile",
            self.PROFILE_PREVIEW_RETURN_RESPONSE,
        )
        bar.connect("response", self.on_preview_banner_response)
        revealer.add(bar)
        return revealer, bar, label

    def create_copy_bar(
        self,
        title,
        combo_tooltip,
        copy_tooltip,
        copy_callback,
    ):
        """Build a bottom profile bar separated from the settings."""
        container = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=6
        )
        container.set_margin_top(8)
        separator = Gtk.Separator(
            orientation=Gtk.Orientation.HORIZONTAL
        )
        container.pack_start(separator, False, False, 0)
        frame = Gtk.Frame(label=title)
        box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        box.set_border_width(6)
        label = Gtk.Label(label="Copy from", xalign=0)
        combo = Gtk.ComboBoxText()
        combo.set_hexpand(True)
        combo.set_tooltip_text(combo_tooltip)
        copy_button = Gtk.Button(label="Copy")
        copy_button.set_tooltip_text(copy_tooltip)
        copy_button.connect("clicked", copy_callback)
        box.pack_start(label, False, False, 0)
        box.pack_start(combo, True, True, 0)
        box.pack_start(copy_button, False, False, 0)
        frame.add(box)
        container.pack_start(frame, False, False, 0)
        return container, combo, copy_button

    def populate_copy_combo(self, combo, target):
        if combo is None or target not in APPEARANCE_MODES:
            return
        previous = combo.get_active_id()
        source_ids = [
            source for source in APPEARANCE_MODES if source != target
        ]
        combo.remove_all()
        for source in source_ids:
            combo.append(source, APPEARANCE_PROFILE_LABELS[source])
        combo.set_active_id(
            previous if previous in source_ids else source_ids[0]
        )

    def update_copy_action_state(self, combo, button, stack):
        if combo is None or button is None or stack is None:
            return
        target = stack.get_visible_child_name()
        source = combo.get_active_id()
        button.set_sensitive(
            source in APPEARANCE_MODES
            and source != target
            and target in APPEARANCE_MODES
        )

    def refresh_copy_controls(self):
        appearance_target = (
            self.settings_appearance_mode_stack.get_visible_child_name()
            if self.settings_appearance_mode_stack is not None
            else None
        )
        header_target = (
            self.settings_header_mode_stack.get_visible_child_name()
            if self.settings_header_mode_stack is not None
            else None
        )
        self.populate_copy_combo(
            self.appearance_copy_combo, appearance_target
        )
        self.populate_copy_combo(self.header_copy_combo, header_target)
        self.update_copy_action_state(
            self.appearance_copy_combo,
            self.appearance_copy_button,
            self.settings_appearance_mode_stack,
        )
        self.update_copy_action_state(
            self.header_copy_combo,
            self.header_copy_button,
            self.settings_header_mode_stack,
        )

    def sync_profile_pages(self, profile):
        if profile not in APPEARANCE_MODES:
            return
        previous = self._suppress_auto_preview
        self._suppress_auto_preview = True
        try:
            for stack in (
                self.settings_appearance_mode_stack,
                self.settings_header_mode_stack,
            ):
                if (
                    stack is not None
                    and stack.get_visible_child_name() != profile
                ):
                    stack.set_visible_child_name(profile)
            self.refresh_copy_controls()
        finally:
            self._suppress_auto_preview = previous

    def sync_preview_controls(self):
        if (
            self.appearance_preview_revealer is None
            and self.header_preview_revealer is None
        ):
            return
        override = getattr(
            self.host, "appearance_profile_override", None
        )
        preview_active = override in APPEARANCE_MODES
        self._syncing_preview_controls = True
        try:
            if preview_active:
                label = APPEARANCE_PROFILE_LABELS[override]
                markup = (
                    "<b>Previewing: "
                    + GLib.markup_escape_text(label)
                    + "</b>\nClose Settings or hide the keyboard to return, "
                    "or press Return to current profile."
                )
                for revealer, widget_label in (
                    (
                        self.appearance_preview_revealer,
                        self.appearance_preview_label,
                    ),
                    (
                        self.header_preview_revealer,
                        self.header_preview_label,
                    ),
                ):
                    if widget_label is not None:
                        widget_label.set_markup(markup)
                    if revealer is not None:
                        revealer.set_reveal_child(True)
            else:
                for revealer in (
                    self.appearance_preview_revealer,
                    self.header_preview_revealer,
                ):
                    if revealer is not None:
                        revealer.set_reveal_child(False)
                if not self._suppress_auto_preview:
                    self.sync_profile_pages(
                        self.host.appearance_ui.active_mode()
                    )
            if self.settings_dialog is not None:
                self.settings_dialog.set_title(
                    f"Options for {APP_DISPLAY_NAME} — Preview: "
                    f"{APPEARANCE_PROFILE_LABELS[override]}"
                    if preview_active
                    else f"Options for {APP_DISPLAY_NAME}"
                )
        finally:
            self._syncing_preview_controls = False

    def on_preview_banner_response(self, bar, response):
        if self._syncing_preview_controls:
            return
        if response == self.PROFILE_PREVIEW_RETURN_RESPONSE:
            self.host.appearance_ui.end_preview(
                restore_mode=True,
                show=False,
            )
            self.sync_preview_controls()

    def on_appearance_copy_combo_changed(self, combo):
        self.update_copy_action_state(
            combo,
            self.appearance_copy_button,
            self.settings_appearance_mode_stack,
        )

    def on_header_copy_combo_changed(self, combo):
        self.update_copy_action_state(
            combo,
            self.header_copy_button,
            self.settings_header_mode_stack,
        )

    def on_appearance_mode_stack_changed(self, stack, pspec):
        self.on_profile_mode_stack_changed(stack)

    def on_header_mode_stack_changed(self, stack, pspec):
        self.on_profile_mode_stack_changed(stack)

    def on_profile_mode_stack_changed(self, stack):
        if self._suppress_auto_preview:
            return
        profile = stack.get_visible_child_name()
        if profile not in APPEARANCE_MODES:
            return
        other = (
            self.settings_header_mode_stack
            if stack is self.settings_appearance_mode_stack
            else self.settings_appearance_mode_stack
        )
        self._suppress_auto_preview = True
        try:
            if (
                other is not None
                and other.get_visible_child_name() != profile
            ):
                other.set_visible_child_name(profile)
            self.refresh_copy_controls()
        finally:
            self._suppress_auto_preview = False
        self.host.appearance_ui.preview_profile(profile)
        self.sync_preview_controls()

    def confirm_profile_copy(self, target_label, kind):
        dialog = Gtk.MessageDialog(
            transient_for=self.settings_dialog,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=f"Copy {kind} settings to {target_label}?",
        )
        dialog.set_default_response(Gtk.ResponseType.NO)
        dialog.format_secondary_text(
            f"The selected profile's {kind} settings will replace this "
            "profile's settings. The other settings of this profile are "
            "kept."
        )
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.YES

    def on_settings_appearance_copy_clicked(self, widget):
        stack = self.settings_appearance_mode_stack
        target = stack.get_visible_child_name() if stack is not None else None
        combo = self.appearance_copy_combo
        source = combo.get_active_id() if combo is not None else None
        if (
            target not in APPEARANCE_MODES
            or source is None
            or source == target
        ):
            return
        if not self.confirm_profile_copy(
            APPEARANCE_PROFILE_LABELS[target], "appearance"
        ):
            return
        self.host.appearance_ui.copy_appearance(source, target)

    def on_settings_header_copy_clicked(self, widget):
        stack = self.settings_header_mode_stack
        target = stack.get_visible_child_name() if stack is not None else None
        combo = self.header_copy_combo
        source = combo.get_active_id() if combo is not None else None
        if (
            target not in APPEARANCE_MODES
            or source is None
            or source == target
        ):
            return
        if not self.confirm_profile_copy(
            APPEARANCE_PROFILE_LABELS[target], "header"
        ):
            return
        self.host.appearance_ui.copy_header(source, target)

    def on_settings_key_repeat_interval_changed(self, widget):
        self.host.input.set_key_repeat_interval(widget.get_value())

    def on_settings_modifier_long_press_delay_changed(self, widget):
        self.host.input.set_modifier_long_press_delay(widget.get_value())

    def on_settings_lockscreen_height_changed(self, widget):
        self.host.set_lockscreen_height(widget.get_value())

    def on_settings_window_mode_changed(self, widget):
        mode = widget.get_active_id()
        if mode in WINDOW_MODES and mode != self.host.window_mode:
            self.host.appearance_ui.clear_profile_override(apply=False)
            self.host.window_mode = mode
            self.host.settings_io.save_settings()
            application = self.host.get_application()
            if application is not None and hasattr(
                application, "rebuild_normal_window"
            ):
                application.rebuild_normal_window()

    def on_settings_dock_height_changed(self, widget):
        height = self.host.settings_io.clamp_dock_height(
            widget.get_value()
        )
        if height == self.host.dock_height:
            return
        self.host.dock_height = height
        if self.host.panel_mode.is_docked:
            self.host.panel_mode.apply_dock_height()
        else:
            self.host.settings_io.save_settings()

    def on_settings_dock_resize_handle_height_changed(self, widget):
        if self._syncing_display_controls:
            return
        self.host.set_dock_resize_handle_height(widget.get_value())

    def on_settings_gnome_indicator_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.set_gnome_indicator_enabled(widget.get_active())

    def on_settings_dock_monitor_changed(self, widget):
        policy = widget.get_active_id()
        if policy in DOCK_MONITOR_POLICIES and policy != self.host.dock_monitor:
            self.host.dock_monitor = policy
            self.host.settings_io.save_settings()
            if self.host.panel_mode.is_docked:
                self.host.panel_mode.apply_dock_monitor_policy()

    def on_settings_header_height_changed(self, widget, mode):
        if self._syncing_header_controls:
            return
        self.host.header_ui.set_header_height(mode, widget.get_value())

    def on_settings_header_enabled_toggled(self, widget, mode):
        if self._syncing_header_controls:
            return
        if is_lockscreen_profile(mode):
            self.sync_header_controls()
            return
        self.host.header_ui.set_header_enabled(mode, widget.get_active())

    def on_settings_header_show_close_toggled(self, widget, mode):
        if self._syncing_header_controls:
            return
        if is_lockscreen_profile(mode):
            self.sync_header_controls()
            return
        self.host.header_ui.set_header_show_close(
            mode, widget.get_active()
        )

    def on_settings_header_title_toggled(self, widget, mode):
        if self._syncing_header_controls:
            return
        self.host.header_ui.set_header_title_visible(
            mode, widget.get_active()
        )

    def on_settings_header_title_text_changed(self, widget, mode):
        if self._syncing_header_controls:
            return
        self.host.header_ui.set_header_title_text(mode, widget.get_text())

    def sync_header_controls(self):
        if (
            not self.settings_header_height_spins
            and not self.settings_header_show_close_checks
            and not self.settings_header_enabled_checks
            and not self.settings_header_title_checks
            and not self.settings_header_title_entries
        ):
            return
        self._syncing_header_controls = True
        try:
            for mode, spin in self.settings_header_height_spins.items():
                value = self.host.header_ui.get_header_height(mode)
                if int(spin.get_value()) != value:
                    spin.set_value(value)
            for mode, check in (
                self.settings_header_show_close_checks.items()
            ):
                value = self.host.header_ui.get_header_show_close(mode)
                if check.get_active() != value:
                    check.set_active(value)
            for mode, check in (
                self.settings_header_enabled_checks.items()
            ):
                value = self.host.header_ui.get_header_enabled(mode)
                if check.get_active() != value:
                    check.set_active(value)
            for mode, check in self.settings_header_title_checks.items():
                value = self.host.header_ui.get_header_title_visible(mode)
                if check.get_active() != value:
                    check.set_active(value)
            for mode, entry in self.settings_header_title_entries.items():
                value = self.host.header_ui.get_header_title_text(mode)
                if entry.get_text() != value:
                    entry.set_text(value)
        finally:
            self._syncing_header_controls = False

    def refresh_header_editor(self):
        self._syncing_header_options = True
        try:
            for (mode, section), listbox in list(
                self.settings_header_item_lists.items()
            ):
                for child in list(listbox.get_children()):
                    listbox.remove(child)
                items = self.host.header_ui.get_header_items(mode, section)
                for index, item in enumerate(items):
                    listbox.add(
                        self.create_header_item_row(
                            mode, section, index, item, len(items)
                        )
                    )
                listbox.show_all()
                self.rebuild_header_add_menu(mode, section)
        finally:
            self._syncing_header_options = False
        for mode in self.settings_header_options_boxes:
            self.clear_header_options_panel(mode)

    def clear_header_options_panel(
        self, mode, hint="Select an item to edit its options."
    ):
        box = self.settings_header_options_boxes.get(mode)
        if box is None:
            return
        for child in list(box.get_children()):
            box.remove(child)
        for key in [
            key
            for key in self.settings_header_option_controls
            if key[0] == mode
        ]:
            del self.settings_header_option_controls[key]
        for key in [
            key
            for key in self.settings_header_alternative_editors
            if key[0] == mode
        ]:
            del self.settings_header_alternative_editors[key]
        if hint:
            label = Gtk.Label(label=hint, xalign=0)
            label.set_line_wrap(True)
            label.set_sensitive(False)
            box.pack_start(label, False, False, 0)
        box.show_all()

    def on_settings_header_item_selected(
        self, listbox, row, mode, section
    ):
        if self._syncing_header_options:
            return
        self._syncing_header_options = True
        try:
            for other in self.settings_header_item_lists.values():
                if other is not listbox:
                    other.unselect_all()
        finally:
            self._syncing_header_options = False
        if row is None:
            self.clear_header_options_panel(mode)
            return
        self.show_header_options(mode, section, row.get_index())

    def show_header_options(self, mode, section, index):
        items = self.host.header_ui.get_header_items(mode, section)
        if not 0 <= index < len(items):
            self.clear_header_options_panel(mode)
            return
        item = items[index]
        item_id = item.get("id", "")
        spec = HEADER_ITEM_REGISTRY.get(item_id, {})
        self.clear_header_options_panel(mode, hint=None)
        box = self.settings_header_options_boxes.get(mode)
        if box is None:
            return
        title = Gtk.Label(
            label=self._header_item_display_label(item_id, item), xalign=0
        )
        box.pack_start(title, False, False, 0)
        schema = spec.get("options", {})
        if not schema:
            hint = Gtk.Label(
                label="This item has no configurable options.", xalign=0
            )
            hint.set_line_wrap(True)
            hint.set_sensitive(False)
            box.pack_start(hint, False, False, 0)
            box.show_all()
            return
        for key, descriptor in schema.items():
            row = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=6
            )
            label = Gtk.Label(
                label=descriptor.get("label", key), xalign=0
            )
            if descriptor.get("type") == "key_list":
                label.set_valign(Gtk.Align.START)
            row.pack_start(label, False, False, 0)
            control = self.create_header_option_control(
                mode, section, index, key, descriptor, item
            )
            if control is not None:
                expand = descriptor.get("type") in ("str", "key_list")
                row.pack_start(control, expand, expand, 0)
                unit = descriptor.get("unit")
                if unit:
                    row.pack_start(Gtk.Label(label=unit), False, False, 0)
                self.settings_header_option_controls[(mode, key)] = control
            hint_text = descriptor.get("hint")
            if hint_text:
                row.set_tooltip_text(hint_text)
            box.pack_start(row, False, False, 0)
            if hint_text:
                hint_label = Gtk.Label(label=hint_text, xalign=0)
                hint_label.set_line_wrap(True)
                hint_label.set_sensitive(False)
                box.pack_start(hint_label, False, False, 0)
        box.show_all()

    def create_header_option_control(
        self, mode, section, index, key, descriptor, item
    ):
        option_type = descriptor.get("type")
        value = get_item_option(item, key)
        if option_type == "int":
            control = Gtk.SpinButton.new_with_range(
                descriptor.get("min", 0),
                descriptor.get("max", 100),
                descriptor.get("step", 1),
            )
            control.set_numeric(True)
            control.set_value(
                value
                if value is not None
                else descriptor.get("default", 0)
            )
            control.connect(
                "value-changed",
                self.on_settings_header_option_int_changed,
                mode,
                section,
                index,
                key,
            )
            return control
        if option_type == "bool":
            control = Gtk.CheckButton()
            control.set_active(bool(value))
            control.connect(
                "toggled",
                self.on_settings_header_option_bool_changed,
                mode,
                section,
                index,
                key,
            )
            return control
        if option_type == "choice":
            control = Gtk.ComboBoxText()
            labels = descriptor.get("choice_labels", {})
            for choice in descriptor.get("choices", ()):
                control.append(choice, labels.get(choice, choice))
            if value is not None:
                control.set_active_id(str(value))
            control.connect(
                "changed",
                self.on_settings_header_option_choice_changed,
                mode,
                section,
                index,
                key,
            )
            return control
        if option_type == "str":
            control = Gtk.Entry()
            control.set_hexpand(True)
            control.set_text(
                str(value)
                if value is not None
                else str(descriptor.get("default", ""))
            )
            control.connect(
                "changed",
                self.on_settings_header_option_str_changed,
                mode,
                section,
                index,
                key,
            )
            if key == "key":
                self.attach_header_key_completion(control)
            return control
        if option_type == "key_list":
            return self.create_header_alternatives_editor(
                mode, section, index, key, value or []
            )
        return None

    def get_header_key_suggestions(self):
        """Return ``(value, display)`` key suggestions for completions."""
        suggestions = {}

        def add(value, label=None):
            if not isinstance(value, str):
                return
            value = value.strip()
            if not value:
                return
            display = header_key_suggestion_display(value, label)
            existing = suggestions.get(value)
            if existing is None:
                suggestions[value] = display
            elif display != value and existing == value:
                suggestions[value] = display

        for token in DEFAULT_KEY_MAP:
            add(token)

        layouts = self.host.layouts
        labels = {}
        rows = []
        if layouts is not None:
            try:
                labels = layouts.get_active_key_labels() or {}
            except (AttributeError, TypeError, ValueError):
                labels = {}
            try:
                rows = layouts.get_active_key_rows() or []
            except (AttributeError, TypeError, ValueError):
                rows = []
        for row in rows:
            for token in row:
                if not isinstance(token, str):
                    continue
                add(token, labels.get(token))

        lookup = {}
        if layouts is not None:
            lookup = getattr(layouts, "layout_character_lookup", {}) or {}
        for char in lookup:
            add(char)
        return tuple(suggestions.items())

    def refresh_header_key_completion(self, entry):
        if entry is None:
            return
        completion = entry.get_completion()
        if completion is None:
            return
        store = completion.get_model()
        if store is None:
            return
        store.clear()
        for value, display in self.get_header_key_suggestions():
            store.append([value, display])

    def attach_header_key_completion(self, entry):
        store = Gtk.ListStore(str, str)
        completion = Gtk.EntryCompletion()
        completion.set_model(store)
        completion.set_text_column(1)
        completion.set_minimum_key_length(0)
        completion.set_popup_completion(True)
        completion.set_inline_selection(False)
        completion.set_inline_completion(False)
        completion.set_match_func(header_key_completion_match, None)
        completion.connect(
            "match-selected",
            self.on_header_key_completion_match_selected,
            entry,
        )
        entry.set_completion(completion)
        entry.connect(
            "focus-in-event", self.on_header_key_entry_focus_in
        )
        self.refresh_header_key_completion(entry)
        return completion

    def on_header_key_entry_focus_in(self, entry, event):
        self.refresh_header_key_completion(entry)
        return False

    def on_header_key_completion_match_selected(
        self, completion, model, tree_iter, entry
    ):
        value = model.get_value(tree_iter, 0)
        if not value:
            return False
        entry.set_text(value)
        entry.set_position(-1)
        return True

    def create_header_alternatives_editor(
        self, mode, section, index, key, alternatives
    ):
        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        container.set_hexpand(True)
        rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        container.pack_start(rows_box, False, False, 0)
        editor = {"rows_box": rows_box, "rows": []}
        self.settings_header_alternative_editors[(mode, key)] = editor
        for alternative in alternatives:
            if not isinstance(alternative, dict):
                continue
            self.append_header_alternative_row(
                editor,
                mode,
                section,
                index,
                key,
                alternative.get("key", ""),
                alternative.get("label", ""),
            )
        add_button = Gtk.Button(label="Add alternative")
        add_button.connect(
            "clicked",
            self.on_settings_header_alternative_add,
            mode,
            section,
            index,
            key,
            editor,
        )
        container.pack_start(add_button, False, False, 0)
        return container

    def append_header_alternative_row(
        self, editor, mode, section, index, key, key_value, label_value
    ):
        row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        key_entry = Gtk.Entry()
        key_entry.set_width_chars(8)
        key_entry.set_placeholder_text("Key")
        key_entry.set_text(str(key_value or ""))
        label_entry = Gtk.Entry()
        label_entry.set_hexpand(True)
        label_entry.set_placeholder_text("Label")
        label_entry.set_text(str(label_value or ""))
        remove_button = Gtk.Button(label="✕")
        remove_button.set_relief(Gtk.ReliefStyle.NONE)
        remove_button.set_tooltip_text("Remove alternative")
        row_data = {
            "box": row_box,
            "key_entry": key_entry,
            "label_entry": label_entry,
        }
        editor["rows"].append(row_data)
        row_box.pack_start(key_entry, False, False, 0)
        row_box.pack_start(label_entry, True, True, 0)
        row_box.pack_start(remove_button, False, False, 0)
        key_entry.connect(
            "changed",
            self.on_settings_header_alternative_changed,
            editor,
            mode,
            section,
            index,
            key,
        )
        self.attach_header_key_completion(key_entry)
        label_entry.connect(
            "changed",
            self.on_settings_header_alternative_changed,
            editor,
            mode,
            section,
            index,
            key,
        )
        remove_button.connect(
            "clicked",
            self.on_settings_header_alternative_remove,
            editor,
            row_data,
            mode,
            section,
            index,
            key,
        )
        editor["rows_box"].pack_start(row_box, False, False, 0)

    def on_settings_header_alternative_add(
        self, widget, mode, section, index, key, editor
    ):
        self.append_header_alternative_row(
            editor, mode, section, index, key, "", ""
        )
        editor["rows_box"].show_all()

    def on_settings_header_alternative_remove(
        self, widget, editor, row_data, mode, section, index, key
    ):
        if row_data in editor["rows"]:
            editor["rows"].remove(row_data)
        parent = row_data["box"].get_parent()
        if parent is not None:
            parent.remove(row_data["box"])
        self.save_header_alternatives(
            editor, mode, section, index, key
        )

    def on_settings_header_alternative_changed(
        self, widget, editor, mode, section, index, key
    ):
        self.save_header_alternatives(
            editor, mode, section, index, key
        )

    def save_header_alternatives(
        self, editor, mode, section, index, key
    ):
        alternatives = []
        for row_data in editor["rows"]:
            key_text = row_data["key_entry"].get_text().strip()
            if not key_text:
                continue
            label_text = row_data["label_entry"].get_text().strip()
            entry = {"key": key_text}
            if label_text:
                entry["label"] = label_text
            alternatives.append(entry)
        self.host.header_ui.set_header_item_option(
            mode, section, index, key, alternatives
        )

    def on_settings_header_option_int_changed(
        self, widget, mode, section, index, key
    ):
        self.host.header_ui.set_header_item_option(
            mode, section, index, key, widget.get_value()
        )

    def on_settings_header_option_bool_changed(
        self, widget, mode, section, index, key
    ):
        self.host.header_ui.set_header_item_option(
            mode, section, index, key, widget.get_active()
        )

    def on_settings_header_option_choice_changed(
        self, widget, mode, section, index, key
    ):
        value = widget.get_active_id()
        if value is not None:
            self.host.header_ui.set_header_item_option(
                mode, section, index, key, value
            )

    def on_settings_header_option_str_changed(
        self, widget, mode, section, index, key
    ):
        self.host.header_ui.set_header_item_option(
            mode, section, index, key, widget.get_text()
        )

    def rebuild_header_add_menu(self, mode, section):
        add_button = self.settings_header_add_buttons.get((mode, section))
        if add_button is None:
            return
        present_ids = set()
        for other_section in HEADER_SECTIONS:
            for item in self.host.header_ui.get_header_items(
                mode, other_section
            ):
                present_ids.add(item.get("id"))
        menu = Gtk.Menu()
        previous_multiple = None
        for item_id, spec in HEADER_ITEM_REGISTRY.items():
            if section not in spec["sections"]:
                continue
            multiple = bool(spec.get("allow_multiple", False))
            if previous_multiple is not None and multiple != previous_multiple:
                menu.append(Gtk.SeparatorMenuItem())
            previous_multiple = multiple
            menu_item = Gtk.MenuItem(label=spec.get("label", item_id))
            description = spec.get("description")
            if description:
                menu_item.set_tooltip_text(description)
            if not multiple and item_id in present_ids:
                menu_item.set_sensitive(False)
            if (
                is_lockscreen_profile(mode)
                and not header_item_lockscreen_allowed(item_id)
            ):
                menu_item.set_sensitive(False)
                menu_item.set_tooltip_text(
                    "Not available on the lock screen."
                )
            menu_item.connect(
                "activate",
                self.on_settings_header_item_add,
                mode,
                section,
                item_id,
            )
            menu.append(menu_item)
        menu.show_all()
        add_button.set_popup(menu)

    def on_settings_header_item_add(self, widget, mode, section, item_id):
        self.host.header_ui.add_header_item(mode, section, item_id)
        self.refresh_header_editor()

    def on_settings_header_item_up(self, widget, mode, section, index):
        self.host.header_ui.move_header_item(mode, section, index, -1)
        self.refresh_header_editor()

    def on_settings_header_item_down(self, widget, mode, section, index):
        self.host.header_ui.move_header_item(mode, section, index, 1)
        self.refresh_header_editor()

    def on_settings_header_item_move_side(self, widget, mode, section, index):
        self.host.header_ui.move_header_item_to_other_side(
            mode, section, index
        )
        self.refresh_header_editor()

    def on_settings_header_item_remove(self, widget, mode, section, index):
        self.host.header_ui.remove_header_item(mode, section, index)
        self.refresh_header_editor()

    def create_modifier_action_combo(self, gesture):
        combo = Gtk.ComboBoxText()
        for action in MODIFIER_ACTIONS:
            combo.append(action, MODIFIER_ACTION_LABELS[action])
        combo.set_active_id(self.host.input.get_modifier_action(gesture))
        combo.connect("changed", self.on_modifier_action_changed, gesture)
        return combo

    def on_modifier_action_changed(self, combo, gesture):
        action = combo.get_active_id()
        if action is not None:
            self.host.input.set_modifier_action(gesture, action)

    def sync_modifier_action_controls(self):
        for gesture, combo in self.settings_modifier_action_combos.items():
            action = self.host.input.get_modifier_action(gesture)
            if combo.get_active_id() != action:
                combo.set_active_id(action)
        if self.settings_modifier_long_press_delay is not None:
            if int(self.settings_modifier_long_press_delay.get_value()) != (
                self.host.modifier_long_press_delay_ms
            ):
                self.settings_modifier_long_press_delay.set_value(
                    self.host.modifier_long_press_delay_ms
                )

    def create_orientation_layout_combo(self, orientation):
        combo = Gtk.ComboBoxText()
        combo.connect(
            "changed", self.on_settings_orientation_layout_changed, orientation
        )
        self.populate_orientation_layout_combo(combo, orientation)
        return combo

    def populate_orientation_layout_combo(self, combo, orientation):
        if combo is None:
            return
        self._syncing_layout_items = True
        try:
            combo.remove_all()
            choices = self.host.layouts.get_layout_choices_for_language(
                self.host.language
            )
            if not choices:
                choices = self.host.layouts.keyboard_layout_choices
            for layout_key, layout_name in choices:
                combo.append(layout_key, layout_name)

            language_preferences = self.host.layout_preferences.get(
                self.host.language, {}
            )
            target = language_preferences.get(orientation)
            if target not in self.host.layouts.keyboard_layouts:
                target = self.host.layouts.resolve_layout_for_orientation(
                    self.host.language, orientation
                )
            combo.set_active_id(target)
        finally:
            self._syncing_layout_items = False

    def on_settings_orientation_layout_changed(self, widget, orientation):
        if self._syncing_layout_items:
            return
        layout_key = widget.get_active_id()
        if layout_key is None:
            return

        metadata = self.host.layouts.keyboard_layouts[layout_key]
        language = metadata.get("language", self.host.language)
        self.host.language = language
        self.host.layout_preferences.setdefault(language, {})[orientation] = layout_key
        if orientation == self.host.layouts.current_orientation:
            self.host.layouts._apply_layout(layout_key)
        else:
            self.host.settings_io.save_settings()
        self.refresh_settings_comboboxes()
        self.host.layouts.refresh_header_layout_selector()

    def on_settings_language_changed(self, widget):
        if self._syncing_layout_items:
            return
        lang_id = widget.get_active_id()
        if lang_id is None:
            return
        if lang_id == "auto":
            self.host.auto_layout = True
            self.host.language_detector._detect_and_apply_language()
            self.host.settings_io.save_settings()
        else:
            self.host.auto_layout = False
            self.host.layouts.apply_language(lang_id)
        self.refresh_settings_comboboxes()

    def refresh_settings_comboboxes(self):
        if self.language_combo is None:
            return
        self.populate_language_combo(self.language_combo)
        self.populate_orientation_layout_combo(
            self.portrait_layout_combo, ORIENTATION_PORTRAIT
        )
        self.populate_orientation_layout_combo(
            self.landscape_layout_combo, ORIENTATION_LANDSCAPE
        )
        if self.settings_generated_arrangement_combo is not None:
            arrangement = normalize_arrangement(
                getattr(
                    self.host,
                    "xkb_arrangement",
                    DEFAULT_ARRANGEMENT,
                )
            )
            if (
                self.settings_generated_arrangement_combo.get_active_id()
                != arrangement
            ):
                self.settings_generated_arrangement_combo.set_active_id(
                    arrangement
                )
        self.refresh_row_visibility_controls()

    def populate_language_combo(self, combo):
        self._syncing_layout_items = True
        try:
            combo.remove_all()
            combo.append("auto", "Automatic (Follow System)")
            language_ids = {}
            for layout_id, layout in self.host.layouts.keyboard_layouts.items():
                language_id = layout.get("language", layout_id)
                metadata = self.host.layouts.language_metadata.get(
                    language_id, {}
                )
                language_ids.setdefault(
                    language_id,
                    metadata.get("label")
                    or layout.get("label", language_id),
                )
            for language_id in (
                self.host.language_detector.get_available_languages()
            ):
                metadata = self.host.layouts.language_metadata.get(
                    language_id, {}
                )
                language_ids.setdefault(
                    language_id, metadata.get("label", language_id)
                )
            for language_id, language_name in sorted(
                language_ids.items(), key=lambda item: item[1].lower()
            ):
                combo.append(language_id, language_name)
            combo.set_active_id(
                "auto" if self.host.auto_layout else self.host.language
            )
        finally:
            self._syncing_layout_items = False

    def on_settings_generated_arrangement_changed(self, widget):
        arrangement_id = widget.get_active_id()
        if arrangement_id is None:
            return
        arrangement = normalize_arrangement(arrangement_id)
        if arrangement == self.host.xkb_arrangement:
            return
        self.host.xkb_arrangement = arrangement
        self.host.settings_io.save_settings()

    def on_settings_regenerate_xkb_clicked(self, widget):
        status = self.settings_generated_layout_status
        styles = tuple(
            style
            for style, check in self.settings_generated_layout_checks.items()
            if check.get_active()
        )
        if not styles:
            if status is not None:
                status.set_text(
                    "Select at least one layout variant to regenerate."
                )
            return
        combo = self.settings_generated_arrangement_combo
        arrangement = normalize_arrangement(
            combo.get_active_id()
            if combo is not None
            else getattr(
                self.host, "xkb_arrangement", DEFAULT_ARRANGEMENT
            )
        )
        if not self.confirm_regenerate_xkb_layouts(styles, arrangement):
            if status is not None:
                status.set_text("Layout regeneration cancelled.")
            return
        try:
            options, model = self.host.language_detector.read_xkb_config()
            message = self.host.layouts.regenerate_current_language(
                styles=styles,
                options=options,
                model=model,
                arrangement=arrangement,
            )
        except Exception as exc:
            logger.debug(
                "Recovered from error in "
                "SettingsDialogController.on_settings_regenerate_xkb_clicked",
                exc_info=True,
            )
            message = f"Could not regenerate layouts: {exc}"
        if status is not None:
            status.set_text(message)
        self.refresh_settings_comboboxes()

    def confirm_regenerate_xkb_layouts(self, styles, arrangement=None):
        labels = dict(STYLES)
        selected = ", ".join(labels.get(style, style) for style in styles)
        arrangement = normalize_arrangement(
            arrangement
            if arrangement is not None
            else getattr(
                self.host, "xkb_arrangement", DEFAULT_ARRANGEMENT
            )
        )
        arrangement_label = dict(ARRANGEMENTS).get(
            arrangement, arrangement
        )
        language = self.host.layouts.language_label()
        dialog = Gtk.MessageDialog(
            transient_for=self.settings_dialog,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text="Overwrite generated layouts?",
        )
        dialog.add_buttons(
            "Cancel",
            Gtk.ResponseType.CANCEL,
            "Regenerate",
            Gtk.ResponseType.OK,
        )
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.format_secondary_text(
            f"The selected generated layouts for {language} will be "
            f"overwritten with {arrangement_label} geometry: {selected}. "
            "Any manual changes made to those files will be lost. Built-in "
            "layouts are not affected."
        )
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.OK

    def refresh_row_visibility_controls(self):
        if self.settings_row_visibility_box is None:
            return

        self._syncing_row_visibility = True
        try:
            for child in self.settings_row_visibility_box.get_children():
                self.settings_row_visibility_box.remove(child)
            self.settings_row_visibility_checks = {}

            options = self.host.layouts.get_row_visibility_options()
            if not options:
                hint = Gtk.Label(
                    label="No rows in the active layout can be hidden."
                )
                hint.set_xalign(0)
                hint.set_line_wrap(True)
                hint.set_sensitive(False)
                self.settings_row_visibility_box.pack_start(
                    hint, False, False, 0
                )
            else:
                for option in options:
                    check = Gtk.CheckButton(label=option["label"])
                    check.set_active(option["hidden"])
                    check.connect(
                        "toggled",
                        self.on_settings_row_visibility_toggled,
                        option["id"],
                    )
                    self.settings_row_visibility_box.pack_start(
                        check, False, False, 0
                    )
                    self.settings_row_visibility_checks[option["id"]] = check

            self.settings_row_visibility_box.show_all()
        finally:
            self._syncing_row_visibility = False

    def on_settings_about_clicked(self, widget):
        self.host.tray.on_tray_about(widget)

    def on_settings_report_bugs_clicked(self, widget):
        self.host.tray.on_report_bugs()

    def on_settings_quit_clicked(self, widget):
        self.host.tray.on_tray_quit(widget)

    def sync_gesture_controls(self):
        prediction_enabled = self._prediction_enabled()
        check = self.settings_gesture_check
        if check is not None:
            effective_enabled = (
                prediction_enabled and self.host.input.gesture_enabled
            )
            if check.get_active() != effective_enabled:
                self._syncing_display_controls = True
                try:
                    check.set_active(effective_enabled)
                finally:
                    self._syncing_display_controls = False
            check.set_sensitive(prediction_enabled)
            if prediction_enabled:
                check.set_tooltip_text(
                    "Swipe across the keyboard to type words."
                )
            else:
                check.set_tooltip_text(
                    "Enable Text Prediction to use Touch Typing."
                )
        combo = self.settings_gesture_algorithm_combo
        if (
            combo is not None
            and combo.get_active_id() != self.host.input.gesture_algorithm_id
        ):
            self._syncing_display_controls = True
            try:
                combo.set_active_id(self.host.input.gesture_algorithm_id)
            finally:
                self._syncing_display_controls = False
        self.update_gesture_algorithm_controls()
        self.host.tray.sync_tray_items()

    def sync_visual_feedback_controls(self):
        self.update_visual_feedback_availability()
        if self.settings_visual_feedback_check is not None:
            if (
                self.settings_visual_feedback_check.get_active()
                != self.host.input.gesture_visual_feedback_enabled
            ):
                self.settings_visual_feedback_check.set_active(
                    self.host.input.gesture_visual_feedback_enabled
                )
        self.host.tray.sync_tray_items()

    def sync_appearance_controls(self):
        if not self.appearance_theme_combos:
            return
        self._syncing_display_controls = True
        try:
            for mode in APPEARANCE_MODES:
                visual = self.host.appearance_ui.get_visual(mode)
                theme_combo = self.appearance_theme_combos.get(mode)
                if theme_combo is not None:
                    self._populate_theme_combo(
                        theme_combo, visual["theme"]
                    )
                adjustment = self.appearance_opacity_adjustments.get(mode)
                if adjustment is not None:
                    value = float(visual["opacity"])
                    if abs(adjustment.get_value() - value) > 1e-6:
                        adjustment.set_value(value)
                altgr_check = self.appearance_altgr_checks.get(mode)
                if altgr_check is not None:
                    if altgr_check.get_active() != visual["show_altgr_values"]:
                        altgr_check.set_active(visual["show_altgr_values"])
                shifted_combo = self.appearance_shifted_combos.get(mode)
                if shifted_combo is not None:
                    if (
                        shifted_combo.get_active_id()
                        != visual["show_shifted_values"]
                    ):
                        shifted_combo.set_active_id(
                            visual["show_shifted_values"]
                        )
                font_button = self.appearance_font_buttons.get(mode)
                if font_button is not None:
                    expected = visual["key_font_family"] or (
                        self._widget_default_font_family(font_button)
                    )
                    if (
                        expected
                        and self._font_family_from_button(font_button)
                        != expected
                    ):
                        font_button.set_font(expected)
        finally:
            self._syncing_display_controls = False

    def sync_prediction_controls(self) -> None:
        check = self.settings_prediction_check
        if check is None:
            return
        enabled = self._prediction_enabled()
        if check.get_active() == enabled:
            return
        self._syncing_display_controls = True
        try:
            check.set_active(enabled)
        finally:
            self._syncing_display_controls = False

    def sync_auto_visibility_controls(self) -> None:
        check = self.settings_auto_visibility_check
        if (
            check is not None
            and check.get_active() != self.host.auto_visibility_enabled
        ):
            self._syncing_display_controls = True
            try:
                check.set_active(self.host.auto_visibility_enabled)
            finally:
                self._syncing_display_controls = False
        self.update_auto_visibility_sensitivity()

    def sync_layout_lock_check(self) -> None:
        check = self.settings_layout_lock_check
        if check is not None and check.get_active() != self.host.layout_lock:
            check.set_active(self.host.layout_lock)

    def sync_tray_icon_check(self) -> None:
        check = self.settings_tray_icon_check
        if (
            check is not None
            and check.get_active() != self.host.tray_icon_enabled
        ):
            check.set_active(self.host.tray_icon_enabled)

    def get_dialog_parent(self) -> Any:
        return self.settings_dialog

    def sync_display_controls(self):
        self._syncing_display_controls = True
        try:
            if self.settings_prediction_check is not None:
                if (
                    self.settings_prediction_check.get_active()
                    != self._prediction_enabled()
                ):
                    self.settings_prediction_check.set_active(
                        self._prediction_enabled()
                    )
            if self.settings_auto_visibility_check is not None:
                if (
                    self.settings_auto_visibility_check.get_active()
                    != self.host.auto_visibility_enabled
                ):
                    self.settings_auto_visibility_check.set_active(
                        self.host.auto_visibility_enabled
                    )
            if self.settings_auto_show_check is not None:
                if (
                    self.settings_auto_show_check.get_active()
                    != self.host.auto_show_on_focus
                ):
                    self.settings_auto_show_check.set_active(
                        self.host.auto_show_on_focus
                    )
            if self.settings_auto_hide_check is not None:
                if (
                    self.settings_auto_hide_check.get_active()
                    != self.host.auto_hide_enabled
                ):
                    self.settings_auto_hide_check.set_active(
                        self.host.auto_hide_enabled
                    )
            self.update_auto_visibility_sensitivity()
            if self.settings_lockscreen_height is not None:
                if int(self.settings_lockscreen_height.get_value()) != (
                    self.host.lockscreen_height
                ):
                    self.settings_lockscreen_height.set_value(
                        self.host.lockscreen_height
                    )
            if self.settings_gnome_indicator_check is not None:
                expected = bool(self.host.gnome_indicator_enabled)
                if (
                    self.settings_gnome_indicator_check.get_active()
                    != expected
                ):
                    self.settings_gnome_indicator_check.set_active(expected)
            self.update_gnome_indicator_sensitivity()
            if self.settings_window_mode_combo is not None:
                if (
                    self.settings_window_mode_combo.get_active_id()
                    != self.host.window_mode
                ):
                    self.settings_window_mode_combo.set_active_id(
                        self.host.window_mode
                    )
            if self.settings_dock_height is not None:
                if int(self.settings_dock_height.get_value()) != (
                    self.host.dock_height
                ):
                    self.settings_dock_height.set_value(self.host.dock_height)
            if self.settings_dock_resize_handle_height is not None:
                if int(self.settings_dock_resize_handle_height.get_value()) != (
                    self.host.dock_resize_handle_height
                ):
                    self.settings_dock_resize_handle_height.set_value(
                        self.host.dock_resize_handle_height
                    )
            if self.settings_dock_monitor_combo is not None:
                if (
                    self.settings_dock_monitor_combo.get_active_id()
                    != self.host.dock_monitor
                ):
                    self.settings_dock_monitor_combo.set_active_id(
                        self.host.dock_monitor
                    )
        finally:
            self._syncing_display_controls = False
        self.sync_appearance_controls()

    def sync_hold_controls(self):
        self._syncing_hold_controls = True
        try:
            self.host.header_ui.update_key_repeat_button_appearance()
            if self.settings_key_repeat_check is not None:
                if (
                    self.settings_key_repeat_check.get_active()
                    != self.host.key_repeat_enabled
                ):
                    self.settings_key_repeat_check.set_active(
                        self.host.key_repeat_enabled
                    )
            target = self.settings_hold_priority_buttons.get(
                self.host.hold_priority
            )
            if target is not None and not target.get_active():
                target.set_active(True)
            if self.settings_alternatives_check is not None:
                if (
                    self.settings_alternatives_check.get_active()
                    != self.host.alternatives_enabled
                ):
                    self.settings_alternatives_check.set_active(
                        self.host.alternatives_enabled
                    )
            if self.settings_key_repeat_interval is not None:
                if int(self.settings_key_repeat_interval.get_value()) != (
                    self.host.key_repeat_interval_ms
                ):
                    self.settings_key_repeat_interval.set_value(
                        self.host.key_repeat_interval_ms
                    )
        finally:
            self._syncing_hold_controls = False
        self.host.tray.sync_tray_items()
