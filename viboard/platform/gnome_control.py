"""Session-bus control endpoint for the GNOME Shell indicator/actions."""

from __future__ import annotations

import logging
from typing import Any

from ..gtk import Gio, GLib

logger = logging.getLogger(__name__)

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


def _error_text(exc: Any) -> Any:
    return exc.message if isinstance(exc, GLib.Error) else str(exc)


class GnomeControlServer:
    """Export Viboard show/hide/settings/quit controls on the session bus."""

    def __init__(self, host: Any, connection: Any = None) -> None:
        self.host = host
        self._connection = connection
        self._owns_connection = connection is None
        self._owner_id = 0
        self._registration_id = 0
        self._started = False
        self.last_error = ""

    def _close_owned_connection(self) -> None:
        if not self._owns_connection:
            return
        connection = self._connection
        self._connection = None
        if connection is not None:
            try:
                connection.close_sync(None)
            except (GLib.Error, AttributeError, TypeError):
                pass

    def start(self) -> bool:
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
            self.last_error = _error_text(exc)
            if self._owns_connection:
                self._close_owned_connection()
            else:
                self._connection = connection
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
            self.last_error = _error_text(exc)
            try:
                connection.unregister_object(self._registration_id)
            except Exception:
                logger.debug(
                    "Could not unregister GNOME control object",
                    exc_info=True,
                )
            self._registration_id = 0
            if self._owns_connection:
                self._close_owned_connection()
            else:
                self._connection = connection
            return False
        self._started = True
        return True

    def shutdown(self) -> None:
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
        self._close_owned_connection()
        self._started = False

    def _on_method_call(
        self,
        _connection: Any,
        _sender: Any,
        _object_path: Any,
        _interface_name: Any,
        method_name: Any,
        _parameters: Any,
        invocation: Any,
    ) -> None:
        try:
            if method_name == "GetVisible":
                visible = bool(self.host._control_visible())
                invocation.return_value(GLib.Variant("(b)", [visible]))
                return
            handlers = {
                "Show": self.host._control_show,
                "Hide": self.host._control_hide,
                "Toggle": self.host._control_toggle,
                "OpenSettings": self.host._control_open_settings,
                "Quit": self.host._control_quit,
            }
            handler = handlers.get(method_name)
            if handler is None:
                invocation.return_dbus_error(
                    "io.github.matthew11.Viboard.Error.UnknownMethod",
                    f"Unknown method: {method_name}",
                )
                return
            result = handler()
            ok = True if result is None else bool(result)
            invocation.return_value(GLib.Variant("(b)", [ok]))
        except Exception as exc:
            logger.debug("Recovered from error in GnomeControlServer._on_method_call", exc_info=True)
            invocation.return_dbus_error(
                "io.github.matthew11.Viboard.Error.Failed",
                str(exc),
            )
