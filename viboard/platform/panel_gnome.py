"""GNOME Shell extension backed docked-panel implementation."""

from __future__ import annotations

import logging
from types import SimpleNamespace

from ..gtk import Gdk, GLib
from .panel import (
    DOCK_MONITOR_BUILT_IN,
    DOCK_MONITOR_LAST_USED,
    RESIZE_GUIDE_HEIGHT,
    PanelBackend,
)

logger = logging.getLogger(__name__)

_BOUNDARY_ERRORS = (
    GLib.Error,
    OSError,
    RuntimeError,
    ValueError,
    TypeError,
    AttributeError,
    KeyError,
    IndexError,
)


_INTERNAL_CONNECTOR_PREFIXES = ("edp", "lvds", "dsi")


def _is_internal_connector(name):
    if not name:
        return False
    lowered = str(name).lower()
    return any(
        lowered.startswith(prefix)
        for prefix in _INTERNAL_CONNECTOR_PREFIXES
    )


class GnomeShellMonitor:
    """Monitor descriptor created from GNOME Shell monitor information."""

    def __init__(self, data):
        self.data = dict(data)
        self.index = int(data.get("index", 0))
        self.connector = str(data.get("connector") or "")
        self.label = str(data.get("label") or self.connector)
        self.builtin = bool(data.get("builtin")) or (
            _is_internal_connector(self.connector)
        )
        self.primary = bool(data.get("primary"))
        self.scale = data.get("scale", 1)
        self._geometry = SimpleNamespace(
            x=int(data.get("x", 0)),
            y=int(data.get("y", 0)),
            width=int(data.get("width", 0)),
            height=int(data.get("height", 0)),
        )
        workarea = data.get("workarea")
        if isinstance(workarea, dict):
            self.workarea = SimpleNamespace(
                x=int(workarea.get("x", self._geometry.x)),
                y=int(workarea.get("y", self._geometry.y)),
                width=int(workarea.get("width", self._geometry.width)),
                height=int(
                    workarea.get("height", self._geometry.height)
                ),
            )
        else:
            self.workarea = SimpleNamespace(
                x=self._geometry.x,
                y=self._geometry.y,
                width=self._geometry.width,
                height=self._geometry.height,
            )

    def get_geometry(self):
        return self._geometry


class GnomeShellResizeGuide:
    """Handle for the extension-owned resize guide actor."""

    def __init__(self, backend, edge, monitor):
        self.backend = backend
        self.edge = edge
        self.monitor = monitor
        self.visible = False


