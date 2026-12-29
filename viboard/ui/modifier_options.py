"""Pinned modifier options panel.

The long-press alternatives widget is a pass-through overlay driven by the
pointer: it is convenient while a key is held, but it cannot stay open and be
clicked after release.  Modifier modes need exactly that, so they use a small
pinned picker instead.

The picker is rendered inside the keyboard window as an overlay child rather
than as a :class:`Gtk.Popover`.  On Wayland a popover creates a new
``xdg_popup`` surface.  The KDE lock-screen overlay protocol only allows the
keyboard's own layer surface, so opening a popover above the lock screen made
the compositor drop the client with a protocol error.
"""

from ..gtk import Gdk, GLib, Gtk

PANEL_MARGIN = 6
PANEL_GAP = 6


def build_option_buttons(
    grid, options, current_value, on_click, tooltips=True
):
    """Populate *grid* with option buttons and return them by value."""
    buttons = {}
    for index, option in enumerate(options):
        label, value, icon, show_label = option
        icon_name = icon if icon and _icon_available(icon) else None
        show_text = show_label or icon_name is None

        button = Gtk.Button()
        button.get_style_context().add_class("modifier-option")
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_can_focus(False)
        if tooltips:
            button.set_tooltip_text(label)

        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        content.set_halign(Gtk.Align.CENTER)
        content.set_valign(Gtk.Align.CENTER)

        if icon_name:
            content.pack_start(
                Gtk.Image.new_from_icon_name(
                    icon_name,
                    Gtk.IconSize.BUTTON if show_text else Gtk.IconSize.DIALOG,
                ),
                False,
                False,
                0,
            )
        if show_text:
            content.pack_start(Gtk.Label(label=label), False, False, 0)

        button.add(content)
        button.connect("clicked", on_click, value)
        if current_value is not None and value == current_value:
            button.get_style_context().add_class("current")

        row = index // 2
        column = index % 2
        grid.attach(button, column, row, 1, 1)
        buttons[value] = button

    return buttons


def _icon_available(icon_name):
    theme = Gtk.IconTheme.get_default()
    return theme is not None and theme.has_icon(icon_name)


