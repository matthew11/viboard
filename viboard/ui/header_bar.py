"""Header bar construction, layout and its lock/repeat controls."""
import copy
import logging
from typing import Any

from ..constants import (
    APP_DISPLAY_NAME,
    HOLD_PRIORITIES,
    LEGACY_MODIFIER_CLASSES,
    MENU_ICON_ABOUT_FALLBACKS,
    MENU_ICON_HOMEPAGE_FALLBACKS,
    MENU_ICON_QUIT_FALLBACKS,
    MENU_ICON_REPORT_BUGS_FALLBACKS,
    MENU_ICON_SETTINGS_FALLBACKS,
    MODIFIER_DIRECT_LOCKED,
    MODIFIER_KEYS,
    MODIFIER_LOCKED,
    MODIFIER_ONESHOT,
    MODIFIER_STATE_CLASSES,
)
from ..context import ControllerBase, HeaderHost
from ..gtk import Gdk, GLib, Gtk, Pango
from ..platform.panel import WINDOW_MODE_DOCK_BOTTOM, WINDOW_MODE_DOCK_TOP, WINDOW_MODE_FLOATING
from .appearance import APPEARANCE_MODES, is_lockscreen_profile
from .header_layout import (
    HEADER_HEIGHT_DEFAULT,
    HEADER_ITEM_REGISTRY,
    HEADER_SECTION_LEFT,
    HEADER_SECTION_RIGHT,
    HEADER_SECTIONS,
    get_item_option,
    header_item_available,
    header_item_lockscreen_allowed,
    normalize_header_height,
    normalize_item_options,
    normalize_option_value,
)
from .ui_availability import (
    AUTO_VISIBILITY_TOOLTIP,
    AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP,
    DOCKING_UNAVAILABLE_TOOLTIP,
    auto_visibility_available,
    docking_available,
)
from .widgets import ShrinkableLabel, create_image_menu_item

logger = logging.getLogger(__name__)


