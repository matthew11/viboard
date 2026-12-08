import configparser
import importlib
import os
import sys
import time
import unicodedata

from .constants import (
    APP_DISPLAY_NAME,
    APP_ICON_FILE,
    APP_ICON_NAME,
    COMMAND_MODIFIER_KEYS,
    COLOR_CHOICES,
    DEFAULT_KEYBOARD_LAYOUT,
    ENHANCED_BACKGROUND_PRESET,
    KEY_WIDTHS,
    LIGHT_BACKGROUND_COLORS,
    MODIFIER_KEYS,
    ONBOARD_BACKGROUND_PRESET,
    SUGGESTION_LIMIT,
    VERSION,
)
from .environment import DESKTOP_ENV, install_kwin_rule, is_kde_environment
from .gtk import (
    APPINDICATOR_AVAILABLE,
    APPINDICATOR_BACKEND,
    AppIndicator3,
    Gdk,
    GdkPixbuf,
    Gio,
    GLib,
    Gtk,
    Pango,
)
from .input_backends import (
    InputBackendUnavailable,
    NullInputBackend,
    UInputBackend,
)
from .header_layout import (
    default_header_layouts,
    dump_header_layout,
    layout_for_mode,
    parse_header_layout,
)
from .keymaps import merge_key_map
from .modifier_options import ModifierOptionsPanel
from .panel import (
    DOCK_HEIGHT_DEFAULT,
    DOCK_HEIGHT_MAX,
    DOCK_HEIGHT_MIN,
    DOCK_HEIGHT_STEP,
    DOCK_MONITOR_ACTIVE,
    DOCK_MONITOR_BUILT_IN,
    DOCK_MONITOR_LABELS,
    DOCK_MONITOR_POLICIES,
    DOCK_EDGES,
    WINDOW_MODES,
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    WINDOW_MODE_FLOATING,
    create_panel_backend,
)
from .layouts import (
    discover_language_metadata,
    discover_layouts,
    get_default_layout_key,
    get_layout_choices,
    load_keyboard_layout,
)
from .settings import KeyboardSettings, shared_setting
from .suggestions import HunspellSuggestionEngine
from .warning_banner import WarningBanner


ORIENTATION_PORTRAIT = "portrait"
ORIENTATION_LANDSCAPE = "landscape"

HOLD_PRIORITY_ALTERNATIVES = "alternatives"
HOLD_PRIORITY_REPEAT = "repeat"
HOLD_PRIORITIES = (HOLD_PRIORITY_ALTERNATIVES, HOLD_PRIORITY_REPEAT)
HOLD_ACTION_ALTERNATIVES = "alternatives"
HOLD_ACTION_REPEAT = "repeat"

SHIFTED_VALUES_ALL = "all"
SHIFTED_VALUES_NON_LETTERS = "non_letters"
SHIFTED_VALUES_OFF = "off"
SHIFTED_VALUES_MODES = (
    SHIFTED_VALUES_ALL,
    SHIFTED_VALUES_NON_LETTERS,
    SHIFTED_VALUES_OFF,
)
SHIFTED_VALUES_LABELS = {
    SHIFTED_VALUES_ALL: "All",
    SHIFTED_VALUES_NON_LETTERS: "Only non-letters",
    SHIFTED_VALUES_OFF: "Off",
}

MODIFIER_OFF = "off"
MODIFIER_ONESHOT = "oneshot"
MODIFIER_LOCKED = "locked"
MODIFIER_DIRECT = "direct"
MODIFIER_DIRECT_LOCKED = "direct_locked"
MODIFIER_STATES = (
    MODIFIER_OFF,
    MODIFIER_ONESHOT,
    MODIFIER_LOCKED,
    MODIFIER_DIRECT,
    MODIFIER_DIRECT_LOCKED,
)

MODIFIER_ACTION_OFF = "off"
MODIFIER_ACTION_ONESHOT = "oneshot"
MODIFIER_ACTION_LOCKED = "locked"
MODIFIER_ACTION_PANEL = "panel"
MODIFIER_ACTIONS = (
    MODIFIER_ACTION_OFF,
    MODIFIER_ACTION_ONESHOT,
    MODIFIER_ACTION_LOCKED,
    MODIFIER_ACTION_PANEL,
)
MODIFIER_ACTION_LABELS = {
    MODIFIER_ACTION_OFF: "Off",
    MODIFIER_ACTION_ONESHOT: "One key",
    MODIFIER_ACTION_LOCKED: "Locked",
    MODIFIER_ACTION_PANEL: "Options panel",
}
MODIFIER_GESTURE_DEFAULTS = {
    "single": MODIFIER_ACTION_ONESHOT,
    "double": MODIFIER_ACTION_PANEL,
    "long": MODIFIER_ACTION_LOCKED,
}
MODIFIER_DOUBLE_CLICK_FALLBACK_MS = 250


STATUS_NOTIFIER_ITEM_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="i" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="IconPixmap" type="a(iiay)" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="OverlayIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="AttentionIconPixmap" type="a(iiay)" access="read"/>
    <property name="AttentionMovieName" type="s" access="read"/>
    <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <method name="ContextMenu">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="Activate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="Scroll">
      <arg name="delta" type="i" direction="in"/>
      <arg name="orientation" type="s" direction="in"/>
    </method>
  </interface>
</node>
"""

DBUS_MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg name="parentId" type="i" direction="in"/>
      <arg name="recursionDepth" type="i" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="revision" type="u" direction="out"/>
      <arg name="layout" type="(ia{sv}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="properties" type="a(ia{sv})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg name="id" type="i" direction="in"/>
      <arg name="name" type="s" direction="in"/>
      <arg name="value" type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg name="id" type="i" direction="in"/>
      <arg name="eventId" type="s" direction="in"/>
      <arg name="data" type="v" direction="in"/>
      <arg name="timestamp" type="u" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg name="events" type="a(isvu)" direction="in"/>
      <arg name="idErrors" type="ai" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg name="id" type="i" direction="in"/>
      <arg name="needUpdate" type="b" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="updatesNeeded" type="ai" direction="out"/>
      <arg name="idErrors" type="ai" direction="out"/>
    </method>
    <signal name="ItemsPropertiesUpdated">
      <arg name="updatedProps" type="a(ia{sv})"/>
      <arg name="removedProps" type="a(ias)"/>
    </signal>
    <signal name="LayoutUpdated">
      <arg name="revision" type="u"/>
      <arg name="parent" type="i"/>
    </signal>
  </interface>
</node>
"""


