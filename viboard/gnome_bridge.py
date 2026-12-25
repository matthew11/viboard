"""D-Bus bridge to the Viboard GNOME Shell extension.

The extension owns a well-known session-bus name and answers ``GetState`` on
its object path.  This module keeps a small, GTK-independent client that
watches name ownership, reconnects after Shell restarts or extension reloads,
and reports validated state changes through a callback.
"""

from __future__ import annotations

import json
from typing import Callable, Optional

from .gtk import Gio, GLib
from .gnome_extension import EXTENSION_UUID


BUS_NAME = "io.github.matthew11.Viboard.Shell"
OBJECT_PATH = "/io/github/matthew11/Viboard/Shell"
INTERFACE = "io.github.matthew11.Viboard.Shell1"
API_VERSION = 1

CALL_TIMEOUT_MS = 1000
GET_STATE_REPLY_TYPE = GLib.VariantType.new("(s)")


class GnomeBridge:
    """Asynchronous client for the Viboard GNOME Shell extension."""

    def __init__(
        self,
        on_changed=None,
        on_focus_changed=None,
        on_screen_keyboard_changed=None,
        connection=None,
    ):
        self.on_changed: Optional[Callable[["GnomeBridge"], None]] = (
            on_changed
        )
        self.on_focus_changed: Optional[Callable[[bool], None]] = (
            on_focus_changed
        )
        self.on_screen_keyboard_changed: Optional[
            Callable[[bool], None]
        ] = on_screen_keyboard_changed
        self._connection = connection
        self._owns_connection = connection is None
        self._running = False
        self._name_subscription_id = None
        self._focus_subscription_id = None
        self._monitors_subscription_id = None
        self._active_monitor_subscription_id = None
        self._screen_keyboard_subscription_id = None
        self._active_monitor_listeners = []
        self._monitors_changed_listeners = []
        self._generation = 0
        self._cancellable = None
        self.state = None
        self.connected = False
        self.available = False
        self.focus_active = None
        self.screen_keyboard_visible = None
        self.last_error = ""

    @property
    def capabilities(self):
        state = self.state
        if not isinstance(state, dict):
            return ()
        capabilities = state.get("capabilities", ())
        if not isinstance(capabilities, (list, tuple)):
            return ()
        return tuple(str(item) for item in capabilities)

    @property
    def extension_version(self):
        state = self.state
        if not isinstance(state, dict):
            return None
        version = state.get("extensionVersion")
        return None if version is None else str(version)

    def start(self):
        """Connect to the session bus and start watching the extension."""
        if self._running:
            return True
        if self._connection is None:
            try:
                self._connection = Gio.bus_get_sync(
                    Gio.BusType.SESSION, None
                )
            except GLib.Error as exc:
                self.last_error = exc.message
                self._connection = None
                return False
        try:
            self._name_subscription_id = (
                self._connection.signal_subscribe(
                    "org.freedesktop.DBus",
                    "org.freedesktop.DBus",
                    "NameOwnerChanged",
                    "/org/freedesktop/DBus",
                    BUS_NAME,
                    Gio.DBusSignalFlags.NONE,
                    self._on_name_owner_changed,
                    None,
                )
            )
        except GLib.Error as exc:
            self.last_error = exc.message
            self._name_subscription_id = None
            return False
        try:
            self._focus_subscription_id = (
                self._connection.signal_subscribe(
                    BUS_NAME,
                    INTERFACE,
                    "FocusChanged",
                    OBJECT_PATH,
                    None,
                    Gio.DBusSignalFlags.NONE,
                    self._on_focus_changed_signal,
                    None,
                )
            )
        except GLib.Error:
            self._focus_subscription_id = None
        try:
            self._monitors_subscription_id = (
                self._connection.signal_subscribe(
                    BUS_NAME,
                    INTERFACE,
                    "MonitorsChanged",
                    OBJECT_PATH,
                    None,
                    Gio.DBusSignalFlags.NONE,
                    self._on_monitors_changed_signal,
                    None,
                )
            )
        except GLib.Error:
            self._monitors_subscription_id = None
        try:
            self._active_monitor_subscription_id = (
                self._connection.signal_subscribe(
                    BUS_NAME,
                    INTERFACE,
                    "ActiveMonitorChanged",
                    OBJECT_PATH,
                    None,
                    Gio.DBusSignalFlags.NONE,
                    self._on_active_monitor_changed_signal,
                    None,
                )
            )
        except GLib.Error:
            self._active_monitor_subscription_id = None
        try:
            self._screen_keyboard_subscription_id = (
                self._connection.signal_subscribe(
                    BUS_NAME,
                    INTERFACE,
                    "ScreenKeyboardChanged",
                    OBJECT_PATH,
                    None,
                    Gio.DBusSignalFlags.NONE,
                    self._on_screen_keyboard_changed_signal,
                    None,
                )
            )
        except GLib.Error:
            self._screen_keyboard_subscription_id = None
        self._running = True
        self.refresh_sync()
        return True

    def shutdown(self):
        """Stop watching the extension and cancel pending calls."""
        self._running = False
        self._generation += 1
        if self._cancellable is not None:
            self._cancellable.cancel()
            self._cancellable = None
        connection = self._connection
        if connection is not None:
            for subscription_id in (
                self._name_subscription_id,
                self._focus_subscription_id,
                self._monitors_subscription_id,
                self._active_monitor_subscription_id,
                self._screen_keyboard_subscription_id,
            ):
                if subscription_id is None:
                    continue
                try:
                    connection.signal_unsubscribe(subscription_id)
                except (GLib.Error, TypeError, ValueError):
                    pass
        self._name_subscription_id = None
        self._focus_subscription_id = None
        self._monitors_subscription_id = None
        self._active_monitor_subscription_id = None
        self._screen_keyboard_subscription_id = None
        self._active_monitor_listeners = []
        self._monitors_changed_listeners = []
        if self._owns_connection:
            self._connection = None
        self.state = None
        self.connected = False
        self.available = False
        self.focus_active = None
        self.screen_keyboard_visible = None
        self.on_changed = None
        self.on_focus_changed = None
        self.on_screen_keyboard_changed = None

    def refresh(self):
        """Request the current state from the extension."""
        connection = self._connection
        if not self._running or connection is None:
            return False
        self._generation += 1
        generation = self._generation
        if self._cancellable is not None:
            self._cancellable.cancel()
        cancellable = Gio.Cancellable()
        self._cancellable = cancellable
        try:
            connection.call(
                BUS_NAME,
                OBJECT_PATH,
                INTERFACE,
                "GetState",
                None,
                GET_STATE_REPLY_TYPE,
                Gio.DBusCallFlags.NO_AUTO_START,
                CALL_TIMEOUT_MS,
                cancellable,
                self._on_get_state,
                generation,
            )
        except GLib.Error as exc:
            self._set_unavailable(exc.message)
            return False
        return True

    def refresh_sync(self):
        """Fetch the extension state synchronously for startup/layout use."""
        connection = self._connection
        if not self._running or connection is None:
            return False
        try:
            reply = connection.call_sync(
                BUS_NAME,
                OBJECT_PATH,
                INTERFACE,
                "GetState",
                None,
                GET_STATE_REPLY_TYPE,
                Gio.DBusCallFlags.NO_AUTO_START,
                CALL_TIMEOUT_MS,
                None,
            )
            unpacked = reply.unpack()
            raw_state = unpacked[0] if unpacked else ""
            state = self.parse_state(raw_state)
        except GLib.Error as exc:
            self._set_unavailable(exc.message)
            return False
        except (ValueError, TypeError, IndexError, KeyError) as exc:
            self._set_unavailable(str(exc))
            return False
        self._apply_state(state)
        return True

    def _apply_state(self, state):
        compatible = state.get("apiVersion") == API_VERSION
        self.state = state
        self.connected = True
        self.available = bool(compatible)
        self.focus_active = self._extract_focus_active(state)
        self.screen_keyboard_visible = self._extract_screen_keyboard_visible(
            state
        )
        if compatible:
            self.last_error = ""
        else:
            self.last_error = (
                f"Unsupported extension API version "
                f"{state.get('apiVersion')!r}; expected {API_VERSION}"
            )
        self._notify_changed()

    def _call_sync(self, method, parameters, signature):
        connection = self._connection
        if connection is None or not self._running:
            return None
        try:
            reply = connection.call_sync(
                BUS_NAME,
                OBJECT_PATH,
                INTERFACE,
                method,
                parameters,
                GLib.VariantType.new(signature),
                Gio.DBusCallFlags.NO_AUTO_START,
                CALL_TIMEOUT_MS,
                None,
            )
            return reply.unpack()
        except (GLib.Error, AttributeError, TypeError, ValueError) as exc:
            self.last_error = str(exc)
            return None

    def get_monitors(self):
        result = self._call_sync("GetMonitors", None, "(s)")
        if not result:
            return None
        try:
            monitors = json.loads(result[0])
        except (ValueError, TypeError, IndexError):
            return None
        if not isinstance(monitors, list):
            return None
        return [item for item in monitors if isinstance(item, dict)]

    def get_active_monitor(self):
        result = self._call_sync("GetActiveMonitor", None, "(s)")
        if not result or not isinstance(result[0], str):
            return None
        return result[0]

    def set_docked(self, edge, height, connector=""):
        parameters = GLib.Variant(
            "(sis)", [str(edge), int(round(float(height))), str(connector or "")]
        )
        result = self._call_sync("SetDocked", parameters, "(bs)")
        return bool(result and result[0])

    def clear_docked(self):
        result = self._call_sync("ClearDocked", None, "(bs)")
        return bool(result and result[0])

    def set_keyboard_visible(self, visible):
        parameters = GLib.Variant("(b)", [bool(visible)])
        result = self._call_sync("SetKeyboardVisible", parameters, "(bs)")
        return bool(result and result[0])

    def set_indicator_visible(self, visible):
        parameters = GLib.Variant("(b)", [bool(visible)])
        result = self._call_sync("SetIndicatorVisible", parameters, "(bs)")
        return bool(result and result[0])

    def show_resize_guide(self, edge, target_height, connector=""):
        parameters = GLib.Variant(
            "(sis)",
            [
                str(edge),
                int(round(float(target_height))),
                str(connector or ""),
            ],
        )
        result = self._call_sync("ShowResizeGuide", parameters, "(bs)")
        return bool(result and result[0])

    def hide_resize_guide(self):
        result = self._call_sync("HideResizeGuide", None, "(bs)")
        return bool(result and result[0])

    def add_active_monitor_listener(self, callback):
        if callback not in self._active_monitor_listeners:
            self._active_monitor_listeners.append(callback)

    def remove_active_monitor_listener(self, callback):
        if callback in self._active_monitor_listeners:
            self._active_monitor_listeners.remove(callback)

    def add_monitors_changed_listener(self, callback):
        if callback not in self._monitors_changed_listeners:
            self._monitors_changed_listeners.append(callback)

    def remove_monitors_changed_listener(self, callback):
        if callback in self._monitors_changed_listeners:
            self._monitors_changed_listeners.remove(callback)

    def _on_get_state(self, connection, result, generation):
        if not self._running or generation != self._generation:
            return
        try:
            reply = connection.call_finish(result)
        except GLib.Error as exc:
            self._set_unavailable(exc.message)
            return
        try:
            unpacked = reply.unpack()
            raw_state = unpacked[0] if unpacked else ""
            state = self.parse_state(raw_state)
        except (ValueError, TypeError, IndexError, KeyError) as exc:
            self._set_unavailable(str(exc))
            return

        self._apply_state(state)

    @staticmethod
    def parse_state(text):
        if not isinstance(text, str) or not text:
            raise ValueError("empty extension state")
        state = json.loads(text)
        if not isinstance(state, dict):
            raise ValueError("extension state must be a JSON object")
        api_version = state.get("apiVersion")
        if not isinstance(api_version, int):
            raise ValueError("extension state has no integer apiVersion")
        if "capabilities" in state and not isinstance(
            state["capabilities"], list
        ):
            raise ValueError("extension capabilities must be a list")
        if "focus" in state:
            focus = state["focus"]
            if not isinstance(focus, dict):
                raise ValueError("extension focus state must be an object")
            if "active" in focus and not isinstance(
                focus["active"], bool
            ):
                raise ValueError(
                    "extension focus.active must be a boolean"
                )
        if "screenKeyboard" in state:
            screen_keyboard = state["screenKeyboard"]
            if not isinstance(screen_keyboard, dict):
                raise ValueError(
                    "extension screenKeyboard state must be an object"
                )
            if "visible" in screen_keyboard and not isinstance(
                screen_keyboard["visible"], bool
            ):
                raise ValueError(
                    "extension screenKeyboard.visible must be a boolean"
                )
        return state

    @staticmethod
    def _extract_focus_active(state):
        focus = state.get("focus") if isinstance(state, dict) else None
        if not isinstance(focus, dict):
            return None
        active = focus.get("active")
        return active if isinstance(active, bool) else None

    @staticmethod
    def _extract_screen_keyboard_visible(state):
        screen_keyboard = (
            state.get("screenKeyboard") if isinstance(state, dict) else None
        )
        if not isinstance(screen_keyboard, dict):
            return None
        visible = screen_keyboard.get("visible")
        return visible if isinstance(visible, bool) else None

    def _on_focus_changed_signal(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        parameters,
        _user_data=None,
    ):
        if not self._running:
            return
        try:
            unpacked = parameters.unpack()
            active = bool(unpacked[0])
        except (ValueError, TypeError, IndexError):
            return
        self.focus_active = active
        if isinstance(self.state, dict):
            focus = self.state.get("focus")
            if not isinstance(focus, dict):
                focus = {}
                self.state["focus"] = focus
            focus["active"] = active
        callback = self.on_focus_changed
        if callback is not None:
            callback(active)

    def _on_monitors_changed_signal(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        _parameters,
        _user_data=None,
    ):
        if not self._running:
            return
        for callback in list(self._monitors_changed_listeners):
            try:
                callback()
            except Exception:
                pass

    def _on_active_monitor_changed_signal(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        parameters,
        _user_data=None,
    ):
        if not self._running:
            return
        try:
            unpacked = parameters.unpack()
            connector = str(unpacked[0])
        except (ValueError, TypeError, IndexError):
            return
        for callback in list(self._active_monitor_listeners):
            try:
                callback(connector)
            except Exception:
                pass

    def _on_screen_keyboard_changed_signal(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        parameters,
        _user_data=None,
    ):
        if not self._running:
            return
        try:
            unpacked = parameters.unpack()
            visible = bool(unpacked[0])
        except (ValueError, TypeError, IndexError):
            return
        self.screen_keyboard_visible = visible
        if isinstance(self.state, dict):
            screen_keyboard = self.state.get("screenKeyboard")
            if not isinstance(screen_keyboard, dict):
                screen_keyboard = {}
                self.state["screenKeyboard"] = screen_keyboard
            screen_keyboard["visible"] = visible
        callback = self.on_screen_keyboard_changed
        if callback is not None:
            callback(visible)

    def _on_name_owner_changed(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        parameters,
        _user_data=None,
    ):
        if not self._running:
            return
        try:
            _name, _old_owner, new_owner = parameters.unpack()
        except (ValueError, TypeError):
            new_owner = ""
        if new_owner:
            self.refresh()
        else:
            self._set_unavailable("Viboard GNOME Shell extension is not running")

    def _set_unavailable(self, reason):
        changed = (
            self.connected
            or self.available
            or self.state is not None
            or self.last_error != reason
        )
        self._generation += 1
        if self._cancellable is not None:
            self._cancellable.cancel()
            self._cancellable = None
        self.state = None
        self.connected = False
        self.available = False
        self.focus_active = None
        self.screen_keyboard_visible = None
        self.last_error = reason
        if changed:
            self._notify_changed()

    def _notify_changed(self):
        callback = self.on_changed
        if callback is not None:
            callback(self)
