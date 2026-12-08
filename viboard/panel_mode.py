"""Docked-panel mode and always-on-top behavior."""

from .gtk import GLib
from .panel import (
    DOCK_EDGES,
    DOCK_MONITOR_ACTIVE,
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
    create_panel_backend,
)


from .context import ControllerBase


class PanelModeController(ControllerBase):
    """Dock placement, monitor tracking and keep-above handling."""

    def __init__(self, host, panel_backend=None):
        super().__init__(host)
        self.panel_backend = panel_backend
        self.is_docked = False
        self.dock_edge = None
        self.current_output_name = None
        self._active_tracking_started = False
        self._monitors_signal_id = None
        self._dock_warning_shown = False
        self._keep_above_retries = 0
        self._keep_above_timer_id = None

    def place_at_bottom_full_width(self, height=None):
        screen = self.host.get_screen()
        if screen is None or screen.get_n_monitors() < 1:
            return
        monitor = max(0, screen.get_primary_monitor())
        geometry = screen.get_monitor_geometry(monitor)
        workarea = screen.get_monitor_workarea(monitor)
        if geometry.width <= 0 or geometry.height <= 0:
            return

        if height is None:
            height = self.host.lockscreen_height
        height = max(1, min(int(round(height)), workarea.height or geometry.height))
        self.host.width = geometry.width
        self.host.height = height
        self.host.pos_x = geometry.x
        self.host.pos_y = workarea.y + workarea.height - height
        self.host.config_pos_x = self.host.pos_x
        self.host.config_pos_y = self.host.pos_y
        if self.host.lockscreen_mode:
            # The lock screen surface is anchored to the bottom and its height
            # comes from the size request. Without it the window collapses to
            # the GTK-computed minimum when the user has resized the normal
            # window smaller.
            self.host.set_size_request(-1, height)
        self.host.resize(self.host.width, self.host.height)
        self.host.move(self.host.pos_x, self.host.pos_y)

    def setup_panel_mode(self):
        """Attach the normal window to a screen edge when docked mode is set."""
        if self.host.lockscreen_mode:
            return
        if self.panel_backend is None:
            self.panel_backend = create_panel_backend()

        self.is_docked = self.host.window_mode in (
            WINDOW_MODE_DOCK_TOP,
            WINDOW_MODE_DOCK_BOTTOM,
        )
        if not self.is_docked:
            return

        self.dock_edge = DOCK_EDGES.get(self.host.window_mode, "bottom")
        backend = self.panel_backend
        if backend is None or not getattr(backend, "available", False):
            reason = getattr(backend, "reason", None) if backend else None
            self.show_dock_warning(reason)
            self.is_docked = False
            return

        monitor, connector = backend.resolve_monitor(
            self.host.dock_monitor, self.host.dock_last_output
        )
        if not backend.attach(
            self.host, self.dock_edge, self.host.dock_height, monitor
        ):
            self.show_dock_warning(getattr(backend, "reason", None))
            self.is_docked = False
            return

        self.is_docked = True
        self.host.set_size_request(-1, self.host.dock_height)
        self.host.set_resizable(False)
        # gtk-layer-shell surfaces are undecorated, so a HeaderBar installed
        # through set_titlebar() is not drawn. Keep the same header as regular
        # content at the top of the panel instead.
        self.host.header_ui.use_content_header(True)
        if connector:
            self.current_output_name = connector
            if connector != self.host.dock_last_output:
                self.host.dock_last_output = connector
                self.host.settings_io.save_settings()
        self.connect_monitor_tracking()
        self.update_active_tracking()

    def show_dock_warning(self, reason=None):
        if self._dock_warning_shown or self.host.warning_banner is None:
            return
        self._dock_warning_shown = True
        detail = "Using a floating window instead."
        if reason:
            detail = f"{detail} {reason}."
        self.host.warning_banner.show_warning(
            "Docked mode is not available on this desktop",
            detail,
            dismissible=True,
        )

    def connect_monitor_tracking(self):
        if self._monitors_signal_id is not None:
            return
        try:
            screen = self.host.get_screen()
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
            self.host.dock_monitor, self.host.dock_last_output
        )
        if monitor is None:
            return False
        if connector and connector == self.current_output_name:
            return False
        if self.panel_backend.set_monitor(self.host, monitor):
            self.current_output_name = connector
            if connector and connector != self.host.dock_last_output:
                self.host.dock_last_output = connector
                self.host.settings_io.save_settings()
        return False

    def update_active_tracking(self, enabled=True):
        if not self.is_docked or self.panel_backend is None:
            return
        wants_tracking = (
            enabled and self.host.dock_monitor == DOCK_MONITOR_ACTIVE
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
            or self.host.dock_monitor != DOCK_MONITOR_ACTIVE
            or monitor is None
            or not connector
            or connector == self.current_output_name
        ):
            return
        if self.panel_backend is None or not self.panel_backend.set_monitor(
            self.host, monitor
        ):
            return
        self.current_output_name = connector
        if connector != self.host.dock_last_output:
            self.host.dock_last_output = connector
            self.host.settings_io.save_settings()

    def apply_dock_monitor_policy(self):
        if not self.is_docked or self.panel_backend is None:
            return
        monitor, connector = self.panel_backend.resolve_monitor(
            self.host.dock_monitor, self.host.dock_last_output
        )
        if monitor is not None and connector != self.current_output_name:
            if self.panel_backend.set_monitor(self.host, monitor):
                self.current_output_name = connector
                if connector:
                    self.host.dock_last_output = connector
                    self.host.settings_io.save_settings()
        self.update_active_tracking()

    def apply_dock_height(self):
        if not self.is_docked:
            return
        self.host.set_size_request(-1, self.host.dock_height)
        if self.panel_backend is not None:
            self.panel_backend.set_height(self.host, self.host.dock_height)
        self.host.queue_resize()
        self.host.settings_io.save_settings()

    def apply_placement_changes(self, snapshot):
        """Apply placement changes after the settings dialog closed."""
        if snapshot is None:
            return False
        old_mode, old_height, old_monitor = snapshot
        if (
            old_mode == self.host.window_mode
            and old_height == self.host.dock_height
            and old_monitor == self.host.dock_monitor
        ):
            return False
        if self.host.lockscreen_mode:
            return False

        if self.host.window_mode != old_mode:
            application = self.host.get_application()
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
            if self.host.dock_height != old_height:
                self.apply_dock_height()
            if self.host.dock_monitor != old_monitor:
                self.apply_dock_monitor_policy()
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
        self.host.set_keep_above(True)
        self.host.stick()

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
