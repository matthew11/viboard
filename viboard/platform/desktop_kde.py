"""KDE Plasma desktop integration.

This module owns the KWin D-Bus interfaces, window-rule management, KDE layout
detection and configuration, Plasma lock-screen and input-panel surfaces, and
KDE-specific monitor resolution for the docked panel backend.
"""

from __future__ import annotations

import configparser
import io
import logging
import os
import re
from dataclasses import replace
from typing import Any

from ..constants import APP_DISPLAY_NAME, APP_ID, BASE_APP_ID
from ..gtk import Gio, GLib
from .desktop import (
    DesktopBackend,
    DesktopCallbacks,
    DesktopCapabilities,
    DesktopSupportStatus,
    SupportExportInfo,
    is_sandboxed,
)
from .panel import (
    DOCK_MONITOR_BUILT_IN,
    DOCK_MONITOR_LAST_USED,
    NoopPanelBackend,
)
from .panel_geometry import (
    find_monitor_for_rect,
    first_monitor,
    get_display,
    monitor_rect,
    screen_primary_monitor,
)
from .panel_layer_shell import LayerShellPanelBackend
from .plasma_input_panel import PlasmaInputPanel
from .plasma_overlay import PlasmaLockscreenOverlay
from .session import is_wayland_session

logger = logging.getLogger(__name__)

KWIN_RULES_SYSTEM_FILE = "/etc/xdg/kwinrulesrc"
KWIN_RULE_GEOMETRY_OPTIONS = ("position", "positionrule", "size", "sizerule")

SCREENSAVER_NAME = "org.freedesktop.ScreenSaver"
SCREENSAVER_PATH = "/ScreenSaver"
KWIN_NAME = "org.kde.KWin"
KWIN_VIRTUAL_KEYBOARD_PATH = "/VirtualKeyboard"
KWIN_VIRTUAL_KEYBOARD_INTERFACE = "org.kde.kwin.VirtualKeyboard"
KDE_LAYOUT_BUS_NAME = "org.kde.keyboard"
KDE_LAYOUT_PATH = "/Layouts"
KDE_LAYOUT_INTERFACE = "org.kde.KeyboardLayouts"

_INTERNAL_CONNECTOR_PREFIXES = ("edp", "lvds", "dsi")


# -- KWin window rules ----------------------------------------------------


def get_kwin_rule_name() -> Any:
    """Rule section name, overridable for development builds."""
    rule_name = os.environ.get("VIBOARD_RULE_NAME")
    if rule_name:
        return rule_name
    return "viboard-dev" if APP_ID != BASE_APP_ID else "viboard"


def get_kwin_rule_description() -> Any:
    description = os.environ.get("VIBOARD_RULE_DESCRIPTION")
    if description:
        return description
    if APP_ID != BASE_APP_ID:
        return f"{APP_DISPLAY_NAME} development build, always on top, no focus"
    return "viboard always on top, no focus"


def get_kwin_rule_values() -> Any:
    return {
        "Description": get_kwin_rule_description(),
        "Enabled": "true",
        "wmclass": APP_ID,
        "wmclassmatch": "1",
        "wmclasscomplete": "false",
        # Restrict the rule to the keyboard toplevel. Dialogs such as the
        # settings or About window have their own titles, so they keep normal
        # focus and stacking behaviour.
        "title": APP_DISPLAY_NAME,
        "titlematch": "1",
        "above": "true",
        "aboverule": "2",
        "acceptfocus": "false",
        "acceptfocusrule": "2",
        "skiptaskbar": "true",
        "skiptaskbarrule": "2",
        "skippager": "true",
        "skippagerrule": "2",
        # Remember the floating window position so hiding and showing the
        # keyboard does not move it to the centre again (Wayland clients
        # cannot position their own toplevels).
        "positionrule": "4",
    }


def get_kwin_rules_config_file() -> Any:
    """Return the kwinrulesrc path, mirroring the installer's scope=auto logic."""
    prefix = os.environ.get("VIBOARD_PREFIX", "/usr/local")
    home = os.path.expanduser("~")

    if prefix.startswith(home):
        use_system = False
    elif os.geteuid() == 0:
        use_system = True
    elif os.path.exists(KWIN_RULES_SYSTEM_FILE) and os.access(
        KWIN_RULES_SYSTEM_FILE, os.W_OK
    ):
        use_system = True
    elif os.access(os.path.dirname(KWIN_RULES_SYSTEM_FILE), os.W_OK):
        use_system = True
    else:
        use_system = False

    if use_system:
        return KWIN_RULES_SYSTEM_FILE

    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return os.path.join(config_home, "kwinrulesrc")


