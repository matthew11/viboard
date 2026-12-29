"""Settings dialog header page builder."""

from __future__ import annotations

from ...constants import APP_DISPLAY_NAME
from ...gtk import Gtk, Pango
from ...keymaps import DEFAULT_KEY_MAP
from ..appearance import is_lockscreen_profile
from ..header_layout import (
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
from .common import APPEARANCE_PROFILE_PAGES


class HeaderPageMixin:
    """Page-building methods for the settings dialog."""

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