class HeaderController(ControllerBase[HeaderHost]):
    """Builds the header bar and handles its own buttons."""

    def __init__(self, host):
        super().__init__(host)
        self.header = Gtk.HeaderBar()
        self.header.get_style_context().add_class("viboard-headerbar")
        self.header.set_title(APP_DISPLAY_NAME)
        self.header.set_show_close_button(True)
        self.title_label = None
        self.empty_title_label = None
        self.opacity_adjustment = None
        self.opacity_scale = None
        self.opacity_icon = None
        self.opacity_control = None
        self.lock_button = None
        self.key_repeat_button = None
        self.auto_visibility_button = None
        self.dock_bottom_button = None
        self.dock_top_button = None
        self.theme_selector = None
        self.theme_selector_menu = None
        self.theme_menu_items = {}
        self.close_button = None
        self.reload_layout_button = None
        self.layout_selector = None
        self.layout_selector_menu = None
        self.menu_button = None
        self._lock_press_active = False
        self._key_repeat_press_active = False
        self._auto_visibility_press_active = False
        self._syncing_theme_menu = False
        self._dock_press_active = {
            WINDOW_MODE_DOCK_BOTTOM: False,
            WINDOW_MODE_DOCK_TOP: False,
        }
        self._content_header = False
        self._collapsed_titlebar_widget = None
        self.header_key_buttons = []
        self._syncing_layout_items = False
        self._syncing_opacity = False
        self._menu_resize_id = None

    def _header_item_available(self, item):
        item_id = item.get("id") if isinstance(item, dict) else item
        capabilities = getattr(self.host.desktop, "capabilities", None)
        features = getattr(capabilities, "lockscreen_features", ())
        return header_item_available(
            item_id,
            lockscreen=self.host.lockscreen_mode,
            lockscreen_features=features,
        )

    def _set_tooltip(self, widget, text):
        if widget is not None and not self.host.lockscreen_mode:
            widget.set_tooltip_text(text)

    def create_settings(self):
        if self.header is None:
            return
        self._create_title_widgets()
        self._create_opacity_control()
        self._create_lock_button()
        self._create_key_repeat_button()
        self._create_auto_visibility_button()
        self._create_dock_buttons()
        self._create_theme_selector()
        self._create_window_buttons()
        self._create_layout_selector()
        self.menu_button = self.create_hamburger_menu()
        self.apply_header_layout()

    def _create_title_widgets(self) -> None:
        self.title_label = self.host.make_shrinkable(Gtk.Label(label=APP_DISPLAY_NAME))
        self.title_label.set_name("header-title")
        self.empty_title_label = Gtk.Label(label="")
        self.empty_title_label.set_can_focus(False)
        self.header.set_custom_title(self.title_label)

    def _create_opacity_control(self) -> None:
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
        self._set_tooltip(self.opacity_scale, "opacity")
        self.opacity_scale.set_size_request(70, 18)
        self.opacity_scale.connect("value-changed", self.on_opacity_scale_changed)

        self.opacity_icon = Gtk.Label(label="◐")
        self.opacity_icon.set_name("opacity-icon")
        self._set_tooltip(self.opacity_icon, "opacity")
        self.opacity_control = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        self.opacity_control.set_name("opacity-control")
        self.opacity_control.set_hexpand(True)
        self._set_tooltip(self.opacity_control, "opacity")
        self.opacity_control.pack_start(self.opacity_icon, False, False, 0)
        self.opacity_control.pack_start(self.opacity_scale, True, True, 0)

    def _create_lock_button(self) -> None:
        self.lock_button = Gtk.Button()
        self.lock_button.set_name("layout-lock-button")
        self.lock_button.set_relief(Gtk.ReliefStyle.NONE)
        self.lock_button.set_valign(Gtk.Align.CENTER)
        self.lock_button.set_can_focus(False)
        self._set_tooltip(
            self.lock_button,
            "Lock layout (ignore screen orientation changes)",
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

    def _create_key_repeat_button(self) -> None:
        self.key_repeat_button = Gtk.Button()
        self.key_repeat_button.set_name("key-repeat-button")
        self.key_repeat_button.set_relief(Gtk.ReliefStyle.NONE)
        self.key_repeat_button.set_valign(Gtk.Align.CENTER)
        self.key_repeat_button.set_can_focus(False)
        self._set_tooltip(
            self.key_repeat_button,
            "Key repeat (hold a key to repeat)",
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

    def _create_auto_visibility_button(self) -> None:
        self.auto_visibility_button = Gtk.Button()
        self.auto_visibility_button.set_name("auto-visibility-button")
        self.auto_visibility_button.set_relief(Gtk.ReliefStyle.NONE)
        self.auto_visibility_button.set_valign(Gtk.Align.CENTER)
        self.auto_visibility_button.set_can_focus(False)
        self._set_tooltip(
            self.auto_visibility_button, AUTO_VISIBILITY_TOOLTIP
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

    def _create_dock_buttons(self) -> None:
        self.dock_bottom_button = self.create_dock_button(
            "dock-bottom-button",
            "Dock the keyboard to the bottom edge",
            self.create_dock_bottom_icon(),
            WINDOW_MODE_DOCK_BOTTOM,
        )
        self.dock_top_button = self.create_dock_button(
            "dock-top-button",
            "Dock the keyboard to the top edge",
            self.create_dock_top_icon(),
            WINDOW_MODE_DOCK_TOP,
        )
        self.update_dock_button_appearance()
        self.sync_capability_controls()

    def _create_theme_selector(self) -> None:
        self.theme_selector = Gtk.MenuButton()
        self._set_tooltip(self.theme_selector, "Theme")
        self.theme_selector.set_name("theme-selector")
        self.theme_selector.set_can_focus(False)
        self.theme_selector.get_style_context().add_class("header-button")
        self.theme_selector.get_style_context().add_class("titlebutton")
        self.theme_selector.set_image(self.create_theme_icon())
        self.theme_selector.set_always_show_image(True)
        self.theme_selector_menu = Gtk.Menu()
        self.theme_selector_menu.get_style_context().add_class("viboard-menu")
        self.theme_selector.set_popup(self.theme_selector_menu)
        self.populate_theme_menu()
        self.refresh_theme_selector()

    def _create_window_buttons(self) -> None:
        self.close_button = Gtk.Button()
        self.close_button.set_name("close-keyboard-button")
        self.close_button.set_relief(Gtk.ReliefStyle.NONE)
        self.close_button.set_valign(Gtk.Align.CENTER)
        self.close_button.set_can_focus(False)
        self._set_tooltip(self.close_button, "Close keyboard")
        self.close_button.set_image(self.create_close_icon())
        self.close_button.connect("clicked", self.on_close_button_clicked)

        self.reload_layout_button = Gtk.Button()
        self.reload_layout_button.set_name("reload-layout-button")
        self.reload_layout_button.set_relief(Gtk.ReliefStyle.NONE)
        self.reload_layout_button.set_valign(Gtk.Align.CENTER)
        self.reload_layout_button.set_can_focus(False)
        self._set_tooltip(
            self.reload_layout_button,
            "Reload the active layout from disk",
        )
        self.reload_layout_button.set_image(self.create_reload_layout_icon())
        self.reload_layout_button._rediscover_layouts = False
        self.reload_layout_button.connect(
            "clicked", self.on_reload_layout_button_clicked
        )

    def _create_layout_selector(self) -> None:
        self.layout_selector = Gtk.MenuButton()
        self._set_tooltip(
            self.layout_selector,
            "Layout for the current orientation",
        )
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

    def _theme_menu_entries(self):
        library = self.host.theme_library
        ids = library.selector_ids()
        active_id = getattr(self.host, "theme_id", None)
        if active_id and active_id not in ids and library.get(active_id):
            ids = [*ids, active_id]
        entries = []
        for theme_id in ids:
            theme = library.get(theme_id)
            if theme is not None:
                entries.append((theme_id, theme.name))
        return entries

    def populate_theme_menu(self):
        if self.theme_selector_menu is None:
            return
        self._syncing_theme_menu = True
        try:
            for child in list(self.theme_selector_menu.get_children()):
                self.theme_selector_menu.remove(child)
            self.theme_menu_items = {}
            group = None
            for theme_id, name in self._theme_menu_entries():
                item = Gtk.RadioMenuItem.new_with_label_from_widget(
                    group, name
                )
                if group is None:
                    group = item
                item.connect(
                    "activate", self.on_header_theme_changed, theme_id
                )
                self.theme_selector_menu.append(item)
                self.theme_menu_items[theme_id] = item
            self.theme_selector_menu.show_all()
        finally:
            self._syncing_theme_menu = False

    def refresh_theme_selector(self):
        if self.theme_selector is None:
            return
        entries = self._theme_menu_entries()
        if list(self.theme_menu_items) != [item[0] for item in entries]:
            self.populate_theme_menu()
        active_label = self.host.theme.get_active_theme_name()
        active_id = getattr(self.host, "theme_id", None)
        self.theme_selector.set_label(
            self.host.theme.get_active_theme_short_label(active_label)
        )
        self._set_tooltip(
            self.theme_selector,
            f"Theme: {active_label}" if active_label else "Theme",
        )
        self._syncing_theme_menu = True
        try:
            for theme_id, item in self.theme_menu_items.items():
                item.set_active(theme_id == active_id)
        finally:
            self._syncing_theme_menu = False

    def on_header_theme_changed(self, item, theme_id):
        if self._syncing_theme_menu or not item.get_active():
            return
        self.host.appearance_ui.set_theme(
            self.host.appearance_ui.active_mode(), theme_id
        )

    def on_opacity_scale_changed(self, widget):
        if self._syncing_opacity:
            return
        self.host.appearance_ui.set_opacity(
            self.host.appearance_ui.active_mode(), widget.get_value()
        )

    def set_opacity_value(self, value):
        if self.opacity_adjustment is None:
            return
        try:
            target = float(value)
        except (TypeError, ValueError):
            return
        self._syncing_opacity = True
        try:
            if abs(self.opacity_adjustment.get_value() - target) > 1e-6:
                self.opacity_adjustment.set_value(target)
        finally:
            self._syncing_opacity = False

    def create_theme_icon(self):
        return self.create_icon_from_names(
            (
                "color-select-symbolic",
                "applications-graphics-symbolic",
                "preferences-desktop-theme-symbolic",
            ),
            "◑",
        )

    def create_close_icon(self):
        return self.create_icon_from_names(
            ("window-close-symbolic", "process-stop-symbolic"),
            "✕",
        )

    def create_reload_layout_icon(self):
        return self.create_icon_from_names(
            (
                "view-refresh-symbolic",
                "emblem-synchronizing-symbolic",
                "process-rotate-symbolic",
            ),
            "↻",
        )

    def on_close_button_clicked(self, widget):
        self.host.close()

    def on_reload_layout_button_clicked(self, widget):
        self.host.layouts.reload_current_layout(
            rediscover=bool(
                getattr(widget, "_rediscover_layouts", False)
            )
        )

    def create_lock_icon(self):
        theme = Gtk.IconTheme.get_default()
        for name in (
            "changes-prevent-symbolic",
            "lock-symbolic",
            "system-lock-screen-symbolic",
        ):
            if theme is not None and theme.has_icon(name):
                return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
        return Gtk.Label(label="🔒")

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
            "view-pin-symbolic",
            "changes-prevent-symbolic",
            "emblem-important-symbolic",
        ):
            if theme is not None and theme.has_icon(name):
                return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
        return Gtk.Label(label="📌")

    def create_dock_button(self, name, tooltip, icon, mode):
        button = Gtk.Button()
        button.set_name(name)
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_valign(Gtk.Align.CENTER)
        button.set_can_focus(False)
        self._set_tooltip(button, tooltip)
        button._available_tooltip = tooltip
        button.set_image(icon)
        button.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
        )
        button.connect(
            "button-press-event", self.on_dock_button_press_event, mode
        )
        button.connect(
            "button-release-event", self.on_dock_button_release_event, mode
        )
        return button

    def create_dock_bottom_icon(self):
        return self.create_icon_from_names(
            (
                "go-bottom-symbolic",
                "go-down-symbolic",
                "arrow-down-symbolic",
            ),
            "↓",
        )

    def create_dock_top_icon(self):
        return self.create_icon_from_names(
            (
                "go-top-symbolic",
                "go-up-symbolic",
                "arrow-up-symbolic",
            ),
            "↑",
        )

    def create_icon_from_names(self, names, fallback_label):
        theme = Gtk.IconTheme.get_default()
        for name in names:
            if theme is not None and theme.has_icon(name):
                return Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
        return Gtk.Label(label=fallback_label)

    def _resolve_header_key_label(self, key, explicit_label=None):
        if isinstance(explicit_label, str) and explicit_label.strip():
            return explicit_label.strip()
        key = str(key or "Esc").strip() or "Esc"
        if len(key) == 1:
            return key
        try:
            labels = self.host.layouts.get_active_key_labels()
        except (AttributeError, TypeError, ValueError):
            labels = {}
        return labels.get(key, key)

    def _build_header_key_spec(self, item):
        key = str(get_item_option(item, "key") or "Esc").strip() or "Esc"
        alternatives = []
        for alternative in get_item_option(item, "alternatives") or ():
            if isinstance(alternative, str):
                alternative = {"key": alternative}
            if not isinstance(alternative, dict):
                continue
            alternative_key = str(
                alternative.get("key") or ""
            ).strip()
            if not alternative_key:
                continue
            alternatives.append(
                {
                    "key": alternative_key,
                    "label": self._resolve_header_key_label(
                        alternative_key, alternative.get("label")
                    ),
                }
            )
        return {
            "key": key,
            "label": self._resolve_header_key_label(
                key, get_item_option(item, "label")
            ),
            "alternatives": tuple(alternatives),
        }

    def on_header_key_button_press(self, widget, event, item):
        return self.host.input.on_header_key_press_event(
            widget, event, self._build_header_key_spec(item)
        )

    def create_header_key_button(self, item):
        key = str(get_item_option(item, "key") or "Esc").strip() or "Esc"
        label_text = self._resolve_header_key_label(
            key, get_item_option(item, "label")
        )
        button = Gtk.Button()
        button.set_name("header-key-button")
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_valign(Gtk.Align.CENTER)
        button.set_can_focus(False)
        if not self.host.lockscreen_mode:
            button.set_tooltip_text(f"Key: {key}")
        label = ShrinkableLabel()
        label.set_label_text(label_text)
        label.set_halign(Gtk.Align.CENTER)
        label.set_valign(Gtk.Align.CENTER)
        button.add(label)
        button.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
        )
        item_copy = copy.deepcopy(item)
        button.connect(
            "button-press-event",
            self.on_header_key_button_press,
            item_copy,
        )
        button.connect(
            "motion-notify-event",
            self.host.input.on_key_button_motion_event,
            key,
        )
        button.connect(
            "button-release-event",
            self.host.input.on_key_button_release_event,
            key,
        )
        button.connect(
            "clicked",
            self.host.input.on_key_button_clicked,
            key,
        )
        self.header_key_buttons.append(
            {
                "button": button,
                "label": label,
                "item": item_copy,
                "key": key,
            }
        )
        self.update_header_key_modifier_state(key)
        return button

    def update_header_key_modifier_state(self, key_event=None):
        input_controller = getattr(self.host, "input", None)
        if input_controller is None:
            return
        for entry in self.header_key_buttons:
            key = entry["key"]
            if key not in MODIFIER_KEYS:
                continue
            if key_event is not None and key != key_event:
                continue
            state = input_controller.modifier_states.get(key)
            button = entry["button"]
            style = button.get_style_context()
            for css_class in (
                *LEGACY_MODIFIER_CLASSES,
                *MODIFIER_STATE_CLASSES,
                "checked",
            ):
                style.remove_class(css_class)
            if state == MODIFIER_ONESHOT:
                style.add_class("modifier-oneshot")
            elif state == MODIFIER_LOCKED:
                style.add_class("modifier-locked")
            elif state == MODIFIER_DIRECT_LOCKED:
                style.add_class("modifier-direct-locked")
            button.reset_style()
            button.queue_draw()
            if not self.host.lockscreen_mode:
                button.set_tooltip_text(
                    input_controller.get_modifier_tooltip(key)
                )

    def refresh_header_key_labels(self):
        for entry in self.header_key_buttons:
            item = entry["item"]
            key = str(get_item_option(item, "key") or "Esc").strip() or "Esc"
            label_text = self._resolve_header_key_label(
                key, get_item_option(item, "label")
            )
            label = entry["label"]
            if label.get_text() != label_text:
                label.set_label_text(label_text)
            if not self.host.lockscreen_mode:
                entry["button"].set_tooltip_text(f"Key: {key}")

    def create_header_item(self, item):
        item_id = item.get("id") if isinstance(item, dict) else item
        if not self._header_item_available(item_id):
            return None
        if item_id == "key" and isinstance(item, dict):
            return self.create_header_key_button(item)
        widgets = {
            "layout_lock": self.lock_button,
            "key_repeat": self.key_repeat_button,
            "auto_visibility": self.auto_visibility_button,
            "dock_bottom": self.dock_bottom_button,
            "dock_top": self.dock_top_button,
            "layout_selector": self.layout_selector,
            "theme_selector": self.theme_selector,
            "reload_layout": self.reload_layout_button,
            "close": self.close_button,
            "opacity": self.opacity_control,
            "menu": self.menu_button,
        }
        widget = widgets.get(item_id)
        if widget is not None:
            return widget
        if item_id == "separator":
            separator = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
            separator.set_name("header-separator")
            separator.get_style_context().add_class(
                "header-separator-subtle"
            )
            separator.set_hexpand(False)
            separator.set_valign(Gtk.Align.CENTER)
            separator.set_size_request(2, 24)
            return separator
        if item_id == "spacer":
            spacer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            spacer.set_name("header-spacer")
            spacer.set_hexpand(True)
            return spacer
        return None

    def _find_title_item(self, layout):
        for item in layout.get("center", []):
            if isinstance(item, dict) and item.get("id") == "title":
                return item
            if item == "title":
                return {"id": "title", "options": {}}
        return None

    def _collapse_floating_titlebar(self):
        """Keep a zero-height CSD titlebar so the floating window retains its
        compositor resize borders while the visible header is disabled."""
        for child in list(self.header.get_children()):
            self.header.remove(child)
        self.header.set_show_close_button(False)
        self.header.set_custom_title(None)
        if self._collapsed_titlebar_widget is None:
            titlebar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            titlebar.set_name("collapsed-titlebar")
            titlebar.set_size_request(-1, 0)
            # Keep the titlebar registered for CSD resize borders, but hidden
            # so it does not leave a visible one-pixel strip above the keys.
            titlebar.set_no_show_all(True)
            titlebar.hide()
            self._collapsed_titlebar_widget = titlebar
        if self.host.get_titlebar() is not self._collapsed_titlebar_widget:
            self.host.set_titlebar(self._collapsed_titlebar_widget)
        # Changing the titlebar must not change the toplevel window title:
        # desktop window rules match it (keep above, no focus, skip taskbar).
        self.host.set_title(APP_DISPLAY_NAME)

    def _restore_titlebar_header(self):
        self.header.show()

    def _hide_disabled_header(self) -> None:
        self._content_header = False
        if (
            not self.host.panel_mode.is_docked
            and not self.host.lockscreen_mode
        ):
            self._collapse_floating_titlebar()
        else:
            parent = self.header.get_parent()
            if parent is not None and parent is not self:
                parent.remove(self.header)
            self.host.set_titlebar(None)
        self._place_dock_resize_handle()
        self.host.set_title(APP_DISPLAY_NAME)

    def _sync_header_title(self, layout: Any) -> None:
        title_item = self._find_title_item(layout)
        show_title = (
            bool(get_item_option(title_item, "show"))
            if title_item is not None
            and self._header_item_available(title_item)
            else False
        )
        title_text = APP_DISPLAY_NAME
        if title_item is not None:
            custom_text = get_item_option(title_item, "text")
            if isinstance(custom_text, str) and custom_text.strip():
                title_text = custom_text.strip()
        self.apply_header_title_markup(title_text)
        if show_title and self.title_label is not None:
            self.header.set_custom_title(self.title_label)
        else:
            self.header.set_custom_title(self.empty_title_label)
            self.header.set_title("")

    def _pack_header_items(self, layout: Any) -> list[tuple[Any, Any]]:
        packed_items = []
        for item in layout.get("left", []):
            widget = self.create_header_item(item)
            if widget is not None:
                self.header.pack_start(widget)
                packed_items.append((item, widget))
        for item in reversed(layout.get("right", [])):
            widget = self.create_header_item(item)
            if widget is not None:
                self.header.pack_end(widget)
                packed_items.append((item, widget))
        return packed_items

    def _bind_header_titlebar(self) -> None:
        if (
            not self._content_header
            and not self.host.panel_mode.is_docked
            and not self.host.lockscreen_mode
        ):
            self.host.set_titlebar(self.header)

    def _compact_header_children(self) -> None:
        for child in self.header.get_children():
            self.host.make_shrinkable(child)
        self._keep_header_button_label_compact(self.layout_selector)
        self._keep_header_button_label_compact(self.theme_selector)
        self._keep_header_button_label_compact(self.menu_button)
        for entry in self.header_key_buttons:
            self._keep_header_button_label_compact(entry["button"])
        if self.opacity_icon is not None:
            self.opacity_icon.set_hexpand(False)

    def _finalize_header_layout(
        self, packed_items: list[tuple[Any, Any]]
    ) -> None:
        self.header.show_all()
        for item, widget in packed_items:
            self.apply_header_item_options(item, widget)
        if (
            (self.host.panel_mode.is_docked or self.host.lockscreen_mode)
            and not self._content_header
        ):
            self.use_content_header(True)
        self._place_dock_resize_handle()
        self._sync_menu_button_width()
        self.sync_capability_controls()
        self.host.set_title(APP_DISPLAY_NAME)

    def apply_header_layout(self) -> None:
        """Pack the header widgets according to the configured layout."""
        if self.header is None:
            return
        for child in list(self.header.get_children()):
            self.header.remove(child)
        self.header_key_buttons = []
        layout = self.host.appearance_ui.get_header(
            self.host.appearance_ui.active_mode()
        )
        if not layout.get("enabled", True):
            self._hide_disabled_header()
            return
        self._restore_titlebar_header()
        self.header.set_show_close_button(layout.get("show_close", True))
        self._sync_header_title(layout)
        packed_items = self._pack_header_items(layout)
        self._bind_header_titlebar()
        self._compact_header_children()
        self._finalize_header_layout(packed_items)


    def _place_dock_resize_handle(self):
        panel_mode = getattr(self.host, "panel_mode", None)
        if panel_mode is not None and panel_mode.is_docked:
            panel_mode.install_resize_handle()

    def apply_header_item_options(self, item, widget):
        if not isinstance(item, dict) or widget is None:
            return
        item_id = item.get("id")
        if item_id == "opacity" and self.opacity_icon is not None:
            show_icon = bool(get_item_option(item, "show_icon"))
            self.opacity_icon.set_no_show_all(not show_icon)
            self.opacity_icon.set_visible(show_icon)
        if item_id in ("opacity", "spacer", "key"):
            width = get_item_option(item, "width")
            if width:
                widget.set_hexpand(False)
                widget.set_size_request(int(width), -1)
            elif item_id == "key":
                widget.set_hexpand(False)
                widget.set_size_request(-1, -1)
            else:
                widget.set_hexpand(True)
                widget.set_size_request(-1, -1)
        if item_id == "reload_layout":
            rediscover = bool(
                get_item_option(item, "rediscover_layouts")
            )
            widget._rediscover_layouts = rediscover
            if not self.host.lockscreen_mode:
                widget.set_tooltip_text(
                    "Reload the active layout and rediscover layout files "
                    "from disk"
                    if rediscover
                    else "Reload the active layout from disk"
                )
        if item_id == "separator":
            style_descriptor = HEADER_ITEM_REGISTRY["separator"][
                "options"
            ]["style"]
            style_names = style_descriptor["choices"]
            style = (
                get_item_option(item, "style")
                or style_descriptor["default"]
            )
            thickness = get_item_option(item, "thickness") or 2
            style_context = widget.get_style_context()
            for name in style_names:
                style_context.remove_class(f"header-separator-{name}")
            style_context.add_class(f"header-separator-{style}")
            widget.set_hexpand(False)
            widget.set_valign(Gtk.Align.CENTER)
            widget.set_size_request(int(thickness), 24)

    def _keep_header_button_label_compact(self, button):
        if button is None:
            return
        for child in button.get_children():
            if isinstance(child, Gtk.Label):
                child.set_hexpand(False)

    def _sync_menu_button_width(self):
        """Keep the menu button square with the bar's actual content height."""
        button = self.menu_button
        if button is None:
            return
        height = button.get_allocated_height()
        if height <= 1:
            return
        desired_width = self._square_menu_button_width(button, height)
        if button.get_property("width-request") != desired_width:
            button.set_property("width-request", desired_width)
            self.header.queue_resize()

    def _square_menu_button_width(self, button, height):
        margin = button.get_style_context().get_property(
            "margin", Gtk.StateFlags.NORMAL
        )
        visible_height = max(0, height - margin.top - margin.bottom)
        return visible_height + margin.left + margin.right

    def on_menu_button_size_allocate(self, widget, allocation):
        desired_width = self._square_menu_button_width(
            widget, allocation.height
        )
        if widget.get_property("width-request") != desired_width:
            widget.set_property("width-request", desired_width)
            self._schedule_menu_resize()

    def _schedule_menu_resize(self):
        if self._menu_resize_id is not None:
            return
        self._menu_resize_id = GLib.idle_add(self._resize_header_for_menu)

    def _resize_header_for_menu(self):
        self._menu_resize_id = None
        if (
            self.header is not None
            and self.menu_button is not None
            and self.menu_button.get_parent() is not None
        ):
            self.header.queue_resize()
        return False

    @property
    def uses_content_header(self) -> bool:
        """Whether the header is packed into the window content area."""
        return self._content_header

    def use_content_header(self, enabled):
        """Use the header as regular content instead of a window titlebar.

        gtk-layer-shell forces the surface to be undecorated, which hides a
        Gtk.HeaderBar set through set_titlebar(). Docked mode therefore packs
        the same header at the top of the content box.
        """
        if self.header is None:
            return
        layout = self.host.appearance_ui.get_header(
            self.host.appearance_ui.active_mode()
        )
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
        self._place_dock_resize_handle()
        self.header.show_all()
        self.host.set_title(APP_DISPLAY_NAME)

    def get_header_height(self, mode):
        """Return the configured minimum height for a header mode."""
        if mode not in APPEARANCE_MODES:
            return HEADER_HEIGHT_DEFAULT
        layout = self.host.appearance_ui.get_header(mode)
        return normalize_header_height(
            layout.get("height", HEADER_HEIGHT_DEFAULT)
        )

    def set_header_height(self, mode, height):
        """Change the minimum height of one header mode and persist it."""
        if mode not in APPEARANCE_MODES:
            return
        height = normalize_header_height(height)
        if height == self.get_header_height(mode):
            return
        layout = self.host.appearance_ui.get_header(mode)
        layout["height"] = height
        self.host.appearance_ui.set_header(mode, layout)

    def get_header_enabled(self, mode):
        """Return whether the header is enabled for a mode."""
        if mode not in APPEARANCE_MODES:
            return True
        layout = self.host.appearance_ui.get_header(mode)
        return bool(layout.get("enabled", True))

    def set_header_enabled(self, mode, enabled):
        """Show or hide the header for one mode."""
        if mode not in APPEARANCE_MODES:
            return
        enabled = bool(enabled)
        if enabled == self.get_header_enabled(mode):
            return
        layout = self.host.appearance_ui.get_header(mode)
        layout["enabled"] = enabled
        self.host.appearance_ui.set_header(mode, layout)

    def get_header_title_visible(self, mode):
        """Return whether the header title is visible for a mode."""
        if mode not in APPEARANCE_MODES:
            return True
        layout = self.host.appearance_ui.get_header(mode)
        title_item = self._find_title_item(layout)
        if title_item is None:
            return False
        return bool(get_item_option(title_item, "show"))

    def set_header_title_visible(self, mode, visible):
        """Show or hide the header title for one mode."""
        if mode not in APPEARANCE_MODES:
            return
        visible = bool(visible)
        layout = self.host.appearance_ui.get_header(mode)
        items = layout.get("center")
        if not isinstance(items, list):
            items = []
            layout["center"] = items
        title_index = None
        for index, item in enumerate(items):
            if isinstance(item, dict) and item.get("id") == "title":
                title_index = index
                break
            if item == "title":
                title_index = index
                items[index] = {"id": "title", "options": {}}
                break
        if title_index is None:
            if not visible:
                return
            items.append({"id": "title", "options": {}})
            self.host.appearance_ui.set_header(mode, layout)
            return
        title_item = items[title_index]
        options = dict(title_item.get("options") or {})
        if visible:
            options.pop("show", None)
        else:
            options["show"] = False
        title_item["options"] = normalize_item_options("title", options)
        self.host.appearance_ui.set_header(mode, layout)

    def apply_header_title_markup(self, markup_text):
        if self.title_label is None:
            return
        try:
            _valid, attributes, parsed, _accel = Pango.parse_markup(
                markup_text, -1, "\0"
            )
        except GLib.Error:
            self.title_label.set_text(markup_text)
            self.title_label.set_attributes(None)
            return
        self.title_label.set_text(parsed)
        self.title_label.set_attributes(attributes)

    def get_header_title_text(self, mode):
        """Return the configured custom title text for a mode."""
        if mode not in APPEARANCE_MODES:
            return ""
        layout = self.host.appearance_ui.get_header(mode)
        title_item = self._find_title_item(layout)
        if title_item is None:
            return ""
        value = get_item_option(title_item, "text")
        return value if isinstance(value, str) else ""

    def set_header_title_text(self, mode, text):
        """Set the custom header title text for one mode."""
        if mode not in APPEARANCE_MODES:
            return
        normalized_text = text.strip() if isinstance(text, str) else ""
        layout = self.host.appearance_ui.get_header(mode)
        items = layout.get("center")
        if not isinstance(items, list):
            items = []
            layout["center"] = items
        title_index = None
        for index, item in enumerate(items):
            if isinstance(item, dict) and item.get("id") == "title":
                title_index = index
                break
            if item == "title":
                title_index = index
                items[index] = {"id": "title", "options": {}}
                break
        if title_index is None:
            if not normalized_text:
                return
            items.append(
                {
                    "id": "title",
                    "options": {"show": False, "text": normalized_text},
                }
            )
        else:
            title_item = items[title_index]
            options = dict(title_item.get("options") or {})
            if normalized_text:
                options["text"] = normalized_text
            else:
                options.pop("text", None)
            title_item["options"] = normalize_item_options("title", options)
        self.host.appearance_ui.set_header(mode, layout)

    def get_header_show_close(self, mode):
        """Return whether the built-in close button is enabled for a mode."""
        if mode not in APPEARANCE_MODES:
            return True
        layout = self.host.appearance_ui.get_header(mode)
        return bool(layout.get("show_close", True))

    def set_header_show_close(self, mode, enabled):
        """Show or hide the built-in close button for one header mode."""
        if mode not in APPEARANCE_MODES:
            return
        enabled = bool(enabled)
        if enabled == self.get_header_show_close(mode):
            return
        layout = self.host.appearance_ui.get_header(mode)
        layout["show_close"] = enabled
        self.host.appearance_ui.set_header(mode, layout)

    def set_header_item_option(self, mode, section, index, key, value):
        """Change one option of a header item and persist the layout."""
        if mode not in APPEARANCE_MODES or section not in HEADER_SECTIONS:
            return False
        layout = self.host.appearance_ui.get_header(mode)
        items = layout.get(section)
        if not isinstance(items, list):
            return False
        try:
            index = int(index)
        except (TypeError, ValueError):
            return False
        if not 0 <= index < len(items):
            return False
        item = items[index]
        if not isinstance(item, dict):
            return False
        item_id = item.get("id")
        spec = HEADER_ITEM_REGISTRY.get(item_id)
        if spec is None:
            return False
        descriptor = spec.get("options", {}).get(key)
        if descriptor is None:
            return False
        options = item.get("options")
        options = dict(options) if isinstance(options, dict) else {}
        normalized = normalize_option_value(descriptor, value)
        if normalized == descriptor.get("default"):
            options.pop(key, None)
        else:
            options[key] = normalized
        item["options"] = normalize_item_options(item_id, options)
        self.host.appearance_ui.set_header(mode, layout)
        return True

    def get_header_items(self, mode, section):
        """Return a copy of the items on one side of a mode's header."""
        if mode not in APPEARANCE_MODES or section not in HEADER_SECTIONS:
            return []
        layout = self.host.appearance_ui.get_header(mode)
        items = layout.get(section)
        return copy.deepcopy(items) if isinstance(items, list) else []

    def add_header_item(self, mode, section, item_id, index=None):
        """Add a registry item to one side and persist the layout."""
        if mode not in APPEARANCE_MODES:
            return False
        spec = HEADER_ITEM_REGISTRY.get(item_id)
        if spec is None or section not in spec["sections"]:
            return False
        if (
            is_lockscreen_profile(mode)
            and not header_item_lockscreen_allowed(item_id)
        ):
            return False
        layout = self.host.appearance_ui.get_header(mode)
        if not spec["allow_multiple"]:
            for other_section in HEADER_SECTIONS:
                entries = layout.get(other_section)
                if not isinstance(entries, list):
                    continue
                if any(item.get("id") == item_id for item in entries):
                    return False
        items = layout.get(section)
        if not isinstance(items, list):
            items = []
            layout[section] = items
        entry = {"id": item_id, "options": {}}
        if index is None:
            items.append(entry)
        else:
            try:
                insert_at = int(index)
            except (TypeError, ValueError):
                insert_at = len(items)
            items.insert(max(0, min(insert_at, len(items))), entry)
        self.host.appearance_ui.set_header(mode, layout)
        return True

    def remove_header_item(self, mode, section, index):
        """Remove one item from a header side and persist the layout."""
        if mode not in APPEARANCE_MODES or section not in HEADER_SECTIONS:
            return False
        layout = self.host.appearance_ui.get_header(mode)
        items = layout.get(section)
        if not isinstance(items, list):
            return False
        try:
            index = int(index)
        except (TypeError, ValueError):
            return False
        if not 0 <= index < len(items):
            return False
        del items[index]
        self.host.appearance_ui.set_header(mode, layout)
        return True

    def move_header_item(self, mode, section, index, delta):
        """Move an item by ``delta`` positions within its side."""
        if mode not in APPEARANCE_MODES or section not in HEADER_SECTIONS:
            return False
        layout = self.host.appearance_ui.get_header(mode)
        items = layout.get(section)
        if not isinstance(items, list):
            return False
        try:
            index = int(index)
            target = index + int(delta)
        except (TypeError, ValueError):
            return False
        if not 0 <= index < len(items) or not 0 <= target < len(items):
            return False
        items.insert(target, items.pop(index))
        self.host.appearance_ui.set_header(mode, layout)
        return True

    def move_header_item_to_other_side(self, mode, section, index):
        """Move an item to the other header side."""
        if (
            mode not in APPEARANCE_MODES
            or section not in (HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT)
        ):
            return False
        other_section = (
            HEADER_SECTION_RIGHT
            if section == HEADER_SECTION_LEFT
            else HEADER_SECTION_LEFT
        )
        layout = self.host.appearance_ui.get_header(mode)
        items = layout.get(section)
        if not isinstance(items, list):
            return False
        try:
            index = int(index)
        except (TypeError, ValueError):
            return False
        if not 0 <= index < len(items):
            return False
        item = items[index]
        spec = HEADER_ITEM_REGISTRY.get(item.get("id"))
        if spec is None or other_section not in spec["sections"]:
            return False
        target_items = layout.get(other_section)
        if not isinstance(target_items, list):
            target_items = []
            layout[other_section] = target_items
        if not spec["allow_multiple"] and any(
            existing.get("id") == item.get("id")
            for existing in target_items
        ):
            return False
        del items[index]
        target_items.insert(
            max(0, min(index, len(target_items))), item
        )
        self.host.appearance_ui.set_header(mode, layout)
        return True

    def create_hamburger_menu(self):
        menu = Gtk.Menu()
        menu.get_style_context().add_class("viboard-menu")

        settings_item = create_image_menu_item(
            "Settings",
            MENU_ICON_SETTINGS_FALLBACKS,
            self.host.settings_ui.open_settings_dialog,
        )
        menu.append(settings_item)

        about_item = create_image_menu_item(
            "About", MENU_ICON_ABOUT_FALLBACKS, self.host.tray.on_tray_about
        )
        menu.append(about_item)

        homepage_item = create_image_menu_item(
            "Homepage", MENU_ICON_HOMEPAGE_FALLBACKS, self.host.tray.on_tray_homepage
        )
        menu.append(homepage_item)

        report_bugs_item = create_image_menu_item(
            "Report bugs",
            MENU_ICON_REPORT_BUGS_FALLBACKS,
            self.host.tray.on_report_bugs,
        )
        menu.append(report_bugs_item)

        menu.append(Gtk.SeparatorMenuItem())

        quit_item = create_image_menu_item(
            "Quit", MENU_ICON_QUIT_FALLBACKS, self.host.tray.on_tray_quit
        )
        menu.append(quit_item)

        menu.show_all()

        menu_button = Gtk.MenuButton()
        menu_button.set_popup(menu)
        menu_button.set_label("☰")
        menu_button.set_name("headbar-button")
        self._set_tooltip(menu_button, "Menu")
        menu_button.set_can_focus(False)
        menu_button.get_style_context().add_class("header-button")
        menu_button.get_style_context().add_class("titlebutton")
        menu_button.connect(
            "size-allocate", self.on_menu_button_size_allocate
        )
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
        self.host.settings_ui.sync_layout_lock_check()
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

    def sync_capability_controls(self):
        auto_available = auto_visibility_available(self.host)
        if self.auto_visibility_button is not None:
            self.auto_visibility_button.set_sensitive(auto_available)
            self._set_tooltip(
                self.auto_visibility_button,
                AUTO_VISIBILITY_TOOLTIP
                if auto_available
                else AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP,
            )
        dock_available = docking_available(self.host)
        for button in (self.dock_bottom_button, self.dock_top_button):
            if button is None:
                continue
            button.set_sensitive(dock_available)
            self._set_tooltip(
                button,
                getattr(button, "_available_tooltip", "Dock the keyboard")
                if dock_available
                else DOCKING_UNAVAILABLE_TOOLTIP,
            )

    def on_auto_visibility_button_press_event(self, widget, event):
        if event.button != 1 or not auto_visibility_available(self.host):
            return False
        self._auto_visibility_press_active = True
        widget.unset_state_flags(Gtk.StateFlags.FOCUSED)
        return False

    def on_auto_visibility_button_release_event(self, widget, event):
        if event.button != 1 or not auto_visibility_available(self.host):
            self._auto_visibility_press_active = False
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
        if not auto_visibility_available(self.host):
            if sync_controls:
                self.sync_auto_visibility_controls()
            return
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
        self.sync_capability_controls()
        self.update_auto_visibility_button_appearance()
        self.host.settings_ui.sync_auto_visibility_controls()

    def on_dock_button_press_event(self, widget, event, mode):
        if event.button != 1 or not docking_available(self.host):
            return False
        self._dock_press_active[mode] = True
        widget.unset_state_flags(Gtk.StateFlags.FOCUSED)
        return False

    def on_dock_button_release_event(self, widget, event, mode):
        if event.button != 1 or not docking_available(self.host):
            self._dock_press_active[mode] = False
            return False
        if self._dock_press_active.get(mode):
            self._dock_press_active[mode] = False
            allocation = widget.get_allocation()
            inside = allocation.width <= 1 or (
                0 <= event.x <= allocation.width
                and 0 <= event.y <= allocation.height
            )
            if inside:
                self.toggle_dock_mode(mode)
        return False

    def toggle_dock_mode(self, mode):
        if not docking_available(self.host):
            self.sync_capability_controls()
            return
        if mode not in (WINDOW_MODE_DOCK_BOTTOM, WINDOW_MODE_DOCK_TOP):
            return
        target = (
            WINDOW_MODE_FLOATING
            if self.host.window_mode == mode
            else mode
        )
        self.set_dock_mode(target)

    def set_dock_mode(self, mode):
        if self.host.lockscreen_mode or not docking_available(self.host):
            self.sync_capability_controls()
            return
        if mode not in (
            WINDOW_MODE_FLOATING,
            WINDOW_MODE_DOCK_BOTTOM,
            WINDOW_MODE_DOCK_TOP,
        ):
            return
        if mode == self.host.window_mode:
            return
        self.host.appearance_ui.clear_profile_override(apply=False)
        self.host.window_mode = mode
        self.update_dock_button_appearance()
        self.host.settings_io.save_settings()
        application = self.host.get_application()
        if application is not None and hasattr(
            application, "rebuild_normal_window"
        ):
            GLib.idle_add(application.rebuild_normal_window)
        else:
            logger.info("Dock mode changed; restart viboard to apply it.")

    def update_dock_button_appearance(self):
        for button, mode in (
            (self.dock_bottom_button, WINDOW_MODE_DOCK_BOTTOM),
            (self.dock_top_button, WINDOW_MODE_DOCK_TOP),
        ):
            if button is None:
                continue
            style = button.get_style_context()
            if self.host.window_mode == mode:
                style.add_class("checked")
            else:
                style.remove_class("checked")
            button.reset_style()
            button.queue_draw()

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
