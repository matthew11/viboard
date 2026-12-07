"""Pinned modifier options popover.

The long-press alternatives widget is a pass-through overlay driven by the
pointer: it is convenient while a key is held, but it cannot stay open and be
clicked after release.  Modifier modes need exactly that, so they use a small
``Gtk.Popover`` instead.  The popover is anchored to the modifier button and
stays open until the user picks an option or clicks elsewhere.
"""

from .gtk import Gtk


class ModifierOptionsPopover:
    def __init__(self, on_select):
        self.on_select = on_select
        self.key_event = None

        self.popover = Gtk.Popover()
        self.popover.set_name("modifier-options-popover-window")
        self.popover.set_position(Gtk.PositionType.TOP)
        self.popover.set_modal(True)
        self.popover.set_constrain_to(Gtk.PopoverConstraint.WINDOW)

        self.grid = Gtk.Grid()
        self.grid.set_name("modifier-options-popover")
        self.grid.set_column_spacing(4)
        self.grid.set_row_spacing(4)
        self.popover.add(self.grid)

        self.buttons = {}

    def show(self, key_event, relative_to, options, current_value=None):
        self.key_event = key_event
        self.popover.set_relative_to(relative_to)
        self._clear()

        for index, option in enumerate(options):
            label, value, icon, show_label = option
            icon_name = icon if icon and self._icon_available(icon) else None
            show_text = show_label or icon_name is None

            button = Gtk.Button()
            button.get_style_context().add_class("modifier-option")
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_can_focus(False)
            button.set_tooltip_text(label)

            content = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=6
            )
            content.set_halign(Gtk.Align.CENTER)
            content.set_valign(Gtk.Align.CENTER)

            if icon_name:
                content.pack_start(
                    Gtk.Image.new_from_icon_name(
                        icon_name,
                        (
                            Gtk.IconSize.BUTTON
                            if show_text
                            else Gtk.IconSize.DIALOG
                        ),
                    ),
                    False,
                    False,
                    0,
                )
            if show_text:
                content.pack_start(Gtk.Label(label=label), False, False, 0)

            button.add(content)
            button.connect("clicked", self._on_button_clicked, value)
            if current_value is not None and value == current_value:
                button.get_style_context().add_class("current")

            row = index // 2
            column = index % 2
            self.grid.attach(button, column, row, 1, 1)
            self.buttons[value] = button

        self.grid.show_all()
        if self.popover.get_visible():
            self.popover.popdown()
        self.popover.popup()

    def hide(self):
        if self.popover.get_visible():
            self.popover.popdown()

    def destroy(self):
        self.popover.destroy()

    def is_showing(self):
        return self.popover.get_visible()

    def _clear(self):
        for child in self.grid.get_children():
            self.grid.remove(child)
        self.buttons = {}

    def _on_button_clicked(self, _button, value):
        key_event = self.key_event
        self.popover.popdown()
        if self.on_select is not None and key_event is not None:
            self.on_select(key_event, value)

    @staticmethod
    def _icon_available(icon_name):
        theme = Gtk.IconTheme.get_default()
        return theme is not None and theme.has_icon(icon_name)