def _read_kwin_rules(config_file):
    """Parse kwinrulesrc, or return None when it cannot be read safely."""
    config = configparser.ConfigParser(
        interpolation=None, allow_no_value=True, strict=False
    )
    config.optionxform = str
    if os.path.exists(config_file):
        try:
            config.read(config_file)
        except (configparser.Error, OSError):
            return None
    return config


def kwin_rule_installed(config_file: Any = None) -> Any:
    """Return True when our rule section exists and matches our app id."""
    config_file = config_file or get_kwin_rules_config_file()
    if not os.path.isfile(config_file):
        return False
    config = _read_kwin_rules(config_file)
    if config is None:
        return False
    rule_name = get_kwin_rule_name()
    if not config.has_section(rule_name):
        return False
    return config.get(rule_name, "wmclass", fallback=None) == APP_ID


def write_kwin_rule(config_file: Any = None) -> bool:
    """Create or refresh the KWin rule."""
    config_file = config_file or get_kwin_rules_config_file()
    config = _read_kwin_rules(config_file)
    if config is None:
        logger.warning(
            "Could not parse %s; leaving KWin rules untouched.",
            config_file,
        )
        return False

    rule_name = get_kwin_rule_name()
    if not config.has_section("General"):
        config.add_section("General")
    if not config.has_section(rule_name):
        config.add_section(rule_name)

    # Drop dynamic and stale keys the same way the old installer did.
    for option in list(config.options(rule_name)):
        if option.endswith("[$d]"):
            config.remove_option(rule_name, option)
    for option in KWIN_RULE_GEOMETRY_OPTIONS:
        config.remove_option(rule_name, option)

    for key, value in get_kwin_rule_values().items():
        config.set(rule_name, key, value)

    rules = [
        item.strip()
        for item in config.get("General", "rules", fallback="").split(",")
        if item.strip()
    ]
    if rule_name not in rules:
        rules.append(rule_name)
    config.set("General", "rules", ",".join(rules))
    config.set("General", "count", str(len(rules)))

    config_dir = os.path.dirname(config_file)
    if config_dir:
        os.makedirs(config_dir, exist_ok=True)
    try:
        with open(config_file, "w", encoding="utf-8") as handle:
            config.write(handle)
    except OSError as exc:
        logger.warning("Could not write %s (%s).", config_file, exc)
        return False
    return True


def build_kwin_rule_export() -> Any:
    """Return a single KWin ``.kwinrule`` document for manual import.

    The KWin rules KCM export/import format is KConfig without a ``[General]``
    metadata group: every non-metadata group is one rule.
    """
    config = configparser.ConfigParser(
        interpolation=None, allow_no_value=True, strict=False
    )
    config.optionxform = str  # type: ignore[method-assign,assignment]
    rule_name = get_kwin_rule_name()
    config.add_section(rule_name)
    for key, value in get_kwin_rule_values().items():
        config.set(rule_name, key, str(value))
    output = io.StringIO()
    config.write(output)
    return output.getvalue()


def export_kwin_rule(path: Any) -> bool:
    """Write an importable ``.kwinrule`` file to ``path``."""
    content = build_kwin_rule_export()
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
    except OSError as exc:
        logger.warning(
            "Could not write KWin rule export %s (%s).", path, exc
        )
        return False
    return True


def reload_kwin_rules(connection: Any = None) -> None:
    """Ask KWin to reload its rules over D-Bus."""
    try:
        if connection is None:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        return

    try:
        connection.call(
            KWIN_NAME,
            "/KWin",
            KWIN_NAME,
            "reconfigure",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            _kwin_reconfigure_done,
            None,
        )
    except GLib.Error:
        pass


def _kwin_reconfigure_done(connection, result, user_data):
    try:
        connection.call_finish(result)
    except GLib.Error:
        pass


def install_kwin_rule(force: Any = False, connection: Any = None) -> bool:
    """Ensure the KWin rule is present."""
    if not force and kwin_rule_installed():
        return False
    if not write_kwin_rule():
        return False
    reload_kwin_rules(connection)
    return True


