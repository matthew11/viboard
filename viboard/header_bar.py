"""Header bar construction, layout and its lock/repeat controls."""

from .constants import APP_DISPLAY_NAME, HOLD_PRIORITIES
from .gtk import Gdk, Gtk
from .header_layout import layout_for_mode


from .context import ControllerBase


class HeaderController(ControllerBase):
    """Builds the header bar and handles its own buttons."""

    def __init__(self, host):
        super().__init__(host)
        self.header = None
        if not host.lockscreen_mode:
            self.header = Gtk.HeaderBar()
            self.header.set_title(APP_DISPLAY_NAME)
            self.header.set_show_close_button(True)
        self.title_label = None
        self.opacity_adjustment = None
        self.opacity_scale = None
        self.opacity_icon = None
        self.opacity_control = None
        self.lock_button = None
        self.key_repeat_button = None
        self.auto_visibility_button = None
        self.layout_selector = None
        self.layout_selector_menu = None
        self.menu_button = None
        self._lock_press_active = False
        self._key_repeat_press_active = False
        self._auto_visibility_press_active = False
        self._content_header = False
        self._syncing_layout_items = False
        self._header_layouts = None

    def create_settings(self):
        if self.header is None:
            return
        self.title_label = self.host.make_shrinkable(Gtk.Label(label=APP_DISPLAY_NAME))
        self.title_label.set_name("header-title")
        self.header.set_custom_title(self.title_label)

        self.opacity_adjustment = Gtk.Adjustment.new(
            float(self.host.theme.opacity), 0.0, 1.0, 0.05, 0.05, 0.0
        )
        self.opacity_scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL,
            adjustment=self.opacity_adjustment,
        )
        self.opacity_scale.set_name("opacity-scale")
        self.opacity_scale.set_digits(2)
        self.opacity_scale.set_draw_value(True)
        self.opacity_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.opacity_scale.set_tooltip_text("opacity")
        self.opacity_scale.set_size_request(70, 18)
        self.opacity_scale.connect("value-changed", self.host.theme.on_opacity_changed)

        self.opacity_icon = Gtk.Label(label="◐")
        self.opacity_icon.set_name("opacity-icon")
        self.opacity_icon.set_tooltip_text("opacity")
        self.opacity_control = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        self.opacity_control.set_name("opacity-control")
        self.opacity_control.set_tooltip_text("opacity")
        self.opacity_control.pack_start(self.opacity_icon, False, False, 0)
        self.opacity_control.pack_start(self.opacity_scale, True, True, 0)

        self.lock_button = Gtk.Button()
        self.lock_button.set_name("layout-lock-button")
        self.lock_button.set_relief(Gtk.ReliefStyle.NONE)
        self.lock_button.set_valign(Gtk.Align.CENTER)
        self.lock_button.set_can_focus(False)
        self.lock_button.set_tooltip_text(
            "Lock layout (ignore screen orientation changes)"
        )
        self.lock_button.set_image(self.create_lock_icon())
        # Handle raw press/release events instead of relying on the button's
        # built-in gesture: some touchscreens deliver pointer events without the
        # enter/leave events that GtkButton needs, so a plain activation would
        # not toggle on touch. The keyboard keys use the same approach.
        self.lock_button.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
        )
        self.lock_button.connect(
            "button-press-event", self.on_lock_button_press_event
        )
        self.lock_button.connect(
            "button-release-event", self.on_lock_button_release_event
        )
        self.update_lock_button_appearance()

        self.key_repeat_button = Gtk.Button()
        self.key_repeat_button.set_name("key-repeat-button")
        self.key_repeat_button.set_relief(Gtk.ReliefStyle.NONE)
        self.key_repeat_button.set_valign(Gtk.Align.CENTER)
        self.key_repeat_button.set_can_focus(False)
        self.key_repeat_button.set_tooltip_text(
            "Key repeat (hold a key to repeat)"
        )
        self.key_repeat_button.set_image(self.create_key_repeat_icon())
        self.key_repeat_button.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
        )
        self.key_repeat_button.connect(
            "button-press-event", self.on_key_repeat_button_press_event
        )
        self.key_repeat_button.connect(
            "button-release-event", self.on_key_repeat_button_release_event
        )
        self.update_key_repeat_button_appearance()

        self.auto_visibility_button = Gtk.Button()
        self.auto_visibility_button.set_name("auto-visibility-button")
        self.auto_visibility_button.set_relief(Gtk.ReliefStyle.NONE)
        self.auto_visibility_button.set_valign(Gtk.Align.CENTER)
        self.auto_visibility_button.set_can_focus(False)
        self.auto_visibility_button.set_tooltip_text(
            "Automatic show and hide on text focus"
        )
        self.auto_visibility_button.set_image(
            self.create_auto_visibility_icon()
        )
        self.auto_visibility_button.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
        )
        self.auto_visibility_button.connect(
            "button-press-event",
            self.on_auto_visibility_button_press_event,
        )
        self.auto_visibility_button.connect(
            "button-release-event",
            self.on_auto_visibility_button_release_event,
        )
        self.update_auto_visibility_button_appearance()

        self.layout_selector = Gtk.MenuButton()
        self.layout_selector.set_tooltip_text("Layout for the current orientation")
        self.layout_selector.set_name("layout-selector")
        self.layout_selector.set_can_focus(False)
        self.layout_selector.get_style_context().add_class("header-button")
        self.layout_selector.get_style_context().add_class("titlebutton")
        self.layout_selector_menu = Gtk.Menu()
        self.layout_selector_menu.get_style_context().add_class("viboard-menu")
        self.layout_selector.set_popup(self.layout_selector_menu)

        choices = self.host.layouts.get_layout_choices_for_language(
            self.host.language
        )
        if not choices:
            # Fallback: show all layouts if none match current language.
            choices = self.host.layouts.keyboard_layout_choices
        self.set_layout_choices(choices, self.host.layouts.keyboard_layout)

        self.menu_button = self.create_hamburger_menu()
        self.apply_header_layout()

    def set_layout_choices(self, choices, active_layout):
        if self.layout_selector is None or self.layout_selector_menu is None:
            return

        self._syncing_layout_items = True
        try:
            for child in list(self.layout_selector_menu.get_children()):
                self.layout_selector_menu.remove(child)

            group = None
            active_label = None
            for layout_key, layout_name in choices:
                item = Gtk.RadioMenuItem.new_with_label_from_widget(
                    group, layout_name
                )
                if group is None:
                    group = item
                item.connect(
                    "activate", self.on_header_layout_changed, layout_key
                )
                self.layout_selector_menu.append(item)
                if layout_key == active_layout:
                    item.set_active(True)
                    active_label = layout_name

            self.layout_selector_menu.show_all()
            if active_label is not None:
                self.layout_selector.set_label(active_label)
            elif choices:
                self.layout_selector.set_label(choices[0][1])
        finally:
            self._syncing_layout_items = False

    def create_lock_icon(self):
        theme = Gtk.IconTheme.get_default()
        for name in (
            "view-pin-symbolic",
            "changes-prevent-symbolic",
            "emblem-important-symbolic",
        ):
            if theme is not None and theme.has_icon(name):
                return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
        return Gtk.Label(label="📌")

    def create_key_repeat_icon(self):
        theme = Gtk.IconTheme.get_default()
        for name in (
            "media-playlist-repeat-symbolic",
            "view-refresh-symbolic",
            "edit-redo-symbolic",
        ):
            if theme is not None and theme.has_icon(name):
                return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
        return Gtk.Label(label="↻")

    def create_auto_visibility_icon(self):
        theme = Gtk.IconTheme.get_default()
        for name in (
            "preferences-desktop-accessibility-symbolic",
            "input-keyboard-symbolic",
            "view-reveal-symbolic",
        ):
            if theme is not None and theme.has_icon(name):
                return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
        return Gtk.Label(label="◉")

    def create_header_item(self, item):
        item_id = item.get("id") if isinstance(item, dict) else item
        widgets = {
            "layout_lock": self.lock_button,
            "key_repeat": self.key_repeat_button,
            "auto_visibility": self.auto_visibility_button,
            "layout_selector": self.layout_selector,
            "opacity": self.opacity_control,
            "menu": self.menu_button,
        }
        widget = widgets.get(item_id)
        if widget is not None:
            return widget
        if item_id == "separator":
            return Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        if item_id == "spacer":
            spacer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            spacer.set_hexpand(True)
            return spacer
        return None

    def apply_header_layout(self):
        """Pack the header widgets according to the configured layout."""
        if self.header is None:
            return
        for child in list(self.header.get_children()):
            self.header.remove(child)
        layout = layout_for_mode(self._header_layouts, self.host.window_mode)
        if not layout.get("enabled", True):
            self._content_header = False
            parent = self.header.get_parent()
            if parent is not None and parent is not self:
                parent.remove(self.header)
            self.host.set_titlebar(None)
            return
        self.header.set_show_close_button(layout.get("show_close", True))
        center_ids = [
            item.get("id") if isinstance(item, dict) else item
            for item in layout.get("center", [])
        ]
        if "title" in center_ids:
            self.header.set_custom_title(self.title_label)
        else:
            self.header.set_custom_title(None)
            self.header.set_title("")
        for item in layout.get("left", []):
            widget = self.create_header_item(item)
            if widget is not None:
                self.header.pack_start(widget)
        # Gtk.HeaderBar's pack_end() prepends each child, so pack the visual
        # right-to-left order.
        for item in reversed(layout.get("right", [])):
            widget = self.create_header_item(item)
            if widget is not None:
                self.header.pack_end(widget)
        if not self._content_header:
            self.host.set_titlebar(self.header)
        for child in self.header.get_children():
            self.host.make_shrinkable(child)

    def use_content_header(self, enabled):
        """Use the header as regular content instead of a window titlebar.

        gtk-layer-shell forces the surface to be undecorated, which hides a
        Gtk.HeaderBar set through set_titlebar(). Docked mode therefore packs
        the same header at the top of the content box.
        """
        if self.header is None:
            return
        layout = layout_for_mode(self._header_layouts, self.host.window_mode)
        if not layout.get("enabled", True):
            self._content_header = False
            parent = self.header.get_parent()
            if parent is not None and parent is not self:
                parent.remove(self.header)
            self.host.set_titlebar(None)
            return
        content = self.host.get_child()
        if content is None:
            return
        if enabled:
            self._content_header = True
            if self.host.get_titlebar() is self.header:
                self.host.set_titlebar(None)
            parent = self.header.get_parent()
            if parent is not None and parent is not content:
                parent.remove(self.header)
            if self.header.get_parent() is not content:
                content.pack_start(self.header, False, False, 0)
            content.reorder_child(self.header, 0)
        else:
            self._content_header = False
            parent = self.header.get_parent()
            if parent is not None and parent is not self:
                parent.remove(self.header)
            self.host.set_titlebar(self.header)
        self.header.show_all()

    def set_header_layout(self, layouts):
        """Apply and persist a header layout (used by a future settings UI)."""
        self._header_layouts = layouts
        self.host.header_layout = dump_header_layout(layouts)
        self.apply_header_layout()
        self.host.settings_io.save_settings()

    def create_hamburger_menu(self):
        menu = Gtk.Menu()
        menu.get_style_context().add_class("viboard-menu")

        settings_item = Gtk.MenuItem(label="Settings")
        settings_item.connect("activate", self.host.settings_ui.open_settings_dialog)
        menu.append(settings_item)

        about_item = Gtk.MenuItem(label="About")
        about_item.connect("activate", self.host.tray.on_tray_about)
        menu.append(about_item)

        homepage_item = Gtk.MenuItem(label="Homepage")
        homepage_item.connect("activate", self.host.tray.on_tray_homepage)
        menu.append(homepage_item)

        report_bugs_item = Gtk.MenuItem(label="Report bugs")
        report_bugs_item.connect("activate", self.host.tray.on_report_bugs)
        menu.append(report_bugs_item)

        menu.append(Gtk.SeparatorMenuItem())

        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self.host.tray.on_tray_quit)
        menu.append(quit_item)

        menu.show_all()

        menu_button = Gtk.MenuButton()
        menu_button.set_popup(menu)
        menu_button.set_label("☰")
        menu_button.set_name("headbar-button")
        menu_button.set_tooltip_text("Menu")
        menu_button.set_can_focus(False)
        menu_button.get_style_context().add_class("header-button")
        menu_button.get_style_context().add_class("titlebutton")
        return menu_button

    def on_lock_button_press_event(self, widget, event):
        if event.button != 1:
            return False
        self._lock_press_active = True
        # Never show the focus ring, even if the theme or the compositor tries
        # to focus the button.
        widget.unset_state_flags(Gtk.StateFlags.FOCUSED)
        return False

    def on_lock_button_release_event(self, widget, event):
        if event.button != 1:
            return False
        if self._lock_press_active:
            self._lock_press_active = False
            allocation = widget.get_allocation()
            inside = allocation.width <= 1 or (
                0 <= event.x <= allocation.width
                and 0 <= event.y <= allocation.height
            )
            if inside:
                self.set_layout_lock(not self.host.layout_lock)
        return False

    def update_lock_button_appearance(self):
        if self.lock_button is None:
            return
        style = self.lock_button.get_style_context()
        if self.host.layout_lock:
            style.add_class("checked")
        else:
            style.remove_class("checked")
        # While the pointer hovers the button GTK keeps the prelight style
        # cached, so a class change is not repainted until the pointer leaves.
        # Force the style to be re-resolved and the button redrawn right away.
        self.lock_button.reset_style()
        self.lock_button.queue_draw()

    def set_layout_lock(self, enabled, sync_controls=True):
        enabled = bool(enabled)
        if enabled == self.host.layout_lock:
            return

        self.host.layout_lock = enabled
        if sync_controls:
            self.sync_layout_lock_controls()
        if not enabled:
            # Unlocking returns to the layout for the current orientation.
            self.host.layouts.apply_orientation_layout()
        self.host.settings_io.save_settings()

    def sync_layout_lock_controls(self):
        self.update_lock_button_appearance()
        if self.host.settings_ui.settings_layout_lock_check is not None:
            if self.host.settings_ui.settings_layout_lock_check.get_active() != self.host.layout_lock:
                self.host.settings_ui.settings_layout_lock_check.set_active(self.host.layout_lock)
        self.host.tray.sync_tray_items()

    def on_key_repeat_button_press_event(self, widget, event):
        if event.button != 1:
            return False
        self._key_repeat_press_active = True
        widget.unset_state_flags(Gtk.StateFlags.FOCUSED)
        return False

    def on_key_repeat_button_release_event(self, widget, event):
        if event.button != 1:
            return False
        if self._key_repeat_press_active:
            self._key_repeat_press_active = False
            allocation = widget.get_allocation()
            inside = allocation.width <= 1 or (
                0 <= event.x <= allocation.width
                and 0 <= event.y <= allocation.height
            )
            if inside:
                self.set_key_repeat_enabled(not self.host.key_repeat_enabled)
        return False

    def update_key_repeat_button_appearance(self):
        if self.key_repeat_button is None:
            return
        style = self.key_repeat_button.get_style_context()
        if self.host.key_repeat_enabled:
            style.add_class("checked")
        else:
            style.remove_class("checked")
        self.key_repeat_button.reset_style()
        self.key_repeat_button.queue_draw()

    def set_key_repeat_enabled(self, enabled, sync_controls=True):
        enabled = bool(enabled)
        if enabled == self.host.key_repeat_enabled:
            return

        self.host.key_repeat_enabled = enabled
        if not enabled:
            self.host.input.stop_key_repeat()
        if sync_controls:
            self.host.settings_ui.sync_hold_controls()
        self.host.settings_io.save_settings()

    def on_auto_visibility_button_press_event(self, widget, event):
        if event.button != 1:
            return False
        self._auto_visibility_press_active = True
        widget.unset_state_flags(Gtk.StateFlags.FOCUSED)
        return False

    def on_auto_visibility_button_release_event(self, widget, event):
        if event.button != 1:
            return False
        if self._auto_visibility_press_active:
            self._auto_visibility_press_active = False
            allocation = widget.get_allocation()
            inside = allocation.width <= 1 or (
                0 <= event.x <= allocation.width
                and 0 <= event.y <= allocation.height
            )
            if inside:
                self.set_auto_visibility_enabled(
                    not self.host.auto_visibility_enabled
                )
        return False

    def update_auto_visibility_button_appearance(self):
        if self.auto_visibility_button is None:
            return
        style = self.auto_visibility_button.get_style_context()
        if self.host.auto_visibility_enabled:
            style.add_class("checked")
        else:
            style.remove_class("checked")
        self.auto_visibility_button.reset_style()
        self.auto_visibility_button.queue_draw()

    def set_auto_visibility_enabled(self, enabled, sync_controls=True):
        enabled = bool(enabled)
        if enabled == self.host.auto_visibility_enabled:
            if sync_controls:
                self.sync_auto_visibility_controls()
            return

        self.host.auto_visibility_enabled = enabled
        app = self.host.get_application()
        if app is not None and hasattr(app, "auto_show"):
            app.auto_show.set_enabled(enabled)
        if sync_controls:
            self.sync_auto_visibility_controls()
        self.host.settings_io.save_settings()

    def sync_auto_visibility_controls(self):
        self.update_auto_visibility_button_appearance()
        check = self.host.settings_ui.settings_auto_visibility_check
        if check is not None:
            if check.get_active() != self.host.auto_visibility_enabled:
                check.set_active(self.host.auto_visibility_enabled)
        self.host.settings_ui.update_auto_visibility_sensitivity()

    def set_hold_mode(self, mode, sync_controls=True):
        mode = str(mode)
        if mode not in HOLD_PRIORITIES:
            return
        if mode == self.host.hold_priority:
            return

        self.host.hold_priority = mode
        if sync_controls:
            self.host.settings_ui.sync_hold_controls()
        self.host.settings_io.save_settings()

    def on_header_layout_changed(self, widget, layout_key):
        if self._syncing_layout_items:
            return
        if (
            layout_key is not None
            and layout_key != self.host.layouts.keyboard_layout
        ):
            self.host.layouts.set_keyboard_layout(layout_key)