class GnomeShellPanelBackend(PanelBackend):
    """Docked panel implemented through the Viboard GNOME Shell extension."""

    name = "gnome-shell"
    # The extension owns positioning and the workspace strut; the window
    # remains resizable so the extension's geometry requests are honored.
    manages_window_geometry = True

    def __init__(self, bridge):
        self.bridge = bridge
        self.reason = None
        self._monitors = []
        self._monitors_loaded = False
        self._window = None
        self._edge = "bottom"
        self._height = 320
        self._monitor = None
        self._active_callback = None
        self._active_listening = False
        self._monitors_listening = False
        self._guides = []

    @property
    def available(self):
        bridge = self.bridge
        if bridge is None or not bridge.available:
            self.reason = (
                "the Viboard GNOME Shell extension is not active"
            )
            return False
        if "panel_docking" not in bridge.capabilities:
            self.reason = (
                "the installed GNOME Shell extension does not support "
                "docking; update the extension and log out and back in"
            )
            return False
        self.reason = None
        return True

    def _load_monitors(self, refresh=False):
        if self._monitors_loaded and not refresh:
            return self._monitors
        try:
            data = self.bridge.get_monitors()
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in GnomeShellPanelBackend._load_monitors", exc_info=True)
            data = None
        if isinstance(data, list):
            monitors = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                monitor = GnomeShellMonitor(item)
                if monitor.connector:
                    monitors.append(monitor)
            if monitors:
                self._monitors = monitors
                self._monitors_loaded = True
        return self._monitors

    def _monitor_for_connector(self, connector, refresh=True):
        monitors = self._load_monitors()
        if connector:
            for monitor in monitors:
                if monitor.connector == connector:
                    return monitor
            if refresh:
                monitors = self._load_monitors(refresh=True)
                for monitor in monitors:
                    if monitor.connector == connector:
                        return monitor
        primary = next(
            (monitor for monitor in monitors if monitor.primary), None
        )
        if primary is not None:
            return primary
        return monitors[0] if monitors else None

    def query_active_output(self):
        if not self.available:
            return None
        try:
            connector = self.bridge.get_active_monitor()
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in GnomeShellPanelBackend.query_active_output", exc_info=True)
            connector = None
        if connector and self._monitor_for_connector(connector) is not None:
            return connector
        return None

    def resolve_monitor(self, policy, last_output=None):
        if not self.available:
            return None, None
        monitors = self._load_monitors(refresh=False)
        if not monitors:
            monitors = self._load_monitors(refresh=True)
        if not monitors:
            self.reason = "no GNOME Shell monitor information is available"
            return None, None
        active = self.query_active_output()
        builtin = next(
            (
                monitor.connector
                for monitor in monitors
                if monitor.builtin or _is_internal_connector(monitor.connector)
            ),
            None,
        )
        first = monitors[0].connector
        candidates = []
        if policy == DOCK_MONITOR_BUILT_IN:
            candidates.extend([builtin, last_output, active])
        elif policy == DOCK_MONITOR_LAST_USED:
            candidates.extend([last_output, builtin, active])
        else:
            candidates.extend([active, builtin, last_output])
        candidates.append(first)
        for connector in candidates:
            if not connector:
                continue
            monitor = self._monitor_for_connector(connector)
            if monitor is not None and monitor.connector == connector:
                return monitor, connector
        return monitors[0], monitors[0].connector

    def refresh_outputs(self):
        self._monitors_loaded = False
        return bool(self._load_monitors(refresh=True))

    def monitor_for_connector(self, name):
        return self._monitor_for_connector(name)

    def start_active_tracking(self, callback):
        if not self.available:
            return False
        self._active_callback = callback
        if not self._active_listening:
            self.bridge.add_active_monitor_listener(
                self._on_active_monitor_changed
            )
            self._active_listening = True
        connector = self.query_active_output()
        if connector and callback is not None:
            monitor = self._monitor_for_connector(connector)
            if monitor is not None:
                callback(monitor, connector)
        return True

    def stop_active_tracking(self):
        if self._active_listening and self.bridge is not None:
            try:
                self.bridge.remove_active_monitor_listener(
                    self._on_active_monitor_changed
                )
            except _BOUNDARY_ERRORS:
                logger.debug(
                    "Could not remove active monitor listener", exc_info=True
                )
        self._active_listening = False
        self._active_callback = None
        return True

    def _start_monitor_tracking(self):
        if self._monitors_listening or self.bridge is None:
            return
        self.bridge.add_monitors_changed_listener(
            self._on_monitors_changed
        )
        self._monitors_listening = True

    def _stop_monitor_tracking(self):
        if not self._monitors_listening or self.bridge is None:
            return
        try:
            self.bridge.remove_monitors_changed_listener(
                self._on_monitors_changed
            )
        except _BOUNDARY_ERRORS:
            logger.debug(
                "Could not remove monitor change listener", exc_info=True
            )
        self._monitors_listening = False

    def _on_active_monitor_changed(self, connector):
        callback = self._active_callback
        if callback is None or not connector:
            return
        monitor = self._monitor_for_connector(connector)
        if monitor is not None:
            callback(monitor, connector)

    def _on_monitors_changed(self):
        self._monitors_loaded = False
        window = self._window
        try:
            panel_mode = window.panel_mode if window is not None else None
        except AttributeError:
            panel_mode = None
        if (
            panel_mode is not None
            and panel_mode.panel_backend is self
            and panel_mode.is_docked
        ):
            panel_mode.on_monitors_changed()
            return
        self._load_monitors(refresh=True)

    def attach(self, window, edge, height, monitor=None):
        if not self.available:
            return False
        self._load_monitors(refresh=False)
        edge = edge if edge in ("top", "bottom") else "bottom"
        try:
            height = max(1, int(round(float(height))))
        except (TypeError, ValueError):
            height = 320
        if monitor is None:
            monitor, _connector = self.resolve_monitor(
                DOCK_MONITOR_BUILT_IN, None
            )
        if monitor is None:
            self.reason = "no monitor is available for docking"
            return False
        connector = monitor.connector
        try:
            ok = self.bridge.set_docked(edge, height, connector)
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in GnomeShellPanelBackend.attach", exc_info=True)
            ok = False
        if not ok:
            self.reason = (
                "could not configure the docked panel in the GNOME Shell "
                "extension"
            )
            return False
        self._window = window
        self._edge = edge
        self._height = height
        self._monitor = monitor
        try:
            window.set_decorated(False)
            window.set_type_hint(Gdk.WindowTypeHint.DOCK)
            window.set_keep_above(True)
            window.set_skip_taskbar_hint(True)
            window.set_skip_pager_hint(True)
            window.stick()
        except _BOUNDARY_ERRORS:
            logger.debug(
                "Could not configure GNOME panel window hints", exc_info=True
            )
        self._start_monitor_tracking()
        return True

    def set_monitor(self, window, monitor):
        if window is not self._window or monitor is None:
            return False
        connector = monitor.connector
        try:
            ok = self.bridge.set_docked(
                self._edge, self._height, connector
            )
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in GnomeShellPanelBackend.set_monitor", exc_info=True)
            ok = False
        if ok:
            self._monitor = monitor
        return ok

    def set_height(self, window, height):
        if window is not self._window:
            return False
        try:
            value = max(1, int(round(float(height))))
        except (TypeError, ValueError):
            return False
        connector = self._monitor.connector
        try:
            ok = self.bridge.set_docked(self._edge, value, connector)
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in GnomeShellPanelBackend.set_height", exc_info=True)
            ok = False
        if ok:
            self._height = value
        return ok

    def create_resize_guide(self, monitor=None, edge="bottom"):
        if not self.available:
            return None
        guide = GnomeShellResizeGuide(
            self,
            edge if edge in ("top", "bottom") else self._edge,
            monitor or self._monitor,
        )
        self._guides.append(guide)
        return guide

    def show_resize_guide(self, guide, margin_top, monitor=None):
        if guide is None or not self.available:
            return False
        monitor = monitor or guide.monitor or self._monitor
        if monitor is None:
            return False
        try:
            delta = int(round(float(margin_top))) + RESIZE_GUIDE_HEIGHT // 2
        except (TypeError, ValueError):
            return False
        target_height = int(round(float(self._height) + delta))
        workarea = monitor.workarea
        if workarea is not None and workarea.height > 0:
            target_height = max(1, min(target_height, workarea.height))
        connector = monitor.connector
        edge = guide.edge or self._edge
        try:
            ok = self.bridge.show_resize_guide(
                edge, target_height, connector
            )
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in GnomeShellPanelBackend.show_resize_guide", exc_info=True)
            ok = False
        guide.visible = bool(ok)
        return bool(ok)

    def hide_resize_guide(self, guide):
        if guide is None:
            return False
        guide.visible = False
        if not self.available:
            return False
        try:
            return bool(self.bridge.hide_resize_guide())
        except _BOUNDARY_ERRORS:
            logger.debug("Recovered from error in GnomeShellPanelBackend.hide_resize_guide", exc_info=True)
            return False

    def destroy_resize_guide(self, guide):
        ok = self.hide_resize_guide(guide)
        if guide in self._guides:
            self._guides.remove(guide)
        return ok

    def close(self):
        self.stop_active_tracking()
        self._stop_monitor_tracking()
        for guide in list(self._guides):
            self.hide_resize_guide(guide)
        self._guides = []
        if self.bridge is not None and self.bridge.available:
            try:
                self.bridge.clear_docked()
            except _BOUNDARY_ERRORS:
                logger.debug(
                    "Could not clear GNOME docked state", exc_info=True
                )
        self._window = None
        self._monitor = None
        self._monitors = []
        self._monitors_loaded = False
