"""Docked-panel mode and always-on-top behavior."""

from __future__ import annotations

import logging
from typing import Any

from .context import ControllerBase, PanelHost
from .gtk import GLib
from .platform.panel import (
    DOCK_EDGES,
    DOCK_HEIGHT_DEFAULT,
    DOCK_HEIGHT_MAX,
    DOCK_HEIGHT_MIN,
    DOCK_HEIGHT_STEP,
    DOCK_MONITOR_ACTIVE,
    RESIZE_GUIDE_HEIGHT,
    WINDOW_MODE_DOCK_BOTTOM,
    WINDOW_MODE_DOCK_TOP,
)

logger = logging.getLogger(__name__)


class PanelModeController(ControllerBase[PanelHost]):
    """Dock placement, monitor tracking and keep-above handling."""

    def __init__(self, host, panel_backend=None):
        super().__init__(host)
        self.panel_backend = panel_backend
        self.is_docked = False
        self.manages_window_geometry = False
        self.dock_edge = None
        self.current_output_name = None
        self._active_tracking_started = False
        self._monitors_signal_id = None
        self._dock_warning_shown = False
        self._keep_above_retries = 0
        self._keep_above_timer_id = None
        self._resize_start_height = None
        self._resize_max_height = None
        self._resize_target_height = None
        self._resize_guide = None
        self._pending_commit_id = None
        self._pending_commit_target = None
        self._initial_dock_geometry_pending = False
        self.current_monitor = None

    @property
    def initial_dock_geometry_pending(self) -> bool:
        """Whether the backend-managed initial dock geometry is still due."""
        return self._initial_dock_geometry_pending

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

    def setup_panel_mode(self) -> None:
        """Attach the normal window to a screen edge when docked mode is set."""
        if self.host.lockscreen_mode:
            return
        if self.panel_backend is None:
            self.panel_backend = self.host.desktop.create_panel_backend()

        self.is_docked = self.host.window_mode in (
            WINDOW_MODE_DOCK_TOP,
            WINDOW_MODE_DOCK_BOTTOM,
        )
        if not self.is_docked:
            return

        self.dock_edge = DOCK_EDGES.get(self.host.window_mode, "bottom")
        backend = self.panel_backend
        if backend is None or not backend.available:
            reason = backend.reason if backend else None
            self.show_dock_warning(reason)
            self.is_docked = False
            return

        monitor, connector = backend.resolve_monitor(
            self.host.dock_monitor, self.host.dock_last_output
        )
        if not backend.attach(
            self.host, self.dock_edge, self.host.dock_height, monitor
        ):
            self.show_dock_warning(backend.reason)
            self.is_docked = False
            return

        self.is_docked = True
        self.current_monitor = monitor
        self.host.set_size_request(-1, self.host.dock_height)
        self.manages_window_geometry = bool(
            backend.manages_window_geometry
        )
        self.host.set_resizable(self.manages_window_geometry)
        self._initial_dock_geometry_pending = self.manages_window_geometry
        # gtk-layer-shell surfaces are undecorated, so a HeaderBar installed
        # through set_titlebar() is not drawn. Keep the same header as regular
        # content at the top of the panel instead.
        self.host.header_ui.use_content_header(True)
        self.install_resize_handle()
        if connector:
            self.current_output_name = connector
            if connector != self.host.dock_last_output:
                self.host.dock_last_output = connector
                self.host.settings_io.save_settings()
        self.connect_monitor_tracking()
        self.update_active_tracking()

    def install_resize_handle(self):
        """Place the resize handle on the inner edge of the docked panel."""
        handle = self.host.dock_resize_handle
        content = self.host.get_child()
        if handle is None or content is None:
            return
        handle.set_edge(self.dock_edge)
        parent = handle.get_parent()
        if parent is not None and parent is not content:
            parent.remove(handle)
        if parent is not content:
            content.pack_start(handle, False, False, 0)
        # Bottom-docked panels grow from their top (inner) edge, top-docked
        # panels from their bottom edge. Keep the handle at that edge of the
        # content box, around the header and key grid.
        if self.dock_edge == "bottom":
            content.reorder_child(handle, 0)
        else:
            content.reorder_child(handle, len(content.get_children()) - 1)
        handle.show_all()

    def clamp_dock_height(self, height, max_height=None):
        upper = DOCK_HEIGHT_MAX
        if max_height is not None:
            upper = min(upper, int(round(float(max_height))))
        upper = max(DOCK_HEIGHT_MIN, upper)
        value = int(round(float(height)))
        return max(DOCK_HEIGHT_MIN, min(upper, value))

    def get_dock_monitor_geometry(self):
        monitor = self.current_monitor
        try:
            geometry = monitor.get_geometry() if monitor is not None else None
            if (
                geometry is not None
                and geometry.width > 0
                and geometry.height > 0
            ):
                return geometry
        except (AttributeError, TypeError, ValueError):
            pass
        screen = self.host.get_screen()
        if screen is None:
            return None
        try:
            monitor_index = max(0, screen.get_primary_monitor())
            geometry = screen.get_monitor_geometry(monitor_index)
            if (
                geometry is not None
                and geometry.width > 0
                and geometry.height > 0
            ):
                return geometry
        except (AttributeError, TypeError, ValueError):
            pass
        return None

    def get_dock_height_limit(self):
        """Return the usable height of the monitor the panel is docked to."""
        geometry = self.get_dock_monitor_geometry()
        if geometry is not None and geometry.height > 0:
            return min(DOCK_HEIGHT_MAX, geometry.height)
        return DOCK_HEIGHT_MAX

    def get_resize_guide_margin(self, target_height):
        # The guide is anchored to the same edge as the panel and has
        # exclusive zone 0, so its baseline is the current panel edge after
        # all other exclusive zones.  Shift it by the height difference
        # (negative margin moves towards the opposite edge) and centre the
        # thin strip on the projected edge.
        base_height = self._resize_start_height
        if base_height is None:
            base_height = self.host.dock_height
        delta = int(round(float(target_height) - base_height))
        return delta - RESIZE_GUIDE_HEIGHT // 2

    def ensure_resize_guide(self) -> Any:
        if self._resize_guide is not None:
            return self._resize_guide
        if self.panel_backend is None:
            return None
        try:
            self._resize_guide = self.panel_backend.create_resize_guide(
                self.current_monitor, self.dock_edge
            )
        except Exception:
            logger.debug("Recovered from error in PanelModeController.ensure_resize_guide", exc_info=True)
            self._resize_guide = None
        return self._resize_guide

    def update_resize_guide(self, target_height: int) -> bool:
        guide = self.ensure_resize_guide()
        if guide is None or self.panel_backend is None:
            return False
        margin = self.get_resize_guide_margin(target_height)
        if margin is None:
            return False
        try:
            return bool(
                self.panel_backend.show_resize_guide(
                    guide, margin, self.current_monitor
                )
            )
        except Exception:
            logger.debug("Recovered from error in PanelModeController.update_resize_guide", exc_info=True)
            return False

    def hide_resize_guide(self) -> bool:
        guide = self._resize_guide
        if guide is None or self.panel_backend is None:
            return False
        try:
            return bool(self.panel_backend.hide_resize_guide(guide))
        except Exception:
            logger.debug("Recovered from error in PanelModeController.hide_resize_guide", exc_info=True)
            return False

    def destroy_resize_guide(self) -> bool:
        self._cancel_pending_dock_commit()
        guide = self._resize_guide
        self._resize_guide = None
        if guide is None or self.panel_backend is None:
            return False
        try:
            return bool(
                self.panel_backend.destroy_resize_guide(guide)
            )
        except Exception:
            logger.debug("Recovered from error in PanelModeController.destroy_resize_guide", exc_info=True)
            return False

    def get_dock_resize_start_height(self):
        if self._resize_start_height is not None:
            return self._resize_start_height
        return int(self.host.dock_height)

    def begin_dock_resize(self):
        if not self.is_docked:
            return False
        self.flush_pending_dock_commit()
        max_height = self.get_dock_height_limit()
        start_height = self.clamp_dock_height(
            self.host.dock_height, max_height
        )
        self._resize_start_height = start_height
        self._resize_max_height = max_height
        self._resize_target_height = start_height
        self.update_resize_guide(self._resize_target_height)
        return True

    def preview_dock_resize(self, delta):
        """Compute the snapped, clamped height without resizing the panel."""
        if not self.is_docked or self._resize_start_height is None:
            return None
        raw = self._resize_start_height + float(delta)
        snapped = (
            int(round(raw / float(DOCK_HEIGHT_STEP))) * DOCK_HEIGHT_STEP
        )
        height = self.clamp_dock_height(snapped, self._resize_max_height)
        self._resize_target_height = height
        self.update_resize_guide(height)
        return height

    def _cancel_pending_dock_commit(self):
        if self._pending_commit_id is not None:
            try:
                GLib.source_remove(self._pending_commit_id)
            except (AttributeError, TypeError):
                pass
            self._pending_commit_id = None
        self._pending_commit_target = None

    def flush_pending_dock_commit(self):
        if self._pending_commit_id is None:
            return False
        try:
            GLib.source_remove(self._pending_commit_id)
        except (AttributeError, TypeError):
            pass
        self._pending_commit_id = None
        target = self._pending_commit_target
        self._pending_commit_target = None
        if (
            not self.is_docked
            or target is None
            or target == self.host.dock_height
        ):
            return False
        self.apply_dock_height(target, persist=True)
        return True

    def _apply_pending_dock_commit(self):
        self._pending_commit_id = None
        target = self._pending_commit_target
        self._pending_commit_target = None
        if not self.is_docked or target is None:
            return False
        if target != self.host.dock_height:
            self.apply_dock_height(target, persist=True)
        return False

    def commit_dock_resize(self):
        target = self._resize_target_height
        self._resize_start_height = None
        self._resize_max_height = None
        self._resize_target_height = None
        self.hide_resize_guide()
        if not self.is_docked or target is None:
            return False
        # Apply the new surface size after the gesture release handler has
        # returned.  Resizing/moving the layer surface synchronously inside
        # drag-end can trigger re-entrant pointer leave/enter events when the
        # pointer ends on another window's edge and leave the gesture stuck.
        self._cancel_pending_dock_commit()
        self._pending_commit_target = target
        self._pending_commit_id = GLib.idle_add(
            self._apply_pending_dock_commit
        )
        return True

    def cancel_dock_resize(self):
        had_session = self._resize_start_height is not None
        self._resize_start_height = None
        self._resize_max_height = None
        self._resize_target_height = None
        self.hide_resize_guide()
        return had_session

    def reset_dock_height(self):
        if not self.is_docked:
            return False
        self.flush_pending_dock_commit()
        if self.host.dock_height == DOCK_HEIGHT_DEFAULT:
            return False
        self.apply_dock_height(
            self.clamp_dock_height(DOCK_HEIGHT_DEFAULT)
        )
        return True

    def _sync_settings_dock_height(self):
        spin = getattr(
            self.host.settings_ui, "settings_dock_height", None
        )
        if spin is None:
            return
        if int(spin.get_value()) != self.host.dock_height:
            spin.set_value(self.host.dock_height)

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
            logger.debug(
                "Could not refresh panel outputs", exc_info=True
            )
        monitor, connector = self.panel_backend.resolve_monitor(
            self.host.dock_monitor, self.host.dock_last_output
        )
        if monitor is None:
            return False
        if connector and connector == self.current_output_name:
            if self.panel_backend.set_monitor(self.host, monitor):
                self.current_monitor = monitor
            return False
        if self.panel_backend.set_monitor(self.host, monitor):
            self.current_monitor = monitor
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
        self.current_monitor = monitor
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
                self.current_monitor = monitor
                self.current_output_name = connector
                if connector:
                    self.host.dock_last_output = connector
                    self.host.settings_io.save_settings()
        self.update_active_tracking()

    def get_dock_window_width(self):
        width, _height = self.host.get_size()
        if width > 1:
            return int(width)
        geometry = self.get_dock_monitor_geometry()
        if geometry is not None:
            return int(geometry.width)
        return 0

    def apply_dock_height(self, height=None, persist=True):
        if not self.is_docked:
            return False
        if height is not None:
            height = self.clamp_dock_height(height)
            self.host.dock_height = height
        target_height = self.host.dock_height
        grid_ui = self.host.grid_ui
        prepare = getattr(grid_ui, "prepare_for_window_height", None)
        if prepare is not None:
            prepare(target_height)
        self.host.set_size_request(-1, target_height)
        # A size request only sets a minimum.  On Wayland a mapped window does
        # not shrink when that minimum is lowered, so explicitly resize the
        # GDK window as well.  Without this the panel can grow but never
        # shrink, and the saved height diverges from the visible height.
        # Backends that manage the geometry themselves (the GNOME Shell
        # extension and EWMH X11) already move and resize the whole frame.
        # Sending an extra client-side height-only resize first races with
        # that request and can leave the window at the old top position (a
        # visible gap at the bottom after shrinking).
        gdk_window = self.host.get_window()
        if gdk_window is not None and not self.manages_window_geometry:
            width = self.get_dock_window_width()
            if width > 1:
                gdk_window.resize(width, target_height)
        if self.panel_backend is not None:
            self.panel_backend.set_height(self.host, target_height)
        self.host.queue_resize()
        # A docked height change can race the size-allocate signal on layer
        # shell surfaces; refresh the compositor blur region again after the
        # new allocation has settled.
        GLib.idle_add(self._refresh_backdrop_after_layout)
        self._sync_settings_dock_height()
        if persist:
            self.host.settings_io.save_settings()
        return True

    def _refresh_backdrop_after_layout(self) -> None:
        backdrop = self.host.backdrop_ui
        if backdrop is not None:
            backdrop.refresh()
        return False

    def release_dock(self):
        """Detach the panel before rebuilding or leaving docked mode."""
        was_docked = bool(self.is_docked)
        self._cancel_pending_dock_commit()
        self.cancel_dock_resize()
        self.destroy_resize_guide()
        self.update_active_tracking(False)
        self._active_tracking_started = False
        self._initial_dock_geometry_pending = False
        if was_docked and self.panel_backend is not None:
            try:
                self.panel_backend.close()
            except Exception:
                logger.debug(
                    "Could not close panel backend", exc_info=True
                )
        self.is_docked = False
        self.manages_window_geometry = False
        self.dock_edge = None
        self.current_monitor = None
        self.current_output_name = None
        return was_docked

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
                logger.info(
                    "Window placement changed; restart viboard to apply it."
                )
            return False

        if self.is_docked:
            if self.host.dock_height != old_height:
                self.apply_dock_height()
            if self.host.dock_monitor != old_monitor:
                self.apply_dock_monitor_policy()
        return False

    def _apply_initial_dock_geometry(self):
        if self.is_docked:
            self.apply_dock_height(self.host.dock_height, persist=False)
        return False

    def on_map_keep_above(self, widget, event):
        if self.is_docked:
            self.update_active_tracking()
            if self._initial_dock_geometry_pending:
                self._initial_dock_geometry_pending = False
                GLib.idle_add(self._apply_initial_dock_geometry)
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
