"""StatusNotifierItem tray icon implementation.

The D-Bus menu protocol lives next to the icon class because both are
only used by the tray integration.
"""
import logging
import os

from ..constants import (
    APP_DISPLAY_NAME,
    MENU_ICON_ABOUT_FALLBACKS,
    MENU_ICON_HIDE_FALLBACKS,
    MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS,
    MENU_ICON_QUIT_FALLBACKS,
    MENU_ICON_SETTINGS_FALLBACKS,
    MENU_ICON_SHOW_FALLBACKS,
)
from ..gtk import Gio, GLib
from .widgets import resolve_menu_icon_name

logger = logging.getLogger(__name__)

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

    def __init__(self, window, icon_name, *, register=True, connection=None):
        self.window = window
        self.icon_name = icon_name
        if register and connection is None:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.connection = connection if register else None
        self.bus_name = f"org.freedesktop.StatusNotifierItem-{os.getpid()}-1"
        self.registration_id = None
        self.menu_registration_id = None
        self.menu_revision = 1
        self.name_acquired = False
        self._icon_pixmap = None
        self._property_values = None
        if not register:
            return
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
            GLib.idle_add(self.window.tray.on_tray_activate, None)
            invocation.return_value(None)
            return

        if method_name == "ContextMenu":
            x, y = parameters.unpack()
            GLib.idle_add(self.window.tray.popup_tray_menu_at_coordinates, x, y)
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
        pixbuf = self.window.tray.get_tray_icon_pixbuf()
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
                    (
                        self.icon_name,
                        icon_pixmap[:1],
                        APP_DISPLAY_NAME,
                        "Virtual Keyboard",
                    ),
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
            properties = []
            for item_id in ids:
                item_properties = self.get_menu_properties(item_id)
                if property_names:
                    item_properties = {
                        name: item_properties[name]
                        for name in property_names
                        if name in item_properties
                    }
                properties.append((item_id, item_properties))
            invocation.return_value(
                GLib.Variant("(a(ia{sv}))", (properties,))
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
            for item_id, event_id, _data, _timestamp in parameters.unpack()[0]:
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
        visible = self.window.get_visible()
        show_icon = resolve_menu_icon_name(
            MENU_ICON_HIDE_FALLBACKS if visible else MENU_ICON_SHOW_FALLBACKS
        )
        rows = [
            (
                1,
                {
                    "label": "Hide" if visible else "Show",
                    "icon-name": show_icon,
                },
            ),
            (
                13,
                {
                    "label": "Settings",
                    "icon-name": resolve_menu_icon_name(
                        MENU_ICON_SETTINGS_FALLBACKS
                    ),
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
                    "icon-name": resolve_menu_icon_name(
                        MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS
                    ),
                },
            ),
            (
                self.MENU_SECOND_SEPARATOR_ID,
                {"type": "separator", "enabled": False},
            ),
            (
                8,
                {
                    "label": "About",
                    "icon-name": resolve_menu_icon_name(
                        MENU_ICON_ABOUT_FALLBACKS
                    ),
                },
            ),
            (
                9,
                {
                    "label": "Quit",
                    "icon-name": resolve_menu_icon_name(
                        MENU_ICON_QUIT_FALLBACKS
                    ),
                },
            ),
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
                self.window.tray.get_tray_layout_choices()
            ):
                if self.layout_item_id(index) == item_id:
                    properties.update(
                        {
                            "label": layout_label,
                            "toggle-type": "radio",
                            "toggle-state": int(
                                layout_key == self.window.layouts.keyboard_layout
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
                    self.window.tray.get_tray_layout_choices()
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
            1: lambda: self.window.tray.on_tray_activate(None),
            8: lambda: self.window.tray.on_tray_about(None),
            9: lambda: self.window.tray.on_tray_quit(None),
            13: lambda: self.window.settings_ui.open_settings_dialog(None),
        }
        if item_id in actions:
            GLib.idle_add(actions[item_id])
            return

        layout_index = item_id - self.MENU_LAYOUT_ID_OFFSET
        layout_choices = self.window.tray.get_tray_layout_choices()
        if 0 <= layout_index < len(layout_choices):
            layout_key = layout_choices[layout_index][0]
            GLib.idle_add(self.window.layouts.set_keyboard_layout, layout_key)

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
            self.window.tray.get_tray_layout_choices()
        ):
            updates.append(
                (
                    self.layout_item_id(index),
                    {
                        "toggle-state": GLib.Variant(
                            "i", int(layout_key == self.window.layouts.keyboard_layout)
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
                logger.debug(
                    "Could not release StatusNotifier bus name",
                    exc_info=True,
                )
            self.name_acquired = False