class StatusNotifierTrayIcon:
    OBJECT_PATH = "/StatusNotifierItem"
    MENU_PATH = "/StatusNotifierItem/Menu"
    INTERFACE_NAME = "org.kde.StatusNotifierItem"
    MENU_INTERFACE_NAME = "com.canonical.dbusmenu"
    WATCHER_NAME = "org.kde.StatusNotifierWatcher"
    WATCHER_PATH = "/StatusNotifierWatcher"
    DBUS_NAME = "org.freedesktop.DBus"
    DBUS_PATH = "/org/freedesktop/DBus"
    MENU_SEPARATOR_ID = 5
    MENU_LAYOUT_ID = 6
    MENU_SECOND_SEPARATOR_ID = 100
    MENU_LAYOUT_ID_OFFSET = 1000

    def __init__(self, window, icon_name):
        self.window = window
        self.icon_name = icon_name
        self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.bus_name = f"org.freedesktop.StatusNotifierItem-{os.getpid()}-1"
        self.registration_id = None
        self.menu_registration_id = None
        self.menu_revision = 1
        self.name_acquired = False
        self._icon_pixmap = None
        self._property_values = None
        try:
            request_result = self.connection.call_sync(
                self.DBUS_NAME,
                self.DBUS_PATH,
                self.DBUS_NAME,
                "RequestName",
                GLib.Variant("(su)", (self.bus_name, 0)),
                GLib.VariantType.new("(u)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            request_reply = request_result.unpack()[0]
            if request_reply not in (1, 4):
                raise RuntimeError(f"Could not acquire D-Bus name {self.bus_name}")
            self.name_acquired = True

            self.node_info = Gio.DBusNodeInfo.new_for_xml(STATUS_NOTIFIER_ITEM_XML)
            self.interface_info = self.node_info.interfaces[0]
            self.menu_node_info = Gio.DBusNodeInfo.new_for_xml(DBUS_MENU_XML)
            self.menu_interface_info = self.menu_node_info.interfaces[0]
            self.menu_registration_id = self.connection.register_object(
                self.MENU_PATH,
                self.menu_interface_info,
                self.on_menu_method_call,
                self.on_menu_get_property,
                None,
            )
            self.registration_id = self.connection.register_object(
                self.OBJECT_PATH,
                self.interface_info,
                self.on_method_call,
                self.on_get_property,
                None,
            )
            self.connection.call_sync(
                self.WATCHER_NAME,
                self.WATCHER_PATH,
                self.WATCHER_NAME,
                "RegisterStatusNotifierItem",
                GLib.Variant("(s)", (self.bus_name,)),
                None,
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
        except Exception:
            self.unregister()
            raise

    def on_method_call(
        self,
        connection,
        sender,
        object_path,
        interface_name,
        method_name,
        parameters,
        invocation,
    ):
        if method_name == "Activate":
            GLib.idle_add(self.window.on_tray_activate, None)
            invocation.return_value(None)
            return

        if method_name == "ContextMenu":
            x, y = parameters.unpack()
            GLib.idle_add(self.window.popup_tray_menu_at_coordinates, x, y)
            invocation.return_value(None)
            return

        if method_name == "SecondaryActivate":
            invocation.return_value(None)
            return

        if method_name == "Scroll":
            invocation.return_value(None)
            return

        invocation.return_dbus_error(
            "org.kde.StatusNotifierItem.Error.NotSupported",
            f"Unsupported tray method: {method_name}",
        )

    def get_icon_pixmap(self):
        """Return the ARGB icon pixel data, built once and cached.

        Building the GLib.Variant from this data (see get_property_values) is
        very slow in the PyGObject override, so it must not run on every
        property read.
        """
        if self._icon_pixmap is None:
            self._icon_pixmap = self._build_icon_pixmap()
        return self._icon_pixmap

    def _build_icon_pixmap(self):
        pixbuf = self.window.get_app_icon_pixbuf()
        if pixbuf is None:
            return []

        width = pixbuf.get_width()
        height = pixbuf.get_height()
        rowstride = pixbuf.get_rowstride()
        n_channels = pixbuf.get_n_channels()
        pixels = pixbuf.get_pixels()
        argb = bytearray(width * height * 4)

        for y in range(height):
            for x in range(width):
                src = y * rowstride + x * n_channels
                dst = (y * width + x) * 4
                r = pixels[src]
                g = pixels[src + 1]
                b = pixels[src + 2]
                a = pixels[src + 3] if n_channels >= 4 else 255
                argb[dst : dst + 4] = bytes((a, r, g, b))

        return [(width, height, bytes(argb))]

    def on_get_property(
        self,
        connection,
        sender,
        object_path,
        interface_name,
        property_name,
    ):
        return self.get_property_values().get(property_name)

    def get_property_values(self):
        """Return the StatusNotifierItem properties, built once and cached.

        All of these values are static, so they are cached. Building the
        IconPixmap variant on every property read is extremely slow in the
        PyGObject override (tens of milliseconds per call), and the tray host
        reads several properties during startup.
        """
        if self._property_values is None:
            icon_pixmap = self.get_icon_pixmap()
            self._property_values = {
                "Category": GLib.Variant("s", "ApplicationStatus"),
                "Id": GLib.Variant("s", "viboard"),
                "Title": GLib.Variant("s", APP_DISPLAY_NAME),
                "Status": GLib.Variant("s", "Active"),
                "WindowId": GLib.Variant("i", 0),
                "IconName": GLib.Variant("s", self.icon_name),
                "IconThemePath": GLib.Variant("s", ""),
                "IconPixmap": GLib.Variant("a(iiay)", icon_pixmap),
                "OverlayIconName": GLib.Variant("s", ""),
                "OverlayIconPixmap": GLib.Variant("a(iiay)", []),
                "AttentionIconName": GLib.Variant("s", ""),
                "AttentionIconPixmap": GLib.Variant("a(iiay)", []),
                "AttentionMovieName": GLib.Variant("s", ""),
                "ToolTip": GLib.Variant(
                    "(sa(iiay)ss)",
                    (self.icon_name, icon_pixmap[:1], APP_DISPLAY_NAME, "Virtual Keyboard"),
                ),
                "ItemIsMenu": GLib.Variant("b", False),
                "Menu": GLib.Variant("o", self.MENU_PATH),
            }
        return self._property_values

    def on_menu_method_call(
        self,
        connection,
        sender,
        object_path,
        interface_name,
        method_name,
        parameters,
        invocation,
    ):
        if method_name == "GetLayout":
            values = parameters.unpack()
            parent_id = values[0] if values else 0
            invocation.return_value(
                GLib.Variant(
                    "(u(ia{sv}av))",
                    (self.menu_revision, self.get_menu_layout(parent_id)),
                )
            )
            return

        if method_name == "GetGroupProperties":
            ids, property_names = parameters.unpack()
            invocation.return_value(
                GLib.Variant(
                    "(a(ia{sv}))",
                    ([self.get_menu_properties(item_id) for item_id in ids],),
                )
            )
            return

        if method_name == "GetProperty":
            item_id, property_name = parameters.unpack()
            value = self.get_menu_properties(item_id).get(
                property_name,
                GLib.Variant("s", ""),
            )
            invocation.return_value(GLib.Variant("(v)", (value,)))
            return

        if method_name == "Event":
            item_id, event_id, data, timestamp = parameters.unpack()
            self.handle_menu_event(item_id, event_id)
            invocation.return_value(None)
            return

        if method_name == "EventGroup":
            for item_id, event_id, data, timestamp in parameters.unpack()[0]:
                self.handle_menu_event(item_id, event_id)
            invocation.return_value(GLib.Variant("(ai)", ([],)))
            return

        if method_name == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
            return

        if method_name == "AboutToShowGroup":
            invocation.return_value(GLib.Variant("(aiai)", ([], [])))
            return

        invocation.return_dbus_error(
            "com.canonical.dbusmenu.Error.NotSupported",
            f"Unsupported menu method: {method_name}",
        )

    def on_menu_get_property(
        self,
        connection,
        sender,
        object_path,
        interface_name,
        property_name,
    ):
        property_values = {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", []),
        }
        return property_values.get(property_name)

    def menu_rows(self):
        rows = [
            (1, {"label": "Hide" if self.window.get_visible() else "Show"}),
            (
                2,
                {
                    "label": "Text Prediction",
                    "toggle-type": "checkmark",
                    "toggle-state": int(self.window.text_prediction_enabled),
                },
            ),
            (13, {"label": "Settings"}),
            (
                12,
                {
                    "label": "Lock Layout",
                    "toggle-type": "checkmark",
                    "toggle-state": int(self.window.layout_lock),
                },
            ),
            (
                14,
                {
                    "label": "Key Repeat",
                    "toggle-type": "checkmark",
                    "toggle-state": int(self.window.key_repeat_enabled),
                },
            ),
            (
                self.MENU_SEPARATOR_ID,
                {"type": "separator", "enabled": False},
            ),
            (
                self.MENU_LAYOUT_ID,
                {
                    "label": "Keyboard Layout",
                    "children-display": "submenu",
                },
            ),
            (
                self.MENU_SECOND_SEPARATOR_ID,
                {"type": "separator", "enabled": False},
            ),
            (8, {"label": "About"}),
            (11, {"label": "Homepage"}),
            (10, {"label": "Report bugs"}),
            (9, {"label": "Quit"}),
        ]
        return rows

    def layout_item_id(self, index):
        return self.MENU_LAYOUT_ID_OFFSET + index

    def get_menu_properties(self, item_id):
        properties = {"enabled": True, "visible": True}
        for row_id, row_properties in self.menu_rows():
            if row_id == item_id:
                properties.update(row_properties)
                break
        else:
            for index, (layout_key, layout_label) in enumerate(
                self.window.get_tray_layout_choices()
            ):
                if self.layout_item_id(index) == item_id:
                    properties.update(
                        {
                            "label": layout_label,
                            "toggle-type": "radio",
                            "toggle-state": int(
                                layout_key == self.window.keyboard_layout
                            ),
                        }
                    )
                    break

        return {
            name: self.menu_property_variant(value)
            for name, value in properties.items()
        }

    def menu_property_variant(self, value):
        if isinstance(value, bool):
            return GLib.Variant("b", value)
        if isinstance(value, int):
            return GLib.Variant("i", value)
        return GLib.Variant("s", value)

    def menu_layout_item(self, item_id, children=None):
        return GLib.Variant(
            "(ia{sv}av)",
            (item_id, self.get_menu_properties(item_id), children or []),
        )

    def get_menu_layout(self, parent_id=0):
        if parent_id == self.MENU_LAYOUT_ID:
            children = [
                self.menu_layout_item(self.layout_item_id(index))
                for index, _choice in enumerate(
                    self.window.get_tray_layout_choices()
                )
            ]
            return (parent_id, self.get_menu_properties(parent_id), children)

        if parent_id != 0:
            return (parent_id, self.get_menu_properties(parent_id), [])

        children = []
        for item_id, _properties in self.menu_rows():
            if item_id == self.MENU_LAYOUT_ID:
                _submenu_id, _submenu_props, submenu_children = self.get_menu_layout(
                    item_id
                )
                children.append(self.menu_layout_item(item_id, submenu_children))
            else:
                children.append(self.menu_layout_item(item_id))
        return (0, {}, children)

    def handle_menu_event(self, item_id, event_id):
        if event_id not in ("clicked", "opened"):
            return
        if event_id == "opened":
            self.emit_menu_updated()
            return

        actions = {
            1: lambda: self.window.on_tray_activate(None),
            2: lambda: self.window.set_text_prediction_enabled(
                not self.window.text_prediction_enabled
            ),
            8: lambda: self.window.on_tray_about(None),
            9: lambda: self.window.on_tray_quit(None),
            10: lambda: self.window.on_report_bugs(None),
            11: lambda: self.window.on_tray_homepage(None),
            12: lambda: self.window.set_layout_lock(
                not self.window.layout_lock
            ),
            13: lambda: self.window.open_settings_dialog(None),
            14: lambda: self.window.set_key_repeat_enabled(
                not self.window.key_repeat_enabled
            ),
        }
        if item_id in actions:
            GLib.idle_add(actions[item_id])
            return

        layout_index = item_id - self.MENU_LAYOUT_ID_OFFSET
        layout_choices = self.window.get_tray_layout_choices()
        if 0 <= layout_index < len(layout_choices):
            layout_key = layout_choices[layout_index][0]
            GLib.idle_add(self.window.set_keyboard_layout, layout_key)

    def emit_menu_updated(self):
        if self.menu_registration_id is None:
            return
        self.menu_revision += 1
        self.connection.emit_signal(
            None,
            self.MENU_PATH,
            self.MENU_INTERFACE_NAME,
            "LayoutUpdated",
            GLib.Variant("(ui)", (self.menu_revision, 0)),
        )
        updates = self.get_toggle_state_updates()
        if updates:
            self.connection.emit_signal(
                None,
                self.MENU_PATH,
                self.MENU_INTERFACE_NAME,
                "ItemsPropertiesUpdated",
                GLib.Variant("(a(ia{sv})a(ias))", (updates, [])),
            )

    def get_toggle_state_updates(self):
        """Collect the current toggle states so clients refresh radio/check marks."""
        updates = []
        for item_id, properties in self.menu_rows():
            if not properties.get("toggle-type"):
                continue
            updates.append(
                (
                    item_id,
                    {
                        "toggle-state": GLib.Variant(
                            "i", int(properties.get("toggle-state", 0))
                        )
                    },
                )
            )
        for index, (layout_key, _label) in enumerate(
            self.window.get_tray_layout_choices()
        ):
            updates.append(
                (
                    self.layout_item_id(index),
                    {
                        "toggle-state": GLib.Variant(
                            "i", int(layout_key == self.window.keyboard_layout)
                        )
                    },
                )
            )
        return updates

    def unregister(self):
        if self.menu_registration_id is not None:
            self.connection.unregister_object(self.menu_registration_id)
            self.menu_registration_id = None
        if self.registration_id is not None:
            self.connection.unregister_object(self.registration_id)
            self.registration_id = None
        if self.name_acquired:
            try:
                self.connection.call_sync(
                    self.DBUS_NAME,
                    self.DBUS_PATH,
                    self.DBUS_NAME,
                    "ReleaseName",
                    GLib.Variant("(s)", (self.bus_name,)),
                    GLib.VariantType.new("(u)"),
                    Gio.DBusCallFlags.NONE,
                    1000,
                    None,
                )
            except Exception:
                pass
            self.name_acquired = False


class ShrinkableLabel(Gtk.Label):
    MULTILINE_SCALE = 0.6
    MULTILINE_LINE_HEIGHT = 0.8
    FIT_INSET = 0
    FIT_SAFETY = 0.98
    MIN_FIT_SCALE = 0.0

    def __init__(self, *args, **kwargs):
        self._font_scale = float(kwargs.pop("font_scale", 1.0))
        self._min_fit_scale = float(
            kwargs.pop("min_fit_scale", self.MIN_FIT_SCALE)
        )
        super().__init__(*args, **kwargs)
        self._fit_scale = 1.0
        self._fit_key = None
        self._fit_font = None

    def do_get_preferred_width(self):
        _minimum, natural = Gtk.Label.do_get_preferred_width(self)
        return 1, natural

    def do_get_preferred_height(self):
        _minimum, natural = Gtk.Label.do_get_preferred_height(self)
        return 1, natural

    def set_label_text(self, text):
        try:
            _valid, attrs, parsed, _accel = Pango.parse_markup(text, -1, "\0")
        except GLib.Error:
            parsed = text
            attrs = None

        line_count = parsed.count("\n") + 1
        if line_count > 1:
            if attrs is None:
                attrs = Pango.AttrList.new()
            attrs.insert(
                Pango.attr_scale_new(
                    min(1.0, self.MULTILINE_SCALE / (line_count - 1))
                )
            )
            attrs.insert(
                Pango.attr_line_height_new(self.MULTILINE_LINE_HEIGHT)
            )

        self.set_text(parsed)
        self.set_attributes(attrs)
        self._fit_scale = 1.0
        self._fit_key = None
        self._fit_font = None

    def fit_text(self, font_size):
        allocation = self.get_allocation()
        if allocation.width <= 1 or allocation.height <= 1:
            return

        context = self.get_pango_context()
        current_font = context.get_font_description()
        if current_font is None:
            return

        attrs = self.get_attributes()
        attrs_string = attrs.to_string() if attrs is not None else ""
        text = self.get_text()
        effective_font_size = font_size * self._font_scale

        key = (
            font_size,
            self._font_scale,
            allocation.width,
            allocation.height,
            text,
            attrs_string,
        )
        if (
            self._fit_key == key
            and self._fit_font is not None
            and current_font.equal(self._fit_font)
        ):
            return

        full_font = current_font.copy()
        full_font.set_absolute_size(effective_font_size * Pango.SCALE)
        layout = Pango.Layout.new(context)
        layout.set_font_description(full_font)
        layout.set_text(text, -1)
        if attrs is not None:
            layout.set_attributes(attrs)
        _ink, logical = layout.get_pixel_extents()
        if logical.width <= 0 or logical.height <= 0:
            return

        available_width = max(1, allocation.width - 2 * self.FIT_INSET)
        available_height = max(1, allocation.height - 2 * self.FIT_INSET)
        self._fit_scale = max(
            self._min_fit_scale,
            min(
                1.0,
                available_width / logical.width,
                available_height / logical.height,
            )
            * self.FIT_SAFETY,
        )
        target_font = full_font.copy()
        target_font.set_absolute_size(
            max(
                1,
                int(
                    round(
                        effective_font_size * self._fit_scale * Pango.SCALE
                    )
                ),
            )
        )
        if not current_font.equal(target_font):
            self.override_font(target_font)
        # Some GTK versions only expose the new font after the next style
        # recomputation, so cache the requested font instead of reading the
        # (possibly stale) context back immediately.
        self._fit_key = key
        self._fit_font = target_font.copy()

    def measure_text_size(self):
        font = self._fit_font
        if font is None:
            font = self.get_pango_context().get_font_description()
        if font is None:
            return 0, 0

        layout = Pango.Layout.new(self.get_pango_context())
        layout.set_font_description(font)
        layout.set_text(self.get_text(), -1)
        attrs = self.get_attributes()
        if attrs is not None:
            layout.set_attributes(attrs)
        _ink, logical = layout.get_pixel_extents()
        return max(1, logical.width), max(1, logical.height)


class SuggestionHeightSpacer(Gtk.DrawingArea):
    """Invisible widget that drives the suggestion strip's natural height.

    The minimum height stays tiny so the strip does not raise the window's
    minimum size; only the natural height grows with the key rows.
    """

    def __init__(self):
        super().__init__()
        self._target_height = 1

    def set_target_height(self, height):
        height = max(1, int(round(height)))
        if height == self._target_height:
            return
        self._target_height = height
        self.queue_resize()

    def do_get_preferred_width(self):
        return 0, 0

    def do_get_preferred_height(self):
        return 1, self._target_height


class VirtualKeyboard(Gtk.Window):
    BASE_KEY_HEIGHT = 52
    BASE_KEY_FONT_SIZE = 30
    SECONDARY_KEY_FONT_SCALE = 0.7
    BASE_WINDOW_WIDTH = 480
    BASE_WINDOW_HEIGHT = 370
    LOCKSCREEN_HEIGHT_DEFAULT = BASE_WINDOW_HEIGHT
    LOCKSCREEN_HEIGHT_MIN = 120
    LOCKSCREEN_HEIGHT_MAX = 2000
    LOCKSCREEN_HEIGHT_STEP = 10
    BASE_SUGGESTION_HEIGHT = 34
    BASE_SUGGESTION_FONT_SIZE = 20
    BASE_SUGGESTION_SPACING = 4
    BASE_SUGGESTION_MARGIN = 3
    BASE_SUGGESTION_MARGIN_BOTTOM = 1
    MIN_SUGGESTION_FONT_SIZE = 10
    # The suggestion strip is kept slightly shorter than a key row.
    SUGGESTION_KEY_HEIGHT_GAP = 4
    MAX_LAYOUT_SCALE = 2.0
    KEY_REPEAT_DELAY_MS = 400
    KEY_REPEAT_DEFAULT_INTERVAL_MS = 100
    KEY_REPEAT_MIN_INTERVAL_MS = 20
    KEY_REPEAT_MAX_INTERVAL_MS = 500
    KEY_REPEAT_INTERVAL_STEP_MS = 10
    # Modifier long-press has its own configurable threshold so it can be
    # tuned independently of the character alternatives/repeat delay.
    MODIFIER_LONG_PRESS_DEFAULT_MS = 400
    MODIFIER_LONG_PRESS_MIN_MS = 100
    MODIFIER_LONG_PRESS_MAX_MS = 2000
    MODIFIER_LONG_PRESS_STEP_MS = 50
    GESTURE_START_MIN_DISTANCE = 8.0
    GESTURE_START_DISTANCE_FACTOR = 0.2

    # These settings are shared with every other keyboard window.  Reading or
    # writing them goes through ``self.keyboard_settings``; the lock-screen
    # overrides (opacity, prediction and gestures) stay window-local below.
    bg_color = shared_setting("bg_color")
    text_color = shared_setting("text_color")
    style_variant = shared_setting("style_variant")
    start_minimized = shared_setting("start_minimized")
    tray_icon_enabled = shared_setting("tray_icon_enabled")
    layout_lock = shared_setting("layout_lock")
    key_repeat_enabled = shared_setting("key_repeat_enabled")
    key_repeat_interval_ms = shared_setting("key_repeat_interval_ms")
    lockscreen_height = shared_setting("lockscreen_height")
    window_mode = shared_setting("window_mode")
    dock_height = shared_setting("dock_height")
    dock_monitor = shared_setting("dock_monitor")
    dock_last_output = shared_setting("dock_last_output")
    header_layout = shared_setting("header_layout")
    hold_priority = shared_setting("hold_priority")
    alternatives_enabled = shared_setting("alternatives_enabled")
    show_altgr_values = shared_setting("show_altgr_values")
    show_shifted_values = shared_setting("show_shifted_values")
    modifier_single_action = shared_setting("modifier_single_action")
    modifier_double_action = shared_setting("modifier_double_action")
    modifier_long_action = shared_setting("modifier_long_action")
    modifier_long_press_delay_ms = shared_setting("modifier_long_press_delay_ms")
    language = shared_setting("language")
    auto_layout = shared_setting("auto_layout")
    layout_preferences = shared_setting("layout_preferences")

    def __init__(
        self,
        application=None,
        role="normal",
        backend=None,
        plasma_overlay=None,
        on_lockscreen_close=None,
        keyboard_settings=None,
        panel_backend=None,
    ):
        super().__init__(title=APP_DISPLAY_NAME, name="toplevel")
        if application is not None:
            self.set_application(application)

        self.role = role
        self.lockscreen_mode = role == "lockscreen"
        self.on_lockscreen_close_callback = on_lockscreen_close
        self.exiting = False
        self.panel_backend = panel_backend
        self.is_docked = False
        self.dock_edge = None
        self.current_output_name = None
        self._content_header = False
        self._active_tracking_started = False
        self._monitors_signal_id = None
        self._placement_snapshot = None
        self._dock_warning_shown = False
        self.set_border_width(0)
        self.set_resizable(True)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.stick()
        self.set_modal(False)
        self.set_focus_on_map(False)
        self.set_can_focus(False)
        self.set_accept_focus(False)
        self.set_deletable(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)

        self.plasma_overlay = None
        if self.lockscreen_mode and plasma_overlay is not None:
            self.plasma_overlay = plasma_overlay
            self.plasma_overlay.attach(self)

        self.connect("delete-event", self.on_delete_event)
        self.connect("destroy", self.on_destroy)
        self.connect("map-event", self.on_map_keep_above)
        self.connect("window-state-event", self.on_window_state_changed)
        self.connect("configure-event", self.on_configure_event_orientation)
        self._keep_above_retries = 0
        self._keep_above_timer_id = None
        self.width = 0
        self.height = 0
        self.pos_x = 0
        self.pos_y = 0
        self.config_pos_x = 0
        self.config_pos_y = 0
        self.set_position(Gtk.WindowPosition.NONE)

        self.CONFIG_DIR = os.path.expanduser("~/.config/viboard")
        self.CONFIG_FILE = os.path.join(self.CONFIG_DIR, "settings.conf")
        self.keyboard_settings = keyboard_settings or KeyboardSettings()
        self.config = self.keyboard_settings.config
        self.keyboard_layouts = discover_layouts(
            os.path.join(self.CONFIG_DIR, "languages")
        )
        self.language_metadata = discover_language_metadata(
            os.path.join(self.CONFIG_DIR, "languages")
        )
        self.keyboard_layout_choices = get_layout_choices(self.keyboard_layouts)

        # Window-local state.  The lock-screen overrides (opacity, text
        # prediction and swipe typing) live here so they never modify the
        # shared user preference.
        self.opacity = "0.90"
        self.text_prediction_enabled = True
        self.gesture_enabled = True
        self.gesture_visual_feedback_enabled = True
        self.key_alternatives = {}
        self.keyboard_layout = DEFAULT_KEYBOARD_LAYOUT
        self.layout_variant = "default"
        self.current_orientation = ORIENTATION_PORTRAIT
        self._syncing_layout_items = False
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None
        self.lock_button = None
        self._lock_press_active = False
        self.key_repeat_button = None
        self._key_repeat_press_active = False
        self._repeat_key_event = None
        self._press_widget = None
        self._press_key_event = None
        self._press_anchor = None
        self._press_state = None
        self._press_hold_action = None
        self._press_can_gesture = False
        self._press_primary_emitted = False
        self._press_modifier_reset_pending = False
        self._modifier_press_key = None
        self._modifier_press_widget = None
        self._modifier_delay_source = None
        self._modifier_long_press_triggered = False
        self._modifier_double_press = False
        self._modifier_double_key = None
        self.alternatives_popup = None
        # The attribute name predates the move from Gtk.Popover to an in-window
        # panel. It is set lazily on first use; the panel widget itself is
        # created before the window is mapped.
        self.modifier_options_popover = None
        self._modifier_options_panel = None
        self.warning_banner = None
        self.layout_selector = None
        self._active_layout_config = None
        self.current_layout_error = None
        if keyboard_settings is None:
            self.bg_color = "0,0,0"
            self.text_color = "white"
            self.style_variant = "onboard"
            self.start_minimized = False
            self.layout_lock = False
            self.tray_icon_enabled = True
            self.key_repeat_enabled = True
            self.key_repeat_interval_ms = self.KEY_REPEAT_DEFAULT_INTERVAL_MS
            self.lockscreen_height = self.LOCKSCREEN_HEIGHT_DEFAULT
            self.window_mode = WINDOW_MODE_FLOATING
            self.dock_height = DOCK_HEIGHT_DEFAULT
            self.dock_monitor = DOCK_MONITOR_BUILT_IN
            self.dock_last_output = ""
            self.header_layout = ""
            self.hold_priority = HOLD_PRIORITY_ALTERNATIVES
            self.alternatives_enabled = True
            self.show_altgr_values = False
            self.show_shifted_values = SHIFTED_VALUES_OFF
            self.language = "en"
            self.auto_layout = True
            self.layout_preferences = {}
            self.modifier_single_action = MODIFIER_GESTURE_DEFAULTS["single"]
            self.modifier_double_action = MODIFIER_GESTURE_DEFAULTS["double"]
            self.modifier_long_action = MODIFIER_GESTURE_DEFAULTS["long"]
            self.modifier_long_press_delay_ms = (
                self.MODIFIER_LONG_PRESS_DEFAULT_MS
            )
            self.read_settings()
        else:
            # A rebuilt or lock-screen window shares the live settings bag but
            # still needs its own local state (opacity, gesture flags, size and
            # position) from the already loaded configuration.
            try:
                self.read_window_local_settings()
            except (configparser.Error, ValueError) as exc:
                print(
                    "Warning: Could not read local window settings "
                    f"({exc}). Using default values."
                )
        self._header_layouts = parse_header_layout(
            getattr(self, "header_layout", "")
        )
        self.current_orientation = self.get_screen_orientation()
        self.keyboard_layout = self.resolve_layout_for_orientation(
            self.language, self.current_orientation
        )
        self.layout_variant = self.keyboard_layouts[self.keyboard_layout].get(
            "variant", "default"
        )
        if self.lockscreen_mode:
            self.opacity = "1.00"
            self.text_prediction_enabled = False
            self.gesture_enabled = False
            self.gesture_visual_feedback_enabled = False

        self.modifiers = {mod_key: False for mod_key in MODIFIER_KEYS}
        self.modifier_states = {
            mod_key: MODIFIER_OFF for mod_key in MODIFIER_KEYS
        }
        self._modifier_last_single = {}
        self.color_map = dict(COLOR_CHOICES)
        if self.width != 0:
            self.set_default_size(self.width, self.height)

        if self.lockscreen_mode:
            self.header = None
        else:
            self.header = Gtk.HeaderBar()
            self.header.set_title(APP_DISPLAY_NAME)
            self.header.set_show_close_button(True)
        self.key_buttons = {}
        self.key_parts = {}
        self.key_label_cache = {}
        self.modifier_buttons = {}
        self.current_word = ""
        self.suggestion_engine = HunspellSuggestionEngine()
        self.suggestion_buttons = []
        self.suggestion_override = None
        self.color_combobox = None
        self.tray_icon = None
        self.tray_menu = None
        self.tray_toggle_item = None
        self.tray_prediction_item = None
        self.tray_start_minimized_item = None
        self.tray_lock_item = None
        self.tray_key_repeat_item = None
        self.tray_layout_item = None
        self.tray_layout_menu = None
        self.tray_layout_items = {}
        self.settings_dialog = None
        self.settings_gesture_check = None
        self.settings_visual_feedback_check = None
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_hold_priority_buttons = {}
        self.settings_key_repeat_check = None
        self.settings_alternatives_check = None
        self.settings_altgr_values_check = None
        self.settings_shifted_values_combo = None
        self.settings_key_repeat_interval = None
        self.settings_lockscreen_height = None
        self.settings_window_mode_combo = None
        self.settings_dock_height = None
        self.settings_dock_monitor_combo = None
        self.settings_modifier_action_combos = {}
        self.settings_modifier_long_press_delay = None
        self.settings_notebook = None
        self.settings_layout_lock_check = None
        self.settings_opacity_scale = None
        self.kwin_rule_button = None
        self.css_provider = Gtk.CssProvider()
        self.css_screen = None
        self._css_provider_registered = False
        self._last_suggestion_scale = None
        self.caps_lock_active = False
        self._syncing_tray_items = False
        self._syncing_tray_icon_controls = False
        self._syncing_hold_controls = False
        self._syncing_display_controls = False
        self.layout_character_lookup = {}
        self.altgr_map = {}
        self.altgr_shift_map = {}
        self.discovered_shifted_map = {}
        self.key_font_size = self.BASE_KEY_FONT_SIZE
        self._key_font_update_pending = False
        self._opacity_css_pending = False
        self._fit_update_pending = False
        self._fit_retry_count = 0
        self._sync_label_fit_pending = False
        self._suggestion_refresh_pending = False
        self.suggestion_font_size = self.BASE_SUGGESTION_FONT_SIZE
        self.suggestion_bar_height = 0
        self.gesture_controller = None
        if self.header is not None:
            self.set_titlebar(self.header)
        self.set_name("viboard-main")
        self.set_default_icon_name(self.get_app_icon_name())

        if not self.lockscreen_mode:
            self.create_settings()
            self.create_tray_icon()
        if backend is not None:
            self.backend = backend
        else:
            try:
                self.backend = UInputBackend()
            except InputBackendUnavailable as exc:
                self.backend = NullInputBackend(exc.reason, hint=exc.hint)
            except Exception as exc:
                self.backend = NullInputBackend(
                    f"Could not initialize uinput backend ({exc})"
                )

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(content)

        self.warning_banner = WarningBanner()
        content.pack_start(self.warning_banner, False, False, 0)

        self.suggestion_revealer = Gtk.Revealer()
        self.suggestion_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.suggestion_revealer.set_no_show_all(True)
        self.suggestion_revealer.set_reveal_child(self.text_prediction_enabled)

        self.suggestion_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.suggestion_bar.set_name("suggestion-bar")
        self.suggestion_bar.set_margin_start(3)
        self.suggestion_bar.set_margin_end(3)
        self.suggestion_bar.set_margin_top(3)
        self.suggestion_bar.set_margin_bottom(1)
        self.suggestion_revealer.add(self.suggestion_bar)
        self.create_suggestion_buttons()

        grid_overlay = Gtk.Overlay()
        self.grid_overlay = grid_overlay
        content.pack_start(self.suggestion_revealer, False, False, 0)
        self.update_suggestion_bar_visibility()
        if self.lockscreen_mode:
            self.lockscreen_bar = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=4
            )
            self.lockscreen_bar.set_name("lockscreen-bar")
            self.lockscreen_bar.set_margin_start(3)
            self.lockscreen_bar.set_margin_end(3)
            self.lockscreen_bar.set_margin_top(3)
            self.lockscreen_bar.set_margin_bottom(1)
            close_button = Gtk.Button(label="✕")
            close_button.set_name("lockscreen-close-button")
            close_button.set_tooltip_text("Close keyboard")
            close_button.set_hexpand(False)
            close_button.set_valign(Gtk.Align.CENTER)
            close_button.set_size_request(28, 24)
            close_button.connect("clicked", self.on_lockscreen_close_clicked)
            self.lockscreen_bar.pack_end(close_button, False, False, 0)
            self.lockscreen_close_button = close_button
            content.pack_start(self.lockscreen_bar, False, False, 0)
        content.pack_start(grid_overlay, True, True, 0)

        grid = Gtk.Grid()
        grid.set_row_homogeneous(True)
        grid.set_column_homogeneous(True)
        grid.set_margin_start(3)
        grid.set_margin_end(3)
        grid.set_name("grid")
        grid.connect("size-allocate", self.on_grid_size_allocate)
        self.grid = grid
        grid_overlay.add(grid)
        self.apply_css()
        if self.text_prediction_enabled:
            GLib.idle_add(self.preload_suggestions)
            GLib.idle_add(self.update_suggestion_bar_scale)

        self.keyboard_layout = self.normalize_keyboard_layout(self.keyboard_layout)
        self.refresh_layout_character_lookup()
        self.apply_backend_key_map()

        # Create the overlay popup layers before the window is mapped so
        # GtkOverlay allocates them the full keyboard area. Overlay children
        # added after mapping only receive their (empty) preferred size.
        self.ensure_alternatives_popup()
        self.ensure_modifier_options_panel()

        self.rebuild_keyboard_grid()

        if self.gesture_enabled:
            self.enable_gesture_typing(sync_controls=False, save=False)

        self.sync_caps_lock_from_system(connect=True)
        self.connect_orientation_monitoring()
        self.setup_panel_mode()

        if self.auto_layout and not self.lockscreen_mode:
            GLib.idle_add(self._detect_and_apply_language)

    def get_app_icon_name(self):
        icon_theme = Gtk.IconTheme.get_default()
        preferred_icon = APP_ICON_NAME
        fallback_icon = "preferences-desktop-keyboard"
        if icon_theme and icon_theme.has_icon(preferred_icon):
            return preferred_icon
        return fallback_icon

    def get_app_icon_pixbuf(self, size=32):
        icon_theme = Gtk.IconTheme.get_default()
        icon_name = self.get_app_icon_name()
        if icon_theme is not None:
            try:
                pixbuf = icon_theme.load_icon(icon_name, size, 0)
                if pixbuf is not None:
                    return pixbuf
            except Exception:
                pass

        local_icon = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            APP_ICON_FILE,
        )
        try:
            return GdkPixbuf.Pixbuf.new_from_file_at_scale(local_icon, size, size, True)
        except Exception:
            return None

    def create_tray_icon(self):
        if not self.tray_icon_enabled:
            return
        icon_name = self.get_app_icon_name()
        if self.create_status_notifier_tray_icon(icon_name):
            return

        if APPINDICATOR_AVAILABLE:
            if APPINDICATOR_BACKEND == "ayatana":
                GLib.log_set_handler(
                    "libayatana-appindicator",
                    GLib.LogLevelFlags.LEVEL_WARNING,
                    lambda domain, level, message, user_data: None,
                    None,
                )

            self.tray_icon = AppIndicator3.Indicator.new(
                APP_ID,
                icon_name,
                AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
            )
            self.tray_icon.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
            self.tray_menu = self.build_tray_menu()
            self.tray_icon.set_menu(self.tray_menu)
            return

        if self.create_status_tray_icon(icon_name):
            return

        self.clear_tray_icon(
            "Warning: Could not create tray icon. Tray disabled."
        )

    def create_status_notifier_tray_icon(self, icon_name):
        try:
            self.tray_icon = StatusNotifierTrayIcon(self, icon_name)
            self.tray_menu = self.build_tray_menu()
            print("Using native StatusNotifierItem for system tray.")
            return True

        except Exception as exc:
            self.clear_tray_icon(
                f"Warning: Could not create native StatusNotifierItem tray icon ({exc})."
            )
            return False

    def create_status_tray_icon(self, icon_name):
        try:
            self.tray_icon = Gtk.StatusIcon()
            self.tray_icon.set_from_icon_name(icon_name)
            self.tray_icon.set_tooltip_text(f"{APP_DISPLAY_NAME} - Virtual Keyboard")
            self.tray_icon.connect("activate", self.on_statusicon_activate)
            self.tray_icon.connect("popup-menu", self.on_statusicon_popup_menu)
            self.tray_menu = self.build_tray_menu()
            print("Using Gtk.StatusIcon for system tray.")
            return True

        except Exception as exc:
            self.clear_tray_icon(
                f"Warning: Could not create Gtk.StatusIcon tray icon ({exc})."
            )
            return False

    def clear_tray_icon(self, warning=None):
        icon = self.tray_icon
        if icon is not None:
            if hasattr(icon, "unregister"):
                icon.unregister()
            if hasattr(icon, "set_visible"):
                icon.set_visible(False)
            if APPINDICATOR_AVAILABLE and hasattr(icon, "set_status"):
                icon.set_status(AppIndicator3.IndicatorStatus.PASSIVE)
        self.tray_icon = None
        self.tray_menu = None
        self.tray_toggle_item = None
        self.tray_prediction_item = None
        self.tray_start_minimized_item = None
        self.tray_lock_item = None
        self.tray_key_repeat_item = None
        self.tray_layout_item = None
        self.tray_layout_menu = None
        self.tray_layout_items = {}
        if warning:
            print(warning)

    def build_tray_menu(self):
        tray_menu = Gtk.Menu()
        self.tray_toggle_item = Gtk.MenuItem(label="Hide")
        self.tray_toggle_item.connect("activate", self.on_tray_toggle)
        tray_menu.append(self.tray_toggle_item)

        self.tray_prediction_item = Gtk.CheckMenuItem(label="Text Prediction")
        self.tray_prediction_item.connect("toggled", self.on_tray_prediction_toggled)
        tray_menu.append(self.tray_prediction_item)

        settings_item = Gtk.MenuItem(label="Settings")
        settings_item.connect("activate", self.open_settings_dialog)
        tray_menu.append(settings_item)

        self.tray_start_minimized_item = Gtk.CheckMenuItem(label="Start Minimized")
        self.tray_start_minimized_item.connect(
            "toggled", self.on_tray_start_minimized_toggled
        )
        tray_menu.append(self.tray_start_minimized_item)

        self.tray_lock_item = Gtk.CheckMenuItem(label="Lock Layout")
        self.tray_lock_item.connect("toggled", self.on_tray_lock_toggled)
        tray_menu.append(self.tray_lock_item)

        self.tray_key_repeat_item = Gtk.CheckMenuItem(label="Key Repeat")
        self.tray_key_repeat_item.connect(
            "toggled", self.on_tray_key_repeat_toggled
        )
        tray_menu.append(self.tray_key_repeat_item)

        tray_menu.append(Gtk.SeparatorMenuItem())

        layout_item = Gtk.MenuItem(label="Keyboard Layout")
        layout_menu = Gtk.Menu()
        layout_item.set_submenu(layout_menu)
        self.tray_layout_item = layout_item
        self.tray_layout_menu = layout_menu
        self.populate_tray_layout_menu()
        tray_menu.append(layout_item)

        tray_menu.append(Gtk.SeparatorMenuItem())

        about_item = Gtk.MenuItem(label="About")
        about_item.connect("activate", self.on_tray_about)
        tray_menu.append(about_item)

        homepage_item = Gtk.MenuItem(label="Homepage")
        homepage_item.connect("activate", self.on_tray_homepage)
        tray_menu.append(homepage_item)

        report_bugs_item = Gtk.MenuItem(label="Report bugs")
        report_bugs_item.connect("activate", self.on_report_bugs)
        tray_menu.append(report_bugs_item)

        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self.on_tray_quit)
        tray_menu.append(quit_item)

        tray_menu.show_all()
        self.sync_tray_items()
        return tray_menu

    def update_tray_menu(self):
        if self.tray_toggle_item is None:
            if hasattr(self.tray_icon, "emit_menu_updated"):
                self.tray_icon.emit_menu_updated()
            return

        self.tray_toggle_item.set_label("Hide" if self.get_visible() else "Show")
        if hasattr(self.tray_icon, "emit_menu_updated"):
            self.tray_icon.emit_menu_updated()

    def toggle_visibility(self):
        if self.get_visible():
            self.hide()
            self.update_active_tracking(False)
        elif self.is_docked:
            self.apply_dock_monitor_policy()
            self.show_all()
            self.update_active_tracking()
        else:
            self.show_all()
            self.present()
            self.request_keep_above()
        self.update_tray_menu()

    def on_tray_activate(self, icon):
        self.toggle_visibility()

    def on_statusicon_activate(self, widget):
        self.on_tray_activate(widget)

    def on_statusicon_popup_menu(self, widget, button, activate_time):
        self.popup_tray_menu(widget, button, activate_time)

    def popup_tray_menu_at_coordinates(self, x, y):
        if self.tray_menu:
            root_window = Gdk.get_default_root_window()
            if root_window is not None:
                rect = Gdk.Rectangle()
                rect.x = x
                rect.y = y
                rect.width = 1
                rect.height = 1
                self.tray_menu.popup_at_rect(
                    root_window,
                    rect,
                    Gdk.Gravity.SOUTH_EAST,
                    Gdk.Gravity.NORTH_WEST,
                    None,
                )
            else:
                self.tray_menu.popup_at_pointer(None)
        return False

    def popup_tray_menu(self, widget, button, activate_time):
        if self.tray_menu:
            self.tray_menu.popup(None, None, widget.position_menu, button, activate_time)

    def on_tray_toggle(self, widget):
        self.on_tray_activate(None)

    def on_tray_prediction_toggled(self, widget):
        if not self._syncing_tray_items:
            self.set_text_prediction_enabled(widget.get_active())

    def on_tray_start_minimized_toggled(self, widget):
        if not self._syncing_tray_items:
            self.set_start_minimized(widget.get_active())

    def on_tray_lock_toggled(self, widget):
        if not self._syncing_tray_items:
            self.set_layout_lock(widget.get_active())

    def on_tray_key_repeat_toggled(self, widget):
        if not self._syncing_tray_items:
            self.set_key_repeat_enabled(widget.get_active())

    def on_tray_layout_toggled(self, widget, layout_key):
        if not self._syncing_tray_items and widget.get_active():
            self.set_keyboard_layout(layout_key)

    def populate_tray_layout_menu(self):
        menu = getattr(self, "tray_layout_menu", None)
        if menu is None:
            return
        choices = self.get_tray_layout_choices()
        if [layout_key for layout_key, _label in choices] == list(
            self.tray_layout_items
        ):
            self.sync_tray_layout_active()
            return
        self._syncing_tray_items = True
        try:
            for child in menu.get_children():
                menu.remove(child)
            self.tray_layout_items = {}
            first_item = None
            for layout_key, layout_label in choices:
                if first_item is None:
                    item = Gtk.RadioMenuItem.new_with_label(None, layout_label)
                    first_item = item
                else:
                    item = Gtk.RadioMenuItem.new_with_label_from_widget(
                        first_item,
                        layout_label,
                    )
                item.connect("toggled", self.on_tray_layout_toggled, layout_key)
                menu.append(item)
                self.tray_layout_items[layout_key] = item
                item.set_active(layout_key == self.keyboard_layout)
            menu.show_all()
        finally:
            self._syncing_tray_items = False

    def sync_tray_layout_active(self):
        self._syncing_tray_items = True
        try:
            for layout_key, item in self.tray_layout_items.items():
                item.set_active(layout_key == self.keyboard_layout)
        finally:
            self._syncing_tray_items = False

    def sync_tray_items(self):
        self._syncing_tray_items = True
        try:
            if self.tray_prediction_item is not None:
                self.tray_prediction_item.set_active(self.text_prediction_enabled)
            if self.tray_start_minimized_item is not None:
                self.tray_start_minimized_item.set_active(self.start_minimized)
            if self.tray_lock_item is not None:
                self.tray_lock_item.set_active(self.layout_lock)
            if self.tray_key_repeat_item is not None:
                self.tray_key_repeat_item.set_active(self.key_repeat_enabled)
            for layout_key, item in self.tray_layout_items.items():
                item.set_active(layout_key == self.keyboard_layout)
        finally:
            self._syncing_tray_items = False
        if hasattr(self.tray_icon, "emit_menu_updated"):
            self.tray_icon.emit_menu_updated()

    def normalize_keyboard_layout(self, layout_key):
        if layout_key in self.keyboard_layouts:
            return layout_key
        return get_default_layout_key(self.keyboard_layouts)

    def get_available_languages(self):
        languages = set(getattr(self, "language_metadata", {}))
        for layout_key, metadata in self.keyboard_layouts.items():
            languages.add(metadata.get("language", layout_key))
        return sorted(languages)

    def normalize_language(self, language):
        available = self.get_available_languages()
        if language in available:
            return language

        resolved = self.resolve_detected_language(language)
        if resolved is not None:
            return resolved

        if "en" in available:
            return "en"
        if available:
            return available[0]
        return DEFAULT_KEYBOARD_LAYOUT

    def resolve_detected_language(self, detected):
        if not detected:
            return None

        candidate = str(detected).lower()
        available = self.get_available_languages()
        if candidate in available:
            return candidate

        for language in available:
            metadata = getattr(self, "language_metadata", {}).get(language, {})
            codes = [
                str(code).lower()
                for code in metadata.get("system_codes", [])
                if isinstance(code, str)
            ]
            if candidate in codes:
                return language
            for code in codes:
                if candidate.startswith(f"{code}_") or candidate.startswith(
                    f"{code}-"
                ):
                    return language
        return None

    def get_layouts_for_language(self, language):
        layouts = [
            (layout_key, metadata)
            for layout_key, metadata in self.keyboard_layouts.items()
            if metadata.get("language", layout_key) == language
        ]

        def sort_key(item):
            layout_key, metadata = item
            order = metadata.get("order")
            if isinstance(order, int):
                return (0, order, layout_key)
            return (1, 0, layout_key)

        return sorted(layouts, key=sort_key)

    def get_layout_choices_for_language(self, language):
        labels = dict(self.keyboard_layout_choices)
        return [
            (
                layout_key,
                labels.get(layout_key, metadata.get("label", layout_key)),
            )
            for layout_key, metadata in self.get_layouts_for_language(language)
        ]

    def get_tray_layout_choices(self):
        """Layout choices shown in the tray, filtered to the active language."""
        return self.get_layout_choices_for_language(self.language) or list(
            self.keyboard_layout_choices
        )

    def get_preferred_layout(self, language, orientation):
        preference = self.layout_preferences.get(language, {}).get(orientation)
        if preference in self.keyboard_layouts:
            metadata = self.keyboard_layouts[preference]
            if metadata.get("language", preference) == language:
                return preference
        return None

    def get_default_variant_layout(self, language, variant):
        if not isinstance(variant, str) or not variant:
            return None
        for layout_key, metadata in self.get_layouts_for_language(language):
            if metadata.get("variant", "default") == variant:
                return layout_key
        return None

    def resolve_layout_for_orientation(self, language, orientation):
        language = self.normalize_language(language)
        other_orientation = (
            ORIENTATION_LANDSCAPE
            if orientation == ORIENTATION_PORTRAIT
            else ORIENTATION_PORTRAIT
        )

        preferred = self.get_preferred_layout(language, orientation)
        if preferred is not None:
            return preferred

        defaults = getattr(self, "language_metadata", {}).get(language, {})
        for key in (
            f"default_{orientation}",
            f"default_{other_orientation}",
        ):
            layout_key = self.get_default_variant_layout(language, defaults.get(key))
            if layout_key is not None:
                return layout_key

        fallback = self.get_preferred_layout(language, other_orientation)
        if fallback is not None:
            return fallback

        layouts = self.get_layouts_for_language(language)
        if layouts:
            return layouts[0][0]

        return get_default_layout_key(self.keyboard_layouts)

    def apply_language(self, language):
        language = self.normalize_language(language)
        self.language = language
        target = self.resolve_layout_for_orientation(language, self.current_orientation)
        if target != self.keyboard_layout:
            self._apply_layout(target)
        else:
            self.save_settings()
        self.refresh_settings_comboboxes()
        self.refresh_header_layout_selector()

    def get_screen_orientation(self):
        display = Gdk.Display.get_default()
        monitor = None
        if display is not None:
            window = self.get_window()
            if window is not None:
                try:
                    monitor = display.get_monitor_at_window(window)
                except Exception:
                    monitor = None
            if monitor is None:
                try:
                    monitor = display.get_primary_monitor()
                except Exception:
                    monitor = None
            if monitor is None:
                try:
                    if display.get_n_monitors() > 0:
                        monitor = display.get_monitor(0)
                except Exception:
                    monitor = None

        if monitor is not None:
            geometry = monitor.get_geometry()
            if geometry.width > 0 and geometry.height > 0:
                return (
                    ORIENTATION_LANDSCAPE
                    if geometry.width > geometry.height
                    else ORIENTATION_PORTRAIT
                )

        width, height = self.get_size()
        if width > 1 and height > 1:
            return (
                ORIENTATION_LANDSCAPE
                if width > height
                else ORIENTATION_PORTRAIT
            )
        return ORIENTATION_PORTRAIT

    def connect_orientation_monitoring(self):
        display = Gdk.Display.get_default()
        if display is not None:
            try:
                display.connect("monitor-changed", self.on_display_monitor_changed)
            except (TypeError, AttributeError):
                pass

        try:
            screen = Gdk.Screen.get_default()
        except AttributeError:
            screen = None
        if screen is not None:
            try:
                screen.connect("size-changed", self.on_screen_size_changed)
            except TypeError:
                pass

    def on_display_monitor_changed(self, display, monitor=None):
        GLib.idle_add(self.refresh_orientation)
        return False

    def on_screen_size_changed(self, screen):
        GLib.idle_add(self.refresh_orientation)
        return False

    def refresh_orientation(self):
        orientation = self.get_screen_orientation()
        if orientation == self.current_orientation:
            return False

        self.current_orientation = orientation
        if self.layout_lock:
            return False
        self.apply_orientation_layout()
        return False

    def apply_orientation_layout(self):
        target = self.resolve_layout_for_orientation(
            self.language, self.current_orientation
        )
        if target != self.keyboard_layout:
            self._apply_layout(target)
        self.refresh_header_layout_selector()
        self.refresh_settings_comboboxes()

    def get_layout_config(self):
        if getattr(self, "_active_layout_config", None) is None:
            self.current_layout_error = None
            metadata = self.keyboard_layouts[self.keyboard_layout]
            try:
                self._active_layout_config = load_keyboard_layout(metadata["path"])
            except (OSError, ValueError) as exc:
                self.current_layout_error = {
                    "path": metadata["path"],
                    "error": str(exc),
                }
                return None
        return self._active_layout_config

    def get_active_key_rows(self):
        config = self.get_layout_config()
        return config["rows"] if config is not None else []

    def get_active_key_labels(self):
        config = self.get_layout_config()
        return config["labels"] if config is not None else {}

    def get_active_shifted_map(self):
        shifted = dict(getattr(self, "discovered_shifted_map", {}))
        config = self.get_layout_config()
        if config is not None:
            shifted.update(config.get("shifted", {}))
        return shifted

    def sync_caps_lock_from_system(self, keymap=None, connect=False):
        try:
            keymap = keymap or Gdk.Keymap.get_default()
            if keymap is None or not hasattr(keymap, "get_caps_lock_state"):
                return
            self.set_caps_lock_active(
                bool(keymap.get_caps_lock_state()),
                update_system=False,
            )
            if connect:
                keymap.connect("state-changed", self.sync_caps_lock_from_system)
        except (AttributeError, TypeError, RuntimeError):
            return

    def _discover_altgr_maps(self):
        """Discover AltGr and Shift+AltGr characters using the Gdk keymap."""
        altgr_map = {}
        altgr_shift_map = {}
        shifted_map = {}
        self.altgr_map = altgr_map
        self.altgr_shift_map = altgr_shift_map
        self.discovered_shifted_map = shifted_map

        try:
            display = Gdk.Display.get_default()
            if not display:
                return altgr_map, altgr_shift_map
            keymap = Gdk.Keymap.get_for_display(display)
        except Exception:
            return altgr_map, altgr_shift_map

        try:
            import uinput
        except ImportError:
            return altgr_map, altgr_shift_map

        config = self.get_layout_config()
        if config is None:
            return altgr_map, altgr_shift_map

        def evdev_code(sym):
            if isinstance(sym, (list, tuple)):
                candidates = sym
            else:
                candidates = (sym,)
            for candidate in candidates:
                if not isinstance(candidate, str):
                    continue
                v = getattr(uinput, candidate, None)
                if isinstance(v, (tuple, list)) and len(v) >= 1:
                    return v[-1]
            return None

        key_map = merge_key_map(config)

        key_events = []
        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event not in key_events:
                    key_events.append(key_event)

        for key_event in key_events:
            if key_event in MODIFIER_KEYS:
                continue
            try:
                symbol = key_map.get(key_event, key_event)
                code = evdev_code(symbol)
                if code is None:
                    continue
                hw = code + 8

                ok, kv, _, level, _ = keymap.translate_keyboard_state(hw, 0, 0)
                primary = Gdk.keyval_to_unicode(kv) if ok else None

                ok, kv, _, level, _ = keymap.translate_keyboard_state(
                    hw, Gdk.ModifierType.SHIFT_MASK, 0
                )
                shifted = Gdk.keyval_to_unicode(kv) if ok else None

                if shifted and shifted != primary:
                    ch = chr(shifted)
                    if len(ch) == 1 and ch.isprintable():
                        shifted_map[key_event] = ch

                ok, kv, _, level, _ = keymap.translate_keyboard_state(
                    hw, Gdk.ModifierType.MOD5_MASK, 0
                )
                altgr = Gdk.keyval_to_unicode(kv) if ok else None

                ok, kv, _, level, _ = keymap.translate_keyboard_state(
                    hw,
                    Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.MOD5_MASK,
                    0,
                )
                altgr_shift = Gdk.keyval_to_unicode(kv) if ok else None

                if altgr and altgr not in (primary, shifted):
                    ch = chr(altgr)
                    if len(ch) == 1 and ch.isprintable():
                        altgr_map[key_event] = ch

                if altgr_shift and altgr_shift not in (primary, shifted, altgr):
                    ch = chr(altgr_shift)
                    if len(ch) == 1 and ch.isprintable():
                        altgr_shift_map[key_event] = ch
            except Exception:
                continue

        # Overlay explicit "altgr" values from the layout JSON.
        for key_event, altgr_char in self.get_layout_config().get("altgr", {}).items():
            altgr_map[key_event] = altgr_char

        self.altgr_map = altgr_map
        self.altgr_shift_map = altgr_shift_map
        self.discovered_shifted_map = shifted_map
        return altgr_map, altgr_shift_map

    def refresh_layout_character_lookup(self):
        self._discover_altgr_maps()
        lookup = {}
        key_labels = self.get_active_key_labels()
        shifted_map = self.get_active_shifted_map()

        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event in MODIFIER_KEYS:
                    continue

                key_label = key_labels.get(key_event, key_event)
                if len(key_label) == 1:
                    if key_label.isalpha():
                        lookup[key_label.lower()] = (key_event, False, False)
                        lookup[key_label.upper()] = (key_event, True, False)
                    else:
                        lookup[key_label] = (key_event, False, False)

                shifted_label = shifted_map.get(key_event)
                if shifted_label is not None:
                    lookup[shifted_label] = (key_event, True, False)

        for key_event, altgr_char in self.altgr_map.items():
            lookup[altgr_char] = (key_event, False, True)

        for key_event, char in self.altgr_shift_map.items():
            if char not in lookup:
                lookup[char] = (key_event, True, True)

        # Layouts may define characters in key_map that are not present as
        # visible keys. This is what makes it possible to keep a compact
        # layout while still reaching accented characters through long-press
        # alternatives. Only explicit layout entries are considered here, so
        # the default A-Z key map cannot leak characters into unrelated
        # (for example non-Latin) layouts.
        layout_key_map = (self.get_layout_config() or {}).get("key_map", {})
        for key_label in layout_key_map:
            if len(key_label) != 1 or not key_label.isalpha():
                continue
            lower = key_label.lower()
            upper = key_label.upper()
            if len(lower) == 1 and lower not in lookup:
                lookup[lower] = (key_label, False, False)
            if len(upper) == 1 and upper not in lookup:
                lookup[upper] = (key_label, True, False)

        self.layout_character_lookup = lookup
        self.refresh_key_alternatives()

    def _visible_key_events(self):
        events = []
        for row in self.get_active_key_rows():
            for key_event in row:
                if key_event in MODIFIER_KEYS or key_event in events:
                    continue
                events.append(key_event)
        return events

    def collect_key_alternatives(self, config):
        """Collect explicit and generated alternatives for the active layout."""
        alternatives = {}

        def add(key_event, char):
            if (
                key_event is None
                or not isinstance(char, str)
                or len(char) != 1
                or not char.isprintable()
            ):
                return
            alternatives.setdefault(key_event, []).append(char)

        raw = (config or {}).get("alternatives", {})
        if isinstance(raw, dict):
            for key_event, chars in raw.items():
                for char in chars:
                    add(key_event, char)

        key_events = self._visible_key_events()
        visible = set(key_events)
        labels = self.get_active_key_labels()
        visible_labels = {
            labels.get(key_event, key_event) for key_event in key_events
        }

        for group in (config or {}).get("alternative_include", ()):
            if group == "accents":
                base_keys = {}
                for key_event in key_events:
                    label = labels.get(key_event, key_event)
                    if len(label) == 1 and label.isalpha():
                        base_keys.setdefault(label.upper(), key_event)

                for label in (config or {}).get("key_map", {}):
                    if len(label) != 1 or not label.isalpha():
                        continue
                    if label in visible_labels:
                        continue
                    decomposed = unicodedata.normalize("NFD", label)
                    if len(decomposed) <= 1:
                        continue
                    base = decomposed[0].upper()
                    key_event = base_keys.get(base)
                    if key_event is not None:
                        add(key_event, label)
            elif group == "digit_shift":
                shifted = self.get_active_shifted_map()
                for key_event in key_events:
                    label = labels.get(key_event, key_event)
                    if len(label) == 1 and label.isdigit():
                        char = shifted.get(key_event)
                        if char:
                            add(key_event, char)
            elif group == "altgr":
                for key_event, char in self.altgr_map.items():
                    if key_event in visible and not char.isalpha():
                        add(key_event, char)
            elif group == "altgr_shift":
                for key_event, char in self.altgr_shift_map.items():
                    if key_event in visible and not char.isalpha():
                        add(key_event, char)
            elif group == "rare_letters":
                for source in (self.altgr_map, self.altgr_shift_map):
                    for key_event, char in source.items():
                        if key_event in visible and char.isalpha():
                            add(key_event, char)
            elif group == "shift":
                for key_event, char in self.get_active_shifted_map().items():
                    if key_event in visible:
                        add(key_event, char)
            else:
                print(f"Warning: Unknown alternative_include group: {group}")

        auto_sources = (config or {}).get("auto_alternatives", ())
        if "altgr" in auto_sources:
            for key_event, char in (config or {}).get("altgr", {}).items():
                add(key_event, char)
        if "shifted" in auto_sources:
            for key_event, char in (config or {}).get("shifted", {}).items():
                add(key_event, char)

        return alternatives

    def refresh_key_alternatives(self):
        config = self.get_layout_config()
        raw_alternatives = self.collect_key_alternatives(config)

        resolved = {}
        skipped = []
        for key_event, chars in raw_alternatives.items():
            usable = []
            seen = set()
            for char in chars:
                if (
                    not isinstance(char, str)
                    or len(char) != 1
                    or not char.isprintable()
                ):
                    skipped.append(char)
                    continue

                normalized = char.lower()
                if normalized in seen:
                    continue
                if (
                    len(key_event) == 1
                    and key_event.isalpha()
                    and normalized == key_event.lower()
                ):
                    continue
                if char not in self.layout_character_lookup:
                    skipped.append(char)
                    continue

                seen.add(normalized)
                usable.append(char)

            if usable:
                resolved[key_event] = tuple(usable)

        self.key_alternatives = resolved
        if skipped:
            formatted = ", ".join(repr(char) for char in skipped)
            print(
                "Warning: Unreachable alternatives in layout "
                f"'{self.keyboard_layout}': {formatted}"
            )

    def apply_backend_key_map(self):
        config = self.get_layout_config()
        if config is not None:
            self.backend.set_key_map(merge_key_map(config))
        self.update_input_warning()

    def get_input_warning(self):
        """Return ``(message, detail)`` when the keyboard cannot emit keys."""
        backend = self.backend

        if not getattr(backend, "available", True):
            reason = (
                getattr(backend, "status_message", None)
                or "the input backend is unavailable"
            )
            detail = getattr(backend, "hint", None)
            return f"Key output is disabled: {reason}", detail

        # A layout error already replaces the grid with its own message; do
        # not stack a second, less specific warning on top of it.
        if (
            self.current_layout_error is None
            and hasattr(backend, "key_map")
            and backend.key_map == {}
        ):
            return (
                "Key output is disabled: no key symbols could be resolved "
                "for this layout.",
                "Check the layout key names and the uinput installation, "
                "then restart viboard.",
            )

        return None

    def update_input_warning(self):
        banner = getattr(self, "warning_banner", None)
        if banner is None:
            return

        warning = self.get_input_warning()
        if warning is None:
            banner.hide_warning()
            return

        message, detail = warning
        banner.show_warning(message, detail=detail, dismissible=False)

    def rebuild_keyboard_grid(self):
        self.grid.set_row_homogeneous(True)
        self.grid.set_column_homogeneous(True)

        for child in self.grid.get_children():
            self.grid.remove(child)

        self.key_buttons = {}
        self.key_parts = {}
        self.key_label_cache = {}
        self.modifier_buttons = {}

        if self.current_layout_error is not None:
            self.grid.set_row_homogeneous(False)
            self.grid.set_column_homogeneous(False)

            error = self.current_layout_error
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
            return False

        self.create_keys(self.grid)

        self.grid.show_all()
        self.update_suggestion_bar_scale()
        return True

    def detect_system_language(self):
        detected = None
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            layouts_result = connection.call_sync(
                "org.kde.keyboard",
                "/Layouts",
                "org.kde.KeyboardLayouts",
                "getLayoutsList",
                None,
                GLib.VariantType.new("(a(sss))"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            layouts = layouts_result.unpack()[0]
            index_result = connection.call_sync(
                "org.kde.keyboard",
                "/Layouts",
                "org.kde.KeyboardLayouts",
                "getLayout",
                None,
                GLib.VariantType.new("(u)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            index = index_result.unpack()[0]
            if 0 <= index < len(layouts):
                detected = layouts[index][0]
        except Exception:
            pass

        if detected is None:
            try:
                connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                result = connection.call_sync(
                    "org.kde.KeyboardLayouts",
                    "/Layouts",
                    "org.kde.KeyboardLayouts",
                    "getCurrentLayout",
                    None,
                    GLib.VariantType.new("(s)"),
                    Gio.DBusCallFlags.NONE,
                    1000,
                    None,
                )
                detected = result.unpack()[0]
            except Exception:
                pass

        if detected is None:
            try:
                settings = Gio.Settings.new("org.gnome.desktop.input-sources")
                sources = settings.get_value("mru-sources").unpack()
                if sources:
                    source = sources[0]
                    if isinstance(source, tuple) and len(source) >= 2:
                        detected = source[1]
            except Exception:
                pass

        return self._map_detected_language(detected)

    def _detect_and_apply_language(self):
        self.detect_system_language_async(self._apply_detected_language)

    def _apply_detected_language(self, detected):
        self.update_detection_label(detected)
        target = self.resolve_detected_language(detected)
        if target is None:
            target = self.normalize_language(self.language)
        if target != self.language:
            self.apply_language(target)
        self.refresh_settings_comboboxes()

    def detect_system_language_async(self, callback):
        """Detect the current system language without blocking the main loop.

        Every D-Bus query is asynchronous, so the UI keeps running while the
        answer is in flight. ``callback(detected_code_or_None)`` is invoked on
        the main loop once detection finishes.
        """
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            callback(self._detect_language_from_settings())
            return

        connection.call(
            "org.kde.keyboard",
            "/Layouts",
            "org.kde.KeyboardLayouts",
            "getLayoutsList",
            None,
            GLib.VariantType.new("(a(sss))"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, result, _user_data: self._on_kde_layouts_list(
                conn, result, callback
            ),
            None,
        )

    def _on_kde_layouts_list(self, connection, result, callback):
        layouts = None
        try:
            layouts = connection.call_finish(result).unpack()[0]
        except Exception:
            layouts = None
        if layouts is None:
            self._detect_kde_current_layout_async(connection, callback)
            return
        connection.call(
            "org.kde.keyboard",
            "/Layouts",
            "org.kde.KeyboardLayouts",
            "getLayout",
            None,
            GLib.VariantType.new("(u)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, res, _user_data: self._on_kde_layout_index(
                conn, res, layouts, callback
            ),
            None,
        )

    def _on_kde_layout_index(self, connection, result, layouts, callback):
        detected = None
        try:
            index = connection.call_finish(result).unpack()[0]
            if 0 <= index < len(layouts):
                detected = layouts[index][0]
        except Exception:
            detected = None
        if detected is None:
            self._detect_kde_current_layout_async(connection, callback)
            return
        callback(self._map_detected_language(detected))

    def _detect_kde_current_layout_async(self, connection, callback):
        connection.call(
            "org.kde.KeyboardLayouts",
            "/Layouts",
            "org.kde.KeyboardLayouts",
            "getCurrentLayout",
            None,
            GLib.VariantType.new("(s)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, result, _user_data: self._on_kde_current_layout(
                conn, result, callback
            ),
            None,
        )

    def _on_kde_current_layout(self, connection, result, callback):
        detected = None
        try:
            detected = connection.call_finish(result).unpack()[0]
        except Exception:
            detected = None
        if detected is None:
            callback(self._detect_language_from_settings())
            return
        callback(self._map_detected_language(detected))

    def _detect_language_from_settings(self):
        try:
            settings = Gio.Settings.new("org.gnome.desktop.input-sources")
            sources = settings.get_value("mru-sources").unpack()
            if sources:
                source = sources[0]
                if isinstance(source, tuple) and len(source) >= 2:
                    return self._map_detected_language(source[1])
        except Exception:
            pass
        return None

    @staticmethod
    def _map_detected_language(detected):
        if not detected:
            return None
        layout_map = {"us": "en", "gb": "en"}
        return layout_map.get(detected, detected)

    def update_detection_label(self, detected: str | None):
        label = getattr(self, "detection_label", None)
        if label is not None:
            if detected:
                label.set_text(f"Detected: {detected}")
            else:
                label.set_text("Detected: unavailable")

    def set_keyboard_layout(self, layout_key):
        if layout_key == "auto":
            if not self.auto_layout:
                self.auto_layout = True
                self._detect_and_apply_language()
                self.save_settings()
            return

        normalized_layout = self.normalize_keyboard_layout(layout_key)
        metadata = self.keyboard_layouts[normalized_layout]
        language = metadata.get("language", normalized_layout)
        self.language = language
        self.layout_preferences.setdefault(language, {})[
            self.current_orientation
        ] = normalized_layout
        self._apply_layout(normalized_layout)
        self.refresh_settings_comboboxes()

    def _apply_layout(self, layout_key):
        self.cancel_press_session()
        normalized_layout = self.normalize_keyboard_layout(layout_key)
        self.keyboard_layout = normalized_layout
        self._active_layout_config = None
        metadata = self.keyboard_layouts[normalized_layout]
        self.language = metadata.get("language", normalized_layout)
        self.layout_variant = metadata.get("variant", "default")
        self.refresh_layout_character_lookup()
        self.apply_backend_key_map()
        self.clear_suggestion_override(update=False)
        self.current_word = ""
        rebuilt = self.rebuild_keyboard_grid()
        if rebuilt:
            self.current_layout_error = None
        self.current_word = ""
        self.update_suggestions()
        self.sync_tray_items()
        self.save_settings()
        self.refresh_header_layout_selector()
        if rebuilt and self.gesture_controller is not None:
            self.gesture_controller.refresh_layout_cache()
            self.gesture_controller.queue_overlay_draw()

    def refresh_header_layout_selector(self):
        self.populate_tray_layout_menu()
        if getattr(self, "layout_selector", None) is None:
            return
        self._syncing_layout_items = True
        try:
            if self.layout_selector.get_model() is None:
                self.layout_selector.set_model(Gtk.ListStore(str, str))
            self.layout_selector.remove_all()
            choices = self.get_layout_choices_for_language(self.language)
            if not choices:
                choices = self.keyboard_layout_choices
            for layout_key, layout_name in choices:
                self.layout_selector.append(layout_key, layout_name)
            self.layout_selector.set_active_id(self.keyboard_layout)
        finally:
            self._syncing_layout_items = False

    def sync_gesture_controls(self):
        if (
            self.settings_gesture_check is not None
            and self.settings_gesture_check.get_active() != self.gesture_enabled
        ):
            self.settings_gesture_check.set_active(self.gesture_enabled)
        self.sync_tray_items()

    def sync_visual_feedback_controls(self):
        if self.settings_visual_feedback_check is not None:
            self.settings_visual_feedback_check.set_sensitive(self.gesture_enabled)
            if (
                self.settings_visual_feedback_check.get_active()
                != self.gesture_visual_feedback_enabled
            ):
                self.settings_visual_feedback_check.set_active(
                    self.gesture_visual_feedback_enabled
                )
        self.sync_tray_items()

    def set_gesture_visual_feedback_enabled(self, enabled, sync_controls=True):
        self.gesture_visual_feedback_enabled = bool(enabled)
        if self.gesture_controller is not None:
            self.gesture_controller.set_visual_feedback_enabled(
                self.gesture_visual_feedback_enabled
            )
        if sync_controls:
            self.sync_visual_feedback_controls()
        self.save_settings()

    def enable_gesture_typing(self, sync_controls=True, save=True):
        if self.lockscreen_mode:
            return
        if self.gesture_controller is None:
            gesture_module = importlib.import_module(f"{__package__}.gesture")
            self.gesture_controller = gesture_module.GestureTypingController(
                self,
                self.grid_overlay,
            )
            self.gesture_controller.refresh_layout_cache()
            self.gesture_controller.queue_overlay_draw()
        self.gesture_controller.set_visual_feedback_enabled(
            self.gesture_visual_feedback_enabled
        )

        self.gesture_enabled = True
        if sync_controls:
            self.sync_gesture_controls()
            self.sync_visual_feedback_controls()
        if save:
            self.save_settings()

    def disable_gesture_typing(self, sync_controls=True, save=True):
        had_gesture_commit = (
            self.gesture_controller is not None and self.gesture_controller.has_committed_text()
        )

        if self.gesture_controller is not None:
            self.gesture_controller.destroy()
            self.gesture_controller = None

        self.gesture_enabled = False
        if had_gesture_commit:
            self.suggestion_override = None
            self.update_suggestions()

        sys.modules.pop(f"{__package__}.gesture", None)
        if sync_controls:
            self.sync_gesture_controls()
            self.sync_visual_feedback_controls()
        if save:
            self.save_settings()

    def on_tray_about(self, widget):
        about_dialog = Gtk.AboutDialog()
        about_dialog.set_modal(True)
        about_dialog.set_program_name(APP_DISPLAY_NAME)
        about_dialog.set_version(VERSION)
        about_dialog.set_comments(
            "A lightweight virtual keyboard for GNU/Linux with Wayland support.\n\n"
            "Viboard is an independent fork of the vboard project. It keeps the "
            "spirit of the original while following its own design decisions, "
            "and it is not affiliated with or maintained by the original vboard "
            "maintainers.\n\n"
            "Originally created by mdev588. The original vboard project was "
            "archived and later maintained by Archisman Panigrahi.\n\n"
            "Special thanks to honjow for the icon and patches.\n"
            "Thanks to Yavuz Kagan Yadigar for the enhanced theme inspiration.\n"
            "Thanks to onboard developers for the droid theme inspiration.\n"
            "Thanks to the Hunspell project for the suggestion engine.\n"
            "This project is licensed under GPLv3."
        )
        about_dialog.set_copyright(
            "Copyright © 2025 mdev588\n"
            "Copyright © 2026 Archisman Panigrahi\n"
            "Copyright © 2026 Viboard contributors"
        )
        about_dialog.set_license_type(Gtk.License.GPL_3_0)
        about_dialog.set_wrap_license(True)
        about_dialog.set_logo_icon_name(self.get_app_icon_name())
        about_dialog.run()
        about_dialog.destroy()

    def dialog_parent(self):
        """Return a transient parent for child dialogs.

        GTK3 on Wayland derives popup placement from the transient-for chain.
        Making a dialog transient for a layer-shell surface therefore makes
        its combo-box menus appear relative to the panel instead of the
        dialog. Docked windows use an unparented dialog so the menus anchor to
        the dialog itself.
        """
        return None if self.is_docked else self

    def show_todo_dialog(self, title, message):
        dialog = Gtk.MessageDialog(
            transient_for=self.dialog_parent(),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=title,
        )
        dialog.format_secondary_text(message)
        dialog.run()
        dialog.destroy()

    def on_tray_homepage(self, widget=None):
        self.show_todo_dialog(
            "Homepage is not available yet",
            "Viboard does not have a public repository or homepage yet. "
            "This will be added once the project is published.",
        )

    def on_report_bugs(self, widget=None):
        self.show_todo_dialog(
            "Bug reporting is not available yet",
            "Viboard does not have a public issue tracker yet. "
            "This will be added once the project is published.",
        )

    def on_tray_quit(self, widget):
        self.exiting = True
        self.save_settings()
        self.clear_tray_icon()
        self.destroy()

    def on_delete_event(self, widget, event):
        if self.exiting:
            return False
        if self.lockscreen_mode:
            self.on_lockscreen_close_clicked()
            return True

        if self.tray_icon is None:
            return False
        self.save_settings()
        self.hide()
        self.update_active_tracking(False)
        self.update_tray_menu()
        return True


    def on_lockscreen_close_clicked(self, widget=None):
        if self.on_lockscreen_close_callback is not None:
            self.on_lockscreen_close_callback()
            return
        application = self.get_application()
        if application is not None and hasattr(application, "quit"):
            application.quit()
        else:
            self.hide()

    def make_shrinkable(self, widget):
        if isinstance(widget, Gtk.Label):
            widget.set_ellipsize(Pango.EllipsizeMode.END)
            widget.set_hexpand(True)
        if isinstance(widget, Gtk.Widget):
            widget.set_size_request(1, 1)
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                self.make_shrinkable(child)
        return widget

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

    def create_settings(self):
        if self.header is None:
            return
        self.title_label = self.make_shrinkable(Gtk.Label(label=APP_DISPLAY_NAME))
        self.header.set_custom_title(self.title_label)

        self.opacity_adjustment = Gtk.Adjustment.new(
            float(self.opacity), 0.0, 1.0, 0.05, 0.05, 0.0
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
        self.opacity_scale.connect("value-changed", self.on_opacity_changed)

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

        self.layout_selector = Gtk.ComboBoxText()
        self.layout_selector.set_tooltip_text("Layout for the current orientation")
        self.layout_selector.set_name("layout-selector")
        for layout_key, layout_name in self.get_layout_choices_for_language(
            self.language
        ):
            self.layout_selector.append(layout_key, layout_name)
        if not self.layout_selector.get_model() or len(
            self.layout_selector.get_model()
        ) == 0:
            # Fallback: show all layouts if none match current language.
            for layout_key, layout_name in self.keyboard_layout_choices:
                self.layout_selector.append(layout_key, layout_name)
        # Set active based on current layout
        self.layout_selector.set_active_id(self.keyboard_layout)
        self.layout_selector.connect("changed", self.on_header_layout_changed)

        self.menu_button = self.create_hamburger_menu()
        self.apply_header_layout()

    def create_header_item(self, item):
        item_id = item.get("id") if isinstance(item, dict) else item
        widgets = {
            "layout_lock": self.lock_button,
            "key_repeat": self.key_repeat_button,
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
        layout = layout_for_mode(self._header_layouts, self.window_mode)
        if not layout.get("enabled", True):
            self._content_header = False
            parent = self.header.get_parent()
            if parent is not None and parent is not self:
                parent.remove(self.header)
            self.set_titlebar(None)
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
            self.set_titlebar(self.header)
        for child in self.header.get_children():
            self.make_shrinkable(child)

    def use_content_header(self, enabled):
        """Use the header as regular content instead of a window titlebar.

        gtk-layer-shell forces the surface to be undecorated, which hides a
        Gtk.HeaderBar set through set_titlebar(). Docked mode therefore packs
        the same header at the top of the content box.
        """
        if self.header is None:
            return
        layout = layout_for_mode(self._header_layouts, self.window_mode)
        if not layout.get("enabled", True):
            self._content_header = False
            parent = self.header.get_parent()
            if parent is not None and parent is not self:
                parent.remove(self.header)
            self.set_titlebar(None)
            return
        content = self.get_child()
        if content is None:
            return
        if enabled:
            self._content_header = True
            if self.get_titlebar() is self.header:
                self.set_titlebar(None)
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
            self.set_titlebar(self.header)
        self.header.show_all()

    def set_header_layout(self, layouts):
        """Apply and persist a header layout (used by a future settings UI)."""
        self._header_layouts = layouts
        self.header_layout = dump_header_layout(layouts)
        self.apply_header_layout()
        self.save_settings()

    def create_settings_page(self):
        page = Gtk.Grid(column_spacing=12, row_spacing=10)
        page.set_border_width(12)
        return page

    def open_settings_dialog(self, widget=None):
        if self.settings_dialog is not None:
            self.settings_dialog.present()
            return

        dialog = Gtk.Dialog(
            title=f"Options for {APP_DISPLAY_NAME}",
            transient_for=self.dialog_parent(),
            modal=True,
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

        general_page = self.create_settings_page()
        typing_page = self.create_settings_page()
        layout_page = self.create_settings_page()
        appearance_page = self.create_settings_page()
        system_page = self.create_settings_page()

        prediction_check = Gtk.CheckButton(label="Text Prediction")
        prediction_check.set_active(self.text_prediction_enabled)
        prediction_check.connect("toggled", self.on_settings_prediction_toggled)
        general_page.attach(prediction_check, 0, 0, 2, 1)

        gesture_check = Gtk.CheckButton(
            label="Touch Typing (requires app restart)"
        )
        gesture_check.set_active(self.gesture_enabled)
        gesture_check.connect("toggled", self.on_settings_gesture_toggled)
        general_page.attach(gesture_check, 0, 1, 2, 1)
        self.settings_gesture_check = gesture_check

        visual_feedback_check = Gtk.CheckButton(label="Visual Feedback")
        visual_feedback_check.set_active(self.gesture_visual_feedback_enabled)
        visual_feedback_check.set_sensitive(self.gesture_enabled)
        visual_feedback_check.connect(
            "toggled", self.on_settings_visual_feedback_toggled
        )
        general_page.attach(visual_feedback_check, 0, 2, 2, 1)
        self.settings_visual_feedback_check = visual_feedback_check

        tray_icon_check = Gtk.CheckButton(label="Show Tray Icon")
        tray_icon_check.set_active(self.tray_icon_enabled)
        tray_icon_check.set_tooltip_text(
            "Keep the tray icon visible. When disabled, closing the window "
            "quits Viboard."
        )
        tray_icon_check.connect("toggled", self.on_settings_tray_icon_toggled)
        general_page.attach(tray_icon_check, 0, 3, 2, 1)
        self.settings_tray_icon_check = tray_icon_check

        start_minimized_check = Gtk.CheckButton(label="Start Minimized")
        start_minimized_check.set_active(self.start_minimized)
        start_minimized_check.set_sensitive(self.tray_icon_enabled)
        start_minimized_check.connect(
            "toggled", self.on_settings_start_minimized_toggled
        )
        general_page.attach(start_minimized_check, 0, 4, 2, 1)
        self.settings_start_minimized_check = start_minimized_check

        key_repeat_check = Gtk.CheckButton(label="Enable Key Repeat")
        key_repeat_check.set_active(self.key_repeat_enabled)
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
        alternatives_check.set_active(self.alternatives_enabled)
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
            self.KEY_REPEAT_MIN_INTERVAL_MS,
            self.KEY_REPEAT_MAX_INTERVAL_MS,
            self.KEY_REPEAT_INTERVAL_STEP_MS,
        )
        key_repeat_interval.set_numeric(True)
        key_repeat_interval.set_value(self.key_repeat_interval_ms)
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

        language_label = Gtk.Label(label="Language", xalign=0)
        language_combo = Gtk.ComboBoxText()
        language_combo.append("auto", "Automatic (Follow System)")
        language_ids = {}
        for layout_id, layout in self.keyboard_layouts.items():
            language_id = layout.get("language", layout_id)
            language_ids.setdefault(language_id, layout.get("label", language_id))
        for language_id in self.get_available_languages():
            metadata = self.language_metadata.get(language_id, {})
            language_ids.setdefault(language_id, metadata.get("label", language_id))
        for language_id, language_name in sorted(
            language_ids.items(), key=lambda item: item[1].lower()
        ):
            language_combo.append(language_id, language_name)
        language_combo.set_active_id(
            "auto" if self.auto_layout else self.language
        )
        language_combo.connect("changed", self.on_settings_language_changed)
        self.language_combo = language_combo
        layout_page.attach(language_label, 0, 0, 1, 1)
        layout_page.attach(language_combo, 1, 0, 1, 1)

        self.detection_label = Gtk.Label(label="", xalign=0)
        self.detection_label.set_tooltip_text("Currently detected system language")
        layout_page.attach(self.detection_label, 0, 1, 2, 1)
        detected = self.detect_system_language()
        self.update_detection_label(detected)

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
        layout_lock_check.set_active(self.layout_lock)
        layout_lock_check.set_tooltip_text(
            "Keep the current layout when the screen orientation changes."
        )
        layout_lock_check.connect(
            "toggled", self.on_settings_layout_lock_toggled
        )
        layout_page.attach(layout_lock_check, 0, 4, 2, 1)
        self.settings_layout_lock_check = layout_lock_check

        theme_label = Gtk.Label(label="Theme", xalign=0)
        color_combo = Gtk.ComboBoxText()
        color_combo.append_text("Change Background")
        for label, _color in COLOR_CHOICES:
            color_combo.append_text(label)
        self.color_combobox = color_combo
        color_combo.set_active(self.get_color_active_index())
        color_combo.connect("changed", self.change_color)
        color_combo.set_name("combobox")
        for cell in color_combo.get_cells():
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            cell.set_property("width_chars", 3)
        appearance_page.attach(theme_label, 0, 0, 1, 1)
        appearance_page.attach(color_combo, 1, 0, 1, 1)

        opacity_label = Gtk.Label(label="Opacity", xalign=0)
        opacity_scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL,
            adjustment=self.opacity_adjustment,
        )
        opacity_scale.set_digits(2)
        opacity_scale.set_draw_value(True)
        opacity_scale.set_value_pos(Gtk.PositionType.RIGHT)
        opacity_scale.set_tooltip_text("opacity")
        opacity_scale.set_size_request(120, -1)
        opacity_scale.connect("value-changed", self.on_opacity_changed)
        appearance_page.attach(opacity_label, 0, 1, 1, 1)
        appearance_page.attach(opacity_scale, 1, 1, 1, 1)
        self.settings_opacity_scale = opacity_scale

        altgr_values_check = Gtk.CheckButton(label="Show Alt Gr values")
        altgr_values_check.set_active(self.show_altgr_values)
        altgr_values_check.set_tooltip_text(
            "Show the Alt Gr character in the lower right corner of each key."
        )
        altgr_values_check.connect(
            "toggled", self.on_settings_altgr_values_toggled
        )
        appearance_page.attach(altgr_values_check, 0, 2, 2, 1)
        self.settings_altgr_values_check = altgr_values_check

        shifted_values_label = Gtk.Label(label="Shifted values", xalign=0)
        shifted_values_combo = Gtk.ComboBoxText()
        for mode in SHIFTED_VALUES_MODES:
            shifted_values_combo.append(mode, SHIFTED_VALUES_LABELS[mode])
        shifted_values_combo.set_active_id(self.show_shifted_values)
        shifted_values_combo.set_tooltip_text(
            "Show the Shift character in the upper right corner of each key. "
            "Only non-letters hides shifted alphabetic characters."
        )
        shifted_values_combo.connect(
            "changed", self.on_settings_shifted_values_changed
        )
        appearance_page.attach(shifted_values_label, 0, 3, 1, 1)
        appearance_page.attach(shifted_values_combo, 1, 3, 1, 1)
        self.settings_shifted_values_combo = shifted_values_combo

        kwin_label = Gtk.Label(label="Window Rules", xalign=0)
        kwin_button = Gtk.Button(label="Install / Repair KWin Rule")
        kwin_button.set_tooltip_text(
            "Recreate the KDE Plasma window rule that keeps Viboard above "
            "other windows and out of the task bar."
        )
        kwin_button.set_sensitive(is_kde_environment())
        kwin_button.connect("clicked", self.on_settings_install_kwin_rule_clicked)
        self.kwin_rule_button = kwin_button
        system_page.attach(kwin_label, 0, 0, 1, 1)
        system_page.attach(kwin_button, 1, 0, 1, 1)

        lockscreen_height_label = Gtk.Label(
            label="Lock screen height", xalign=0
        )
        lockscreen_height = Gtk.SpinButton.new_with_range(
            self.LOCKSCREEN_HEIGHT_MIN,
            self.LOCKSCREEN_HEIGHT_MAX,
            self.LOCKSCREEN_HEIGHT_STEP,
        )
        lockscreen_height.set_numeric(True)
        lockscreen_height.set_value(self.lockscreen_height)
        lockscreen_height.set_tooltip_text(
            "Height of the keyboard shown above the KDE lock screen "
            "(pixels). The normal window stays freely resizable."
        )
        lockscreen_height.connect(
            "value-changed", self.on_settings_lockscreen_height_changed
        )
        self.settings_lockscreen_height = lockscreen_height
        lockscreen_height_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=4
        )
        lockscreen_height_box.pack_start(lockscreen_height, False, False, 0)
        lockscreen_height_box.pack_start(Gtk.Label(label="px"), False, False, 0)
        system_page.attach(lockscreen_height_label, 0, 1, 1, 1)
        system_page.attach(lockscreen_height_box, 1, 1, 1, 1)

        placement_label = Gtk.Label(label="Window placement", xalign=0)
        placement_combo = Gtk.ComboBoxText()
        placement_combo.append(WINDOW_MODE_FLOATING, "Floating window")
        placement_combo.append(WINDOW_MODE_DOCK_TOP, "Docked at top")
        placement_combo.append(WINDOW_MODE_DOCK_BOTTOM, "Docked at bottom")
        placement_combo.set_active_id(self.window_mode)
        placement_combo.set_tooltip_text(
            "Docked mode reserves screen space at the top or bottom like a "
            "panel. It requires a Wayland layer-shell compositor (KDE Plasma)."
        )
        placement_combo.connect(
            "changed", self.on_settings_window_mode_changed
        )
        self.settings_window_mode_combo = placement_combo
        system_page.attach(placement_label, 0, 2, 1, 1)
        system_page.attach(placement_combo, 1, 2, 1, 1)

        dock_height_label = Gtk.Label(label="Docked height", xalign=0)
        dock_height = Gtk.SpinButton.new_with_range(
            DOCK_HEIGHT_MIN,
            DOCK_HEIGHT_MAX,
            DOCK_HEIGHT_STEP,
        )
        dock_height.set_numeric(True)
        dock_height.set_value(self.dock_height)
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
        system_page.attach(dock_height_label, 0, 3, 1, 1)
        system_page.attach(dock_height_box, 1, 3, 1, 1)

        dock_monitor_label = Gtk.Label(label="Docked monitor", xalign=0)
        dock_monitor_combo = Gtk.ComboBoxText()
        for policy in DOCK_MONITOR_POLICIES:
            dock_monitor_combo.append(policy, DOCK_MONITOR_LABELS[policy])
        dock_monitor_combo.set_active_id(self.dock_monitor)
        dock_monitor_combo.set_tooltip_text(
            "Built-in keeps the keyboard on the internal panel. Active "
            "follows the focused window (useful on touch screens). Last used "
            "restores the monitor where the panel was last placed."
        )
        dock_monitor_combo.connect(
            "changed", self.on_settings_dock_monitor_changed
        )
        self.settings_dock_monitor_combo = dock_monitor_combo
        system_page.attach(dock_monitor_label, 0, 4, 1, 1)
        system_page.attach(dock_monitor_combo, 1, 4, 1, 1)

        if not (
            self.panel_backend is not None
            and getattr(self.panel_backend, "available", False)
        ):
            dock_hint = Gtk.Label(
                label=(
                    "Docked mode is not available on this session. "
                    "It requires KDE Plasma Wayland with layer-shell support; "
                    "the window will stay floating."
                ),
                xalign=0,
            )
            dock_hint.set_line_wrap(True)
            dock_hint.set_sensitive(False)
            system_page.attach(dock_hint, 0, 5, 2, 1)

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
            self.MODIFIER_LONG_PRESS_MIN_MS,
            self.MODIFIER_LONG_PRESS_MAX_MS,
            self.MODIFIER_LONG_PRESS_STEP_MS,
        )
        modifier_delay.set_numeric(True)
        modifier_delay.set_value(self.modifier_long_press_delay_ms)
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

        notebook.append_page(general_page, Gtk.Label(label="General"))
        notebook.append_page(typing_page, Gtk.Label(label="Typing"))
        notebook.append_page(layout_page, Gtk.Label(label="Layout"))
        notebook.append_page(
            appearance_page, Gtk.Label(label="Appearance")
        )
        notebook.append_page(system_page, Gtk.Label(label="System"))
        content.add(notebook)
        dialog.set_default_size(420, 420)

        self.settings_dialog = dialog
        self._placement_snapshot = (
            self.window_mode,
            self.dock_height,
            self.dock_monitor,
        )
        self.sync_tray_icon_controls()
        self.sync_hold_controls()
        self.sync_modifier_action_controls()
        self.sync_layout_lock_controls()
        self.sync_display_controls()
        dialog.show_all()

    def on_settings_dialog_response(self, dialog, response_id):
        dialog.destroy()

    def on_settings_dialog_destroy(self, dialog):
        snapshot = self._placement_snapshot
        self._placement_snapshot = None
        self.settings_dialog = None
        self.settings_gesture_check = None
        self.settings_visual_feedback_check = None
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_hold_priority_buttons = {}
        self.settings_key_repeat_check = None
        self.settings_alternatives_check = None
        self.settings_altgr_values_check = None
        self.settings_shifted_values_combo = None
        self.settings_key_repeat_interval = None
        self.settings_lockscreen_height = None
        self.settings_window_mode_combo = None
        self.settings_dock_height = None
        self.settings_dock_monitor_combo = None
        self.settings_modifier_action_combos = {}
        self.settings_modifier_long_press_delay = None
        self.settings_notebook = None
        self.settings_layout_lock_check = None
        self.settings_opacity_scale = None
        self.kwin_rule_button = None
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None
        self.color_combobox = None
        if snapshot is not None:
            GLib.idle_add(self.apply_placement_changes, snapshot)

    def on_settings_install_kwin_rule_clicked(self, widget):
        written = install_kwin_rule(force=True)
        dialog = Gtk.MessageDialog(
            transient_for=(
                None if self.is_docked else (self.settings_dialog or self)
            ),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text="KWin rule installed" if written else "KWin rule not changed",
        )
        dialog.format_secondary_text(
            "The window rule was written and KWin was asked to reload it."
            if written
            else "Viboard could not write the KWin rule for this session."
        )
        dialog.run()
        dialog.destroy()

    def on_settings_prediction_toggled(self, widget):
        self.set_text_prediction_enabled(widget.get_active())

    def on_settings_gesture_toggled(self, widget):
        if widget.get_active():
            self.enable_gesture_typing()
        else:
            self.disable_gesture_typing()
        if self.settings_visual_feedback_check is not None:
            self.settings_visual_feedback_check.set_sensitive(self.gesture_enabled)

    def on_settings_visual_feedback_toggled(self, widget):
        self.set_gesture_visual_feedback_enabled(widget.get_active())

    def on_settings_start_minimized_toggled(self, widget):
        self.set_start_minimized(widget.get_active())

    def on_settings_tray_icon_toggled(self, widget):
        if self._syncing_tray_icon_controls:
            return
        self.set_tray_icon_enabled(widget.get_active())

    def on_settings_layout_lock_toggled(self, widget):
        self.set_layout_lock(widget.get_active())

    def on_settings_hold_mode_toggled(self, widget, mode):
        if self._syncing_hold_controls or not widget.get_active():
            return
        self.set_hold_mode(mode)

    def on_settings_key_repeat_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.set_key_repeat_enabled(widget.get_active())

    def on_settings_alternatives_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.set_alternatives_enabled(widget.get_active())

    def on_settings_altgr_values_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.set_show_altgr_values(widget.get_active())

    def on_settings_shifted_values_changed(self, widget):
        if self._syncing_display_controls:
            return
        mode = widget.get_active_id()
        if mode is not None:
            self.set_show_shifted_values(mode)

    def on_settings_key_repeat_interval_changed(self, widget):
        self.set_key_repeat_interval(widget.get_value())

    def on_settings_modifier_long_press_delay_changed(self, widget):
        self.set_modifier_long_press_delay(widget.get_value())

    def on_settings_lockscreen_height_changed(self, widget):
        self.set_lockscreen_height(widget.get_value())

    def on_settings_window_mode_changed(self, widget):
        mode = widget.get_active_id()
        if mode in WINDOW_MODES and mode != self.window_mode:
            self.window_mode = mode
            self.save_settings()

    def on_settings_dock_height_changed(self, widget):
        height = self.clamp_dock_height(widget.get_value())
        if height != self.dock_height:
            self.dock_height = height
            self.save_settings()

    def on_settings_dock_monitor_changed(self, widget):
        policy = widget.get_active_id()
        if policy in DOCK_MONITOR_POLICIES and policy != self.dock_monitor:
            self.dock_monitor = policy
            self.save_settings()

    def modifier_action_attribute(self, gesture):
        return {
            "single": "modifier_single_action",
            "double": "modifier_double_action",
            "long": "modifier_long_action",
        }[gesture]

    def get_modifier_action(self, gesture):
        return getattr(self, self.modifier_action_attribute(gesture))

    def set_modifier_action(self, gesture, action, sync_controls=True):
        if action not in MODIFIER_ACTIONS:
            return
        attribute = self.modifier_action_attribute(gesture)
        if getattr(self, attribute) == action:
            return

        setattr(self, attribute, action)
        for modifier in self.modifiers:
            self._update_modifier_button(modifier)
        if sync_controls:
            self.sync_modifier_action_controls()
        self.save_settings()

    def clamp_modifier_long_press_delay(self, delay_ms):
        return max(
            self.MODIFIER_LONG_PRESS_MIN_MS,
            min(
                self.MODIFIER_LONG_PRESS_MAX_MS,
                int(round(float(delay_ms))),
            ),
        )

    def set_modifier_long_press_delay(self, delay_ms, sync_controls=True):
        delay_ms = self.clamp_modifier_long_press_delay(delay_ms)
        if delay_ms == self.modifier_long_press_delay_ms:
            return

        self.modifier_long_press_delay_ms = delay_ms
        if sync_controls:
            self.sync_modifier_action_controls()
        self.save_settings()

    def create_modifier_action_combo(self, gesture):
        combo = Gtk.ComboBoxText()
        for action in MODIFIER_ACTIONS:
            combo.append(action, MODIFIER_ACTION_LABELS[action])
        combo.set_active_id(self.get_modifier_action(gesture))
        combo.connect("changed", self.on_modifier_action_changed, gesture)
        return combo

    def on_modifier_action_changed(self, combo, gesture):
        action = combo.get_active_id()
        if action is not None:
            self.set_modifier_action(gesture, action)

    def sync_modifier_action_controls(self):
        for gesture, combo in self.settings_modifier_action_combos.items():
            action = self.get_modifier_action(gesture)
            if combo.get_active_id() != action:
                combo.set_active_id(action)
        if self.settings_modifier_long_press_delay is not None:
            if int(self.settings_modifier_long_press_delay.get_value()) != (
                self.modifier_long_press_delay_ms
            ):
                self.settings_modifier_long_press_delay.set_value(
                    self.modifier_long_press_delay_ms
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
            choices = self.get_layout_choices_for_language(self.language)
            if not choices:
                choices = self.keyboard_layout_choices
            for layout_key, layout_name in choices:
                combo.append(layout_key, layout_name)

            target = self.layout_preferences.get(self.language, {}).get(orientation)
            if target not in self.keyboard_layouts:
                target = self.resolve_layout_for_orientation(
                    self.language, orientation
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

        metadata = self.keyboard_layouts[layout_key]
        language = metadata.get("language", self.language)
        self.language = language
        self.layout_preferences.setdefault(language, {})[orientation] = layout_key
        if orientation == self.current_orientation:
            self._apply_layout(layout_key)
        else:
            self.save_settings()
        self.refresh_settings_comboboxes()
        self.refresh_header_layout_selector()

    def on_header_layout_changed(self, widget):
        if self._syncing_layout_items:
            return
        layout_key = widget.get_active_id()
        if layout_key is not None and layout_key != self.keyboard_layout:
            self.set_keyboard_layout(layout_key)

    def on_settings_language_changed(self, widget):
        if self._syncing_layout_items:
            return
        lang_id = widget.get_active_id()
        if lang_id is None:
            return
        if lang_id == "auto":
            self.auto_layout = True
            self._detect_and_apply_language()
            self.save_settings()
        else:
            self.auto_layout = False
            self.apply_language(lang_id)
        self.refresh_settings_comboboxes()

    def refresh_settings_comboboxes(self):
        if self.language_combo is None:
            return
        self._syncing_layout_items = True
        try:
            self.language_combo.set_active_id(
                "auto" if self.auto_layout else self.language
            )
        finally:
            self._syncing_layout_items = False
        self.populate_orientation_layout_combo(
            self.portrait_layout_combo, ORIENTATION_PORTRAIT
        )
        self.populate_orientation_layout_combo(
            self.landscape_layout_combo, ORIENTATION_LANDSCAPE
        )

    def on_settings_about_clicked(self, widget):
        self.on_tray_about(widget)

    def on_settings_report_bugs_clicked(self, widget):
        self.on_report_bugs()

    def on_settings_quit_clicked(self, widget):
        self.on_tray_quit(widget)

    def create_suggestion_buttons(self):
        self.suggestion_height_spacer = SuggestionHeightSpacer()
        self.suggestion_bar.pack_start(
            self.suggestion_height_spacer, False, False, 0
        )
        for _ in range(SUGGESTION_LIMIT):
            button = Gtk.Button()
            button.set_name("suggestion-button")
            button.add(self.make_shrinkable(ShrinkableLabel(label=" ")))
            button.set_sensitive(False)
            button.connect("clicked", self.on_suggestion_clicked)
            self.make_shrinkable(button)
            self.suggestion_bar.pack_start(button, True, True, 0)
            self.suggestion_buttons.append(button)

    def set_suggestion_button_label(self, button, text):
        child = button.get_child()
        if isinstance(child, ShrinkableLabel):
            child.set_text(text)
        else:
            button.set_label(text)

    def update_suggestion_bar_visibility(self):
        self.suggestion_revealer.set_reveal_child(self.text_prediction_enabled)
        if self.text_prediction_enabled:
            self.suggestion_revealer.show()
            self.suggestion_bar.show_all()
        else:
            self.suggestion_revealer.hide()
        self._last_suggestion_scale = None
        self.suggestion_bar_height = 0
        self.update_suggestion_bar_scale()

    def set_text_prediction_enabled(self, enabled):
        if self.lockscreen_mode:
            return
        enabled = bool(enabled)
        if enabled == self.text_prediction_enabled:
            return

        self.text_prediction_enabled = enabled
        self.current_word = ""
        self.clear_suggestion_override(update=False)
        self.update_suggestion_bar_visibility()
        self.update_suggestions()
        if self.text_prediction_enabled:
            GLib.idle_add(self.preload_suggestions)
        self.sync_tray_items()

        self.save_settings()

    def set_start_minimized(self, enabled):
        enabled = bool(enabled)
        if enabled == self.start_minimized:
            return

        self.start_minimized = enabled
        self.sync_tray_items()
        self.save_settings()

    def set_tray_icon_enabled(self, enabled, sync_controls=True):
        if self.lockscreen_mode:
            return
        enabled = bool(enabled)
        if enabled == self.tray_icon_enabled:
            return

        self.tray_icon_enabled = enabled
        if enabled:
            self.create_tray_icon()
        else:
            self.clear_tray_icon()
        if sync_controls:
            self.sync_tray_icon_controls()
        self.save_settings()

    def sync_tray_icon_controls(self):
        self._syncing_tray_icon_controls = True
        try:
            if self.settings_tray_icon_check is not None:
                if (
                    self.settings_tray_icon_check.get_active()
                    != self.tray_icon_enabled
                ):
                    self.settings_tray_icon_check.set_active(
                        self.tray_icon_enabled
                    )
            if self.settings_start_minimized_check is not None:
                self.settings_start_minimized_check.set_sensitive(
                    self.tray_icon_enabled
                )
        finally:
            self._syncing_tray_icon_controls = False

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
                self.set_layout_lock(not self.layout_lock)
        return False

    def update_lock_button_appearance(self):
        if self.lock_button is None:
            return
        style = self.lock_button.get_style_context()
        if self.layout_lock:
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
        if enabled == self.layout_lock:
            return

        self.layout_lock = enabled
        if sync_controls:
            self.sync_layout_lock_controls()
        if not enabled:
            # Unlocking returns to the layout for the current orientation.
            self.apply_orientation_layout()
        self.save_settings()

    def sync_layout_lock_controls(self):
        self.update_lock_button_appearance()
        if self.settings_layout_lock_check is not None:
            if self.settings_layout_lock_check.get_active() != self.layout_lock:
                self.settings_layout_lock_check.set_active(self.layout_lock)
        self.sync_tray_items()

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
                self.set_key_repeat_enabled(not self.key_repeat_enabled)
        return False

    def update_key_repeat_button_appearance(self):
        if self.key_repeat_button is None:
            return
        style = self.key_repeat_button.get_style_context()
        if self.key_repeat_enabled:
            style.add_class("checked")
        else:
            style.remove_class("checked")
        self.key_repeat_button.reset_style()
        self.key_repeat_button.queue_draw()

    def set_key_repeat_enabled(self, enabled, sync_controls=True):
        enabled = bool(enabled)
        if enabled == self.key_repeat_enabled:
            return

        self.key_repeat_enabled = enabled
        if not enabled:
            self.stop_key_repeat()
        if sync_controls:
            self.sync_hold_controls()
        self.save_settings()

    def get_hold_mode(self):
        return self.hold_priority

    def set_hold_mode(self, mode, sync_controls=True):
        mode = str(mode)
        if mode not in HOLD_PRIORITIES:
            return
        if mode == self.hold_priority:
            return

        self.hold_priority = mode
        if sync_controls:
            self.sync_hold_controls()
        self.save_settings()

    def set_alternatives_enabled(self, enabled, sync_controls=True):
        enabled = bool(enabled)
        if enabled == self.alternatives_enabled:
            return

        self.alternatives_enabled = enabled
        if sync_controls:
            self.sync_hold_controls()
        self.save_settings()

    def set_show_altgr_values(self, enabled, sync_controls=True):
        enabled = bool(enabled)
        if enabled == self.show_altgr_values:
            return

        self.show_altgr_values = enabled
        if sync_controls:
            self.sync_display_controls()
        self.update_key_labels()
        self.save_settings()

    def set_show_shifted_values(self, mode, sync_controls=True):
        mode = self.normalize_shifted_values_mode(mode)
        if mode == self.show_shifted_values:
            return

        self.show_shifted_values = mode
        if sync_controls:
            self.sync_display_controls()
        self.update_key_labels()
        self.save_settings()

    def normalize_shifted_values_mode(self, mode):
        value = str(mode).strip().lower().replace("-", "_")
        return value if value in SHIFTED_VALUES_MODES else SHIFTED_VALUES_OFF

    def sync_display_controls(self):
        self._syncing_display_controls = True
        try:
            if self.settings_altgr_values_check is not None:
                if (
                    self.settings_altgr_values_check.get_active()
                    != self.show_altgr_values
                ):
                    self.settings_altgr_values_check.set_active(
                        self.show_altgr_values
                    )
            if self.settings_shifted_values_combo is not None:
                if (
                    self.settings_shifted_values_combo.get_active_id()
                    != self.show_shifted_values
                ):
                    self.settings_shifted_values_combo.set_active_id(
                        self.show_shifted_values
                    )
            if self.settings_lockscreen_height is not None:
                if int(self.settings_lockscreen_height.get_value()) != (
                    self.lockscreen_height
                ):
                    self.settings_lockscreen_height.set_value(
                        self.lockscreen_height
                    )
            if self.settings_window_mode_combo is not None:
                if (
                    self.settings_window_mode_combo.get_active_id()
                    != self.window_mode
                ):
                    self.settings_window_mode_combo.set_active_id(
                        self.window_mode
                    )
            if self.settings_dock_height is not None:
                if int(self.settings_dock_height.get_value()) != (
                    self.dock_height
                ):
                    self.settings_dock_height.set_value(self.dock_height)
            if self.settings_dock_monitor_combo is not None:
                if (
                    self.settings_dock_monitor_combo.get_active_id()
                    != self.dock_monitor
                ):
                    self.settings_dock_monitor_combo.set_active_id(
                        self.dock_monitor
                    )
        finally:
            self._syncing_display_controls = False

    def get_key_alternatives(self, key_event):
        """Return the alternatives defined for a key in the active layout."""
        return tuple(self.key_alternatives.get(key_event, ()))

    def get_key_alternatives_for_display(self, key_event):
        """Return alternatives with the same case as the key currently shows."""
        chars = self.get_key_alternatives(key_event)
        shift_active = self.modifiers["Shift_L"] or self.modifiers["Shift_R"]
        uppercase_active = shift_active != self.caps_lock_active

        display = []
        for char in chars:
            if char.isalpha():
                adjusted = char.upper() if uppercase_active else char.lower()
                if len(adjusted) == 1 and adjusted in self.layout_character_lookup:
                    char = adjusted
            display.append(char)
        return tuple(display)

    def has_key_alternatives(self, key_event):
        return bool(self.get_key_alternatives(key_event))

    def get_hold_action(self, key_event):
        if (
            self.alternatives_enabled
            and self.has_key_alternatives(key_event)
            and (
                not self.key_repeat_enabled
                or self.hold_priority == HOLD_PRIORITY_ALTERNATIVES
            )
        ):
            return HOLD_ACTION_ALTERNATIVES
        if self.key_repeat_enabled:
            return HOLD_ACTION_REPEAT
        return None

    def set_key_repeat_interval(self, interval_ms, sync_controls=True):
        interval_ms = max(
            self.KEY_REPEAT_MIN_INTERVAL_MS,
            min(
                self.KEY_REPEAT_MAX_INTERVAL_MS,
                int(round(float(interval_ms))),
            ),
        )
        if interval_ms == self.key_repeat_interval_ms:
            return

        self.key_repeat_interval_ms = interval_ms
        if hasattr(self, "repeat_source") and self._repeat_key_event is not None:
            GLib.source_remove(self.repeat_source)
            del self.repeat_source
            self.repeat_source = GLib.timeout_add(
                self.key_repeat_interval_ms,
                self.repeat_key,
                self._repeat_key_event,
            )
        if sync_controls:
            self.sync_hold_controls()
        self.save_settings()

    def set_lockscreen_height(self, height, sync_controls=True):
        height = self.clamp_lockscreen_height(height)
        if height == self.lockscreen_height:
            return

        self.lockscreen_height = height
        application = self.get_application()
        lockscreen_window = getattr(application, "lockscreen_window", None)
        if lockscreen_window is not None:
            lockscreen_window.place_at_bottom_full_width(height)
        if sync_controls:
            self.sync_display_controls()
        self.save_settings()

    def refresh_settings_ui(self):
        """Re-render widgets that depend on settings changed in another window.

        Both windows share the live values, but this window may have been
        hidden while the user changed the language, layout or which secondary
        key labels are shown.  This is not a data copy: it re-applies the
        already-shared values to this window's own widgets.
        """
        target = self.resolve_layout_for_orientation(
            self.language, self.current_orientation
        )
        if target != self.keyboard_layout:
            self._apply_layout(target)
        else:
            self.update_key_labels()
        for key_event in self.modifier_buttons:
            self._update_modifier_button(key_event)
        self.apply_css()

    def sync_hold_controls(self):
        self._syncing_hold_controls = True
        try:
            self.update_key_repeat_button_appearance()
            if self.settings_key_repeat_check is not None:
                if (
                    self.settings_key_repeat_check.get_active()
                    != self.key_repeat_enabled
                ):
                    self.settings_key_repeat_check.set_active(
                        self.key_repeat_enabled
                    )
            target = self.settings_hold_priority_buttons.get(
                self.hold_priority
            )
            if target is not None and not target.get_active():
                target.set_active(True)
            if self.settings_alternatives_check is not None:
                if (
                    self.settings_alternatives_check.get_active()
                    != self.alternatives_enabled
                ):
                    self.settings_alternatives_check.set_active(
                        self.alternatives_enabled
                    )
            if self.settings_key_repeat_interval is not None:
                if int(self.settings_key_repeat_interval.get_value()) != (
                    self.key_repeat_interval_ms
                ):
                    self.settings_key_repeat_interval.set_value(
                        self.key_repeat_interval_ms
                    )
        finally:
            self._syncing_hold_controls = False
        self.sync_tray_items()

    def preload_suggestions(self):
        self.suggestion_engine.start_loading()
        return False

    def place_at_bottom_full_width(self, height=None):
        screen = self.get_screen()
        if screen is None or screen.get_n_monitors() < 1:
            return
        monitor = max(0, screen.get_primary_monitor())
        geometry = screen.get_monitor_geometry(monitor)
        workarea = screen.get_monitor_workarea(monitor)
        if geometry.width <= 0 or geometry.height <= 0:
            return

        if height is None:
            height = self.lockscreen_height
        height = max(1, min(int(round(height)), workarea.height or geometry.height))
        self.width = geometry.width
        self.height = height
        self.pos_x = geometry.x
        self.pos_y = workarea.y + workarea.height - height
        self.config_pos_x = self.pos_x
        self.config_pos_y = self.pos_y
        if self.lockscreen_mode:
            # The lock screen surface is anchored to the bottom and its height
            # comes from the size request. Without it the window collapses to
            # the GTK-computed minimum when the user has resized the normal
            # window smaller.
            self.set_size_request(-1, height)
        self.resize(self.width, self.height)
        self.move(self.pos_x, self.pos_y)

    def setup_panel_mode(self):
        """Attach the normal window to a screen edge when docked mode is set."""
        if self.lockscreen_mode:
            return
        if self.panel_backend is None:
            self.panel_backend = create_panel_backend()

        self.is_docked = self.window_mode in (
            WINDOW_MODE_DOCK_TOP,
            WINDOW_MODE_DOCK_BOTTOM,
        )
        if not self.is_docked:
            return

        self.dock_edge = DOCK_EDGES.get(self.window_mode, "bottom")
        backend = self.panel_backend
        if backend is None or not getattr(backend, "available", False):
            reason = getattr(backend, "reason", None) if backend else None
            self.show_dock_warning(reason)
            self.is_docked = False
            return

        monitor, connector = backend.resolve_monitor(
            self.dock_monitor, self.dock_last_output
        )
        if not backend.attach(
            self, self.dock_edge, self.dock_height, monitor
        ):
            self.show_dock_warning(getattr(backend, "reason", None))
            self.is_docked = False
            return

        self.is_docked = True
        self.set_size_request(-1, self.dock_height)
        self.set_resizable(False)
        # gtk-layer-shell surfaces are undecorated, so a HeaderBar installed
        # through set_titlebar() is not drawn. Keep the same header as regular
        # content at the top of the panel instead.
        self.use_content_header(True)
        if connector:
            self.current_output_name = connector
            if connector != self.dock_last_output:
                self.dock_last_output = connector
                self.save_settings()
        self.connect_monitor_tracking()
        self.update_active_tracking()

    def show_dock_warning(self, reason=None):
        if self._dock_warning_shown or self.warning_banner is None:
            return
        self._dock_warning_shown = True
        detail = "Using a floating window instead."
        if reason:
            detail = f"{detail} {reason}."
        self.warning_banner.show_warning(
            "Docked mode is not available on this desktop",
            detail,
            dismissible=True,
        )

    def connect_monitor_tracking(self):
        if self._monitors_signal_id is not None:
            return
        try:
            screen = self.get_screen()
            if screen is not None:
                self._monitors_signal_id = screen.connect(
                    "monitors-changed", self.on_monitors_changed
                )
        except (AttributeError, TypeError):
            self._monitors_signal_id = None

    def on_monitors_changed(self, screen=None):
        if not self.is_docked or self.panel_backend is None:
            return False
        try:
            self.panel_backend.refresh_outputs()
        except Exception:
            pass
        monitor, connector = self.panel_backend.resolve_monitor(
            self.dock_monitor, self.dock_last_output
        )
        if monitor is None:
            return False
        if connector and connector == self.current_output_name:
            return False
        if self.panel_backend.set_monitor(self, monitor):
            self.current_output_name = connector
            if connector and connector != self.dock_last_output:
                self.dock_last_output = connector
                self.save_settings()
        return False

    def update_active_tracking(self, enabled=True):
        if not self.is_docked or self.panel_backend is None:
            return
        wants_tracking = (
            enabled and self.dock_monitor == DOCK_MONITOR_ACTIVE
        )
        if wants_tracking and not self._active_tracking_started:
            self.panel_backend.start_active_tracking(
                self.on_active_output_changed
            )
            self._active_tracking_started = True
        elif not wants_tracking and self._active_tracking_started:
            self.panel_backend.stop_active_tracking()
            self._active_tracking_started = False

    def on_active_output_changed(self, monitor, connector):
        if (
            not self.is_docked
            or self.dock_monitor != DOCK_MONITOR_ACTIVE
            or monitor is None
            or not connector
            or connector == self.current_output_name
        ):
            return
        if self.panel_backend is None or not self.panel_backend.set_monitor(
            self, monitor
        ):
            return
        self.current_output_name = connector
        if connector != self.dock_last_output:
            self.dock_last_output = connector
            self.save_settings()

    def apply_dock_monitor_policy(self):
        if not self.is_docked or self.panel_backend is None:
            return
        monitor, connector = self.panel_backend.resolve_monitor(
            self.dock_monitor, self.dock_last_output
        )
        if monitor is not None and connector != self.current_output_name:
            if self.panel_backend.set_monitor(self, monitor):
                self.current_output_name = connector
                if connector:
                    self.dock_last_output = connector
                    self.save_settings()
        self.update_active_tracking()

    def apply_dock_height(self):
        if not self.is_docked:
            return
        self.set_size_request(-1, self.dock_height)
        if self.panel_backend is not None:
            self.panel_backend.set_height(self, self.dock_height)
        self.queue_resize()
        self.save_settings()

    def apply_placement_changes(self, snapshot):
        """Apply placement changes after the settings dialog closed."""
        if snapshot is None:
            return False
        old_mode, old_height, old_monitor = snapshot
        if (
            old_mode == self.window_mode
            and old_height == self.dock_height
            and old_monitor == self.dock_monitor
        ):
            return False
        if self.lockscreen_mode:
            return False

        if self.window_mode != old_mode:
            application = self.get_application()
            if application is not None and hasattr(
                application, "rebuild_normal_window"
            ):
                application.rebuild_normal_window()
            else:
                print(
                    "Window placement changed; restart viboard to apply it."
                )
            return False

        if self.is_docked:
            if self.dock_height != old_height:
                self.apply_dock_height()
            if self.dock_monitor != old_monitor:
                self.apply_dock_monitor_policy()
        return False

    def on_resize(self, widget, event):
        if not self.is_docked:
            self.width, self.height = self.get_size()
            x, y = self.get_position()
            if x > 0 and y > 0:
                self.pos_x, self.pos_y = x, y
        if self.gesture_controller is not None:
            self.gesture_controller.refresh_layout_cache()
        self.update_key_font_scale()
        self.update_suggestion_bar_scale()
        self.schedule_fit_labels()

    def on_grid_size_allocate(self, widget, allocation):
        if self.gesture_controller is not None:
            self.gesture_controller.refresh_layout_cache()
            self.gesture_controller.queue_overlay_draw()
        self.update_key_font_scale()
        self.update_suggestion_bar_scale()
        self.schedule_fit_labels()
        self.refresh_orientation()
        if (
            self.alternatives_popup is not None
            and self.alternatives_popup.grid.get_visible()
        ):
            self.alternatives_popup.refresh()

    def get_layout_scale(self):
        if getattr(self, "current_layout_error", None) is not None:
            return 1.0

        width, height = self.get_size()
        if width <= 1 or height <= 1:
            return 1.0
        scale = max(
            1.0,
            min(width / self.BASE_WINDOW_WIDTH, height / self.BASE_WINDOW_HEIGHT),
        )
        return min(scale, 2.0)

    def update_key_font_scale(self):
        font_size = max(
            self.BASE_KEY_FONT_SIZE,
            int(round(self.BASE_KEY_FONT_SIZE * self.get_layout_scale())),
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
        self._sync_label_fit_pending = True
        GLib.idle_add(
            self.apply_sync_label_fit,
            priority=GLib.PRIORITY_HIGH_IDLE,
        )

    def apply_sync_label_fit(self):
        self._sync_label_fit_pending = False
        if self.grid.get_mapped():
            self.grid.check_resize()
            self.fit_label_sizes()
        return False

    def schedule_fit_labels(self):
        if self._fit_update_pending:
            return
        self._fit_update_pending = True
        self._fit_retry_count = 0
        GLib.idle_add(self.apply_fit_labels)

    def apply_fit_labels(self):
        if self._fit_retry_count < 10 and self._fit_labels_unallocated():
            self._fit_retry_count += 1
            return True

        self._fit_update_pending = False
        self._fit_retry_count = 0
        self.fit_label_sizes()
        return False

    def _fit_labels_unallocated(self):
        for button in self.key_buttons.values():
            child = button.get_child()
            if child is None:
                continue
            if isinstance(child, ShrinkableLabel):
                labels = (child,)
            elif isinstance(child, Gtk.Container):
                labels = child.get_children()
            else:
                continue
            for label in labels:
                if not isinstance(label, ShrinkableLabel):
                    continue
                allocation = label.get_allocation()
                if allocation.width <= 1 or allocation.height <= 1:
                    return True

        return False

    def fit_label_sizes(self):
        for button in self.key_buttons.values():
            child = button.get_child()
            if child is None:
                continue
            if isinstance(child, ShrinkableLabel):
                child.fit_text(self.key_font_size)
                continue
            if not isinstance(child, Gtk.Container):
                continue

            labels = [
                label
                for label in child.get_children()
                if isinstance(label, ShrinkableLabel)
            ]
            primary = next(
                (label for label in labels if label._font_scale == 1.0),
                None,
            )
            primary_font_size = self.key_font_size
            if primary is not None:
                primary.fit_text(primary_font_size)
                primary_font_size *= primary._fit_scale
            for label in labels:
                if label is primary:
                    continue
                label.fit_text(primary_font_size)

            self.shrink_key_labels_to_fit(child, labels)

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

    def compute_suggestion_bar_height(
        self, available, rows, margin, margin_bottom
    ):
        """Return the strip height for the space shared with the key grid.

        ``available`` is the total height of the key grid plus the suggestion
        strip. Deriving the target from that total, instead of from the grid
        allocation that the strip itself has already reduced, keeps the
        calculation independent of the height this method is about to
        request. Feeding the post-allocation height back in let the strip and
        the grid shrink and grow in response to each other during a resize.

        The strip should be one ``SUGGESTION_KEY_HEIGHT_GAP`` shorter than a
        key row, and its margins sit inside the revealer. With ``rows`` rows
        and ``key = grid / rows``::

            available = grid + strip + margins
            strip     = key - gap - margins

        Solving for ``strip`` gives the formula below.
        """
        rows = max(1, int(rows))
        gap = self.SUGGESTION_KEY_HEIGHT_GAP
        return max(
            1,
            int(
                round(
                    (available - gap * rows) / (rows + 1)
                    - margin
                    - margin_bottom
                )
            ),
        )

    def update_suggestion_bar_scale(self):
        if not self.text_prediction_enabled:
            return False

        scale = self.get_layout_scale()
        spacing = max(1, int(round(self.BASE_SUGGESTION_SPACING * scale)))
        margin = max(1, int(round(self.BASE_SUGGESTION_MARGIN * scale)))
        margin_bottom = max(0, int(round(self.BASE_SUGGESTION_MARGIN_BOTTOM * scale)))

        grid = getattr(self, "grid", None)
        revealer = getattr(self, "suggestion_revealer", None)
        if grid is None or revealer is None:
            return False

        available = (
            grid.get_allocated_height() + revealer.get_allocated_height()
        )
        if available <= 1:
            return False

        bar_height = self.compute_suggestion_bar_height(
            available,
            len(self.get_active_key_rows()),
            margin,
            margin_bottom,
        )

        # Grow the font with the strip, but keep it at or below the key label
        # size so the suggestions never overpower the keyboard itself.
        fitted_font_size = max(
            self.MIN_SUGGESTION_FONT_SIZE,
            int(
                round(
                    self.BASE_SUGGESTION_FONT_SIZE
                    * bar_height
                    / self.BASE_SUGGESTION_HEIGHT
                )
            ),
        )
        max_font_size = min(
            self.key_font_size,
            int(
                round(
                    self.BASE_SUGGESTION_FONT_SIZE * self.MAX_LAYOUT_SCALE
                )
            ),
        )
        suggestion_font_size = min(fitted_font_size, max_font_size)

        scale_values = (
            suggestion_font_size,
            spacing,
            margin,
            margin_bottom,
        )
        style_changed = scale_values != self._last_suggestion_scale
        height_changed = (
            self.suggestion_bar_height == 0
            or abs(bar_height - self.suggestion_bar_height) >= 2
        )
        if not style_changed and not height_changed:
            return False

        self.suggestion_bar_height = bar_height
        spacer = getattr(self, "suggestion_height_spacer", None)
        if spacer is not None:
            spacer.set_target_height(bar_height)
            # GtkRevealer does not always invalidate its parent's size cache
            # when the child's natural size changes. Queue the refresh after
            # the current allocation cycle instead of changing sizes from
            # within it. Coalesce bursts so a resize only refreshes the strip
            # layout once per idle turn.
            self.schedule_suggestion_strip_refresh()
        self._last_suggestion_scale = scale_values
        self.suggestion_font_size = suggestion_font_size
        self.suggestion_bar.set_spacing(spacing)
        self.suggestion_bar.set_margin_start(margin)
        self.suggestion_bar.set_margin_end(margin)
        self.suggestion_bar.set_margin_top(margin)
        self.suggestion_bar.set_margin_bottom(margin_bottom)

        if style_changed and not self._key_font_update_pending:
            self.apply_css()
        return False

    def schedule_suggestion_strip_refresh(self):
        if self._suggestion_refresh_pending:
            return
        self._suggestion_refresh_pending = True
        GLib.idle_add(self.refresh_suggestion_strip_layout)

    def refresh_suggestion_strip_layout(self):
        self._suggestion_refresh_pending = False
        content = self.get_child()
        if content is not None:
            content.queue_resize()
        return False

    def on_map_keep_above(self, widget, event):
        if self.is_docked:
            self.update_active_tracking()
            return False
        self.request_keep_above()
        self._keep_above_retries = 30
        if self._keep_above_timer_id is None:
            self._keep_above_timer_id = GLib.timeout_add(500, self.keep_above_tick)
        return False

    def request_keep_above(self):
        if self.is_docked:
            return
        self.set_keep_above(True)
        self.stick()

    def keep_above_tick(self):
        if self.is_docked:
            self._keep_above_timer_id = None
            return False
        self.request_keep_above()
        self._keep_above_retries -= 1
        if self._keep_above_retries <= 0:
            self._keep_above_timer_id = None
            return False
        return True


    def on_window_state_changed(self, widget, event):
        if self.is_docked:
            return False
        self.request_keep_above()
        return False

    def on_configure_event_orientation(self, widget, event):
        self.refresh_orientation()
        return False

    def create_hamburger_menu(self):
        menu = Gtk.Menu()

        settings_item = Gtk.MenuItem(label="Settings")
        settings_item.connect("activate", self.open_settings_dialog)
        menu.append(settings_item)

        about_item = Gtk.MenuItem(label="About")
        about_item.connect("activate", self.on_tray_about)
        menu.append(about_item)

        homepage_item = Gtk.MenuItem(label="Homepage")
        homepage_item.connect("activate", self.on_tray_homepage)
        menu.append(homepage_item)

        report_bugs_item = Gtk.MenuItem(label="Report bugs")
        report_bugs_item.connect("activate", self.on_report_bugs)
        menu.append(report_bugs_item)

        menu.append(Gtk.SeparatorMenuItem())

        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self.on_tray_quit)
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

    def get_color_active_index(self):
        active_label = None
        if self.style_variant == "onboard":
            active_label = "Onboard Droid Theme"
        elif self.style_variant == "enhanced":
            for label, color in COLOR_CHOICES:
                if (
                    isinstance(color, tuple)
                    and len(color) == 2
                    and color[0] == ENHANCED_BACKGROUND_PRESET
                    and color[1] == self.bg_color
                ):
                    active_label = label
                    break
        else:
            for label, color in COLOR_CHOICES:
                if color == self.bg_color:
                    active_label = label
                    break

        active_index = 0
        if active_label is not None:
            for index, (label, _color) in enumerate(COLOR_CHOICES, start=1):
                if label == active_label:
                    active_index = index
                    break
        return active_index

    def change_color(self, widget):
        selected_label = self.color_combobox.get_active_text()
        selected_color = self.color_map.get(selected_label)
        if selected_color is not None:
            if selected_color == ONBOARD_BACKGROUND_PRESET:
                self.style_variant = "onboard"
            elif (
                isinstance(selected_color, tuple)
                and len(selected_color) == 2
                and selected_color[0] == ENHANCED_BACKGROUND_PRESET
            ):
                self.style_variant = "enhanced"
                self.bg_color = selected_color[1]
            else:
                self.style_variant = "classic"
                self.bg_color = selected_color

        if self.bg_color in LIGHT_BACKGROUND_COLORS:
            self.text_color = "#1C1C1C"
        else:
            self.text_color = "white"
        self.apply_css()

    def on_opacity_changed(self, widget):
        self.opacity = f"{widget.get_value():.2f}"
        if self._opacity_css_pending:
            return
        self._opacity_css_pending = True
        GLib.idle_add(self.apply_opacity_css)

    def apply_opacity_css(self):
        self._opacity_css_pending = False
        self.apply_css()
        return False

    def apply_css(self):
        gnome_specific = ""
        if "GNOME" in DESKTOP_ENV:
            gnome_specific = "background-image: none;"
        theme_opacity = max(0.0, min(1.0, float(self.opacity)))
        command_modifier_rgb = (
            (0, 0, 0)
            if self.style_variant == "classic" and self.bg_color == "255,0,0"
            else (194, 40, 40)
        )

        def rgba(rgb_values, alpha_scale=1.0):
            red, green, blue = rgb_values
            alpha = max(0.0, min(1.0, theme_opacity * alpha_scale))
            return f"rgba({red}, {green}, {blue}, {alpha:.3f})"

        def parse_rgb_value(value):
            try:
                parts = [int(component.strip()) for component in value.split(",")]
                if len(parts) == 3:
                    return tuple(max(0, min(255, component)) for component in parts)
            except (AttributeError, ValueError):
                pass
            return (0, 0, 0)

        def adjust_rgb(rgb_values, amount):
            return tuple(max(0, min(255, component + amount)) for component in rgb_values)

        def rgb_css(rgb_values):
            return f"{rgb_values[0]}, {rgb_values[1]}, {rgb_values[2]}"

        def luminance(rgb_values):
            red, green, blue = rgb_values
            return 0.299 * red + 0.587 * green + 0.114 * blue

        def contrast_text_rgb(rgb_values):
            return (28, 28, 28) if luminance(rgb_values) >= 128 else (255, 255, 255)

        def accent_color(rgb_values):
            red, green, blue = rgb_values
            maximum = max(rgb_values)
            minimum = min(rgb_values)
            if maximum == 0 or (maximum - minimum) / maximum < 0.25:
                return "#000000" if luminance(rgb_values) >= 128 else "#FFFFFF"

            color_range = maximum - minimum
            if maximum == red:
                hue = ((green - blue) / color_range) % 6
            elif maximum == green:
                hue = (blue - red) / color_range + 2
            else:
                hue = (red - green) / color_range + 4
            hue /= 6.0

            sector = int(hue * 6)
            fraction = hue * 6 - sector
            palette = (
                (1, fraction, 0),
                (1 - fraction, 1, 0),
                (0, 1, fraction),
                (0, 1 - fraction, 1),
                (fraction, 0, 1),
                (1, 0, 1 - fraction),
            )
            accent_rgb = palette[sector % 6]
            return "#{:02X}{:02X}{:02X}".format(
                int(accent_rgb[0] * 255),
                int(accent_rgb[1] * 255),
                int(accent_rgb[2] * 255),
            )

        lock_key_border = "1px solid transparent"
        lock_key_background = "transparent"
        lock_key_image = "none"
        lock_key_color = self.text_color
        # The resting (unlocked) look is deliberately flat: only the icon is
        # visible, so an inactive toggle cannot be mistaken for the filled
        # checked state. The high-specificity selector also keeps the theme's
        # header-button hover highlight from imitating the checked state.
        lock_base_background = "transparent"
        lock_base_border = "1px solid transparent"

        popup_background = "rgb(20, 24, 32)"
        popup_border = "1px solid rgba(255, 255, 255, 0.18)"
        popup_cell_background = "rgb(48, 58, 76)"
        popup_cell_border = "1px solid transparent"
        popup_cell_text = "rgba(244, 247, 251, 1.0)"
        popup_hover_background = "rgb(64, 76, 98)"
        popup_current_border = "1px solid #00CACB"
        popup_selected_background = "rgb(0, 202, 203)"
        popup_selected_text = "rgb(20, 24, 32)"

        if self.style_variant == "onboard":
            lock_key_border = f"1px solid {rgba((12, 20, 32), 1.0)}"
            lock_key_background = rgba((48, 58, 76), 1.0)
            lock_key_image = (
                "linear-gradient(to bottom, "
                f"{rgba((75, 86, 109), 1.0)}, {rgba((42, 51, 69), 1.0)})"
            )
            lock_key_color = rgba((244, 247, 251), 1.0)
            css = f"""
            #viboard-main {{
                background-color: {rgba((18, 24, 33), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((28, 35, 46), 1.0)},
                    {rgba((18, 24, 33), 1.0)}
                );
                border: 1px solid {rgba((7, 11, 18), 0.95)};
                border-radius: 16px;
                color: {rgba((239, 243, 250), 1.0)};
            }}

            #viboard-main headerbar {{
                background-color: {rgba((31, 39, 53), 0.96)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((52, 61, 78), 0.96)},
                    {rgba((31, 39, 53), 0.96)}
                );
                border: 0px;
                border-bottom: 1px solid {rgba((8, 12, 19), 0.9)};
                box-shadow: none;
                padding: 0px 2px;
                min-height: 18px;
            }}

            #viboard-main headerbar button {{
                min-width: 1px;
                min-height: 1px;
                padding: 0px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 8px;
                margin: 0px 2px;
                color: {rgba((239, 243, 250), 1.0)};
                background-color: {rgba((38, 49, 66), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((69, 80, 101), 1.0)},
                    {rgba((40, 50, 68), 1.0)}
                );
                box-shadow: inset 0 1px {rgba((255, 255, 255), 0.08)};
                {gnome_specific};
            }}

            #viboard-main headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            #viboard-main headerbar button:hover,
            #viboard-main #combobox button.combo:hover {{
                background-image: linear-gradient(
                    to bottom,
                    {rgba((81, 94, 118), 1.0)},
                    {rgba((49, 59, 79), 1.0)}
                );
            }}

            #viboard-main headerbar button:active,
            #viboard-main #combobox button.combo:active {{
                background-image: linear-gradient(
                    to bottom,
                    {rgba((41, 51, 68), 1.0)},
                    {rgba((75, 87, 112), 1.0)}
                );
            }}

            #viboard-main headerbar button label {{
                color: {rgba((239, 243, 250), 1.0)};
            }}

            #viboard-main headerbar .title {{
                color: {rgba((239, 243, 250), 0.72)};
                font-weight: 600;
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: {rgba((239, 243, 250), 1.0)};
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: {rgba((239, 243, 250), 1.0)};
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border-radius: 3px;
                background-color: {rgba((13, 21, 33), 1.0)};
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 12px;
                background-color: {rgba((239, 243, 250), 1.0)};
            }}

            #viboard-main #headbar-button,
            #viboard-main #combobox button.combo {{
                background-color: {rgba((38, 49, 66), 1.0)};
            }}

            #viboard-main #grid button label {{
                color: {rgba((244, 247, 251), 1.0)};
                font-weight: 500;
            }}

            #viboard-main #grid button {{
                min-width: 1px;
                min-height: 1px;
                border: 1px solid {rgba((12, 20, 32), 1.0)};
                border-radius: 8px;
                background-color: {rgba((48, 58, 76), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((75, 86, 109), 1.0)},
                    {rgba((42, 51, 69), 1.0)}
                );
                padding: 1px;
                margin: 1px;
                box-shadow:
                    inset 0 1px {rgba((255, 255, 255), 0.09)},
                    inset 0 -1px {rgba((0, 0, 0), 0.18)},
                    0 1px 2px {rgba((0, 0, 0), 0.25)};
            }}

            #viboard-main button {{
                color: {rgba((239, 243, 250), 1.0)};
            }}

            #viboard-main #grid button:hover {{
                border: 1px solid {rgba((110, 126, 151), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((86, 98, 123), 1.0)},
                    {rgba((50, 60, 81), 1.0)}
                );
            }}

            #viboard-main #grid button:active,
            #viboard-main #grid button:active:hover {{
                border: 1px solid {rgba((141, 164, 196), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((39, 48, 63), 1.0)},
                    {rgba((70, 81, 106), 1.0)}
                );
            }}

            #viboard-main #grid button.active-modifier {{
                border: 1px solid {rgba((138, 163, 200), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((96, 112, 141), 1.0)},
                    {rgba((55, 69, 90), 1.0)}
                );
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier {{
                border: 1px solid {rgba(command_modifier_rgb, 1.0)};
                color: {rgba((247, 248, 251), 1.0)};
                background-color: {rgba(command_modifier_rgb, 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba(command_modifier_rgb, 0.92)},
                    {rgba(command_modifier_rgb, 0.72)}
                );
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier label {{
                color: {rgba((247, 248, 251), 1.0)};
            }}

            #viboard-main tooltip {{
                color: white;
                padding: 5px;
            }}

            #viboard-main #combobox button.combo {{
                color: {rgba((239, 243, 250), 1.0)};
                padding: 5px;
                border: 1px solid {rgba((13, 21, 33), 1.0)};
                border-radius: 8px;
                background-image: linear-gradient(
                    to bottom,
                    {rgba((69, 80, 101), 1.0)},
                    {rgba((40, 50, 68), 1.0)}
                );
            }}

            #viboard-main #suggestion-bar {{
                background-color: transparent;
            }}

            #viboard-main #suggestion-button {{
                border: 1px solid {rgba((17, 25, 37), 1.0)};
                border-radius: 8px;
                background-color: {rgba((32, 41, 56), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((51, 64, 85), 1.0)},
                    {rgba((32, 41, 56), 1.0)}
                );
                min-height: 0px;
                padding: 2px 8px;
                box-shadow: inset 0 1px {rgba((255, 255, 255), 0.06)};
            }}

            #viboard-main #suggestion-button label,
            #viboard-main #suggestion-button:disabled label {{
                color: {rgba((216, 223, 234), 1.0)};
                font-size: {self.suggestion_font_size}px;
            }}

            #viboard-main #suggestion-button.has-suggestion {{
                border: 1px solid {rgba((37, 49, 68), 1.0)};
            }}

            #viboard-main #suggestion-button.has-suggestion:hover {{
                border: 1px solid {rgba((115, 130, 154), 1.0)};
                background-image: linear-gradient(
                    to bottom,
                    {rgba((59, 73, 96), 1.0)},
                    {rgba((38, 49, 68), 1.0)}
                );
            }}
            """
        elif self.style_variant == "enhanced":
            base_rgb = parse_rgb_value(self.bg_color)
            window_rgb = adjust_rgb(base_rgb, -40)
            header_rgb = adjust_rgb(base_rgb, -18)
            key_rgb = adjust_rgb(base_rgb, 30)
            hover_rgb = adjust_rgb(base_rgb, 48)
            pressed_rgb = adjust_rgb(base_rgb, 78)
            suggestion_rgb = adjust_rgb(base_rgb, 18)
            text_rgb = contrast_text_rgb(key_rgb)
            accent = accent_color(base_rgb)
            lock_key_border = "1px solid transparent"
            lock_key_background = rgba(key_rgb, 1.0)
            lock_key_image = "none"
            lock_key_color = f"rgb({rgb_css(text_rgb)})"
            popup_background = f"rgb({rgb_css(adjust_rgb(window_rgb, 8))})"
            popup_border = rgba(adjust_rgb(hover_rgb, 24), 0.55)
            popup_cell_background = f"rgb({rgb_css(key_rgb)})"
            popup_cell_border = "1px solid transparent"
            popup_cell_text = f"rgb({rgb_css(text_rgb)})"
            popup_hover_background = f"rgb({rgb_css(hover_rgb)})"
            popup_current_border = f"1px solid {accent}"
            popup_selected_background = f"rgb({rgb_css(pressed_rgb)})"
            popup_selected_text = f"rgb({rgb_css(text_rgb)})"
            css = f"""
            #viboard-main {{
                background-color: {rgba(window_rgb, 1.0)};
                color: rgb({rgb_css(text_rgb)});
            }}

            #viboard-main headerbar {{
                background-color: {rgba(header_rgb, 1.0)};
                border: 0px;
                box-shadow: none;
                padding: 0px 2px;
                min-height: 18px;
            }}

            #viboard-main headerbar button {{
                min-width: 1px;
                min-height: 1px;
                padding: 0px;
                border: 1px solid transparent;
                border-radius: 6px;
                margin: 0px 2px;
                color: rgb({rgb_css(text_rgb)});
                background-color: transparent;
                background-image: none;
                {gnome_specific};
            }}

            #viboard-main headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            #viboard-main headerbar button:hover,
            #viboard-main #combobox button.combo:hover {{
                border: 1px solid {accent};
                background-color: {rgba(key_rgb, 0.85)};
                background-image: none;
            }}

            #viboard-main headerbar button:active,
            #viboard-main #combobox button.combo:active {{
                border: 1px solid rgb({rgb_css(text_rgb)});
                background-color: {rgba(pressed_rgb, 1.0)};
                background-image: none;
            }}

            #viboard-main headerbar button label,
            #viboard-main headerbar .title {{
                color: rgb({rgb_css(text_rgb)});
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: rgb({rgb_css(text_rgb)});
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: rgb({rgb_css(text_rgb)});
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border: 1px solid {accent};
                border-radius: 3px;
                background-color: {rgba(key_rgb, 0.55)};
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {accent};
                border-radius: 12px;
                background-color: rgb({rgb_css(text_rgb)});
            }}

            #viboard-main #headbar-button,
            #viboard-main #combobox button.combo {{
                background-image: none;
            }}

            #viboard-main #grid button label {{
                color: rgb({rgb_css(text_rgb)});
                font-weight: 500;
            }}

            #viboard-main #grid button {{
                min-width: 1px;
                min-height: 1px;
                border: 1px solid transparent;
                border-radius: 7px;
                background-color: {rgba(key_rgb, 1.0)};
                background-image: none;
                padding: 1px;
                margin: 2px;
                {gnome_specific};
            }}

            #viboard-main button {{
                background-color: transparent;
                color: rgb({rgb_css(text_rgb)});
            }}

            #viboard-main #grid button:hover {{
                border: 1px solid {accent};
                background-color: {rgba(hover_rgb, 1.0)};
            }}

            #viboard-main #grid button:active,
            #viboard-main #grid button:active:hover {{
                border: 1px solid rgb({rgb_css(text_rgb)});
                background-color: {rgba(pressed_rgb, 1.0)};
            }}

            #viboard-main #grid button.active-modifier {{
                border: 1px solid {accent};
                background-color: {rgba(pressed_rgb, 1.0)};
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier {{
                border: 1px solid {rgba(command_modifier_rgb, 1.0)};
                color: white;
                background-color: {rgba(command_modifier_rgb, 1.0)};
                background-image: none;
                {gnome_specific};
            }}

            #viboard-main #grid button.active-command-modifier label {{
                color: white;
            }}

            #viboard-main tooltip {{
                color: white;
                padding: 5px;
            }}

            #viboard-main #combobox button.combo {{
                color: rgb({rgb_css(text_rgb)});
                padding: 5px;
                border: 1px solid transparent;
                border-radius: 6px;
                background-color: transparent;
                background-image: none;
            }}

            #viboard-main #suggestion-bar {{
                background-color: transparent;
            }}

            #viboard-main #suggestion-button {{
                border: 1px solid transparent;
                border-radius: 6px;
                background-color: {rgba(suggestion_rgb, 1.0)};
                background-image: none;
                min-height: 0px;
                padding: 2px 8px;
            }}

            #viboard-main #suggestion-button label,
            #viboard-main #suggestion-button:disabled label {{
                color: rgb({rgb_css(text_rgb)});
                font-size: {self.suggestion_font_size}px;
            }}

            #viboard-main #suggestion-button.has-suggestion {{
                border: 1px solid rgb({rgb_css(text_rgb)});
            }}

            #viboard-main #suggestion-button.has-suggestion:hover {{
                border: 1px solid {accent};
                background-color: {rgba(hover_rgb, 1.0)};
            }}
            """
        else:
            lock_key_border = f"1px solid {self.text_color}"
            lock_key_background = f"alpha({self.text_color}, 0.16)"
            lock_key_image = "none"
            lock_key_color = self.text_color
            popup_background = f"rgb({self.bg_color})"
            popup_border = f"1px solid {self.text_color}"
            popup_cell_background = "transparent"
            popup_cell_border = f"1px solid {self.text_color}"
            popup_cell_text = self.text_color
            popup_hover_background = f"alpha({self.text_color}, 0.16)"
            popup_current_border = "1px solid #00CACB"
            popup_selected_background = f"alpha({self.text_color}, 0.25)"
            popup_selected_text = self.text_color
            css = f"""
            #viboard-main {{
                background-color: rgba({self.bg_color}, {self.opacity});
            }}

            #viboard-main headerbar {{
                background-color: rgba({self.bg_color}, {self.opacity});
                border: 0px;
                box-shadow: none;
                padding: 0px 2px;
                min-height: 18px;
            }}

            #viboard-main headerbar button {{
                min-width: 1px;
                padding: 0px;
                border: 0px;
                margin: 0px;
                {gnome_specific}
            }}

            #viboard-main headerbar .titlebutton {{
                min-width: 16px;
                min-height: 16px;
            }}

            #viboard-main headerbar button label {{
                color: {self.text_color};
            }}

            #viboard-main #opacity-scale {{
                min-width: 70px;
                min-height: 18px;
                color: {self.text_color};
                margin: 0px 2px;
            }}

            #viboard-main #opacity-icon {{
                color: {self.text_color};
                font-size: 10px;
                min-width: 12px;
            }}

            #viboard-main #opacity-scale trough {{
                min-height: 6px;
                border: 1px solid {self.text_color};
                border-radius: 3px;
                background-color: transparent;
            }}

            #viboard-main #opacity-scale slider {{
                min-width: 16px;
                min-height: 16px;
                border: 1px solid {self.text_color};
                border-radius: 12px;
                background-color: {self.text_color};
            }}

            #viboard-main #headbar-button,
            #viboard-main #combobox button.combo {{
                background-image: none;
            }}

            #viboard-main #grid button label {{
                color: {self.text_color};
            }}

            #viboard-main #grid button {{
                min-width: 1px;
                border: 1px solid {self.text_color};
                background-image: none;
                padding: 1px;
                margin: 1px;
            }}

            #viboard-main button {{
                background-color: transparent;
                color: {self.text_color};
            }}

            #viboard-main #grid button:hover {{
                border: 1px solid #00CACB;
            }}

            #viboard-main #grid button.pressed,
            #viboard-main #grid button.pressed:hover {{
                border: 1px solid {self.text_color};
            }}

            #viboard-main #grid button.active-modifier {{
                border: 1px solid #00CACB;
                {gnome_specific}
            }}

            #viboard-main #grid button.active-command-modifier {{
                border: 1px solid rgb{command_modifier_rgb};
                color: white;
                background-color: {rgba(command_modifier_rgb, 1.0)};
                background-image: none;
                {gnome_specific}
            }}

            #viboard-main #grid button.active-command-modifier label {{
                color: white;
            }}

            #viboard-main tooltip {{
                color: white;
                padding: 5px;
            }}

            #viboard-main #combobox button.combo {{
                color: {self.text_color};
                padding: 5px;
            }}

            #viboard-main #suggestion-bar {{
                background-color: transparent;
            }}

            #viboard-main #suggestion-button {{
                border: 1px solid transparent;
                background-image: none;
                min-height: 0px;
                padding: 2px 8px;
            }}

            #viboard-main #suggestion-button label,
            #viboard-main #suggestion-button:disabled label {{
                color: {self.text_color};
                font-size: {self.suggestion_font_size}px;
            }}

            #viboard-main #suggestion-button.has-suggestion {{
                border: 1px solid {self.text_color};
            }}

            #viboard-main #suggestion-button.has-suggestion:hover {{
                border: 1px solid #00CACB;
            }}
            """

        css += f"""
            #viboard-main #lockscreen-bar {{
                background-color: rgba(0, 0, 0, 0.35);
                border-bottom: 1px solid rgba(255, 255, 255, 0.12);
            }}

            #viboard-main #lockscreen-close-button {{
                border: 1px solid rgba(255, 255, 255, 0.45);
                border-radius: 4px;
                background-color: rgba(0, 0, 0, 0.55);
                color: {self.text_color};
                font-size: 14px;
                padding: 0px;
                min-width: 28px;
                min-height: 24px;
            }}

            #viboard-main #lockscreen-close-button:hover {{
                border-color: #00CACB;
                background-color: rgba(40, 40, 40, 0.85);
            }}
        """

        css += f"""
            #viboard-main #warning-banner {{
                background-color: rgba(255, 193, 7, 0.96);
                border-bottom: 1px solid rgba(120, 80, 0, 0.55);
                padding: 4px 8px;
            }}

            #viboard-main #warning-banner label {{
                color: rgba(32, 26, 8, 1.0);
            }}

            #viboard-main #warning-banner .warning-banner-detail {{
                font-size: 90%;
                color: rgba(56, 44, 10, 0.9);
            }}

            #viboard-main #warning-banner-close {{
                border: 0px;
                background-color: transparent;
                background-image: none;
                box-shadow: none;
                color: rgba(32, 26, 8, 1.0);
                min-width: 20px;
                min-height: 20px;
                padding: 2px;
            }}

            #viboard-main #warning-banner-close:hover {{
                background-color: rgba(32, 26, 8, 0.12);
                border-radius: 4px;
            }}
        """

        css += f"""
            #viboard-main #layout-lock-button,
            #viboard-main #key-repeat-button {{
                min-width: 20px;
                min-height: 20px;
                padding: 3px;
                border-radius: 6px;
                border: {lock_base_border};
                background-color: {lock_base_background};
                background-image: none;
                box-shadow: none;
                outline: none;
            }}

            #viboard-main #layout-lock-button.checked,
            #viboard-main #key-repeat-button.checked {{
                border: {lock_key_border};
                background-color: {lock_key_background};
                background-image: {lock_key_image};
                color: {lock_key_color};
            }}
        """

        css += """
            #viboard-main #grid button.locked-modifier {
                box-shadow: inset 0 0 0 2px #00CACB;
            }

            #viboard-main #grid button.direct-modifier {
                border: 2px dashed #00CACB;
            }

            #viboard-main #grid button.direct-modifier label {
                color: #00CACB;
            }

            #viboard-main #grid button.join-top {
                border-top-width: 0px;
                margin-top: 0px;
                border-top-left-radius: 0px;
                border-top-right-radius: 0px;
            }

            #viboard-main #grid button.join-bottom {
                border-bottom-width: 0px;
                margin-bottom: 0px;
                border-bottom-left-radius: 0px;
                border-bottom-right-radius: 0px;
            }

            #viboard-main #grid button.join-left {
                border-left-width: 0px;
                margin-left: 0px;
                border-top-left-radius: 0px;
                border-bottom-left-radius: 0px;
            }

            #viboard-main #grid button.join-right {
                border-right-width: 0px;
                margin-right: 0px;
                border-top-right-radius: 0px;
                border-bottom-right-radius: 0px;
            }

        """

        css += f"""
            #viboard-main #alternatives-popup {{
                background-color: {popup_background};
                border: {popup_border};
                border-radius: 10px;
                padding: 4px;
            }}

            #viboard-main #alternatives-popup .alternatives-cell {{
                border-radius: 8px;
                border: {popup_cell_border};
                background-color: {popup_cell_background};
            }}

            #viboard-main #alternatives-popup .alternatives-cell label {{
                color: {popup_cell_text};
                font-weight: 500;
            }}

            #viboard-main #alternatives-popup .alternatives-cell.current {{
                border: {popup_current_border};
            }}

            #viboard-main #alternatives-popup .alternatives-cell.selected {{
                background-color: {popup_selected_background};
            }}

            #viboard-main #alternatives-popup .alternatives-cell.selected label,
            #viboard-main #alternatives-popup .alternatives-cell.selected image {{
                color: {popup_selected_text};
            }}
        """

        css += f"""
            #modifier-options-panel {{
                background-color: {popup_background};
                border: {popup_border};
                border-radius: 10px;
                padding: 0;
                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.45);
            }}

            #modifier-options-content {{
                padding: 6px;
            }}

            #modifier-options-content button.modifier-option {{
                background-color: {popup_cell_background};
                border: {popup_cell_border};
                border-radius: 8px;
                padding: 6px 10px;
                color: {popup_cell_text};
            }}

            #modifier-options-content button.modifier-option:hover {{
                background-color: {popup_hover_background};
            }}

            #modifier-options-content button.modifier-option.current {{
                border: {popup_current_border};
                background-color: {popup_selected_background};
                color: {popup_selected_text};
            }}

            #modifier-options-content button.modifier-option label,
            #modifier-options-content button.modifier-option image {{
                color: {popup_cell_text};
            }}

            #modifier-options-content button.modifier-option.current label,
            #modifier-options-content button.modifier-option.current image {{
                color: {popup_selected_text};
            }}
        """

        try:
            self.css_provider.load_from_data(css.encode("utf-8"))
        except GLib.GError as exc:
            print(f"CSS Error: {exc.message}")
            return

        screen = self.get_screen()
        if screen is not None and not self._css_provider_registered:
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                self.css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )
            self._css_provider_registered = True
            self.css_screen = screen

    def on_destroy(self, widget):
        if self._keep_above_timer_id is not None:
            GLib.source_remove(self._keep_above_timer_id)
            self._keep_above_timer_id = None
        self.update_active_tracking(False)
        if self._monitors_signal_id is not None:
            try:
                screen = self.get_screen()
                if screen is not None:
                    screen.disconnect(self._monitors_signal_id)
            except (AttributeError, TypeError):
                pass
            self._monitors_signal_id = None
        self.cancel_press_session()
        panel = self.modifier_options_popover or self._modifier_options_panel
        if panel is not None:
            panel.destroy()
        self.modifier_options_popover = None
        self._modifier_options_panel = None
        if self.alternatives_popup is not None:
            self.alternatives_popup.destroy()
            self.alternatives_popup = None
        self.remove_css_provider()

    def remove_css_provider(self):
        if self._css_provider_registered and self.css_screen is not None:
            Gtk.StyleContext.remove_provider_for_screen(
                self.css_screen, self.css_provider
            )
        self._css_provider_registered = False

    def _create_button_label(self, label_def: str, shifted=None, altgr=None):
        if not shifted and not altgr:
            label = ShrinkableLabel()
            label.set_label_text(label_def)
            self.make_shrinkable(label)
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

        def add_secondary(text, valign, role):
            label = ShrinkableLabel(
                font_scale=self.SECONDARY_KEY_FONT_SCALE,
                min_fit_scale=0.0,
            )
            label.set_label_text(text)
            label.set_xalign(1.0)
            label.set_yalign(0.0 if valign == Gtk.Align.START else 1.0)
            label.set_margin_end(4)
            label._key_label_role = role
            if valign == Gtk.Align.START:
                label.set_margin_top(1)
            else:
                label.set_margin_bottom(1)
            overlay.add_overlay(label)
            # The labels are only visual hints; without pass-through they would
            # cover the key and swallow pointer events in their area.
            if hasattr(overlay, "set_overlay_pass_through"):
                overlay.set_overlay_pass_through(label, True)
            return label

        if shifted:
            add_secondary(shifted, Gtk.Align.START, "shifted")
        if altgr:
            add_secondary(altgr, Gtk.Align.END, "altgr")

        self.make_shrinkable(overlay)
        overlay.show_all()
        return overlay

    def get_key_metrics(self, key_event):
        widths = {**KEY_WIDTHS, **self.get_layout_config().get("key_widths", {})}
        heights = self.get_layout_config().get("key_heights", {})
        if key_event.isspace():
            width = widths.get(key_event, max(2, len(key_event)))
        else:
            width = widths.get(key_event, 2)
        return width, heights.get(key_event, 1)

    def get_key_placements(self):
        occupied = set()
        placements = []
        shapes_config = self.get_layout_config().get("key_shapes") or {}
        for row_index, keys in enumerate(self.get_active_key_rows()):
            col = 0
            for key_event in keys:
                width, height = self.get_key_metrics(key_event)
                if key_event.isspace():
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
        return placements

    def create_keys(self, grid):
        for placement in self.get_key_placements():
            key_event = placement["key"]
            button = Gtk.Button()
            button.set_can_focus(False)
            if placement["primary"]:
                label_spec = self.get_key_label_spec(key_event)
            else:
                label_spec = (" ", None, None)
            button.add(self._create_button_label(*label_spec))
            self.make_shrinkable(button)
            button.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK
                | Gdk.EventMask.BUTTON_RELEASE_MASK
                | Gdk.EventMask.POINTER_MOTION_MASK
            )
            button.connect("button-press-event", self.on_key_button_press_event, key_event)
            button.connect("motion-notify-event", self.on_key_button_motion_event, key_event)
            button.connect("button-release-event", self.on_key_button_release_event, key_event)
            button.connect("clicked", self.on_key_button_clicked, key_event)
            self.key_parts.setdefault(key_event, []).append(button)
            if placement["primary"]:
                self.key_buttons[key_event] = button
                self.key_label_cache[key_event] = label_spec
            if key_event in self.modifiers and placement["primary"]:
                self.modifier_buttons[key_event] = button
                self._update_modifier_button(key_event)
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

    def get_button_label(self, key_event):
        key_labels = self.get_active_key_labels()

        if key_event == "CapsLock":
            return key_labels.get("CapsLock", "Caps")

        if key_event in MODIFIER_KEYS:
            return key_labels.get(key_event, key_event[:-2])

        shifted_map = self.get_active_shifted_map()
        shift_active = self.modifiers["Shift_L"] or self.modifiers["Shift_R"]
        key_label = key_labels.get(key_event, key_event)
        altgr_active = self.modifiers["Alt_R"]

        if altgr_active:
            if shift_active and key_event in self.altgr_shift_map:
                return self.altgr_shift_map[key_event]
            if key_event in self.altgr_map:
                return self.altgr_map[key_event]

        if len(key_label) == 1 and key_label.isalpha():
            uppercase_active = shift_active != self.caps_lock_active
            return key_label.upper() if uppercase_active else key_label.lower()

        if shift_active and key_event in shifted_map:
            return shifted_map[key_event]

        return key_label

    def get_key_label_spec(self, key_event):
        """Return the primary, shifted and AltGr labels for a key."""
        primary = self.get_button_label(key_event)
        if key_event in MODIFIER_KEYS or key_event == "CapsLock":
            return primary, None, None

        shift_active = self.modifiers["Shift_L"] or self.modifiers["Shift_R"]
        altgr_active = self.modifiers["Alt_R"]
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
        mode = self.show_shifted_values
        if mode == SHIFTED_VALUES_OFF:
            return None

        shifted = self.get_active_shifted_map().get(key_event)
        if not shifted or shifted == primary:
            return None
        if mode == SHIFTED_VALUES_NON_LETTERS and shifted.isalpha():
            return None
        return shifted

    def get_button_altgr_label(self, key_event, primary):
        if not self.show_altgr_values:
            return None

        altgr = self.altgr_map.get(key_event)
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
            child = button.get_child()
            if child is not None:
                button.remove(child)
            button.add(self._create_button_label(*label_spec))
            button.queue_resize()
            changed = True
        if changed:
            self.grid.queue_resize()
            self.schedule_sync_label_fit()

    def update_modifier(self, key_event, value):
        self.set_modifier_state(
            key_event, MODIFIER_ONESHOT if value else MODIFIER_OFF
        )

    def set_modifier_state(self, key_event, state, update_labels=True):
        if key_event not in self.modifier_states or state not in MODIFIER_STATES:
            return

        self.modifier_states[key_event] = state
        self.modifiers[key_event] = state in (
            MODIFIER_ONESHOT,
            MODIFIER_LOCKED,
        )
        self._update_modifier_button(key_event)
        if update_labels:
            self.update_key_labels()

    def _update_modifier_button(self, key_event):
        button = self.modifier_buttons.get(key_event)
        if button is None:
            return

        state = self.modifier_states[key_event]
        style_context = button.get_style_context()
        for css_class in (
            "active-modifier",
            "active-command-modifier",
            "locked-modifier",
            "direct-modifier",
        ):
            style_context.remove_class(css_class)

        if state in (MODIFIER_ONESHOT, MODIFIER_LOCKED):
            modifier_class = (
                "active-command-modifier"
                if key_event.startswith(("Shift", "Ctrl", "Alt", "Super"))
                else "active-modifier"
            )
            style_context.add_class(modifier_class)
            if state == MODIFIER_LOCKED:
                style_context.add_class("locked-modifier")
        elif state == MODIFIER_DIRECT_LOCKED:
            style_context.add_class("direct-modifier")

        button.set_tooltip_text(self.get_modifier_tooltip(key_event))

    def get_modifier_tooltip(self, key_event):
        state = self.modifier_states.get(key_event, MODIFIER_OFF)
        single = MODIFIER_ACTION_LABELS[self.modifier_single_action].lower()
        double = MODIFIER_ACTION_LABELS[self.modifier_double_action].lower()
        long = MODIFIER_ACTION_LABELS[self.modifier_long_action].lower()

        if state == MODIFIER_DIRECT_LOCKED:
            if self.modifier_single_action == MODIFIER_ACTION_OFF:
                tap_hint = "tap: off"
            elif self.modifier_single_action == MODIFIER_ACTION_PANEL:
                tap_hint = "tap: options panel"
            else:
                tap_hint = "tap: send the key"
            return f"Direct emit. {tap_hint}; double: {double}; hold: {long}."

        prefix = "Locked. " if state == MODIFIER_LOCKED else ""
        return f"{prefix}Tap: {single}; double: {double}; hold: {long}."

    def consume_modifiers(self):
        changed = False
        for mod_key, state in self.modifier_states.items():
            if state != MODIFIER_ONESHOT:
                continue
            self.modifier_states[mod_key] = MODIFIER_OFF
            self.modifiers[mod_key] = False
            self._update_modifier_button(mod_key)
            changed = True

        if changed:
            self.update_key_labels()

    def set_caps_lock_active(self, active, update_system=True):
        active = bool(active)
        if update_system and active != self.caps_lock_active:
            empty_modifiers = {modifier: False for modifier in MODIFIER_KEYS}
            if self.gesture_controller is not None:
                self.gesture_controller.note_non_gesture_key()
            self.backend.emit_key("CapsLock", empty_modifiers)

        if active == self.caps_lock_active:
            return

        self.caps_lock_active = active
        button = self.key_buttons.get("CapsLock")
        if button is not None:
            style_context = button.get_style_context()
            style_context.remove_class("active-modifier")
            style_context.remove_class("active-command-modifier")
            if active:
                style_context.add_class("active-command-modifier")
        self.update_key_labels()

    def toggle_caps_lock(self):
        self.set_caps_lock_active(not self.caps_lock_active)
        self.current_word = ""
        self.update_suggestions()

    def on_key_button_press_event(self, widget, event, key_event):
        if event.type in (
            Gdk.EventType._2BUTTON_PRESS,
            Gdk.EventType._3BUTTON_PRESS,
        ):
            if (
                event.type == Gdk.EventType._2BUTTON_PRESS
                and key_event in self.modifiers
            ):
                self.start_modifier_press(widget, event, key_event)
            return True

        self.cancel_press_session()
        self.clear_suggestion_override(update=False)

        if event.button == 3:
            if key_event not in self.modifiers:
                self.emit_shifted_key(key_event)
            return True

        if event.button != 1:
            return False

        if key_event == "CapsLock":
            self.toggle_caps_lock()
            self.consume_modifiers()
            return False

        if key_event in self.modifiers:
            self.start_modifier_press(widget, event, key_event)
            return False

        self.start_press_session(widget, event, key_event)
        return False

    def start_modifier_press(self, widget, event, key_event):
        if self._modifier_double_press and self._modifier_double_key == key_event:
            # Some backends may send both a normal press and a _2BUTTON_PRESS
            # for the same physical click; only handle the second press once.
            return

        self.cancel_press_session()
        self.clear_suggestion_override(update=False)

        self._modifier_press_key = key_event
        self._modifier_press_widget = widget
        self._modifier_long_press_triggered = False

        if self.is_modifier_double_click(key_event, event):
            self._modifier_double_press = True
            self._modifier_double_key = key_event
            self.cancel_modifier_delay()
            self.restore_modifier_before_single(key_event)
            return

        self._modifier_double_press = False
        self._modifier_double_key = None
        self._modifier_last_single.pop(key_event, None)

        self._modifier_delay_source = GLib.timeout_add(
            self.modifier_long_press_delay_ms,
            self.on_modifier_long_press,
            key_event,
        )

    def is_modifier_double_click(self, key_event, event):
        if event.type == Gdk.EventType._2BUTTON_PRESS:
            return True
        record = self._modifier_last_single.get(key_event)
        if record is None:
            return False
        timestamp, _state = record
        elapsed_ms = (time.monotonic() - timestamp) * 1000.0
        return elapsed_ms <= self.get_modifier_double_click_ms()

    def get_modifier_double_click_ms(self):
        settings = Gtk.Settings.get_default()
        if settings is not None:
            try:
                return int(settings.get_property("gtk-double-click-time"))
            except (TypeError, ValueError):
                pass
        return MODIFIER_DOUBLE_CLICK_FALLBACK_MS

    def restore_modifier_before_single(self, key_event):
        record = self._modifier_last_single.pop(key_event, None)
        if record is None:
            return
        _timestamp, state = record
        self.set_modifier_state(key_event, state)

    def on_modifier_long_press(self, key_event):
        self._modifier_delay_source = None
        if (
            self._modifier_press_key != key_event
            or self._modifier_double_press
        ):
            return False

        self._modifier_long_press_triggered = True
        # Panel actions open as soon as the hold threshold is reached, just
        # like the state-changing actions. The panel is pinned, so it survives
        # the release.
        self.apply_modifier_action(key_event, self.modifier_long_action)
        return False

    def ensure_modifier_options_panel(self):
        if self._modifier_options_panel is None:
            self._modifier_options_panel = ModifierOptionsPanel(
                self.apply_modifier_choice,
                self.grid_overlay,
                tooltips=not self.lockscreen_mode,
            )
        return self._modifier_options_panel

    def ensure_modifier_options_popover(self):
        if self.modifier_options_popover is None:
            self.modifier_options_popover = self.ensure_modifier_options_panel()
        return self.modifier_options_popover

    def show_modifier_options(self, key_event):
        if self._modifier_press_widget is None:
            return

        popover = self.ensure_modifier_options_popover()
        popover.show(
            key_event,
            self._modifier_press_widget,
            [
                ("Off", MODIFIER_OFF, "action-unavailable-symbolic", False),
                ("1 key", MODIFIER_ONESHOT, "input-keyboard-symbolic", False),
                ("Locked", MODIFIER_LOCKED, "changes-prevent-symbolic", False),
                ("Emit once", MODIFIER_DIRECT, "document-send-symbolic", True),
                (
                    "Emit locked",
                    MODIFIER_DIRECT_LOCKED,
                    "document-send-symbolic",
                    True,
                ),
            ],
            current_value=self.modifier_states.get(key_event),
        )

    def finish_modifier_press(self, event):
        key_event = self._modifier_press_key
        if key_event is None:
            return

        self.cancel_modifier_delay()

        if self._modifier_double_press:
            self._modifier_double_press = False
            self._modifier_double_key = None
            action = self.modifier_double_action
            if action == MODIFIER_ACTION_PANEL:
                self.show_modifier_options(key_event)
            else:
                self.apply_modifier_action(key_event, action)
            self.cancel_modifier_session()
            return

        if self._modifier_long_press_triggered:
            # The long-press action already ran when the threshold was
            # reached; showing it again here would rebuild and reposition an
            # open panel.
            self.cancel_modifier_session()
            return

        previous_state = self.modifier_states.get(key_event, MODIFIER_OFF)
        action = self.modifier_single_action
        if action == MODIFIER_ACTION_PANEL:
            self.show_modifier_options(key_event)
        elif (
            previous_state == MODIFIER_DIRECT_LOCKED
            and action in (MODIFIER_ACTION_ONESHOT, MODIFIER_ACTION_LOCKED)
        ):
            # Direct-locked remains useful: a single tap sends the modifier
            # key itself instead of silently changing to another mode.
            self.emit_modifier_direct(key_event)
        else:
            self.apply_modifier_action(key_event, action)

        self._modifier_last_single[key_event] = (
            time.monotonic(),
            previous_state,
        )
        self.cancel_modifier_session()

    def apply_modifier_action(self, key_event, action):
        if action == MODIFIER_ACTION_PANEL:
            self.show_modifier_options(key_event)
            return

        state = self.modifier_states.get(key_event, MODIFIER_OFF)
        if action == MODIFIER_ACTION_ONESHOT:
            self.set_modifier_state(
                key_event,
                (
                    MODIFIER_OFF
                    if state == MODIFIER_ONESHOT
                    else MODIFIER_ONESHOT
                ),
            )
            return
        if action == MODIFIER_ACTION_LOCKED:
            self.set_modifier_state(
                key_event,
                (
                    MODIFIER_OFF
                    if state == MODIFIER_LOCKED
                    else MODIFIER_LOCKED
                ),
            )
            return
        self.set_modifier_state(key_event, MODIFIER_OFF)

    def apply_modifier_choice(self, key_event, choice):
        if choice not in MODIFIER_STATES:
            return

        if choice == MODIFIER_DIRECT:
            self.emit_modifier_direct(key_event)
            self.set_modifier_state(key_event, MODIFIER_OFF)
            return

        if choice == MODIFIER_DIRECT_LOCKED:
            self.set_modifier_state(key_event, MODIFIER_DIRECT_LOCKED)
            return

        self.set_modifier_state(key_event, choice)

    def emit_modifier_direct(self, key_event):
        modifiers = {
            modifier: self.modifiers[modifier] for modifier in MODIFIER_KEYS
        }
        modifiers[key_event] = False

        if self.gesture_controller is not None:
            self.gesture_controller.note_non_gesture_key()
        self.track_current_word(key_event, modifiers)
        self.backend.emit_key(key_event, modifiers)
        self.consume_modifiers()

    def cancel_modifier_delay(self):
        if self._modifier_delay_source is not None:
            GLib.source_remove(self._modifier_delay_source)
            self._modifier_delay_source = None

    def cancel_modifier_session(self):
        self.cancel_modifier_delay()
        self._modifier_press_key = None
        self._modifier_press_widget = None
        self._modifier_long_press_triggered = False
        self._modifier_double_press = False
        self._modifier_double_key = None

    def start_press_session(self, widget, event, key_event):
        self.cancel_press_session()

        hold_action = self.get_hold_action(key_event)
        if self.has_active_command_modifier():
            # Shortcuts must be emitted immediately; neither long-press
            # alternatives nor key repeat should take over a modified key.
            hold_action = None
        can_gesture = self.can_start_gesture(key_event)

        self._press_widget = widget
        self._press_key_event = key_event
        self._press_anchor = self.get_overlay_point(widget, event)
        self._press_state = "pending"
        self._press_hold_action = hold_action
        self._press_can_gesture = can_gesture
        self._press_primary_emitted = False
        self._press_modifier_reset_pending = False

        # Gesture-capable keys and keys with an alternatives popup must wait:
        # their primary character is emitted on release, or by the hold action.
        # A repeat keeps one-shot modifiers alive until the key is released,
        # because the whole hold is one logical key event.
        if not can_gesture and hold_action != HOLD_ACTION_ALTERNATIVES:
            keep_modifiers = hold_action == HOLD_ACTION_REPEAT
            self.emit_key(key_event, keep_modifiers=keep_modifiers)
            if keep_modifiers:
                self._press_modifier_reset_pending = True
            self._press_primary_emitted = True

        if hold_action == HOLD_ACTION_ALTERNATIVES:
            self.delay_source = GLib.timeout_add(
                self.KEY_REPEAT_DELAY_MS,
                self.show_alternatives_for_press,
                key_event,
            )
        elif hold_action == HOLD_ACTION_REPEAT:
            self.delay_source = GLib.timeout_add(
                self.KEY_REPEAT_DELAY_MS, self.start_repeat, key_event
            )

    def cancel_press_session(self):
        self.cancel_modifier_session()
        self.stop_key_repeat()
        if self.modifier_options_popover is not None:
            self.modifier_options_popover.hide()
        if self.alternatives_popup is not None:
            self.alternatives_popup.hide()
        if self._press_modifier_reset_pending:
            self._press_modifier_reset_pending = False
            self.consume_modifiers()
        self._press_widget = None
        self._press_key_event = None
        self._press_anchor = None
        self._press_state = None
        self._press_hold_action = None
        self._press_can_gesture = False
        self._press_primary_emitted = False

    def can_start_gesture(self, key_event):
        return (
            self.gesture_controller is not None
            and self.gesture_controller.can_start_gesture(key_event)
        )

    def get_overlay_point(self, widget, event):
        translated = widget.translate_coordinates(self.grid_overlay, 0, 0)
        if translated is None:
            allocation = widget.get_allocation()
            translated = (allocation.x, allocation.y)
        return (translated[0] + event.x, translated[1] + event.y)

    def get_gesture_start_distance(self):
        if self.gesture_controller is not None:
            pitch = self.gesture_controller.gesture_key_pitch
        else:
            pitch = self.BASE_KEY_HEIGHT
        return max(
            self.GESTURE_START_MIN_DISTANCE,
            pitch * self.GESTURE_START_DISTANCE_FACTOR,
        )

    def ensure_alternatives_popup(self):
        if self.alternatives_popup is None:
            module = importlib.import_module(f"{__package__}.alternatives")
            self.alternatives_popup = module.AlternativesPopup(
                self, self.grid_overlay
            )
        return self.alternatives_popup

    def show_alternatives_for_press(self, key_event):
        if hasattr(self, "delay_source"):
            del self.delay_source
        if (
            self._press_state != "pending"
            or self._press_key_event != key_event
            or self._press_hold_action != HOLD_ACTION_ALTERNATIVES
            or self._press_widget is None
        ):
            return False

        chars = self.get_key_alternatives_for_display(key_event)
        if not chars:
            return False

        self._press_state = "alternatives"
        popup = self.ensure_alternatives_popup()
        popup.show(self._press_widget, key_event, chars)
        return False

    def on_key_button_motion_event(self, widget, event, key_event):
        if self._press_widget is not widget or self._press_state is None:
            return False

        if self._press_state == "alternatives":
            if self.alternatives_popup is not None:
                self.alternatives_popup.update_selection(
                    self.get_overlay_point(widget, event)
                )
            return False

        if self._press_state == "swipe":
            if self.gesture_controller is not None:
                self.gesture_controller.handle_key_motion(widget, event)
            return False

        if self._press_state != "pending" or not self._press_can_gesture:
            return False

        point = self.get_overlay_point(widget, event)
        anchor = self._press_anchor
        if anchor is None:
            return False

        delta_x = point[0] - anchor[0]
        delta_y = point[1] - anchor[1]
        threshold = self.get_gesture_start_distance()
        if delta_x * delta_x + delta_y * delta_y < threshold * threshold:
            return False

        self._press_state = "swipe"
        self.stop_key_repeat()
        if self.gesture_controller is not None:
            self.gesture_controller.begin_gesture_at(
                widget, self._press_key_event, anchor
            )
            self.gesture_controller.handle_key_motion(widget, event)
        return False

    def clear_button_state(self, widget):
        widget.set_state_flags(
            widget.get_state_flags()
            & ~(Gtk.StateFlags.ACTIVE | Gtk.StateFlags.PRELIGHT | Gtk.StateFlags.FOCUSED),
            True,
        )
        return False

    def on_key_button_release_event(self, widget, event, key_event):
        if event.button != 1:
            return False

        GLib.idle_add(self.clear_button_state, widget)

        if (
            self._modifier_press_key is not None
            and self._modifier_press_key == key_event
            and self._modifier_press_widget is widget
        ):
            self.finish_modifier_press(event)
            return False

        if self._press_widget is not widget or self._press_state is None:
            self.stop_key_repeat()
            return False

        state = self._press_state
        press_key_event = self._press_key_event

        if state == "alternatives":
            selected = None
            if self.alternatives_popup is not None:
                selected = self.alternatives_popup.get_selected_char()
            if selected is not None and self.emit_character(selected):
                pass
            elif not self._press_primary_emitted:
                self.emit_key(press_key_event)
            self.cancel_press_session()
            return False

        if state == "swipe":
            handled = False
            if self.gesture_controller is not None:
                handled = self.gesture_controller.handle_key_release(
                    widget, event, press_key_event
                )
            if not handled and not self._press_primary_emitted:
                self.emit_key(press_key_event)
            self.cancel_press_session()
            return False

        if state == "repeat":
            self.cancel_press_session()
            return False

        if not self._press_primary_emitted:
            self.emit_key(press_key_event)
        self.cancel_press_session()
        return False

    def on_key_button_clicked(self, widget, key_event):
        """Fallback for backends where the release event is not delivered.

        The normal path finishes the press session in the release handler. If a
        synthetic/touch backend still reports a completed click, emit the
        deferred primary character instead of losing the keystroke entirely.
        """
        if self._press_widget is not widget or self._press_state != "pending":
            return False
        if not self._press_primary_emitted:
            self.emit_key(key_event)
        self.cancel_press_session()
        return False

    def stop_key_repeat(self):
        for attribute in ("delay_source", "repeat_source"):
            source = getattr(self, attribute, None)
            if source is not None:
                GLib.source_remove(source)
                delattr(self, attribute)
        self._repeat_key_event = None

    def start_repeat(self, key_event):
        if hasattr(self, "delay_source"):
            del self.delay_source

        if self._press_state is not None:
            if (
                self._press_state != "pending"
                or self._press_key_event != key_event
                or self._press_hold_action != HOLD_ACTION_REPEAT
            ):
                return False
            self._press_state = "repeat"
            if not self._press_primary_emitted:
                self.emit_key(key_event, keep_modifiers=True)
                self._press_modifier_reset_pending = True
                self._press_primary_emitted = True

        self._repeat_key_event = key_event
        self.repeat_source = GLib.timeout_add(
            self.key_repeat_interval_ms, self.repeat_key, key_event
        )
        return False

    def repeat_key(self, key_event):
        if self._repeat_key_event != key_event:
            return False
        self.emit_key(key_event, keep_modifiers=True)
        return True


    def emit_shifted_key(self, key_event):
        modifiers = dict(self.modifiers)
        modifiers["Shift_L"] = True
        self.emit_key(key_event, modifiers)

    def emit_key(self, key_event, modifiers=None, keep_modifiers=False):
        active_modifiers = self.modifiers if modifiers is None else modifiers
        if self.gesture_controller is not None:
            self.gesture_controller.note_non_gesture_key()
        self.track_current_word(key_event, active_modifiers)
        self.backend.emit_key(key_event, active_modifiers)
        if not keep_modifiers:
            self.consume_modifiers()

    def emit_text(self, text):
        for char in text:
            key_event, modifiers = self.character_to_key_event(char)
            if key_event is None:
                continue
            self.backend.emit_key(key_event, modifiers)

    def emit_character(self, char):
        key_event, modifiers = self.character_to_key_event(char)
        if key_event is None:
            return False

        if self.gesture_controller is not None:
            self.gesture_controller.note_non_gesture_key()
        self.track_current_word(key_event, modifiers)
        self.backend.emit_key(key_event, modifiers)
        self.consume_modifiers()
        return True

    def clear_suggestion_override(self, update=False):
        has_gesture_commit = (
            self.gesture_controller is not None and self.gesture_controller.has_committed_text()
        )
        if self.suggestion_override is None and not has_gesture_commit:
            return

        self.suggestion_override = None
        if self.gesture_controller is not None:
            self.gesture_controller.clear_committed_text()
        if update:
            self.update_suggestions()

    def track_current_word(self, key_event, modifiers=None):
        active_modifiers = self.modifiers if modifiers is None else modifiers
        self.clear_suggestion_override(update=False)

        if not self.text_prediction_enabled:
            self.current_word = ""
            return

        if self.has_active_command_modifier(active_modifiers):
            self.current_word = ""
            self.update_suggestions()
            return

        if key_event == "Backspace":
            self.current_word = self.current_word[:-1]
            self.update_suggestions()
            return

        if key_event in {"Space", "Tab", "Enter", "Esc", "CapsLock", "←", "→", "↑", "↓"}:
            self.current_word = ""
            self.update_suggestions()
            return

        typed_char = self.key_event_to_character(key_event, active_modifiers)
        if typed_char and all(char.isalpha() or char in {"'", "-"} for char in typed_char):
            self.current_word += typed_char
        else:
            self.current_word = ""

        self.update_suggestions()

    def has_active_command_modifier(self, modifiers=None):
        active_modifiers = self.modifiers if modifiers is None else modifiers
        return any(active_modifiers[modifier] for modifier in COMMAND_MODIFIER_KEYS)

    def key_event_to_character(self, key_event, modifiers=None):
        active_modifiers = self.modifiers if modifiers is None else modifiers
        shift_active = active_modifiers["Shift_L"] or active_modifiers["Shift_R"]
        key_labels = self.get_active_key_labels()
        shifted_map = self.get_active_shifted_map()
        key_label = key_labels.get(key_event, key_event)

        if active_modifiers["Alt_R"]:
            if shift_active and key_event in self.altgr_shift_map:
                return self.altgr_shift_map[key_event]
            if key_event in self.altgr_map:
                return self.altgr_map[key_event]

        if len(key_label) == 1 and key_label.isalpha():
            uppercase_active = shift_active != self.caps_lock_active
            return key_label.upper() if uppercase_active else key_label.lower()

        if shift_active and key_event in shifted_map:
            return shifted_map[key_event]

        if len(key_label) == 1:
            return key_label

        return None

    def update_suggestions(self):
        if not self.text_prediction_enabled:
            suggestions = []
        elif self.suggestion_override is not None:
            suggestions = self.suggestion_override
        elif not self.current_word:
            # No input yet: don't touch the (possibly still loading) dictionary
            # just because the layout was (re)built during startup.
            suggestions = []
        else:
            suggestions = self.suggestion_engine.get_suggestions(
                self.current_word,
                SUGGESTION_LIMIT,
            )

        for index, button in enumerate(self.suggestion_buttons):
            style_context = button.get_style_context()
            if index < len(suggestions):
                label = suggestions[index]
                if self.suggestion_override is None:
                    label = self.apply_suggestion_case(label)
                self.set_suggestion_button_label(button, label)
                button.set_sensitive(True)
                style_context.add_class("has-suggestion")
            else:
                self.set_suggestion_button_label(button, " ")
                button.set_sensitive(False)
                style_context.remove_class("has-suggestion")
            button.show()

        self.suggestion_revealer.set_reveal_child(self.text_prediction_enabled)

    def apply_suggestion_case(self, suggestion):
        if self.current_word.isupper():
            return suggestion.upper()
        if self.current_word[:1].isupper() and self.current_word[1:].islower():
            return suggestion.capitalize()
        return suggestion

    def get_suggestion_text(self, button):
        child = button.get_child()
        if isinstance(child, Gtk.Label):
            return child.get_text().strip()
        return (button.get_label() or "").strip()

    def on_suggestion_clicked(self, widget):
        suggestion = self.get_suggestion_text(widget)
        if not suggestion:
            return

        if (
            self.gesture_controller is not None
            and self.suggestion_override is not None
            and self.gesture_controller.has_committed_text()
        ):
            self.gesture_controller.replace_committed_word(suggestion)
            return

        if not self.current_word:
            return

        completion = suggestion[len(self.current_word):]
        if not completion:
            return

        self.consume_modifiers()

        for char in completion:
            key_event, modifiers = self.character_to_key_event(char)
            if key_event is None:
                continue
            self.backend.emit_key(key_event, modifiers)

        self.current_word = suggestion
        self.update_suggestions()

    def character_to_key_event(self, char):
        modifiers = {modifier: False for modifier in MODIFIER_KEYS}

        if char == " ":
            return "Space", modifiers

        key_event_with_shift = self.layout_character_lookup.get(char)
        if key_event_with_shift is not None:
            key_event, needs_shift, needs_altgr = key_event_with_shift
            if self.caps_lock_active and char.isalpha():
                needs_shift = not needs_shift
            if needs_altgr:
                modifiers["Alt_R"] = True
            if needs_shift:
                modifiers["Shift_L"] = True
            return key_event, modifiers

        return None, modifiers

    def read_settings(self):
        try:
            os.makedirs(self.CONFIG_DIR, exist_ok=True)
        except PermissionError:
            print("Warning: No permission to create the config directory. Proceeding without it.")

        try:
            if os.path.exists(self.CONFIG_FILE):
                self.config.read(self.CONFIG_FILE)
                self.bg_color = self.config.get(
                    "DEFAULT", "bg_color", fallback="0,0,0"
                ).replace(" ", "")
                self.text_color = self.config.get("DEFAULT", "text_color", fallback="white")
                self.style_variant = self.config.get(
                    "DEFAULT", "style_variant", fallback="classic"
                )
                self.start_minimized = self.config.getboolean(
                    "DEFAULT",
                    "start_minimized",
                    fallback=False,
                )
                self.tray_icon_enabled = self.config.getboolean(
                    "DEFAULT",
                    "tray_icon_enabled",
                    fallback=True,
                )
                self.layout_lock = self.config.getboolean(
                    "DEFAULT",
                    "layout_lock",
                    fallback=False,
                )
                self.key_repeat_enabled = self.config.getboolean(
                    "DEFAULT",
                    "key_repeat_enabled",
                    fallback=True,
                )
                self.key_repeat_interval_ms = max(
                    self.KEY_REPEAT_MIN_INTERVAL_MS,
                    min(
                        self.KEY_REPEAT_MAX_INTERVAL_MS,
                        self.config.getint(
                            "DEFAULT",
                            "key_repeat_interval_ms",
                            fallback=self.KEY_REPEAT_DEFAULT_INTERVAL_MS,
                        ),
                    ),
                )
                self.lockscreen_height = self.clamp_lockscreen_height(
                    self.read_int_setting(
                        "lockscreen_height",
                        self.LOCKSCREEN_HEIGHT_DEFAULT,
                    )
                )
                self.window_mode = self.normalize_window_mode(
                    self.config.get(
                        "DEFAULT",
                        "window_mode",
                        fallback=WINDOW_MODE_FLOATING,
                    )
                )
                self.dock_height = self.clamp_dock_height(
                    self.read_int_setting(
                        "dock_height",
                        DOCK_HEIGHT_DEFAULT,
                    )
                )
                self.dock_monitor = self.normalize_dock_monitor(
                    self.config.get(
                        "DEFAULT",
                        "dock_monitor",
                        fallback=DOCK_MONITOR_BUILT_IN,
                    )
                )
                self.dock_last_output = self.config.get(
                    "DEFAULT", "dock_last_output", fallback=""
                ).strip()
                self.header_layout = self.config.get(
                    "DEFAULT", "header_layout", fallback=""
                )
                hold_priority = self.config.get(
                    "DEFAULT",
                    "hold_priority",
                    fallback=HOLD_PRIORITY_ALTERNATIVES,
                ).strip().lower()
                self.hold_priority = (
                    hold_priority
                    if hold_priority in HOLD_PRIORITIES
                    else HOLD_PRIORITY_ALTERNATIVES
                )
                self.alternatives_enabled = self.config.getboolean(
                    "DEFAULT",
                    "alternatives_enabled",
                    fallback=True,
                )
                self.show_altgr_values = self.config.getboolean(
                    "DEFAULT",
                    "show_altgr_values",
                    fallback=False,
                )
                self.show_shifted_values = self.normalize_shifted_values_mode(
                    self.config.get(
                        "DEFAULT",
                        "show_shifted_values",
                        fallback=SHIFTED_VALUES_OFF,
                    )
                )
                self.modifier_single_action = self.read_modifier_action(
                    "modifier_single_action",
                    MODIFIER_GESTURE_DEFAULTS["single"],
                )
                self.modifier_double_action = self.read_modifier_action(
                    "modifier_double_action",
                    MODIFIER_GESTURE_DEFAULTS["double"],
                )
                self.modifier_long_action = self.read_modifier_action(
                    "modifier_long_action",
                    MODIFIER_GESTURE_DEFAULTS["long"],
                )
                self.modifier_long_press_delay_ms = (
                    self.clamp_modifier_long_press_delay(
                        self.read_int_setting(
                            "modifier_long_press_delay_ms",
                            self.MODIFIER_LONG_PRESS_DEFAULT_MS,
                        )
                    )
                )
                self.language = self.normalize_language(
                    self.config.get("DEFAULT", "language", fallback="en")
                )
                self.auto_layout = self.config.getboolean(
                    "DEFAULT", "auto_layout", fallback=True
                )
                self.layout_preferences = self.read_layout_preferences()
                self.read_window_local_settings()

        except (configparser.Error, ValueError) as exc:
            print(f"Warning: Could not read config file ({exc}). Using default values.")

    def read_window_local_settings(self):
        """Read per-window state from the already loaded configuration."""
        self.opacity = self.config.get("DEFAULT", "opacity", fallback="0.90")
        self.gesture_enabled = self.config.getboolean(
            "DEFAULT", "gesture_enabled", fallback=True
        )
        self.gesture_visual_feedback_enabled = self.config.getboolean(
            "DEFAULT",
            "gesture_visual_feedback_enabled",
            fallback=True,
        )
        self.text_prediction_enabled = self.config.getboolean(
            "DEFAULT",
            "text_prediction_enabled",
            fallback=True,
        )
        self.width = self.config.getint("DEFAULT", "width", fallback=0)
        self.height = self.config.getint("DEFAULT", "height", fallback=0)
        pos_x_str = self.config.get("DEFAULT", "pos_x", fallback="0")
        pos_y_str = self.config.get("DEFAULT", "pos_y", fallback="0")
        try:
            self.pos_x = int(pos_x_str)
            self.pos_y = int(pos_y_str)
        except ValueError:
            self.pos_x = 0
            self.pos_y = 0
        self.config_pos_x = self.pos_x
        self.config_pos_y = self.pos_y

    def read_modifier_action(self, key, default):
        value = self.config.get("DEFAULT", key, fallback=default)
        value = str(value).strip().lower()
        return value if value in MODIFIER_ACTIONS else default

    def clamp_lockscreen_height(self, height):
        return max(
            self.LOCKSCREEN_HEIGHT_MIN,
            min(self.LOCKSCREEN_HEIGHT_MAX, int(round(float(height)))),
        )

    def normalize_window_mode(self, value):
        value = str(value).strip().lower().replace("-", "_")
        return value if value in WINDOW_MODES else WINDOW_MODE_FLOATING

    def normalize_dock_monitor(self, value):
        value = str(value).strip().lower().replace("-", "_")
        return (
            value
            if value in DOCK_MONITOR_POLICIES
            else DOCK_MONITOR_BUILT_IN
        )

    def clamp_dock_height(self, height):
        return max(
            DOCK_HEIGHT_MIN,
            min(DOCK_HEIGHT_MAX, int(round(float(height)))),
        )

    def read_int_setting(self, key, default):
        try:
            return self.config.getint("DEFAULT", key, fallback=default)
        except ValueError:
            return default

    def read_layout_preferences(self):
        preferences = {}
        for section in self.config.sections():
            entry = {}
            for orientation in (ORIENTATION_PORTRAIT, ORIENTATION_LANDSCAPE):
                layout_key = self.config.get(
                    section, f"layout_{orientation}", fallback=None
                )
                if layout_key not in self.keyboard_layouts:
                    continue
                metadata = self.keyboard_layouts[layout_key]
                if metadata.get("language", layout_key) == section:
                    entry[orientation] = layout_key
            if entry:
                preferences[section] = entry
        return preferences

    def save_settings(self):
        if self.lockscreen_mode:
            return
        self.config["DEFAULT"] = {
            "bg_color": self.bg_color,
            "opacity": self.opacity,
            "text_color": self.text_color,
            "style_variant": self.style_variant,
            "text_prediction_enabled": str(self.text_prediction_enabled),
            "start_minimized": str(self.start_minimized),
            "tray_icon_enabled": str(self.tray_icon_enabled),
            "layout_lock": str(self.layout_lock),
            "key_repeat_enabled": str(self.key_repeat_enabled),
            "key_repeat_interval_ms": str(self.key_repeat_interval_ms),
            "lockscreen_height": str(self.lockscreen_height),
            "window_mode": self.window_mode,
            "dock_height": str(self.dock_height),
            "dock_monitor": self.dock_monitor,
            "dock_last_output": self.dock_last_output,
            "header_layout": self.header_layout,
            "hold_priority": self.hold_priority,
            "alternatives_enabled": str(self.alternatives_enabled),
            "show_altgr_values": str(self.show_altgr_values),
            "show_shifted_values": self.show_shifted_values,
            "modifier_single_action": self.modifier_single_action,
            "modifier_double_action": self.modifier_double_action,
            "modifier_long_action": self.modifier_long_action,
            "modifier_long_press_delay_ms": str(
                self.modifier_long_press_delay_ms
            ),
            "gesture_enabled": str(self.gesture_enabled),
            "gesture_visual_feedback_enabled": str(
                self.gesture_visual_feedback_enabled
            ),
            "language": self.language,
            "auto_layout": str(self.auto_layout),
            "width": self.width,
            "height": self.height,
            "pos_x": str(self.pos_x),
            "pos_y": str(self.pos_y),
        }

        for language, preferences in self.layout_preferences.items():
            if not isinstance(language, str) or not language:
                continue
            if not self.config.has_section(language):
                self.config.add_section(language)
            for orientation, layout_key in preferences.items():
                self.config.set(language, f"layout_{orientation}", layout_key)

        try:
            with open(self.CONFIG_FILE, "w") as configfile:
                self.config.write(configfile)
        except (configparser.Error, IOError) as exc:
            print(f"Warning: Could not write to config file ({exc}). Changes will not be saved.")
