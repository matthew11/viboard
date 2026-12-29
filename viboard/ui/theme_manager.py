"""Theme library manager and theme editor dialogs."""
import copy
import logging
import re

from ..gtk import Gdk, Gtk
from ..styles import all_styles, get_style
from .theme_library import DEFAULT_THEME_ID, ThemeLibraryError

logger = logging.getLogger(__name__)

_COLOR_RE = re.compile(r"^\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*$")


def _parse_rgb_text(value):
    match = _COLOR_RE.match(str(value))
    if not match:
        return (0, 0, 0)
    parts = [max(0, min(255, int(part))) for part in match.groups()]
    return tuple(parts)


def _rgb_to_rgba(rgb):
    rgba = Gdk.RGBA()
    rgba.red = rgb[0] / 255.0
    rgba.green = rgb[1] / 255.0
    rgba.blue = rgb[2] / 255.0
    rgba.alpha = 1.0
    return rgba


class ThemeEditorDialog:
    """Create or edit a user theme using its style's parameter schema."""

    def __init__(
        self,
        library,
        theme=None,
        on_saved=None,
        parent=None,
        host=None,
    ):
        self.library = library
        self.theme = theme
        self.on_saved = on_saved
        self.host = host
        self._suppress_preview = False
        self._preview_active = False
        self._destroyed = False
        self._params = (
            copy.deepcopy(theme.params)
            if theme is not None
            else {}
        )
        self._default_style = (
            theme.style
            if theme is not None
            else ("enhanced" if get_style("enhanced") else "onboard")
        )
        self._param_widgets = {}
        self.dialog = Gtk.Dialog(
            title="Edit theme" if theme is not None else "New theme",
            transient_for=parent,
            modal=False,
        )
        self.dialog.set_default_size(360, -1)
        self.dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.dialog.add_button("Save", Gtk.ResponseType.OK)
        self.dialog.set_default_response(Gtk.ResponseType.OK)

        content = self.dialog.get_content_area()
        content.set_border_width(12)
        content.set_spacing(8)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        content.pack_start(grid, True, True, 0)

        name_label = Gtk.Label(label="Name", xalign=0)
        self.name_entry = Gtk.Entry()
        self.name_entry.set_activates_default(True)
        if theme is not None:
            self.name_entry.set_text(theme.name)
        grid.attach(name_label, 0, 0, 1, 1)
        grid.attach(self.name_entry, 1, 0, 1, 1)

        self.style_combo = Gtk.ComboBoxText()
        for style in all_styles():
            self.style_combo.append(style.id, style.name)
        self.style_combo.set_active_id(self._default_style)
        self.style_combo.connect("changed", self.on_style_changed)
        grid.attach(Gtk.Label(label="Style", xalign=0), 0, 1, 1, 1)
        grid.attach(self.style_combo, 1, 1, 1, 1)

        self.params_box = Gtk.Grid(column_spacing=8, row_spacing=8)
        grid.attach(self.params_box, 0, 2, 2, 1)

        self.error_label = Gtk.Label(xalign=0)
        self.error_label.set_line_wrap(True)
        content.pack_start(self.error_label, False, False, 0)
        self.dialog.connect("response", self.on_response)
        self.dialog.connect("destroy", self._on_destroy)
        self._rebuild_params(use_defaults=False)
        self.dialog.show_all()

    def present(self):
        if self.dialog is not None and not self._destroyed:
            self.dialog.present()

    def close(self):
        if self.dialog is not None and not self._destroyed:
            self.dialog.destroy()

    def on_style_changed(self, widget):
        self._rebuild_params(use_defaults=True)

    def _rebuild_params(self, use_defaults):
        self._suppress_preview = True
        try:
            for child in list(self.params_box.get_children()):
                self.params_box.remove(child)
            self._param_widgets = {}
            style_id = self.style_combo.get_active_id()
            style = get_style(style_id)
            if style is None:
                return
            if use_defaults:
                self._params = dict(style.default_params)
            for row, spec in enumerate(style.params_schema):
                label = Gtk.Label(label=spec.label, xalign=0)
                widget = self._create_widget(spec)
                if spec.help:
                    label.set_tooltip_text(spec.help)
                    widget.set_tooltip_text(spec.help)
                self._param_widgets[spec.key] = (spec, widget)
                self.params_box.attach(label, 0, row, 1, 1)
                self.params_box.attach(widget, 1, row, 1, 1)
            self.params_box.show_all()
        finally:
            self._suppress_preview = False
        self._preview_current()

    def _connect_preview_signal(self, widget, signal_name):
        widget.connect(signal_name, self._on_parameter_changed)

    def _on_parameter_changed(self, *args):
        self._preview_current()

    def _preview_current(self):
        if (
            self._suppress_preview
            or self._destroyed
            or self.host is None
        ):
            return
        style_id = self.style_combo.get_active_id()
        if get_style(style_id) is None:
            return
        try:
            params = self._collect_params()
        except Exception:
            logger.debug("Recovered from error in ThemeEditorDialog._preview_current", exc_info=True)
            return
        self.host.theme.preview_theme(style_id, params)
        self._preview_active = True

    def _clear_preview(self):
        if self.host is not None and self._preview_active:
            self.host.theme.clear_preview()
        self._preview_active = False

    def _on_destroy(self, _widget):
        self._destroyed = True
        self._clear_preview()
        self.dialog = None

    def _create_widget(self, spec):
        value = self._params.get(spec.key, spec.default)
        if spec.kind == "color":
            button = Gtk.ColorButton()
            button.set_use_alpha(False)
            button.set_rgba(_rgb_to_rgba(_parse_rgb_text(value)))
            self._connect_preview_signal(button, "color-set")
            return button
        if spec.kind == "bool":
            check = Gtk.CheckButton()
            check.set_active(bool(value))
            self._connect_preview_signal(check, "toggled")
            return check
        if spec.kind == "choice":
            combo = Gtk.ComboBoxText()
            for choice_id, choice_label in spec.choices:
                combo.append(choice_id, choice_label)
            combo.set_active_id(str(value))
            self._connect_preview_signal(combo, "changed")
            return combo
        if spec.kind == "number":
            adjustment = Gtk.Adjustment(
                value=float(value),
                lower=spec.minimum if spec.minimum is not None else -1e9,
                upper=spec.maximum if spec.maximum is not None else 1e9,
                step_increment=spec.step if spec.step is not None else 1,
            )
            spin = Gtk.SpinButton.new(adjustment, 0, 2)
            self._connect_preview_signal(spin, "value-changed")
            return spin
        entry = Gtk.Entry()
        entry.set_text(str(value))
        self._connect_preview_signal(entry, "changed")
        return entry

    def _collect_params(self):
        style = get_style(self.style_combo.get_active_id())
        params = copy.deepcopy(self._params)
        for key, (spec, widget) in self._param_widgets.items():
            if spec.kind == "color":
                rgba = widget.get_rgba()
                params[key] = ",".join(
                    str(int(round(channel * 255)))
                    for channel in (rgba.red, rgba.green, rgba.blue)
                )
            elif spec.kind == "bool":
                params[key] = widget.get_active()
            elif spec.kind == "choice":
                params[key] = widget.get_active_id() or spec.default
            elif spec.kind == "number":
                params[key] = widget.get_value()
            else:
                params[key] = widget.get_text()
        return style.normalize_params(params)

    def on_response(self, dialog, response):
        if response != Gtk.ResponseType.OK:
            dialog.destroy()
            return
        try:
            params = self._collect_params()
            if self.theme is None:
                theme = self.library.create_theme(
                    self.name_entry.get_text(),
                    self.style_combo.get_active_id(),
                    params,
                )
            else:
                theme = self.library.update_theme(
                    self.theme.id,
                    name=self.name_entry.get_text(),
                    style=self.style_combo.get_active_id(),
                    params=params,
                )
        except ThemeLibraryError as exc:
            self.error_label.set_text(str(exc))
            return
        self._clear_preview()
        if self.on_saved is not None:
            self.on_saved(theme)
        dialog.destroy()