class ModifierOptionsPanel:
    """Clickable modifier picker rendered inside the keyboard overlay."""

    def __init__(self, on_select, overlay, tooltips=True):
        self.on_select = on_select
        self.overlay = overlay
        self.tooltips = tooltips
        self.key_event = None
        self.relative_to = None
        self.buttons = {}

        self.layer = Gtk.Fixed()
        self.layer.set_name("modifier-options-layer")
        self.layer.set_halign(Gtk.Align.FILL)
        self.layer.set_valign(Gtk.Align.FILL)
        self.layer.set_hexpand(True)
        self.layer.set_vexpand(True)
        self.layer.set_can_focus(False)
        self.layer.show()
        overlay.add_overlay(self.layer)

        self.panel = Gtk.Frame()
        self.panel.set_shadow_type(Gtk.ShadowType.NONE)
        self.panel.set_name("modifier-options-panel")
        self.panel.set_can_focus(False)
        self.panel.set_no_show_all(True)

        self.grid = Gtk.Grid()
        self.grid.set_name("modifier-options-content")
        self.grid.set_column_spacing(4)
        self.grid.set_row_spacing(4)
        self.grid.set_can_focus(False)
        self.panel.add(self.grid)
        self.layer.put(self.panel, 0, 0)
        self.panel.hide()

        # While the picker is closed the full-size layer must not intercept
        # pointer events from the keyboard below it.
        self._set_layer_pass_through(True)

        self._pending_outside_press = False
        self._window_press_handler = None
        self._window_release_handler = None
        self._window = overlay.get_toplevel()
        if isinstance(self._window, Gtk.Window):
            self._window.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK
                | Gdk.EventMask.BUTTON_RELEASE_MASK
            )
            self._window_press_handler = self._window.connect(
                "button-press-event", self._on_window_button_press
            )
            self._window_release_handler = self._window.connect(
                "button-release-event", self._on_window_button_release
            )

        self._size_handler = overlay.connect(
            "size-allocate", self._on_overlay_size_allocate
        )
        self._overlay_allocation = None
        self._panel_size_handler = self.panel.connect(
            "size-allocate", self._on_panel_size_allocate
        )

    def show(self, key_event, relative_to, options, current_value=None):
        self.key_event = key_event
        self.relative_to = relative_to
        self._pending_outside_press = False
        self._clear()

        self.buttons = build_option_buttons(
            self.grid,
            options,
            current_value,
            self._on_button_clicked,
            tooltips=self.tooltips,
        )

        self.panel.show()
        self.grid.show_all()
        self.layer.show()
        self._set_layer_pass_through(False)
        # Gtk.Fixed only honours a child position once the newly shown child
        # has been allocated. Moving it before that allocation would be
        # ignored, so the panel's size-allocate handler does the positioning.
        GLib.idle_add(self._schedule_position)

    def _schedule_position(self):
        if self.is_showing():
            self._position()
        return False

    def hide(self):
        self.key_event = None
        self.relative_to = None
        self.panel.hide()
        self._set_layer_pass_through(True)

    def _set_layer_pass_through(self, pass_through):
        if hasattr(self.overlay, "set_overlay_pass_through"):
            self.overlay.set_overlay_pass_through(self.layer, pass_through)
        elif pass_through:
            self.layer.hide()
        else:
            self.layer.show()

    def destroy(self):
        self.hide()
        if self._size_handler is not None:
            self.overlay.disconnect(self._size_handler)
            self._size_handler = None
        if self._panel_size_handler is not None:
            self.panel.disconnect(self._panel_size_handler)
            self._panel_size_handler = None
        if self._window_press_handler is not None:
            self._window.disconnect(self._window_press_handler)
            self._window_press_handler = None
        if self._window_release_handler is not None:
            self._window.disconnect(self._window_release_handler)
            self._window_release_handler = None
        self.panel.destroy()
        self.layer.destroy()

    def is_showing(self):
        return self.panel.get_visible()

    def _on_button_clicked(self, _button, value):
        key_event = self.key_event
        self.hide()
        if self.on_select is not None and key_event is not None:
            self.on_select(key_event, value)

    def _on_window_button_press(self, _widget, event):
        if not self.is_showing() or event is None or event.button != 1:
            return False
        if self._event_inside_panel(event):
            self._pending_outside_press = False
            return False
        # Keep the layer blocking the keyboard until the matching release, so
        # the release cannot activate the key that was clicked outside.
        self._pending_outside_press = True
        return True

    def _on_window_button_release(self, _widget, event):
        if not self._pending_outside_press:
            return False
        self._pending_outside_press = False
        self.hide()
        return True

    def _event_inside_panel(self, event):
        translated = self.panel.translate_coordinates(self._window, 0, 0)
        if translated is None:
            return False
        panel_x, panel_y = translated
        allocation = self.panel.get_allocation()
        return (
            panel_x <= event.x < panel_x + allocation.width
            and panel_y <= event.y < panel_y + allocation.height
        )

    def _on_overlay_size_allocate(self, _widget, allocation):
        size = (allocation.width, allocation.height)
        if size == self._overlay_allocation:
            return
        self._overlay_allocation = size
        if self.is_showing():
            GLib.idle_add(self._schedule_position)

    def _on_panel_size_allocate(self, _widget, _allocation):
        if self.is_showing():
            GLib.idle_add(self._schedule_position)

    def _position(self):
        if self.relative_to is None:
            return
        translated = self.relative_to.translate_coordinates(self.overlay, 0, 0)
        if translated is None:
            allocation = self.relative_to.get_allocation()
            translated = (allocation.x, allocation.y)
        button_x, button_y = translated
        allocation = self.relative_to.get_allocation()

        _minimum, natural = self.panel.get_preferred_size()
        width = max(1, natural.width)
        height = max(1, natural.height)

        overlay_width = self.overlay.get_allocated_width()
        overlay_height = self.overlay.get_allocated_height()

        x = button_x + (allocation.width - width) / 2
        x = max(PANEL_MARGIN, min(x, overlay_width - width - PANEL_MARGIN))

        y = button_y - height - PANEL_GAP
        if y < PANEL_MARGIN:
            y = button_y + allocation.height + PANEL_GAP
        y = max(PANEL_MARGIN, min(y, overlay_height - height - PANEL_MARGIN))

        self.layer.move(self.panel, int(round(x)), int(round(y)))

    def _clear(self):
        for child in self.grid.get_children():
            self.grid.remove(child)
        self.buttons = {}