def read_kde_options() -> Any:
    """Return (options, model) from KDE's kxkbrc, if present."""
    path = os.path.expanduser("~/.config/kxkbrc")
    parser = configparser.ConfigParser()
    try:
        parser.read(path, encoding="utf-8")
    except (OSError, configparser.Error):
        return (), "pc105"
    if not parser.has_section("Layout"):
        return (), "pc105"
    raw_options = parser.get("Layout", "OptionsList", fallback="")
    options = [
        option.strip()
        for option in raw_options.split(",")
        if option.strip()
    ]
    model = parser.get("Layout", "Model", fallback="") or "pc105"
    return tuple(options), model


# -- KDE monitor resolution / panel backend -------------------------------


def _is_internal_connector(name):
    if not name:
        return False
    lowered = name.lower()
    return any(lowered.startswith(prefix) for prefix in _INTERNAL_CONNECTOR_PREFIXES)


class KdeOutputMap:
    """Map Plasma connector names to GDK monitors using KWin D-Bus data."""

    _SCREEN_HEADER_RE = re.compile(r"\nScreen \d+:\n-+\n")
    _NAME_RE = re.compile(r"^Name:\s*(.+)$", re.MULTILINE)
    _ENABLED_RE = re.compile(r"^Enabled:\s*(\d+)$", re.MULTILINE)
    _GEOMETRY_RE = re.compile(
        r"^Geometry:\s*(-?\d+),(-?\d+),(\d+)x(\d+)$", re.MULTILINE
    )

    def __init__(self, connection: Any = None, display_getter: Any = None) -> None:
        self._outputs: dict[str, Any] = {}
        self._connection: Any  =  connection
        self._display_getter = display_getter or get_display
        self._loaded = False

    def invalidate(self) -> None:
        self._loaded = False

    def _get_connection(self):
        if self._connection is None:
            self._connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return self._connection

    def _fetch_support_information(self):
        try:
            connection = self._get_connection()
            result = connection.call_sync(
                KWIN_NAME,
                "/KWin",
                KWIN_NAME,
                "supportInformation",
                None,
                GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return result.unpack()[0]
        except (GLib.Error, AttributeError, TypeError, IndexError, ValueError):
            return None

    @classmethod
    def parse_support_information(cls, text: Any) -> Any:
        if not text:
            return {}
        blocks = cls._SCREEN_HEADER_RE.split(text)
        outputs = {}
        for block in blocks[1:]:
            name_match = cls._NAME_RE.search(block)
            geometry_match = cls._GEOMETRY_RE.search(block)
            if not name_match or not geometry_match:
                continue
            enabled_match = cls._ENABLED_RE.search(block)
            enabled = True
            if enabled_match is not None:
                enabled = enabled_match.group(1) != "0"
            name = name_match.group(1).strip()
            x, y, width, height = (
                int(geometry_match.group(1)),
                int(geometry_match.group(2)),
                int(geometry_match.group(3)),
                int(geometry_match.group(4)),
            )
            outputs[name] = (x, y, width, height, enabled)
        return outputs

    def refresh(self) -> bool:
        text = self._fetch_support_information()
        if text is None:
            return False
        outputs = self.parse_support_information(text)
        if not outputs:
            return False
        self._outputs = outputs
        self._loaded = True
        return True

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.refresh()

    def connector_for_monitor(self, monitor: Any) -> Any:
        if monitor is None:
            return None
        self.ensure_loaded()
        x, y, width, height = monitor_rect(monitor)
        for name, (ox, oy, _ow, _oh, enabled) in self._outputs.items():
            if not enabled:
                continue
            if abs(ox - x) <= 2 and abs(oy - y) <= 2:
                return name
        return None

    def monitor_for_connector(self, name: Any) -> Any:
        if not name:
            return None
        self.ensure_loaded()
        entry = self._outputs.get(name)
        if entry is None or not entry[4]:
            return None
        return find_monitor_for_rect(self._display_getter(), entry[:4])

    def internal_connector(self) -> Any:
        self.ensure_loaded()
        for name, entry in self._outputs.items():
            if entry[4] and _is_internal_connector(name):
                return name
        return None

    def first_connector(self) -> Any:
        self.ensure_loaded()
        for name, entry in self._outputs.items():
            if entry[4]:
                return name
        return None

    def query_active_output(self) -> Any:
        try:
            connection = self._get_connection()
            result = connection.call_sync(
                KWIN_NAME,
                "/KWin",
                KWIN_NAME,
                "activeOutputName",
                None,
                GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return result.unpack()[0]
        except (GLib.Error, AttributeError, TypeError, IndexError, ValueError):
            return None

    def resolve(self, policy: Any, last_output: Any = None) -> Any:
        display = self._display_getter()
        self.ensure_loaded()
        candidates = []
        if policy == DOCK_MONITOR_BUILT_IN:
            candidates.append(self.internal_connector())
            candidates.append(last_output)
            candidates.append(self.query_active_output())
        elif policy == DOCK_MONITOR_LAST_USED:
            candidates.append(last_output)
            candidates.append(self.internal_connector())
            candidates.append(self.query_active_output())
        else:  # active
            candidates.append(self.query_active_output())
            candidates.append(self.internal_connector())
            candidates.append(last_output)
        candidates.append(self.first_connector())

        for name in candidates:
            monitor = self.monitor_for_connector(name)
            if monitor is not None:
                return monitor, name

        monitor = screen_primary_monitor(display) or first_monitor(display)
        if monitor is not None:
            connector = self.connector_for_monitor(monitor)
            return monitor, connector
        return None, None


class ActiveOutputTracker:
    """Poll KWin's active output without a subprocess."""

    def __init__(self, callback: Any, connection: Any = None) -> None:
        self._callback = callback
        self._connection = connection
        self._source_id = None
        self._pending = False
        self._running = False
        self._last_name = None

    def _get_connection(self):
        if self._connection is None:
            self._connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return self._connection

    def start(self) -> None:
        if self._source_id is not None:
            return
        self._running = True
        self._source_id = GLib.timeout_add(1000, self._tick)
        self._tick()

    def stop(self) -> None:
        self._running = False
        if self._source_id is not None:
            GLib.source_remove(self._source_id)
            self._source_id = None
        self._pending = False

    def _tick(self):
        if not self._running:
            return False
        if not self._pending:
            self._query()
        return True

    def _query(self):
        try:
            connection = self._get_connection()
        except GLib.Error:
            return
        self._pending = True
        try:
            connection.call(
                KWIN_NAME,
                "/KWin",
                KWIN_NAME,
                "activeOutputName",
                None,
                GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
                self._on_result,
                None,
            )
        except GLib.Error:
            self._pending = False

    def _on_result(self, connection, result, user_data):
        self._pending = False
        if not self._running:
            return
        try:
            name = connection.call_finish(result).unpack()[0]
        except (GLib.Error, AttributeError, TypeError, IndexError, ValueError):
            return
        if name and name != self._last_name:
            self._last_name = name
            self._callback(name)


class KdePanelOutputProvider:
    """KWin-backed output resolution and active-output tracking for panels."""

    def __init__(
        self, output_map: Any = None, active_tracker: Any = None
    ) -> None:
        self.output_map = output_map or KdeOutputMap()
        self.active_tracker = (
            active_tracker or ActiveOutputTracker(self._on_active_output)
        )
        self._active_callback = None

    def resolve(self, policy: Any, last_output: Any = None) -> Any:
        return self.output_map.resolve(policy, last_output)

    def refresh(self) -> Any:
        self.output_map.invalidate()
        return self.output_map.refresh()

    def query_active_output(self) -> Any:
        return self.output_map.query_active_output()

    def monitor_for_connector(self, name: Any) -> Any:
        return self.output_map.monitor_for_connector(name)

    def start_active_tracking(self, callback: Any) -> bool:
        self._active_callback = callback
        self.active_tracker.start()
        return True

    def stop_active_tracking(self) -> bool:
        self.active_tracker.stop()
        self._active_callback = None
        return True

    def _on_active_output(self, name):
        monitor = self.output_map.monitor_for_connector(name)
        if monitor is None or self._active_callback is None:
            return
        self._active_callback(monitor, name)


class KdeLayerShellPanelBackend(LayerShellPanelBackend):
    """KDE Plasma Wayland panel: layer-shell protocol plus KWin outputs."""

    name = "kde-layer-shell"

    def __init__(self) -> None:
        provider = KdePanelOutputProvider()
        super().__init__(output_provider=provider)
        self.output_map = provider.output_map
        self.active_tracker = provider.active_tracker

    @property
    def available(self) -> Any:  # type: ignore[override]
        return self._available and is_wayland_session()


# -- KDE backend ----------------------------------------------------------


class KdeDesktopBackend(DesktopBackend):
    """KDE Plasma implementation of the desktop backend."""

    name = "kde"
    capabilities = DesktopCapabilities(
        focus_reporting=True,
        support_install=True,
        support_export=True,
        lockscreen_overlay=True,
        docked_panel=True,
        keyboard_visibility_sync=True,
        backdrop_blur=True,
    )

    def __init__(
        self,
        display_server: Any = None,
        *,
        connection: Any = None,
        connection_factory: Any = None,
        lockscreen_overlay_detector: Any = None,
        input_panel_detector: Any = None,
        panel_backend_factory: Any = None,
    ) -> None:
        super().__init__(display_server=display_server)
        self._connection = connection
        self._connection_factory = connection_factory
        self._lockscreen_overlay_detector = lockscreen_overlay_detector
        self._input_panel_detector = input_panel_detector
        self._panel_backend_factory = panel_backend_factory
        self._screensaver_signal_id = None
        self._kwin_signal_id = None
        self._layout_signal_id = None
        self._layout_signals_active = False
        self._ignore_focus_until = 0
        self._osk_state_cleared = False
        self._input_panel = None
        self._lockscreen_overlay = None
        if is_sandboxed():
            self.capabilities = replace(
                self.capabilities,
                support_install=False,
            )
        if self.display_server.name != "wayland":
            self.capabilities = replace(
                self.capabilities,
                lockscreen_overlay=False,
                docked_panel=bool(
                    self.display_server.capabilities.docked_panel
                ),
                keyboard_visibility_sync=False,
            )

    def _get_connection(self):
        if self._connection is None:
            if self._connection_factory is not None:
                self._connection = self._connection_factory()
            else:
                self._connection = Gio.bus_get_sync(
                    Gio.BusType.SESSION, None
                )
        return self._connection

    def start(self, callbacks: DesktopCallbacks) -> None:
        super().start(callbacks)
        overlay_detector = (
            self._lockscreen_overlay_detector
            or PlasmaLockscreenOverlay.detect
        )
        self._lockscreen_overlay = overlay_detector()
        if (
            self._lockscreen_overlay is None
            and self.capabilities.lockscreen_overlay
        ):
            self.capabilities = replace(
                self.capabilities,
                lockscreen_overlay=False,
                lockscreen_features=frozenset(),
            )
        panel_detector = (
            self._input_panel_detector or PlasmaInputPanel.detect
        )
        self._input_panel = panel_detector()

        try:
            connection = self._get_connection()
        except GLib.Error:
            return
        self._connection = connection

        locked = False
        try:
            result = connection.call_sync(
                SCREENSAVER_NAME,
                SCREENSAVER_PATH,
                SCREENSAVER_NAME,
                "GetActive",
                None,
                GLib.VariantType.new("(b)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            locked = bool(result.unpack()[0])
        except GLib.Error:
            locked = False
        self._notify_screen_locked(locked)
        if not locked:
            self.deactivate_keyboard(ignore=False)

        try:
            self._screensaver_signal_id = connection.signal_subscribe(
                SCREENSAVER_NAME,
                SCREENSAVER_NAME,
                "ActiveChanged",
                SCREENSAVER_PATH,
                None,
                Gio.DBusSignalFlags.NONE,
                self._on_screensaver_active_changed,
                None,
            )
        except GLib.Error:
            self._screensaver_signal_id = None

        try:
            self._kwin_signal_id = connection.signal_subscribe(
                KWIN_NAME,
                KWIN_VIRTUAL_KEYBOARD_INTERFACE,
                "activeChanged",
                KWIN_VIRTUAL_KEYBOARD_PATH,
                None,
                Gio.DBusSignalFlags.NONE,
                self._on_kwin_active_changed,
                None,
            )
        except GLib.Error:
            self._kwin_signal_id = None

        try:
            self._layout_signal_id = connection.signal_subscribe(
                KDE_LAYOUT_BUS_NAME,
                KDE_LAYOUT_INTERFACE,
                "layoutChanged",
                KDE_LAYOUT_PATH,
                None,
                Gio.DBusSignalFlags.NONE,
                self._on_layout_changed_signal,
                None,
            )
        except GLib.Error:
            self._layout_signal_id = None

        self._layout_signals_active = (
            self._layout_signal_id is not None
            and self._dbus_name_has_owner(connection, KDE_LAYOUT_BUS_NAME)
        )

    def shutdown(self) -> None:
        self.clear_keyboard_state_sync()
        if self._input_panel is not None:
            self._input_panel.destroy()
            self._input_panel = None
        connection = self._connection
        if connection is not None:
            if self._screensaver_signal_id is not None:
                connection.signal_unsubscribe(self._screensaver_signal_id)
            if self._kwin_signal_id is not None:
                connection.signal_unsubscribe(self._kwin_signal_id)
            if self._layout_signal_id is not None:
                connection.signal_unsubscribe(self._layout_signal_id)
        self._screensaver_signal_id = None
        self._kwin_signal_id = None
        self._layout_signal_id = None
        self._connection = None
        self._lockscreen_overlay = None
        self._layout_signals_active = False
        super().shutdown()

    def supports_layout_signals(self) -> Any:
        return self._layout_signals_active

    def _notify_focus(self, active):
        callbacks = self.callbacks
        if callbacks is not None and callbacks.on_focus_changed is not None:
            callbacks.on_focus_changed(bool(active))

    def _notify_screen_locked(self, locked):
        callbacks = self.callbacks
        if (
            callbacks is not None
            and callbacks.on_screen_locked_changed is not None
        ):
            callbacks.on_screen_locked_changed(bool(locked))

    def _on_layout_changed_signal(
        self, connection, sender, path, interface, signal, parameters, user_data
    ):
        callbacks = self.callbacks
        if callbacks is not None and callbacks.on_layout_changed is not None:
            callbacks.on_layout_changed()

    def _on_screensaver_active_changed(
        self, connection, sender, path, interface, signal, parameters, user_data
    ):
        self._notify_screen_locked(bool(parameters.unpack()[0]))

    def _on_kwin_active_changed(
        self, connection, sender, path, interface, signal, parameters, user_data
    ):
        if self._ignoring_focus():
            return
        values = parameters.unpack()
        if values:
            self._notify_focus(bool(values[0]))
            return
        # KWin 6.6 emits activeChanged without a payload.
        self._query_kwin_active(self._on_active_property)

    def _query_kwin_active(self, callback):
        connection = self._connection
        if connection is None:
            return
        connection.call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            "org.freedesktop.DBus.Properties",
            "Get",
            GLib.Variant(
                "(ss)", (KWIN_VIRTUAL_KEYBOARD_INTERFACE, "active")
            ),
            GLib.VariantType.new("(v)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            self._on_kwin_active_query_result,
            callback,
        )

    def _on_kwin_active_query_result(self, connection, result, callback):
        active = self._read_active_result(connection, result)
        if active is None:
            return
        callback(active)

    def _on_active_property(self, active):
        if self._ignoring_focus():
            return
        self._notify_focus(active)

    @staticmethod
    def _read_active_result(connection, result):
        try:
            value = connection.call_finish(result).unpack()[0]
        except (GLib.Error, ValueError, IndexError, AttributeError):
            return None
        # PyGObject unwraps a nested variant to its plain value when the
        # reply is unpacked, but older bindings may hand back a GLib.Variant.
        if isinstance(value, GLib.Variant):
            return bool(value.unpack())
        return bool(value)

    def refresh_focus_state(self, callback: Any) -> None:
        if self._connection is None:
            return

        def deliver(active: Any) -> None:
            if self._ignoring_focus():
                return
            callback(active)

        self._query_kwin_active(deliver)

    def _dbus_name_has_owner(self, connection, name):
        try:
            result = connection.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "NameHasOwner",
                GLib.Variant("(s)", (name,)),
                GLib.VariantType.new("(b)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            return bool(result.unpack()[0])
        except GLib.Error:
            return False

    def _ignoring_focus(self):
        return GLib.get_monotonic_time() < self._ignore_focus_until

    def _ignore_focus_for(self, microseconds):
        self._ignore_focus_until = (
            GLib.get_monotonic_time() + microseconds
        )

    def _send_osk_property_message(self, name, value):
        connection = self._connection
        if connection is None:
            return False
        message = Gio.DBusMessage.new_method_call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            "org.freedesktop.DBus.Properties",
            "Set",
        )
        message.set_body(
            GLib.Variant(
                "(ssv)",
                (
                    KWIN_VIRTUAL_KEYBOARD_INTERFACE,
                    name,
                    GLib.Variant("b", value),
                ),
            )
        )
        try:
            connection.send_message(message, Gio.DBusSendMessageFlags.NONE)
            return True
        except GLib.Error:
            return False

    def clear_keyboard_state_sync(self) -> None:
        """Tell KWin that the on-screen keyboard is no longer active.

        Both ``active`` and ``enabled`` are cleared. Messages are only sent
        and flushed to the socket, never awaited: KWin handles
        ``enabled=false`` by terminating this input-method process and waits
        for it to exit before replying.
        """
        if self._osk_state_cleared:
            return
        connection = self._connection
        if connection is None:
            return
        sent = self._send_osk_property_message("active", False)
        sent = self._send_osk_property_message("enabled", False) or sent
        if not sent:
            return
        try:
            connection.flush_sync(None)
        except GLib.Error:
            return
        self._osk_state_cleared = True

    def set_osk_property(self, name: Any, value: Any, ignore: Any = True) -> None:
        connection = self._connection
        if connection is None:
            return
        if ignore and name == "active" and not value:
            self._ignore_focus_for(2_000_000)
        connection.call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            "org.freedesktop.DBus.Properties",
            "Set",
            GLib.Variant(
                "(ssv)",
                (
                    KWIN_VIRTUAL_KEYBOARD_INTERFACE,
                    name,
                    GLib.Variant("b", value),
                ),
            ),
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            self._on_osk_property_done,
            None,
        )

    def _on_osk_property_done(self, connection, result, user_data):
        try:
            connection.call_finish(result)
        except GLib.Error:
            pass

    def deactivate_keyboard(self, ignore: Any = True) -> None:
        self.set_osk_property("active", False, ignore=ignore)

    def force_activate_keyboard(self) -> None:
        connection = self._connection
        if connection is None:
            return
        self._ignore_focus_for(2_000_000)
        connection.call(
            KWIN_NAME,
            KWIN_VIRTUAL_KEYBOARD_PATH,
            KWIN_VIRTUAL_KEYBOARD_INTERFACE,
            "forceActivate",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            self._on_force_activate_done,
            None,
        )

    def _on_force_activate_done(self, connection, result, user_data):
        try:
            connection.call_finish(result)
        except GLib.Error:
            pass

    def set_keyboard_visible(self, visible: Any) -> None:
        if self._input_panel is None:
            return
        if visible:
            self._input_panel.show()
        else:
            self._input_panel.hide()
        self.set_osk_property("active", bool(visible), ignore=False)

    def attach_lockscreen_window(self, window: Any) -> bool:
        if self._lockscreen_overlay is None:
            return False
        self._lockscreen_overlay.attach(window)
        return True

    def install_support_script(self, force: Any = False) -> Any:
        if not self.capabilities.support_install:
            return False
        return install_kwin_rule(force=force, connection=self._connection)

    def export_support_script(self, path: Any) -> Any:
        if not self.capabilities.support_export:
            return False
        return export_kwin_rule(path)

    def get_support_status(self) -> Any:
        if self.capabilities.support_install:
            if kwin_rule_installed():
                return DesktopSupportStatus(
                    "active",
                    "KWin window rule is installed",
                    "Viboard keeps itself above other windows and out of "
                    "the task bar.",
                )
            return DesktopSupportStatus(
                "not-installed",
                "KWin window rule is not installed",
                "Use Install / Repair Desktop Support to create it.",
            )
        if self.capabilities.support_export:
            return DesktopSupportStatus(
                "export-only",
                "KWin window rule must be imported manually",
                "Export it in Settings → System → Desktop support and "
                "import it in Plasma's Window Rules settings.",
            )
        return None

    def get_support_export_info(self) -> Any:
        return SupportExportInfo(
            dialog_title="Export KWin Window Rule",
            default_filename="viboard.kwinrule",
            filter_name="KWin Rules (*.kwinrule)",
            pattern="*.kwinrule",
            help_title="KWin window rule exported",
            help_text=(
                "Saved {filename}.\n\n"
                "Open System Settings → Window Management → Window Rules "
                "(or run kcmshell6 kcm_kwinrules), click Import, select the "
                "saved .kwinrule file, and apply the rule."
            ),
            suffix=".kwinrule",
        )

    def get_sandbox_support_warning(self) -> Any:
        return (
            "KWin window rule is not installed",
            "Viboard is running in a sandbox and cannot install its KWin "
            "window rule automatically. Export it in Settings → System → "
            "Desktop support and import it in Plasma's Window Rules "
            "settings.",
        )

    def detect_layout(self) -> Any:
        layout = None
        variant = ""
        connection = None
        try:
            connection = self._get_connection()
            layouts_result = connection.call_sync(
                KDE_LAYOUT_BUS_NAME,
                KDE_LAYOUT_PATH,
                KDE_LAYOUT_INTERFACE,
                "getLayoutsList",
                None,
                GLib.VariantType.new("(a(sss))"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            layouts = layouts_result.unpack()[0]
            index_result = connection.call_sync(
                KDE_LAYOUT_BUS_NAME,
                KDE_LAYOUT_PATH,
                KDE_LAYOUT_INTERFACE,
                "getLayout",
                None,
                GLib.VariantType.new("(u)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            index = index_result.unpack()[0]
            if 0 <= index < len(layouts):
                layout = layouts[index][0]
                variant = layouts[index][1] if len(layouts[index]) > 1 else ""
        except Exception:
            logger.debug(
                "Could not evaluate KWin layout script", exc_info=True
            )

        if layout is None:
            try:
                connection = self._get_connection()
                result = connection.call_sync(
                    KDE_LAYOUT_BUS_NAME,
                    KDE_LAYOUT_PATH,
                    KDE_LAYOUT_INTERFACE,
                    "getCurrentLayout",
                    None,
                    GLib.VariantType.new("(s)"),
                    Gio.DBusCallFlags.NONE,
                    1000,
                    None,
                )
                layout = result.unpack()[0]
            except Exception:
                logger.debug(
                    "Could not query KDE keyboard layout", exc_info=True
                )

        if layout is None:
            return None
        return layout, variant or ""

    def detect_layout_async(self, callback: Any) -> None:
        try:
            connection = self._get_connection()
        except GLib.Error:
            callback(None)
            return

        connection.call(
            KDE_LAYOUT_BUS_NAME,
            KDE_LAYOUT_PATH,
            KDE_LAYOUT_INTERFACE,
            "getLayoutsList",
            None,
            GLib.VariantType.new("(a(sss))"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, result, _user_data: self._on_layouts_list(
                conn, result, callback
            ),
            None,
        )

    def _on_layouts_list(self, connection, result, callback):
        layouts = None
        try:
            layouts = connection.call_finish(result).unpack()[0]
        except Exception:
            logger.debug("Recovered from error in KdeDesktopBackend._on_layouts_list", exc_info=True)
            layouts = None
        if layouts is None:
            self._detect_current_layout_async(connection, callback)
            return
        connection.call(
            KDE_LAYOUT_BUS_NAME,
            KDE_LAYOUT_PATH,
            KDE_LAYOUT_INTERFACE,
            "getLayout",
            None,
            GLib.VariantType.new("(u)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, res, _user_data: self._on_layout_index(
                conn, res, layouts, callback
            ),
            None,
        )

    def _on_layout_index(self, connection, result, layouts, callback):
        detected = None
        try:
            index = connection.call_finish(result).unpack()[0]
            if 0 <= index < len(layouts):
                entry = layouts[index]
                detected = (
                    entry[0],
                    entry[1] if len(entry) > 1 else "",
                )
        except Exception:
            logger.debug("Recovered from error in KdeDesktopBackend._on_layout_index", exc_info=True)
            detected = None
        if detected is None:
            self._detect_current_layout_async(connection, callback)
            return
        callback(detected)

    def _detect_current_layout_async(self, connection, callback):
        connection.call(
            KDE_LAYOUT_BUS_NAME,
            KDE_LAYOUT_PATH,
            KDE_LAYOUT_INTERFACE,
            "getCurrentLayout",
            None,
            GLib.VariantType.new("(s)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, result, _user_data: self._on_current_layout(
                conn, result, callback
            ),
            None,
        )

    def _on_current_layout(self, connection, result, callback):
        detected = None
        try:
            detected = connection.call_finish(result).unpack()[0]
        except Exception:
            logger.debug("Recovered from error in KdeDesktopBackend._on_current_layout", exc_info=True)
            detected = None
        if detected is None:
            callback(None)
            return
        callback((detected, ""))

    def read_xkb_config(self) -> Any:
        return read_kde_options()

    def create_backdrop_blur(self, window: Any) -> Any:
        if not self.capabilities.backdrop_blur:
            return None
        from .backdrop_kde import create_kde_backdrop_blur

        return create_kde_backdrop_blur(window)

    def create_panel_backend(self) -> Any:
        if self.display_server.name != "wayland":
            return self.display_server.create_panel_backend()
        factory = self._panel_backend_factory or KdeLayerShellPanelBackend
        backend = factory()
        if backend.available:
            return backend
        return NoopPanelBackend(backend.reason)