class ThemeManagerDialog:
    """Manage the user's theme library and selector list."""

    def __init__(self, host, settings_ui=None, on_changed=None):
        self.host = host
        self.library = host.theme_library
        self.settings_ui = settings_ui
        self.on_changed = on_changed
        self._refreshing = False
        self.editor = None
        self.preview_buttons = {}
        self._display_order = []
        self._preview_original_theme_id = None
        self._preview_theme_id = None
        parent = getattr(settings_ui, "settings_dialog", None)
        self.dialog = Gtk.Dialog(
            title="Themes",
            transient_for=parent,
            modal=False,
        )
        self.dialog.set_default_size(500, 420)
        self.dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        self.dialog.connect("response", self.on_response)
        self.dialog.connect("destroy", self.on_destroy)

        content = self.dialog.get_content_area()
        content.set_border_width(12)
        content.set_spacing(8)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        top.pack_start(Gtk.Label(label="Theme", xalign=0), False, False, 0)
        self.theme_combo = Gtk.ComboBoxText()
        self.theme_combo.connect("changed", self.on_selection_changed)
        top.pack_start(self.theme_combo, True, True, 0)
        content.pack_start(top, False, False, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.new_button = Gtk.Button(label="New")
        self.new_button.connect("clicked", self.on_new_clicked)
        self.copy_button = Gtk.Button(label="Duplicate")
        self.copy_button.connect("clicked", self.on_copy_clicked)
        self.edit_button = Gtk.Button(label="Edit")
        self.edit_button.connect("clicked", self.on_edit_clicked)
        self.delete_button = Gtk.Button(label="Delete")
        self.delete_button.connect("clicked", self.on_delete_clicked)
        for button in (
            self.new_button,
            self.copy_button,
            self.edit_button,
            self.delete_button,
        ):
            actions.pack_start(button, False, False, 0)
        content.pack_start(actions, False, False, 0)

        selector_label = Gtk.Label(
            label="Shown in the theme selector (use arrows to reorder)",
            xalign=0,
        )
        content.pack_start(selector_label, False, False, 0)
        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC
        )
        scrolled.set_min_content_height(220)
        scrolled.add(self.list_box)
        content.pack_start(scrolled, True, True, 0)

        self.status_label = Gtk.Label(xalign=0)
        self.status_label.set_line_wrap(True)
        content.pack_start(self.status_label, False, False, 0)
        self.refresh()
        self.dialog.show_all()

    def present(self):
        self.dialog.present()

    def restore_preview(self):
        """Restore the profile theme that was active before previewing."""
        original = self._preview_original_theme_id
        preview_id = self._preview_theme_id
        self._preview_original_theme_id = None
        self._preview_theme_id = None
        if preview_id is None:
            return
        if getattr(self.host, "theme_id", None) != preview_id:
            return
        if self.library.get(original) is None:
            original = DEFAULT_THEME_ID
        if self.library.get(original) is None:
            return
        self.host.theme_id = original
        self.host.theme.apply_css()
        header_ui = getattr(self.host, "header_ui", None)
        if header_ui is not None:
            header_ui.refresh_theme_selector()

    def preview_theme(self, theme_id):
        """Temporarily render *theme_id* without changing any profile."""
        theme = self.library.get(theme_id)
        if theme is None:
            return False
        current = getattr(self.host, "theme_id", None)
        if (
            self._preview_theme_id is None
            or current != self._preview_theme_id
        ):
            self._preview_original_theme_id = current
        self._preview_theme_id = theme_id
        self.host.theme_id = theme_id
        self.host.theme.apply_css()
        header_ui = getattr(self.host, "header_ui", None)
        if header_ui is not None:
            header_ui.refresh_theme_selector()
        self.status_label.set_text(f"Previewing: {theme.name}")
        return True

    def on_destroy(self, widget):
        editor = getattr(self, "editor", None)
        if editor is not None:
            editor.close()
        self.restore_preview()
        if getattr(self.settings_ui, "theme_manager_dialog", None) is self:
            self.settings_ui.theme_manager_dialog = None

    def on_response(self, dialog, response):
        self.restore_preview()
        dialog.destroy()

    def _ordered_ids(self):
        selector = self.library.selector_ids()
        known = {theme.id for theme in self.library.all_themes()}
        # Keep rows stable while the dialog is open: toggling a checkbox must
        # not move the row to the bottom of the list. Newly created themes are
        # appended at the end.
        ids = [
            theme_id
            for theme_id in self._display_order
            if theme_id in known
        ]
        for theme_id in [*selector, *[
            theme.id for theme in self.library.all_themes()
        ]]:
            if theme_id in known and theme_id not in ids:
                ids.append(theme_id)
        self._display_order = ids
        return ids, selector

    def refresh(self):
        self._refreshing = True
        try:
            selected_id = self.theme_combo.get_active_id()
            self.theme_combo.remove_all()
            ids, selector = self._ordered_ids()
            for theme_id in ids:
                theme = self.library.get(theme_id)
                if theme is None:
                    continue
                label = theme.name
                if self.library.is_override(theme_id):
                    label += " (modified)"
                self.theme_combo.append(theme_id, label)
            if selected_id and self.library.get(selected_id) is not None:
                self.theme_combo.set_active_id(selected_id)
            elif selector:
                self.theme_combo.set_active_id(selector[0])
            elif ids:
                self.theme_combo.set_active(0)

            for child in list(self.list_box.get_children()):
                self.list_box.remove(child)
            self.preview_buttons = {}
            for theme_id in ids:
                theme = self.library.get(theme_id)
                if theme is None:
                    continue
                row = Gtk.ListBoxRow()
                box = Gtk.Box(
                    orientation=Gtk.Orientation.HORIZONTAL, spacing=6
                )
                check = Gtk.CheckButton()
                check.set_active(theme_id in selector)
                check.set_tooltip_text(
                    "Show this theme in the theme selector"
                )
                check.connect(
                    "toggled", self.on_selector_toggled, theme_id
                )
                box.pack_start(check, False, False, 0)
                preview_button = Gtk.Button(label=theme.name)
                preview_button.set_relief(Gtk.ReliefStyle.NONE)
                preview_button.set_tooltip_text(
                    "Temporarily preview this theme"
                )
                preview_button.connect(
                    "clicked", self.on_preview_theme_clicked, theme_id
                )
                box.pack_start(preview_button, True, True, 0)
                self.preview_buttons[theme_id] = preview_button
                up = Gtk.Button(label="↑")
                up.set_sensitive(theme_id in selector)
                up.connect("clicked", self.on_move_clicked, theme_id, -1)
                down = Gtk.Button(label="↓")
                down.set_sensitive(theme_id in selector)
                down.connect("clicked", self.on_move_clicked, theme_id, 1)
                box.pack_start(up, False, False, 0)
                box.pack_start(down, False, False, 0)
                row.add(box)
                self.list_box.add(row)
            self.list_box.show_all()
            self.update_buttons()
        finally:
            self._refreshing = False

    def update_buttons(self):
        theme_id = self.theme_combo.get_active_id()
        theme = self.library.get(theme_id) if theme_id else None
        self.copy_button.set_sensitive(theme is not None)
        self.edit_button.set_sensitive(self.library.can_edit(theme_id or ""))
        self.delete_button.set_sensitive(
            self.library.can_delete(theme_id or "")
        )

    def on_selection_changed(self, widget):
        if self._refreshing:
            return
        self.update_buttons()

    def _changed(self):
        self.refresh()
        if self.on_changed is not None:
            self.on_changed()

    def on_selector_toggled(self, check, theme_id):
        if self._refreshing:
            return
        ids = self.library.selector_ids()
        if check.get_active():
            if theme_id not in ids:
                ids.append(theme_id)
        else:
            ids = [item for item in ids if item != theme_id]
        try:
            self.library.set_selector(ids)
        except ThemeLibraryError as exc:
            self.status_label.set_text(str(exc))
        self._changed()

    def on_preview_theme_clicked(self, button, theme_id):
        self.preview_theme(theme_id)

    def on_move_clicked(self, button, theme_id, delta):
        ids = self.library.selector_ids()
        if theme_id not in ids:
            return
        index = ids.index(theme_id)
        target = index + delta
        if target < 0 or target >= len(ids):
            return
        other_id = ids[target]
        ids[index], ids[target] = ids[target], ids[index]
        try:
            self.library.set_selector(ids)
        except ThemeLibraryError as exc:
            self.status_label.set_text(str(exc))
            return
        if theme_id in self._display_order and other_id in self._display_order:
            first = self._display_order.index(theme_id)
            second = self._display_order.index(other_id)
            self._display_order[first], self._display_order[second] = (
                self._display_order[second],
                self._display_order[first],
            )
        self._changed()

    def on_new_clicked(self, button):
        if self.editor is not None:
            self.editor.close()
        self.editor = ThemeEditorDialog(
            self.library,
            theme=None,
            on_saved=self.on_theme_saved,
            parent=self.dialog,
            host=self.host,
        )
        self.editor.present()

    def on_edit_clicked(self, button):
        theme_id = self.theme_combo.get_active_id()
        theme = self.library.get(theme_id) if theme_id else None
        if theme is None or not self.library.can_edit(theme.id):
            return
        if self.editor is not None:
            self.editor.close()
        self.editor = ThemeEditorDialog(
            self.library,
            theme=theme,
            on_saved=self.on_theme_saved,
            parent=self.dialog,
            host=self.host,
        )
        self.editor.present()

    def on_theme_saved(self, theme):
        self.theme_combo.set_active_id(theme.id)
        self._changed()

    def on_copy_clicked(self, button):
        theme_id = self.theme_combo.get_active_id()
        if not theme_id:
            return
        try:
            copied = self.library.copy_theme(theme_id)
        except ThemeLibraryError as exc:
            self.status_label.set_text(str(exc))
            return
        self.status_label.set_text(f'Added "{copied.name}" to your themes.')
        self.refresh()
        self.theme_combo.set_active_id(copied.id)
        if self.on_changed is not None:
            self.on_changed()

    def on_delete_clicked(self, button):
        theme_id = self.theme_combo.get_active_id()
        if not theme_id or not self.library.can_delete(theme_id):
            return
        theme = self.library.get(theme_id)
        usage = 0
        appearance_ui = getattr(self.host, "appearance_ui", None)
        if appearance_ui is not None:
            usage = appearance_ui.theme_usage_count(theme_id)
        if usage:
            dialog = Gtk.MessageDialog(
                transient_for=self.dialog,
                modal=True,
                message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.YES_NO,
                text=f'Delete theme "{theme.name}"?',
            )
            dialog.format_secondary_text(
                f"Theme is used by {usage} profile(s). Those profiles will "
                f"fall back to the default theme ({DEFAULT_THEME_ID})."
            )
            dialog.set_default_response(Gtk.ResponseType.NO)
            response = dialog.run()
            dialog.destroy()
            if response != Gtk.ResponseType.YES:
                return
        try:
            still_exists = self.library.delete_theme(theme_id)
        except ThemeLibraryError as exc:
            self.status_label.set_text(str(exc))
            return
        if not still_exists and appearance_ui is not None:
            appearance_ui.replace_theme_references(
                theme_id, DEFAULT_THEME_ID
            )
        self.status_label.set_text(f'Deleted theme "{theme.name}".')
        self._changed()
