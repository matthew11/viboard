"""Key grid construction, label fitting and key rendering."""

from .constants import (
    KEY_WIDTHS,
    MODIFIER_KEYS,
    SHIFTED_VALUES_MODES,
    SHIFTED_VALUES_NON_LETTERS,
    SHIFTED_VALUES_OFF,
)
from .context import ControllerBase, KeyboardGridHost
from .gtk import Gdk, GLib, Gtk
from .ui.widgets import ShrinkableLabel


class KeyButton(Gtk.Button):
    """Key button with a shrinkable minimum and a controllable row height."""

    def __init__(self):
        super().__init__()
        self._row_height = 1

    def set_row_height(self, height):
        height = max(1, int(height))
        if height == self._row_height:
            return False
        self._row_height = height
        self.queue_resize()
        return True

    def get_row_height(self):
        return self._row_height

    def do_get_preferred_height(self):
        return 1, self._row_height

    def do_get_preferred_height_for_width(self, width):
        return 1, self._row_height


class KeyboardGridController(ControllerBase[KeyboardGridHost]):
    """Builds and sizes the key grid and its labels."""

    def __init__(self, host):
        super().__init__(host)
        self.grid = None
        self.grid_overlay = None
        self.join_layer = None
        self.key_buttons = {}
        self.key_parts = {}
        self.key_join_gaps = {}
        self.key_button_placements = []
        self._join_gap_entries = []
        self._join_gap_idle_source_id = None
        self.key_label_cache = {}
        self.modifier_buttons = {}
        self._simple_labels = {}
        self._overlay_labels = {}
        self._gap_placements = []
        self.key_font_size = host.BASE_KEY_FONT_SIZE
        self._key_font_update_pending = False
        self._fit_update_pending = False
        self._fit_retry_count = 0
        self._sync_label_fit_pending = False
        self._fit_idle_source_id = None
        self._sync_fit_source_id = None
        self._dirty_fit_keys = set()
        self._in_sync_label_fit = False
        self._applying_row_gaps = False
        self._row_gap_settings = ()
        self._row_gap_boundaries = frozenset()
        self._row_gap_last_height = None
        self._row_gap_update_pending = False
        self._row_gap_pending_height = None
        self._row_gap_check_pending = False

    @property
    def row_gap_last_height(self):
        """Height used by the latest applied row-gap pass."""
        return self._row_gap_last_height

    @property
    def fit_update_pending(self) -> bool:
        """Whether a regular label-fit idle is pending."""
        return self._fit_update_pending

    @property
    def fit_idle_source_id(self):
        """The GLib source id for the regular label-fit idle."""
        return self._fit_idle_source_id

    @property
    def sync_label_fit_pending(self) -> bool:
        """Whether a synchronous label-fit idle is pending."""
        return self._sync_label_fit_pending

    @property
    def gap_placements(self):
        """Configured whitespace-gap placements for the active layout."""
        return tuple(self._gap_placements)

    def rebuild_keyboard_grid(self):
        self.grid.set_row_homogeneous(False)
        self.grid.set_column_homogeneous(True)

        for child in self.grid.get_children():
            self.grid.remove(child)

        self.key_buttons = {}
        self.key_parts = {}
        self.key_join_gaps = {}
        self.key_button_placements = []
        self._join_gap_entries = []
        self.key_label_cache = {}
        self.modifier_buttons = {}
        self._simple_labels = {}
        self._overlay_labels = {}
        self._gap_placements = []
        self.cancel_fit_sources()
        self._clear_join_gaps()
        self._dirty_fit_keys = set()
        self._row_gap_settings = ()
        self._row_gap_boundaries = frozenset()
        self._row_gap_last_height = None

        if self.host.layouts.current_layout_error is not None:
            self.grid.set_row_homogeneous(False)
            self.grid.set_column_homogeneous(False)

            error = self.host.layouts.current_layout_error
            message = Gtk.Label()
            err_msg = error.get('error', 'Unknown')
            err_path = error.get('path', 'Unknown')
            message.set_text(f"⚠️ Error loading layout:\n{err_msg}\n\nPath: {err_path}")
            message.set_line_wrap(True)
            message.set_width_chars(30)
            message.set_max_width_chars(30)
            message.set_halign(Gtk.Align.CENTER)
            message.set_valign(Gtk.Align.CENTER)
            self.grid.add(message)
            message.show()
            self.host.suggestions_ui.update_suggestion_bar_visibility()
            return False

        self.create_keys(self.grid)

        self.grid.show_all()
        self.schedule_join_gap_layout()
        self.host.suggestions_ui.update_suggestion_bar_visibility()
        return True

    def on_grid_size_allocate(self, widget, allocation):
        self.schedule_row_gap_update(allocation.height)
        if self.host.input.gesture_controller is not None:
            self.host.input.gesture_controller.refresh_layout_cache()
            self.host.input.gesture_controller.queue_overlay_draw()
        self.update_key_font_scale()
        self.host.suggestions_ui.schedule_suggestion_bar_scale_update()
        self.schedule_fit_labels()
        self.host.layouts.refresh_orientation()
        if (
            self.host.input.alternatives_popup is not None
            and self.host.input.alternatives_popup.grid.get_visible()
        ):
            self.host.input.alternatives_popup.refresh()
        self.schedule_join_gap_layout()

    def get_layout_scale_for_size(self, width, height):
        if self.host.layouts.current_layout_error is not None:
            return 1.0
        if width <= 1 or height <= 1:
            return 1.0
        scale = max(
            1.0,
            min(
                width / self.host.BASE_WINDOW_WIDTH,
                height / self.host.BASE_WINDOW_HEIGHT,
            ),
        )
        return min(scale, self.host.MAX_LAYOUT_SCALE)

    def get_layout_scale(self):
        width, height = self.host.get_size()
        return self.get_layout_scale_for_size(width, height)

    def update_key_font_scale(self):
        font_size = max(
            self.host.BASE_KEY_FONT_SIZE,
            int(round(self.host.BASE_KEY_FONT_SIZE * self.get_layout_scale())),
        )
        if font_size == self.key_font_size:
            return
        self.key_font_size = font_size
        if self._key_font_update_pending:
            return
        self._key_font_update_pending = True
        GLib.idle_add(self.apply_key_font)

    def apply_key_font(self):
        self._key_font_update_pending = False
        self.schedule_fit_labels()
        return False

    def cancel_fit_sources(self):
        if self._fit_idle_source_id is not None:
            GLib.source_remove(self._fit_idle_source_id)
            self._fit_idle_source_id = None
        if self._sync_fit_source_id is not None:
            GLib.source_remove(self._sync_fit_source_id)
            self._sync_fit_source_id = None
        self._fit_update_pending = False
        self._sync_label_fit_pending = False
        self._fit_retry_count = 0

    def schedule_sync_label_fit(self):
        """Fit freshly rebuilt key labels before the next frame is drawn.

        The normal fit idle runs after GTK has already painted the new labels
        once with their unfitted font, which shows up as a visible flash when a
        modifier is turned off. A high-priority idle is processed before the
        frame draw; forcing the allocation first makes fit_text see the final
        label geometry. This is preferred over fitting synchronously inside
        update_key_labels because that would block the click handler.
        """
        if self._sync_label_fit_pending:
            return
        # A pending regular fit would otherwise repeat the same work after the
        # synchronous pass. Drop it and let the high-priority fit cover the
        # changed labels.
        if self._fit_idle_source_id is not None:
            GLib.source_remove(self._fit_idle_source_id)
            self._fit_idle_source_id = None
            self._fit_update_pending = False
            self._fit_retry_count = 0
        self._sync_label_fit_pending = True
        self._sync_fit_source_id = GLib.idle_add(
            self.apply_sync_label_fit,
            priority=GLib.PRIORITY_HIGH_IDLE,
        )

    def apply_sync_label_fit(self):
        self._sync_fit_source_id = None
        self._sync_label_fit_pending = False
        if not self.grid.get_mapped():
            return False
        self._in_sync_label_fit = True
        try:
            self.grid.check_resize()
        finally:
            self._in_sync_label_fit = False
        keys = [
            key_event
            for key_event in self._dirty_fit_keys
            if key_event in self.key_buttons
        ]
        if keys:
            self.fit_label_sizes(keys)
        return False

    def schedule_fit_labels(self):
        if (
            self._sync_label_fit_pending
            or self._in_sync_label_fit
            or self._fit_update_pending
        ):
            return
        self._fit_update_pending = True
        self._fit_retry_count = 0
        self._fit_idle_source_id = GLib.idle_add(self.apply_fit_labels)

    def apply_fit_labels(self):
        if self._fit_retry_count < 10 and self._fit_labels_unallocated():
            self._fit_retry_count += 1
            return True

        self._fit_idle_source_id = None
        self._fit_update_pending = False
        self._fit_retry_count = 0
        self.fit_label_sizes()
        return False

    def _fit_labels_unallocated(self):
        for button in self.key_buttons.values():
            child = button.get_child()
            if child is None:
                continue
            labels = self._visible_button_labels(child)
            for label in labels:
                allocation = label.get_allocation()
                if allocation.width <= 1 or allocation.height <= 1:
                    return True

        return False

    @staticmethod
    def _visible_button_labels(child):
        if isinstance(child, ShrinkableLabel):
            return (child,) if child.get_visible() else ()
        if not isinstance(child, Gtk.Container):
            return ()
        return tuple(
            label
            for label in child.get_children()
            if isinstance(label, ShrinkableLabel) and label.get_visible()
        )

    def fit_label_sizes(self, key_events=None):
        if key_events is None:
            items = list(self.key_buttons.items())
            self._dirty_fit_keys.clear()
        else:
            keys = [
                key_event
                for key_event in key_events
                if key_event in self.key_buttons
            ]
            items = [(key_event, self.key_buttons[key_event]) for key_event in keys]
            self._dirty_fit_keys.difference_update(keys)
        for _key_event, button in items:
            self._fit_button_labels(button)

    def _fit_button_labels(self, button):
        child = button.get_child()
        if child is None:
            return
        font_family = getattr(self.host, "key_font_family", "")
        if isinstance(child, ShrinkableLabel):
            if child.get_visible():
                child.fit_text(self.key_font_size, font_family)
            return
        if not isinstance(child, Gtk.Container):
            return

        labels = list(self._visible_button_labels(child))
        primary = next(
            (label for label in labels if label._font_scale == 1.0),
            None,
        )
        primary_font_size = self.key_font_size
        if primary is not None:
            primary.fit_text(primary_font_size, font_family)
            primary_font_size *= primary._fit_scale
        for label in labels:
            if label is primary:
                continue
            label.fit_text(primary_font_size, font_family)

        self.shrink_key_labels_to_fit(child, labels)

    def _reset_key_label_fonts(self, widget):
        if isinstance(widget, ShrinkableLabel):
            widget.reset_font_override()
            return
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                self._reset_key_label_fonts(child)

    def refresh_key_font(self):
        if self.grid is not None:
            self._reset_key_label_fonts(self.grid)
        for label in self._simple_labels.values():
            label.reset_font_override()
        for entry in self._overlay_labels.values():
            for role in ("primary", "shifted", "altgr"):
                label = entry.get(role)
                if label is not None:
                    label.reset_font_override()
        self.schedule_fit_labels()

    def shrink_key_labels_to_fit(self, container, labels):
        """Shrink all key labels until their visible boxes do not overlap."""
        if len(labels) < 2:
            return

        allocation = container.get_allocation()
        width, height = allocation.width, allocation.height
        if width <= 1 or height <= 1:
            return

        roles = {
            label: getattr(label, "_key_label_role", None) for label in labels
        }
        primary = next(
            (label for label, role in roles.items() if role == "primary"),
            None,
        )
        if primary is None:
            return
        if not any(role in ("shifted", "altgr") for role in roles.values()):
            return

        sizes = {label: label.measure_text_size() for label in labels}
        has_shifted = any(role == "shifted" for role in roles.values())
        pad = 0.5

        def boxes(scale):
            result = {}
            for label, (text_width, text_height) in sizes.items():
                box_width = text_width * scale
                box_height = text_height * scale
                role = roles[label]
                if role == "primary":
                    x = label.get_margin_start()
                    if has_shifted:
                        y = (height - box_height) / 2.0
                    else:
                        y = label.get_margin_top()
                else:
                    x = width - label.get_margin_end() - box_width
                    if role == "shifted":
                        y = label.get_margin_top()
                    else:
                        y = height - label.get_margin_bottom() - box_height
                result[label] = (x, y, box_width, box_height)
            return result

        def fits(scale):
            values = list(boxes(scale).values())
            for x, y, box_width, box_height in values:
                if (
                    x < -0.01
                    or y < -0.01
                    or x + box_width > width + 0.01
                    or y + box_height > height + 0.01
                ):
                    return False
            for index, first in enumerate(values):
                for second in values[index + 1 :]:
                    ax, ay, aw, ah = first
                    bx, by, bw, bh = second
                    if (
                        ax < bx + bw + pad
                        and ax + aw + pad > bx
                        and ay < by + bh + pad
                        and ay + ah + pad > by
                    ):
                        return False
            return True

        if fits(1.0):
            return

        low, high = 0.0, 1.0
        for _ in range(24):
            middle = (low + high) / 2.0
            if fits(middle):
                low = middle
            else:
                high = middle

        scale = low
        if scale >= 0.999:
            return

        for label in labels:
            font = getattr(label, "_fit_font", None)
            if font is None:
                continue
            new_font = font.copy()
            new_size = max(1, int(round(font.get_size() * scale)))
            if font.get_size_is_absolute():
                new_font.set_absolute_size(new_size)
            else:
                new_font.set_size(new_size)
            label.override_font(new_font)
            label._fit_font = new_font
            label._fit_scale *= scale

    def _create_button_label(self, label_def: str, shifted=None, altgr=None):
        if not shifted and not altgr:
            label = ShrinkableLabel()
            label.set_label_text(label_def)
            self.host.make_shrinkable(label)
            label.show()
            return label

        overlay = Gtk.Overlay()
        primary = ShrinkableLabel()
        primary.set_label_text(label_def)
        primary.set_xalign(0.0)
        primary.set_margin_start(4)
        primary._key_label_role = "primary"
        if not shifted:
            primary.set_yalign(0.0)
            primary.set_margin_top(1)
        overlay.add(primary)

        if shifted:
            self._add_secondary_label(
                overlay, shifted, Gtk.Align.START, "shifted"
            )
        if altgr:
            self._add_secondary_label(
                overlay, altgr, Gtk.Align.END, "altgr"
            )

        self.host.make_shrinkable(overlay)
        overlay.show_all()
        return overlay

    def _add_secondary_label(self, overlay, text, valign, role):
        label = ShrinkableLabel(
            font_scale=self.host.SECONDARY_KEY_FONT_SCALE,
            min_fit_scale=0.0,
        )
        label.set_label_text(text)
        label._source_text = text
        label.set_xalign(1.0)
        label.set_yalign(0.0 if valign == Gtk.Align.START else 1.0)
        label.set_margin_end(4)
        label._key_label_role = role
        if valign == Gtk.Align.START:
            label.set_margin_top(1)
        else:
            label.set_margin_bottom(1)
        self.host.make_shrinkable(label)
        overlay.add_overlay(label)
        # The labels are only visual hints; without pass-through they would
        # cover the key and swallow pointer events in their area.
        if hasattr(overlay, "set_overlay_pass_through"):
            overlay.set_overlay_pass_through(label, True)
        label.show()
        return label

    @staticmethod
    def _set_cached_label_text(label, text):
        if getattr(label, "_source_text", None) == text:
            return
        label.set_label_text(text)
        label._source_text = text

    def _ensure_simple_label(self, key_event, primary_text):
        label = self._simple_labels.get(key_event)
        if label is None:
            label = ShrinkableLabel()
            self.host.make_shrinkable(label)
            label.show()
            self._simple_labels[key_event] = label
        self._set_cached_label_text(label, primary_text)
        return label

    def _ensure_overlay_label(self, key_event, label_spec):
        primary_text, shifted_text, altgr_text = label_spec
        entry = self._overlay_labels.get(key_event)
        if entry is None:
            overlay = Gtk.Overlay()
            primary = ShrinkableLabel()
            primary._key_label_role = "primary"
            primary.set_xalign(0.0)
            primary.set_margin_start(4)
            self.host.make_shrinkable(primary)
            overlay.add(primary)
            self.host.make_shrinkable(overlay)
            overlay.show()
            primary.show()
            entry = {
                "overlay": overlay,
                "primary": primary,
                "shifted": None,
                "altgr": None,
            }
            self._overlay_labels[key_event] = entry

        primary = entry["primary"]
        self._set_cached_label_text(primary, primary_text)
        if shifted_text:
            primary.set_yalign(0.5)
            primary.set_margin_top(0)
        else:
            primary.set_yalign(0.0)
            primary.set_margin_top(1)

        for role, text, valign in (
            ("shifted", shifted_text, Gtk.Align.START),
            ("altgr", altgr_text, Gtk.Align.END),
        ):
            secondary = entry[role]
            if text:
                if secondary is None:
                    secondary = self._add_secondary_label(
                        entry["overlay"], text, valign, role
                    )
                    entry[role] = secondary
                else:
                    self._set_cached_label_text(secondary, text)
                    if not secondary.get_visible():
                        secondary.show()
            elif secondary is not None and secondary.get_visible():
                secondary.hide()
        return entry["overlay"]

    def _apply_key_label_spec(
        self, button, key_event, label_spec, mark_dirty=True
    ):
        primary_text, shifted_text, altgr_text = label_spec
        if shifted_text or altgr_text:
            desired = self._ensure_overlay_label(key_event, label_spec)
        else:
            desired = self._ensure_simple_label(key_event, primary_text)
        current = button.get_child()
        if current is not desired:
            if current is not None:
                button.remove(current)
            button.add(desired)
            desired.show()
        button.queue_resize()
        if mark_dirty:
            self._dirty_fit_keys.add(key_event)

    def get_key_metrics(self, key_event):
        widths = {
            **KEY_WIDTHS,
            **self.host.layouts.get_layout_config().get("key_widths", {}),
        }
        heights = self.host.layouts.get_layout_config().get("key_heights", {})
        if key_event.isspace():
            width = widths.get(key_event, max(2, len(key_event)))
        else:
            width = widths.get(key_event, 2)
        return width, heights.get(key_event, 1)

    def get_key_placements(self):
        occupied = set()
        placements = []
        self._gap_placements = []
        shapes_config = self.host.layouts.get_active_key_shapes() or {}
        for row_index, keys in enumerate(self.host.layouts.get_active_key_rows()):
            col = 0
            for key_event in keys:
                width, height = self.get_key_metrics(key_event)
                if key_event.isspace():
                    self._gap_placements.append(
                        {
                            "row": row_index,
                            "col": col,
                            "width": width,
                        }
                    )
                    col += width
                    continue
                shapes = [
                    (part["dx"], part["dy"], part["width"], part["height"])
                    for part in shapes_config.get(key_event, [])
                ] or [(0, 0, width, height)]
                while True:
                    rects = [
                        (row_index + dy, col + dx, part_width, part_height)
                        for dx, dy, part_width, part_height in shapes
                    ]
                    cells = set()
                    for rect_row, rect_col, rect_width, rect_height in rects:
                        for row in range(rect_row, rect_row + rect_height):
                            for column in range(rect_col, rect_col + rect_width):
                                cells.add((row, column))
                    if not any(cell in occupied for cell in cells):
                        break
                    col += 1
                occupied.update(cells)
                primary_part = max(
                    range(len(rects)),
                    key=lambda index: (rects[index][2] * rects[index][3], index),
                )
                for part_index, (
                    rect_row,
                    rect_col,
                    rect_width,
                    rect_height,
                ) in enumerate(rects):
                    last_row = rect_row + rect_height - 1
                    last_col = rect_col + rect_width - 1
                    joins = {
                        "top": any(
                            (rect_row - 1, column) in cells
                            for column in range(rect_col, rect_col + rect_width)
                        ),
                        "bottom": any(
                            (rect_row + rect_height, column) in cells
                            for column in range(rect_col, rect_col + rect_width)
                        ),
                        "left": any(
                            (row, rect_col - 1) in cells
                            for row in range(rect_row, rect_row + rect_height)
                        ),
                        "right": any(
                            (row, rect_col + rect_width) in cells
                            for row in range(rect_row, rect_row + rect_height)
                        ),
                        "top-left": (
                            (rect_row - 1, rect_col) in cells
                            or (rect_row, rect_col - 1) in cells
                        ),
                        "top-right": (
                            (rect_row - 1, last_col) in cells
                            or (rect_row, last_col + 1) in cells
                        ),
                        "bottom-left": (
                            (last_row + 1, rect_col) in cells
                            or (last_row, rect_col - 1) in cells
                        ),
                        "bottom-right": (
                            (last_row + 1, last_col) in cells
                            or (last_row, last_col + 1) in cells
                        ),
                    }
                    placements.append(
                        {
                            "row": rect_row,
                            "key": key_event,
                            "col": rect_col,
                            "width": rect_width,
                            "height": rect_height,
                            "primary": part_index == primary_part,
                            "joins": joins,
                        }
                    )
                col += max(dx + part_width for dx, _dy, part_width, _height in shapes)
        if self._gap_placements and occupied:
            self._gap_placements = [
                gap
                for gap in self._gap_placements
                if not any(
                    (gap["row"], column) in occupied
                    for column in range(
                        gap["col"], gap["col"] + gap["width"]
                    )
                )
            ]
        return placements

    def create_keys(self, grid):
        for placement in self.get_key_placements():
            key_event = placement["key"]
            button = KeyButton()
            button.set_can_focus(False)
            if placement["primary"]:
                label_spec = self.get_key_label_spec(key_event)
                self._apply_key_label_spec(
                    button, key_event, label_spec, mark_dirty=False
                )
            else:
                label_spec = (" ", None, None)
                button.add(self._create_button_label(*label_spec))
            self.host.make_shrinkable(button)
            button.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK
                | Gdk.EventMask.BUTTON_RELEASE_MASK
                | Gdk.EventMask.POINTER_MOTION_MASK
            )
            button.connect(
                "button-press-event",
                self.host.input.on_key_button_press_event,
                key_event,
            )
            button.connect(
                "motion-notify-event",
                self.host.input.on_key_button_motion_event,
                key_event,
            )
            button.connect(
                "button-release-event",
                self.host.input.on_key_button_release_event,
                key_event,
            )
            button.connect("clicked", self.host.input.on_key_button_clicked, key_event)
            self.key_parts.setdefault(key_event, []).append(button)
            self.key_button_placements.append((button, placement))
            if placement["primary"]:
                self.key_buttons[key_event] = button
                self.key_label_cache[key_event] = label_spec
            if key_event in self.host.input.modifiers and placement["primary"]:
                self.modifier_buttons[key_event] = button
                self.host.input._update_modifier_button(key_event)
            style_context = button.get_style_context()
            for edge, joined in placement["joins"].items():
                if joined:
                    style_context.add_class(f"join-{edge}")
            grid.attach(
                button,
                placement["col"],
                placement["row"],
                placement["width"],
                placement["height"],
            )

        # Empty grid columns collapse entirely if no widget touches them.  A
        # transparent spacer in each gap keeps the horizontal breathing room
        # between key groups (for example the navigation cluster and numpad).
        for gap in self._gap_placements:
            spacer = Gtk.Box()
            spacer.set_can_focus(False)
            spacer.set_sensitive(False)
            spacer.set_size_request(0, 0)
            grid.attach(
                spacer,
                gap["col"],
                gap["row"],
                gap["width"],
                1,
            )
            spacer.show()

        self._create_join_gaps()

        self._row_gap_settings = self.host.layouts.get_visible_row_settings()
        self._row_gap_boundaries = frozenset(
            self.suppressed_row_boundaries()
        )
        self._row_gap_last_height = None
        self.apply_row_gaps()

    def _clear_join_gaps(self):
        if self._join_gap_idle_source_id is not None:
            GLib.source_remove(self._join_gap_idle_source_id)
            self._join_gap_idle_source_id = None
        self.key_join_gaps = {}
        self._join_gap_entries = []
        if self.join_layer is not None:
            for child in self.join_layer.get_children():
                self.join_layer.remove(child)

    def _create_join_gaps(self):
        self._clear_join_gaps()
        if self.join_layer is None:
            return
        parts_by_key = {}
        for button, placement in self.key_button_placements:
            parts_by_key.setdefault(placement["key"], []).append(
                (button, placement)
            )

        connected = set()
        for key_event, parts in parts_by_key.items():
            if len(parts) < 2:
                continue
            primary_style = None
            primary_button = self.key_buttons.get(key_event)
            if primary_button is not None:
                primary_style = primary_button.get_style_context()
            modifier_classes = ()
            if primary_style is not None:
                modifier_classes = tuple(
                    css_class
                    for css_class in primary_style.list_classes()
                    if css_class.startswith("modifier-")
                )
            for upper_button, upper in parts:
                for lower_button, lower in parts:
                    if upper is lower:
                        continue
                    if upper["row"] + upper["height"] != lower["row"]:
                        continue
                    overlap_start = max(upper["col"], lower["col"])
                    overlap_end = min(
                        upper["col"] + upper["width"],
                        lower["col"] + lower["width"],
                    )
                    if overlap_start >= overlap_end:
                        continue
                    gap_button = Gtk.Button()
                    gap_button.set_can_focus(False)
                    gap_button.set_relief(Gtk.ReliefStyle.NONE)
                    gap_button.set_size_request(1, 1)
                    gap_style = gap_button.get_style_context()
                    gap_style.add_class("join-gap")
                    for css_class in modifier_classes:
                        gap_style.add_class(css_class)
                    self.join_layer.put(gap_button, 0, 0)
                    gap_button.show()
                    self.key_join_gaps.setdefault(key_event, []).append(
                        gap_button
                    )
                    self._join_gap_entries.append(
                        {
                            "button": gap_button,
                            "upper": upper_button,
                            "lower": lower_button,
                        }
                    )
                    connected.add(upper_button)
                    connected.add(lower_button)

        for button in connected:
            button.connect(
                "size-allocate", self._on_join_part_size_allocate
            )
        if self._join_gap_entries:
            self.schedule_join_gap_layout()

    def _on_join_part_size_allocate(self, _widget, _allocation):
        self.schedule_join_gap_layout()

    def schedule_join_gap_layout(self):
        if self.join_layer is None or not self._join_gap_entries:
            return
        if self._join_gap_idle_source_id is not None:
            return
        self._join_gap_idle_source_id = GLib.idle_add(
            self._apply_join_gap_layout
        )

    def _apply_join_gap_layout(self):
        self._join_gap_idle_source_id = None
        self.layout_join_gaps()
        return False

    @staticmethod
    def _style_margins(button):
        style = button.get_style_context()
        margin = style.get_margin(style.get_state())
        return (
            margin.left,
            margin.top,
            margin.right,
            margin.bottom,
        )

    def layout_join_gaps(self):
        if self.join_layer is None:
            return False
        changed = False
        for entry in self._join_gap_entries:
            gap_button = entry["button"]
            upper = entry["upper"]
            lower = entry["lower"]
            upper_alloc = upper.get_allocation()
            lower_alloc = lower.get_allocation()
            if (
                upper_alloc.width <= 1
                or upper_alloc.height <= 1
                or lower_alloc.width <= 1
                or lower_alloc.height <= 1
            ):
                if gap_button.get_visible():
                    gap_button.hide()
                    changed = True
                continue
            upper_position = upper.translate_coordinates(
                self.join_layer, 0, 0
            )
            lower_position = lower.translate_coordinates(
                self.join_layer, 0, 0
            )
            if upper_position is None or lower_position is None:
                if gap_button.get_visible():
                    gap_button.hide()
                    changed = True
                continue
            upper_x, upper_y = upper_position
            lower_x, lower_y = lower_position
            u_left, _u_top, u_right, u_bottom = self._style_margins(upper)
            l_left, l_top, l_right, _l_bottom = self._style_margins(lower)
            x0 = max(
                upper_x + u_left,
                lower_x + l_left,
            )
            x1 = min(
                upper_x + upper_alloc.width - u_right,
                lower_x + lower_alloc.width - l_right,
            )
            y0 = upper_y + upper_alloc.height - u_bottom
            y1 = lower_y + l_top
            width = int(x1 - x0)
            height = int(y1 - y0)
            if width < 1 or height < 1:
                if gap_button.get_visible():
                    gap_button.hide()
                    changed = True
                continue
            x = int(x0)
            y = int(y0)
            if gap_button.get_size_request() != (width, height):
                gap_button.set_size_request(width, height)
                changed = True
            allocation = gap_button.get_allocation()
            if allocation.x != x or allocation.y != y:
                self.join_layer.move(gap_button, x, y)
                changed = True
            if not gap_button.get_visible():
                gap_button.show()
                changed = True
        return changed

    def _gap_percent(self, setting, field):
        value = setting.get(field, 0)
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and value > 0
        ):
            return float(value)
        return 0.0

    def suppressed_row_boundaries(self):
        suppressed = set()
        for _button, placement in self.key_button_placements:
            row = placement["row"]
            height = placement["height"]
            if placement["joins"]["top"]:
                suppressed.add(row - 1)
            if placement["joins"]["bottom"]:
                suppressed.add(row + height - 1)
        return suppressed

    def _distribute_gap_pixels(self, total_px, weights):
        total_weight = sum(weights)
        if total_px <= 0 or total_weight <= 0:
            return [0] * len(weights)

        exact = [total_px * weight / total_weight for weight in weights]
        values = [int(value) for value in exact]
        remainder = total_px - sum(values)
        if remainder > 0:
            order = sorted(
                range(len(weights)),
                key=lambda index: (
                    exact[index] - values[index],
                    weights[index],
                ),
                reverse=True,
            )
            for index in order[:remainder]:
                values[index] += 1
        return values

    def row_gap_metrics(self, settings, height):
        row_count = len(settings)
        if row_count <= 0:
            return None

        top_percent = [
            self._gap_percent(setting, "gap_top") for setting in settings
        ]
        bottom_percent = [
            self._gap_percent(setting, "gap_bottom") for setting in settings
        ]

        for boundary in self._row_gap_boundaries:
            if 0 <= boundary < row_count - 1:
                bottom_percent[boundary] = 0.0
                top_percent[boundary + 1] = 0.0

        total_percent = sum(top_percent) + sum(bottom_percent)
        if height > 1:
            key_height = max(
                1,
                int(height / (row_count + total_percent / 100.0)),
            )
            gap_total_px = max(0, height - row_count * key_height)
            if total_percent > 0:
                gap_px = self._distribute_gap_pixels(
                    gap_total_px,
                    top_percent + bottom_percent,
                )
                top_px = gap_px[:row_count]
                bottom_px = gap_px[row_count:]
            else:
                top_px = [0] * row_count
                bottom_px = [0] * row_count
                bottom_px[-1] = gap_total_px
        else:
            key_height = max(
                1,
                int(round(self.host.BASE_KEY_HEIGHT * self.get_layout_scale())),
            )
            top_px = [
                int(key_height * percent / 100.0) for percent in top_percent
            ]
            bottom_px = [
                int(key_height * percent / 100.0)
                for percent in bottom_percent
            ]

        return key_height, top_px, bottom_px

    def prepare_for_window_height(self, target_window_height):
        """Update key row and suggestion strip heights before shrinking.

        GtkWindow is non-resizable in docked mode and follows the preferred
        height of its content.  Recompute the row heights synchronously for the
        target height so the content prefers the smaller size as soon as the
        resize request arrives.

        The suggestion strip shares the available height with the grid and its
        height changes with the window, so it is prepared for the target total
        height as well.  Treating the old strip allocation as fixed would
        subtract too much space and shrink the key grid far too much.
        """
        if not self.key_button_placements or self.grid is None:
            return False
        if self.host.panel_mode.is_docked:
            current_window_height = 0
            try:
                current_window_height = int(self.host.get_allocated_height())
            except (AttributeError, TypeError, ValueError):
                current_window_height = 0
            if current_window_height <= 1:
                try:
                    _width, size_height = self.host.get_size()
                    current_window_height = int(size_height)
                except (AttributeError, TypeError, ValueError):
                    current_window_height = 0
            current_grid_height = int(self.grid.get_allocated_height())
            if (
                current_window_height <= 1
                or current_grid_height <= 1
                or target_window_height >= current_window_height
            ):
                return False
            suggestions_ui = self.host.suggestions_ui
            revealer = suggestions_ui.suggestion_revealer
            current_revealer_height = 0
            if revealer is not None and (
                suggestions_ui.is_suggestion_strip_visible()
            ):
                try:
                    current_revealer_height = max(
                        0, int(revealer.get_allocated_height())
                    )
                except (AttributeError, TypeError, ValueError):
                    current_revealer_height = 0
            fixed_height = max(
                0,
                current_window_height
                - current_grid_height
                - current_revealer_height,
            )
            target_height = int(round(float(target_window_height)))
            target_available = max(1, target_height - fixed_height)
            width = 0
            try:
                width, _height = self.host.get_size()
                width = int(width)
            except (AttributeError, TypeError, ValueError):
                width = 0
            if width <= 1:
                try:
                    width = int(self.host.get_allocated_width())
                except (AttributeError, TypeError, ValueError):
                    width = 0
            target_scale = self.get_layout_scale_for_size(
                width, target_height
            )
            target_revealer_height = 0
            try:
                target_revealer_height = max(
                    0,
                    int(
                        suggestions_ui.prepare_for_window_height(
                            target_available, target_scale
                        )
                    ),
                )
            except (AttributeError, TypeError, ValueError, OverflowError):
                target_revealer_height = current_revealer_height
            target_grid_height = max(
                1, target_available - target_revealer_height
            )
            return self.apply_row_gaps(target_grid_height)
        return False

    def schedule_row_gap_update(self, height):
        self._row_gap_pending_height = height
        if self._row_gap_update_pending:
            return
        self._row_gap_update_pending = True
        GLib.idle_add(self._apply_pending_row_gaps)

    def _apply_pending_row_gaps(self):
        self._row_gap_update_pending = False
        height = self._row_gap_pending_height
        self._row_gap_pending_height = None
        self.apply_row_gaps(height)
        return False

    def apply_row_gaps(self, height=None):
        if self._applying_row_gaps or not self.key_button_placements:
            return False

        if height is None:
            height = self.grid.get_allocated_height() if self.grid else 0
        if height == self._row_gap_last_height:
            return False

        settings = self._row_gap_settings
        if not settings:
            settings = self.host.layouts.get_visible_row_settings()
            self._row_gap_settings = settings
        if not settings:
            return False

        metrics = self.row_gap_metrics(settings, height)
        if metrics is None:
            return False

        key_height, top_px, bottom_px = metrics
        changed = False
        self._applying_row_gaps = True
        try:
            for button, placement in self.key_button_placements:
                row = placement["row"]
                row_span = placement["height"]
                if row < 0 or row + row_span > len(settings):
                    continue

                internal_gap = sum(
                    bottom_px[boundary] + top_px[boundary + 1]
                    for boundary in range(row, row + row_span - 1)
                )
                desired_height = key_height * row_span + internal_gap
                desired_top = top_px[row]
                desired_bottom = bottom_px[row + row_span - 1]

                if button.set_row_height(desired_height):
                    changed = True
                if button.get_margin_top() != desired_top:
                    button.set_margin_top(desired_top)
                    changed = True
                if button.get_margin_bottom() != desired_bottom:
                    button.set_margin_bottom(desired_bottom)
                    changed = True
        finally:
            self._applying_row_gaps = False

        self._row_gap_last_height = height
        if changed:
            self._force_row_gap_relayout()
        return changed

    def _force_row_gap_relayout(self):
        """Force GTK to recompute the whole allocation chain.

        GtkGrid can keep stale row allocations when a child's preferred
        height changes during a resize. Checking the window and its
        intermediate containers avoids rebuilding the whole key grid.
        """
        for widget in (
            self.grid,
            self.grid_overlay,
            self.host.get_child(),
            self.host,
        ):
            if widget is not None:
                widget.queue_resize()
        if self._row_gap_check_pending:
            return
        self._row_gap_check_pending = True
        GLib.idle_add(self._check_row_gap_relayout)

    def _check_row_gap_relayout(self):
        self._row_gap_check_pending = False
        for widget in (
            self.grid,
            self.grid_overlay,
            self.host.get_child(),
            self.host,
        ):
            check_resize = getattr(widget, "check_resize", None)
            if check_resize is not None:
                check_resize()
        return False

    def get_button_label(self, key_event):
        key_labels = self.host.layouts.get_active_key_labels()

        if key_event == "CapsLock":
            return key_labels.get("CapsLock", "Caps")

        if key_event in MODIFIER_KEYS:
            return key_labels.get(key_event, key_event[:-2])

        shifted_map = self.host.layouts.get_active_shifted_map()
        shift_active = (
            self.host.input.modifiers["Shift_L"]
            or self.host.input.modifiers["Shift_R"]
        )
        key_label = key_labels.get(key_event, key_event)
        altgr_active = self.host.input.modifiers["Alt_R"]

        if altgr_active:
            if shift_active and key_event in self.host.layouts.altgr_shift_map:
                return self.host.layouts.altgr_shift_map[key_event]
            if key_event in self.host.layouts.altgr_map:
                return self.host.layouts.altgr_map[key_event]

        if shift_active:
            shifted_value = shifted_map.get(key_event)
            if shifted_value:
                # Letters whose Shift level is their uppercase form keep the
                # CapsLock/Shift inversion behaviour.  Keys whose Shift level
                # is a different character (Czech digits, Thai letters, ...)
                # must show that character instead of an auto-cased label.
                normal_case = (
                    len(key_label) == 1
                    and key_label.isalpha()
                    and shifted_value == key_label.upper()
                )
                if not normal_case:
                    return shifted_value

        if len(key_label) == 1 and key_label.isalpha():
            uppercase_active = shift_active != self.host.input.caps_lock_active
            return key_label.upper() if uppercase_active else key_label.lower()

        return key_label

    def get_key_label_spec(self, key_event):
        """Return the primary, shifted and AltGr labels for a key."""
        primary = self.get_button_label(key_event)
        if key_event in MODIFIER_KEYS or key_event == "CapsLock":
            return primary, None, None

        shift_active = (
            self.host.input.modifiers["Shift_L"]
            or self.host.input.modifiers["Shift_R"]
        )
        altgr_active = self.host.input.modifiers["Alt_R"]
        if shift_active or altgr_active:
            # With a character modifier held down the key only shows the
            # character it will actually emit.
            return primary, None, None

        return (
            primary,
            self.get_button_shifted_label(key_event, primary),
            self.get_button_altgr_label(key_event, primary),
        )

    def get_button_shifted_label(self, key_event, primary):
        mode = self.host.show_shifted_values
        if mode == SHIFTED_VALUES_OFF:
            return None

        shifted = self.host.layouts.get_active_shifted_map().get(key_event)
        if not shifted or shifted == primary:
            return None
        if mode == SHIFTED_VALUES_NON_LETTERS and shifted.isalpha():
            return None
        return shifted

    def get_button_altgr_label(self, key_event, primary):
        if not self.host.show_altgr_values:
            return None

        altgr = self.host.layouts.altgr_map.get(key_event)
        if not altgr or altgr == primary:
            return None
        return altgr

    def update_key_labels(self):
        changed = False
        for key_event, button in self.key_buttons.items():
            label_spec = self.get_key_label_spec(key_event)
            if self.key_label_cache.get(key_event) == label_spec:
                continue
            self.key_label_cache[key_event] = label_spec
            self._apply_key_label_spec(
                button, key_event, label_spec, mark_dirty=True
            )
            changed = True
        if changed:
            self.grid.queue_resize()
            self.schedule_sync_label_fit()

    def set_show_altgr_values(self, enabled, sync_controls=True):
        self.host.appearance_ui.set_show_altgr_values(
            self.host.appearance_ui.active_mode(),
            enabled,
            sync_controls=sync_controls,
        )

    def set_show_shifted_values(self, mode, sync_controls=True):
        self.host.appearance_ui.set_show_shifted_values(
            self.host.appearance_ui.active_mode(),
            mode,
            sync_controls=sync_controls,
        )

    def normalize_shifted_values_mode(self, mode):
        value = str(mode).strip().lower().replace("-", "_")
        return value if value in SHIFTED_VALUES_MODES else SHIFTED_VALUES_OFF
