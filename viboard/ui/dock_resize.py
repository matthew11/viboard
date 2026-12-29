"""Resize handle for the docked keyboard panel."""
import logging

from ..gtk import Gdk, Gtk
from ..platform.panel import DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT

logger = logging.getLogger(__name__)


class DockResizeHandle(Gtk.EventBox):
    """A thin drag strip on the inner edge of a docked panel.

    Layer-shell surfaces have no window-manager resize border.  This widget
    gives the docked keyboard an application-level alternative: dragging the
    strip changes the panel height while keeping the existing exclusive-zone
    machinery in :class:`PanelModeController`.

    A GtkGestureDrag is used instead of raw motion events because it handles
    pointer grabs and converts every event to widget-relative coordinates.
    Wayland does not expose reliable global pointer positions, and raw motion
    events delivered to a grabbing widget can use different coordinate
    origins depending on which child window is under the pointer.  The drag
    only works with the gesture's local offsets; the panel is resized on
    release while the drag shows a numeric height preview.
    """

    GRIP_HEIGHT = DOCK_RESIZE_HANDLE_HEIGHT_DEFAULT
    GRIP_WIDTH = 48

    def __init__(self, host, handle_height=None):
        super().__init__()
        self.host = host
        self.edge = "bottom"
        self._dragging = False
        self._handle_height = None
        self.set_name("dock-resize-handle")
        self.set_tooltip_text("Drag to resize the keyboard")
        self.set_can_focus(False)
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.BUTTON_MOTION_MASK
            | Gdk.EventMask.BUTTON1_MOTION_MASK
        )
        self.connect("realize", self.on_realize)

        self._drag_gesture = Gtk.GestureDrag.new(self)
        self._drag_gesture.set_button(1)
        self._drag_gesture.connect("drag-begin", self.on_drag_begin)
        self._drag_gesture.connect("drag-update", self.on_drag_update)
        self._drag_gesture.connect("drag-end", self.on_drag_end)
        try:
            self._drag_gesture.connect("cancel", self.on_drag_cancel)
        except TypeError:
            pass

        self.grip = Gtk.Box()
        self.grip.set_name("dock-resize-grip")
        self.grip.set_halign(Gtk.Align.CENTER)
        self.grip.set_valign(Gtk.Align.CENTER)
        self.grip.set_can_focus(False)
        self.add(self.grip)
        self.set_handle_size(handle_height)
        try:
            self.host.connect("hide", self.on_host_hidden)
            self.host.connect("unmap", self.on_host_hidden)
        except TypeError:
            pass

    def set_handle_size(self, handle_height=None):
        if handle_height is None:
            handle_height = self.GRIP_HEIGHT
        height = max(1, int(round(float(handle_height))))
        if height == self._handle_height:
            return False
        self._handle_height = height
        self.set_size_request(-1, height)
        line_height = max(3, min(8, (height + 3) // 4))
        grip_width = max(self.GRIP_WIDTH, min(96, height * 4))
        self.grip.set_size_request(grip_width, line_height)
        return True

    def get_handle_size(self):
        return self._handle_height or self.GRIP_HEIGHT

    @property
    def drag_gesture(self):
        """The drag gesture wired to this handle."""
        return self._drag_gesture

    @property
    def is_dragging(self) -> bool:
        """Whether a pointer drag is currently in progress."""
        return self._dragging

    def set_edge(self, edge):
        self.edge = edge or "bottom"

    def on_realize(self, widget):
        gdk_window = widget.get_window()
        if gdk_window is None:
            return
        try:
            display = widget.get_display()
            cursor = Gdk.Cursor.new_from_name(display, "ns-resize")
            if cursor is not None:
                gdk_window.set_cursor(cursor)
        except (AttributeError, TypeError):
            pass

    def show_height_preview(self, height):
        preview = getattr(self.host, "dock_resize_preview", None)
        if preview is None or height is None:
            return
        preview.set_text(f"{int(height)} px")
        preview.show()

    def hide_height_preview(self):
        preview = getattr(self.host, "dock_resize_preview", None)
        if preview is not None:
            preview.hide()

    def _abort_drag(self):
        self._dragging = False
        self.get_style_context().remove_class("dragging")
        self.hide_height_preview()
        self.host.panel_mode.cancel_dock_resize()

    def on_host_hidden(self, widget=None):
        if self._dragging:
            self._abort_drag()

    def on_drag_begin(self, gesture, start_x, start_y):
        # Clear any leftover visuals/session from an interrupted drag before
        # starting a new one.
        if self._dragging:
            self._abort_drag()
        else:
            self.hide_height_preview()
        event = None
        get_last_event = getattr(gesture, "get_last_event", None)
        if get_last_event is not None:
            event = get_last_event()
        if getattr(event, "type", None) == Gdk.EventType._2BUTTON_PRESS:
            self.host.panel_mode.reset_dock_height()
            return
        if not self.host.panel_mode.begin_dock_resize():
            self._abort_drag()
            return
        self._dragging = True
        self.get_style_context().add_class("dragging")
        self.show_height_preview(
            self.host.panel_mode.get_dock_resize_start_height()
        )

    def preview_offset_y(self, offset_y):
        if self.edge == "top":
            delta = offset_y
        else:
            delta = -offset_y
        height = self.host.panel_mode.preview_dock_resize(delta)
        self.show_height_preview(height)
        return height

    def on_drag_update(self, gesture, offset_x, offset_y):
        if not self._dragging:
            return
        self.preview_offset_y(offset_y)

    def on_drag_end(self, gesture, offset_x, offset_y):
        if not self._dragging:
            return
        try:
            self.preview_offset_y(offset_y)
        except Exception:
            logger.debug("Recovered from error in DockResizeHandle.on_drag_end", exc_info=True)
            self._abort_drag()
            return
        self._dragging = False
        self.get_style_context().remove_class("dragging")
        self.hide_height_preview()
        self.host.panel_mode.commit_dock_resize()

    def on_drag_cancel(self, gesture, sequence=None):
        if not self._dragging:
            self.hide_height_preview()
            self.host.panel_mode.cancel_dock_resize()
            return
        self._abort_drag()
