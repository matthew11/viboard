"""Long-press option popup.

The popup shows character alternatives (and can also render generic option
cells).  Modifier modes use a separate pinned panel because this popup is
pass-through and driven by the pointer, so it cannot stay open after release.
It is deliberately not a :class:`Gtk.Popover`: a popover would grab the
pointer, so the keyboard button would stop receiving motion and release events.
Instead the popup is a pass-through overlay layer with real widgets, and the
keyboard session decides which cell is selected from the pointer position.
"""

from collections import namedtuple

from ..gtk import Gtk, Pango
from ..layouts import KeyAlternative

PopupOption = namedtuple("PopupOption", "label value icon show_label")

POPUP_MARGIN = 6
CELL_GAP = 4
ICON_SIZE = 18
MIN_CELL_SIZE = 34
MAX_CELL_SIZE = 72


class AlternativesPopup:
    def __init__(self, keyboard, overlay):
        self.keyboard = keyboard
        self.overlay = overlay
        self.chars = ()
        self.items = []
        self.values = []
        self.labels = []
        self.char_mode = True
        self.current_value = None
        self.cells = []
        self.cell_labels = []
        self.key_cell_labels = set()
        self.key_widget = None
        self.selected_index = None
        self.cell_width = MIN_CELL_SIZE
        self.cell_height = MIN_CELL_SIZE
        self.max_columns = 1
        self.popup_position = (0, 0)
        self._font_size = None
        self._font_family = None

        self._size_handler = None
        self.layer = Gtk.Fixed()
        self.layer.set_name("alternatives-popup-layer")
        self.layer.set_can_focus(False)
        self.layer.show()
        overlay.add_overlay(self.layer)
        overlay.set_overlay_pass_through(self.layer, True)
        self._size_handler = overlay.connect(
            "size-allocate", self._on_overlay_size_allocate
        )

        self.grid = Gtk.Grid()
        self.grid.set_name("alternatives-popup")
        self.grid.set_column_spacing(CELL_GAP)
        self.grid.set_row_spacing(CELL_GAP)
        self.grid.set_can_focus(False)
        self.grid.set_no_show_all(True)
        self.grid.show()
        self.layer.put(self.grid, 0, 0)
        self.grid.hide()

    def hide(self):
        self.chars = ()
        self.items = []
        self.values = []
        self.labels = []
        self.char_mode = True
        self.current_value = None
        self.cells = []
        self.cell_labels = []
        self.key_cell_labels = set()
        self.key_widget = None
        self.selected_index = None
        self._font_size = None
        self._font_family = None
        self.grid.hide()

    def _show_grid(self):
        # The grid is no-show-all so that Window.show_all() does not reveal an
        # empty or stale popup when the window is mapped again.
        self.grid.set_no_show_all(False)
        self.grid.show_all()
        self.grid.set_no_show_all(True)

    def refresh(self):
        if self.key_widget is None or not self.cells:
            return

        cell_width, cell_height = self._get_cell_size(self.key_widget)
        max_columns = self._get_max_columns(cell_width)
        font_size = self.keyboard.grid_ui.key_font_size
        font_family = getattr(self.keyboard, "key_font_family", "")
        if (
            cell_width == self.cell_width
            and cell_height == self.cell_height
            and max_columns == self.max_columns
            and font_size == self._font_size
            and font_family == self._font_family
        ):
            return

        self.cell_width = cell_width
        self.cell_height = cell_height
        if max_columns != self.max_columns:
            self.max_columns = max_columns
            for cell in self.cells:
                self.grid.remove(cell)
            for index, cell in enumerate(self.cells):
                row = index // self.max_columns
                column = index % self.max_columns
                self.grid.attach(cell, column, row, 1, 1)

        for cell in self.cells:
            cell.set_size_request(cell_width, cell_height)
        for label in self.cell_labels:
            if self.char_mode and label not in self.key_cell_labels:
                self._apply_cell_font(label)
            else:
                self._apply_option_font(label)
        self._font_size = font_size
        self._font_family = font_family

        self._show_grid()
        self.overlay.check_resize()
        self._position(self.key_widget)

    def destroy(self):
        self.hide()
        if self._size_handler is not None:
            self.overlay.disconnect(self._size_handler)
            self._size_handler = None
        parent = self.layer.get_parent()
        if parent is not None:
            parent.remove(self.layer)

    def _on_overlay_size_allocate(self, _overlay, allocation):
        if allocation.width > 0 and allocation.height > 0:
            self.layer.set_size_request(allocation.width, allocation.height)

    def show(self, key_widget, key_event, chars):
        self.show_options(
            key_widget,
            key_event,
            [(char, char) for char in chars],
            char_mode=True,
        )

    def show_options(
        self,
        key_widget,
        key_event,
        options,
        current_value=None,
        char_mode=False,
    ):
        self.items = [self._normalize_option(option) for option in options]
        self.values = [item.value for item in self.items]
        self.labels = [item.label for item in self.items]
        self.char_mode = bool(char_mode)
        self.chars = tuple(self.labels) if self.char_mode else ()
        self.current_value = current_value
        self.selected_index = None
        self.cells = []
        self.cell_labels = []
        self.key_cell_labels = set()
        self.key_widget = key_widget
        self._clear_grid()

        if not self.items:
            self.hide()
            return

        overlay_width = self.overlay.get_allocated_width()
        overlay_height = self.overlay.get_allocated_height()
        if overlay_width > 0 and overlay_height > 0:
            self.layer.set_size_request(overlay_width, overlay_height)

        cell_width, cell_height = self._get_cell_size(key_widget)
        max_columns = self._get_max_columns(cell_width)
        self.cell_width = cell_width
        self.cell_height = cell_height
        self.max_columns = max_columns

        for index, option in enumerate(self.items):
            # Use a windowless widget for the cell. EventBox would create a
            # GdkWindow above the pressed key, which can swallow the release
            # event on some backends (notably touch input), leaving the
            # keyboard session stuck without emitting anything.
            cell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            cell.get_style_context().add_class("alternatives-cell")
            cell.set_can_focus(False)
            cell.set_size_request(cell_width, cell_height)
            if not getattr(self.keyboard, "lockscreen_mode", False):
                cell.set_tooltip_text(option.label)

            if self.char_mode:
                label = Gtk.Label(label=option.label)
                label.set_halign(Gtk.Align.CENTER)
                label.set_valign(Gtk.Align.CENTER)
                label.set_xalign(0.5)
                label.set_yalign(0.5)
                label.set_hexpand(True)
                label.set_vexpand(True)
                label.set_ellipsize(Pango.EllipsizeMode.END)
                if isinstance(option.value, KeyAlternative):
                    # Key labels can be longer than a single character, so
                    # use the smaller option font and let the label ellipsize.
                    self._apply_option_font(label)
                    self.key_cell_labels.add(label)
                else:
                    self._apply_cell_font(label)
                self.cell_labels.append(label)
                cell.pack_start(label, True, True, 0)
            else:
                content = Gtk.Box(
                    orientation=Gtk.Orientation.HORIZONTAL, spacing=4
                )
                content.set_halign(Gtk.Align.CENTER)
                content.set_valign(Gtk.Align.CENTER)

                icon_name = option.icon
                if icon_name and not self._icon_available(icon_name):
                    icon_name = None
                show_label = option.show_label or icon_name is None

                if icon_name:
                    content.pack_start(
                        Gtk.Image.new_from_icon_name(
                            icon_name,
                            (
                                Gtk.IconSize.BUTTON
                                if show_label
                                else Gtk.IconSize.DIALOG
                            ),
                        ),
                        False,
                        False,
                        0,
                    )

                if show_label:
                    label = Gtk.Label(label=option.label)
                    label.set_halign(Gtk.Align.CENTER)
                    label.set_valign(Gtk.Align.CENTER)
                    label.set_ellipsize(Pango.EllipsizeMode.END)
                    self._apply_option_font(label)
                    self.cell_labels.append(label)
                    content.pack_start(label, False, False, 0)

                cell.pack_start(content, True, True, 0)

            if current_value is not None and option.value == current_value:
                cell.get_style_context().add_class("current")

            row = index // max_columns
            column = index % max_columns
            self.grid.attach(cell, column, row, 1, 1)
            self.cells.append(cell)

        self._font_size = self.keyboard.grid_ui.key_font_size
        self._font_family = getattr(self.keyboard, "key_font_family", "")
        self._show_grid()
        # GtkOverlay does not re-run allocation for newly added overlay
        # children until something asks it to; force it so the popup grid and
        # its cells receive real allocations immediately.
        self.overlay.check_resize()
        self._position(key_widget)

    def update_selection(self, point):
        selected = None
        if point is not None:
            for index, cell in enumerate(self.cells):
                rect = self._get_cell_rect(cell)
                if rect is None:
                    continue
                x, y, width, height = rect
                if x <= point[0] <= x + width and y <= point[1] <= y + height:
                    selected = index
                    break

        if selected == self.selected_index:
            return self.get_selected_char()

        self.selected_index = selected
        for index, cell in enumerate(self.cells):
            style = cell.get_style_context()
            if index == selected:
                style.add_class("selected")
            else:
                style.remove_class("selected")
        return self.get_selected_char()

    def get_selected_value(self):
        if self.selected_index is None:
            return None
        if 0 <= self.selected_index < len(self.values):
            return self.values[self.selected_index]
        return None

    def get_selected_char(self):
        if not self.char_mode:
            return None
        return self.get_selected_value()

    def _clear_grid(self):
        for child in self.grid.get_children():
            self.grid.remove(child)

    @staticmethod
    def _normalize_option(option):
        if isinstance(option, PopupOption):
            return option
        if len(option) == 2:
            label, value = option
            return PopupOption(label, value, None, True)
        if len(option) == 3:
            label, value, icon = option
            return PopupOption(label, value, icon, True)
        label, value, icon, show_label = option
        return PopupOption(label, value, icon, bool(show_label))

    @staticmethod
    def _icon_available(icon_name):
        theme = Gtk.IconTheme.get_default()
        return theme is not None and theme.has_icon(icon_name)

    def _get_cell_size(self, key_widget):
        allocation = key_widget.get_allocation()
        width = allocation.width if allocation.width > 0 else 0
        height = allocation.height if allocation.height > 0 else 0
        if self.char_mode:
            # Match a normal single-cell keyboard key exactly and scale with
            # the UI.  Fall back to a square base size when the window has not
            # been allocated yet.
            if width > 0 and height > 0:
                return width, height
            base = (
                self.keyboard.BASE_KEY_HEIGHT
                * self.keyboard.get_layout_scale()
            )
            base = max(1, int(round(base)))
            return base, base

        base = max(width, height)
        if base <= 0:
            base = (
                self.keyboard.BASE_KEY_HEIGHT
                * self.keyboard.get_layout_scale()
            )
        base = max(MIN_CELL_SIZE, min(MAX_CELL_SIZE, base))
        visible_labels = []
        has_icon_and_label = False
        for option in self.items:
            icon_name = option.icon
            if icon_name and not self._icon_available(icon_name):
                icon_name = None
            show_label = option.show_label or icon_name is None
            if not show_label:
                continue
            visible_labels.append(option.label)
            if icon_name:
                has_icon_and_label = True

        context = key_widget.get_pango_context()
        layout = Pango.Layout(context)
        layout.set_text(
            max(visible_labels, key=len) if visible_labels else "",
            -1,
        )
        font = context.get_font_description()
        font = font.copy() if font is not None else Pango.FontDescription()
        font_family = getattr(self.keyboard, "key_font_family", "")
        if font_family:
            font.set_family(font_family)
        font.set_absolute_size(self._option_font_size() * Pango.SCALE)
        layout.set_font_description(font)
        text_width, text_height = layout.get_pixel_size()

        icon_extra = ICON_SIZE + 4 if has_icon_and_label else 0
        cell_width = max(base, text_width + icon_extra + 18)
        cell_height = max(base, text_height + 14)

        overlay_width = self.overlay.get_allocated_width()
        if overlay_width > 2 * POPUP_MARGIN:
            cell_width = min(cell_width, overlay_width - 2 * POPUP_MARGIN)
        return cell_width, cell_height

    def _get_max_columns(self, cell_width):
        available = self.overlay.get_allocated_width() - 2 * POPUP_MARGIN
        if available <= 0:
            return max(1, len(self.items))
        return max(1, int((available + CELL_GAP) // (cell_width + CELL_GAP)))

    def _apply_cell_font(self, label):
        # The alternative cells are key-sized, so use the same font scale as
        # the keyboard key labels.
        self._set_label_font(label, 1.0)

    def _apply_option_font(self, label):
        self._set_label_font(label, 0.5)

    def _option_font_size(self):
        return max(11, int(round(self.keyboard.grid_ui.key_font_size * 0.5)))

    def _set_label_font(self, label, factor):
        font_size = max(11, int(round(self.keyboard.grid_ui.key_font_size * factor)))
        base_font = getattr(label, "_base_font", None)
        if base_font is None:
            context = label.get_pango_context()
            font = context.get_font_description()
            base_font = (
                font.copy() if font is not None else Pango.FontDescription()
            )
            label._base_font = base_font
        font = base_font.copy()
        font_family = getattr(self.keyboard, "key_font_family", "")
        if font_family:
            font.set_family(font_family)
        font.set_absolute_size(font_size * Pango.SCALE)
        label.override_font(font)

    def _position(self, key_widget):
        translated = key_widget.translate_coordinates(self.overlay, 0, 0)
        if translated is None:
            allocation = key_widget.get_allocation()
            translated = (allocation.x, allocation.y)
        key_x, key_y = translated
        key_allocation = key_widget.get_allocation()

        _minimum, natural = self.grid.get_preferred_size()
        popup_width = max(1, natural.width)
        popup_height = max(1, natural.height)

        overlay_width = self.overlay.get_allocated_width()
        overlay_height = self.overlay.get_allocated_height()

        x = key_x + (key_allocation.width // 2) - (popup_width // 2)
        y = key_y - popup_height - POPUP_MARGIN
        if y < POPUP_MARGIN:
            y = key_y + key_allocation.height + POPUP_MARGIN

        max_x = max(POPUP_MARGIN, overlay_width - popup_width - POPUP_MARGIN)
        if overlay_height > 0:
            max_y = max(POPUP_MARGIN, overlay_height - popup_height - POPUP_MARGIN)
        else:
            max_y = y
        x = max(POPUP_MARGIN, min(x, max_x))
        y = max(POPUP_MARGIN, min(y, max_y))

        self.popup_position = (x, y)
        self.layer.move(self.grid, x, y)

    def _get_cell_rect(self, cell):
        translated = cell.translate_coordinates(self.overlay, 0, 0)
        allocation = cell.get_allocation()
        if (
            translated is not None
            and allocation.width > 0
            and allocation.height > 0
        ):
            return (
                translated[0],
                translated[1],
                allocation.width,
                allocation.height,
            )

        # Before the first allocation (or in tests without a mapped window)
        # fall back to the logical grid geometry so dragging still works.
        try:
            index = self.cells.index(cell)
        except ValueError:
            return None
        row = index // self.max_columns
        column = index % self.max_columns
        x = (
            self.popup_position[0]
            + POPUP_MARGIN
            + column * (self.cell_width + CELL_GAP)
        )
        y = (
            self.popup_position[1]
            + POPUP_MARGIN
            + row * (self.cell_height + CELL_GAP)
        )
        return (x, y, self.cell_width, self.cell_height)
