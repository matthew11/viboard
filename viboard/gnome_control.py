"""Session-bus control endpoint for the GNOME Shell indicator/actions."""

from __future__ import annotations

from .gtk import Gio, GLib


CONTROL_BUS_NAME = "io.github.matthew11.Viboard.Control"
CONTROL_OBJECT_PATH = "/io/github/matthew11/Viboard/Control"
CONTROL_INTERFACE = "io.github.matthew11.Viboard.Control1"
CONTROL_XML = f"""
<node>
  <interface name="{CONTROL_INTERFACE}">
    <method name="Show">
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="Hide">
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="Toggle">
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="OpenSettings">
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="Quit">
      <arg type="b" direction="out" name="ok"/>
    </method>
    <method name="GetVisible">
      <arg type="b" direction="out" name="visible"/>
    </method>
  </interface>
</node>
"""


class GnomeControlServer:
    """Export Viboard show/hide/settings/quit controls on the session bus."""

    def __init__(self, host, connection=None):
        self.host = host
        self._connection = connection
        self._owns_connection = connection is None
        self._owner_id = 0
        self._registration_id = 0
        self._started = False
        self.last_error = ""

    def start(self):
        if self._started:
            return True
        connection = self._connection
        if connection is None:
            try:
                connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            except GLib.Error as exc:
                self.last_error = exc.message
                self._connection = None
                return False
            self._connection = connection
        try:
            node = Gio.DBusNodeInfo.new_for_xml(CONTROL_XML).interfaces[0]
            self._registration_id = connection.register_object(
                CONTROL_OBJECT_PATH,
                node,
                self._on_method_call,
                None,
                None,
            )
        except (GLib.Error, AttributeError, TypeError) as exc:
            self.last_error = str(getattr(exc, "message", exc))
            self._connection = None if self._owns_connection else connection
            return False
        try:
            self._owner_id = Gio.bus_own_name_on_connection(
                connection,
                CONTROL_BUS_NAME,
                Gio.BusNameOwnerFlags.NONE,
                None,
                None,
            )
        except (GLib.Error, AttributeError, TypeError) as exc:
            self.last_error = str(getattr(exc, "message", exc))
            try:
                connection.unregister_object(self._registration_id)
            except Exception:
                pass
            self._registration_id = 0
            self._connection = None if self._owns_connection else connection
            return False
        self._started = True
        return True

    def shutdown(self):
        connection = self._connection
        if connection is not None and self._registration_id:
            try:
                connection.unregister_object(self._registration_id)
            except (GLib.Error, AttributeError, TypeError):
                pass
        self._registration_id = 0
        if self._owner_id:
            Gio.bus_unown_name(self._owner_id)
            self._owner_id = 0
        if self._owns_connection and connection is not None:
            try:
                connection.close_sync(None)
            except (GLib.Error, AttributeError, TypeError):
                pass
            self._connection = None
        self._started = False

    def _invoke_handler(self, name):
        handler = getattr(self.host, f"_control_{name}", None)
        if handler is None:
            return False
        result = handler()
        return True if result is None else bool(result)

    def _on_method_call(
        self,
        _connection,
        _sender,
        _object_path,
        _interface_name,
        method_name,
        _parameters,
        invocation,
    ):
        try:
            if method_name == "GetVisible":
                visible = bool(
                    getattr(self.host, "_control_visible", lambda: False)()
                )
                invocation.return_value(GLib.Variant("(b)", [visible]))
                return
            handlers = {
                "Show": "show",
                "Hide": "hide",
                "Toggle": "toggle",
                "OpenSettings": "open_settings",
                "Quit": "quit",
            }
            handler_name = handlers.get(method_name)
            if handler_name is None:
                invocation.return_dbus_error(
                    "io.github.matthew11.Viboard.Error.UnknownMethod",
                    f"Unknown method: {method_name}",
                )
                return
            ok = self._invoke_handler(handler_name)
            invocation.return_value(GLib.Variant("(b)", [bool(ok)]))
        except Exception as exc:
            invocation.return_dbus_error(
                "io.github.matthew11.Viboard.Error.Failed",
                str(exc),
            )
