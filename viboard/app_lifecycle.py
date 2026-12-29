"""Testable application lifecycle independent of GApplication.

The lifecycle owns the normal/lockscreen windows, focus and automatic
visibility state, lockscreen transitions, window rebuilds, control actions and
shutdown cleanup.  :class:`viboard.app.ViboardApplication` is a thin
GApplication adapter that delegates runtime behavior to this service.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from .auto_show import AutoShowController
from .gtk import GLib

logger = logging.getLogger(__name__)


class ApplicationLifecycle:
    """Window and focus lifecycle for a running Viboard application."""

    def __init__(
        self,
        desktop: Any,
        window_factory: Callable[..., Any],
        dictionaries: Any = None,
        *,
        quit_app: Callable[[], Any] | None = None,
        auto_show: Any = None,
    ) -> None:
        self.desktop = desktop
        self.window_factory = window_factory
        self.dictionaries = dictionaries
        self._quit_app = quit_app or (lambda: None)
        self.auto_show = (
            auto_show if auto_show is not None else AutoShowController(self)
        )
        self.window: Any = None
        self.lockscreen_window: Any = None
        self.settings_ui: Any = None
        self.panel_backend: Any = None
        self._recreating_window = False
        self._screen_locked = False
        self._normal_visibility_before_lock = False
        self._language_poll_id: int | None = None
        self._startup_active_guard_until = 0
        self._last_configure_signature: tuple[int, int, int, int] | None = None
        self._screen_keyboard_visible = False

    @property
    def screen_locked(self) -> bool:
        return self._screen_locked

    def arm_startup_active_guard(self) -> None:
        if not self._screen_locked:
            self._startup_active_guard_until = (
                GLib.get_monotonic_time() + 1_000_000
            )

    def start_language_poll(self) -> None:
        if self._language_poll_id is None:
            self._language_poll_id = GLib.timeout_add(
                2000, self.poll_language, None
            )

    def poll_language(self, _user_data: Any = None) -> bool:
        if self.window is None:
            return True
        if self.window.auto_layout:
            self.window.language_detector._detect_and_apply_language()
        return True

    def shutdown(
        self, extra_cleanup: Callable[[], None] | None = None
    ) -> None:
        self.auto_show.cancel()
        self.auto_show.set_window_visible(False)
        window = self.window
        if window is not None:
            try:
                window.settings_io.save_settings()
            except Exception:
                logger.warning(
                    "Could not save settings during shutdown",
                    exc_info=True,
                )
        settings_ui = self.settings_ui
        if settings_ui is not None:
            settings_ui.dispose()
        if self.dictionaries is not None:
            self.dictionaries.dispose()
        if extra_cleanup is not None:
            extra_cleanup()
        if self._language_poll_id is not None:
            GLib.source_remove(self._language_poll_id)
            self._language_poll_id = None
        if self.panel_backend is not None:
            try:
                self.panel_backend.stop_active_tracking()
            except Exception:
                logger.debug(
                    "Could not stop panel active tracking", exc_info=True
                )
            try:
                self.panel_backend.close()
            except Exception:
                logger.debug("Could not close panel backend", exc_info=True)
        self.desktop.shutdown()

    def on_layout_changed(self) -> None:
        if self.window is None or not self.window.auto_layout:
            return
        self.window.language_detector._detect_and_apply_language()

    def refresh_panel_backend(self, window: Any) -> None:
        """Swap the panel backend when extension capabilities change."""
        panel_mode = window.panel_mode
        new_backend = self.desktop.create_panel_backend()
        old_backend = panel_mode.panel_backend
        if old_backend is not None and type(old_backend) is type(new_backend):
            self.panel_backend = old_backend
            return
        if panel_mode.is_docked:
            panel_mode.release_dock()
        self.panel_backend = new_backend
        panel_mode.panel_backend = new_backend
        panel_mode.setup_panel_mode()

    def on_capabilities_changed(self) -> None:
        self.auto_show.cancel()
        window = self.window
        if window is None:
            return
        window.header_ui.sync_capability_controls()
        window.settings_ui.sync_capability_controls()
        self.refresh_panel_backend(window)
        self.sync_shell_indicator(window)
        self.desktop.set_keyboard_visible(window.get_visible())
        self.refresh_auto_show()

    def on_focus_changed(self, active: bool) -> None:
        self.apply_focus_active(active)

    def on_screen_keyboard_changed(self, visible: bool) -> None:
        visible = bool(visible)
        if visible == self._screen_keyboard_visible:
            return
        self._screen_keyboard_visible = visible
        if visible:
            self.auto_show.cancel()
            if not self._screen_locked:
                window = self.window
                if window is not None and window.get_visible():
                    self.hide_normal_window_for_focus()
            return
        if not self._screen_locked:
            self.refresh_auto_show()

    def sync_shell_indicator(self, window: Any = None) -> None:
        window = window if window is not None else self.window
        if window is None:
            return
        if not self.desktop.capabilities.shell_indicator:
            return
        try:
            self.desktop.set_shell_indicator_visible(
                bool(window.gnome_indicator_enabled)
            )
        except Exception:
            logger.debug(
                "Could not sync shell indicator visibility", exc_info=True
            )

    def focus_following_enabled(self) -> bool:
        if self._screen_keyboard_visible:
            return False
        if self.window is None:
            return True
        return bool(self.window.auto_visibility_enabled)

    def apply_focus_active(self, active: bool) -> None:
        if self._screen_locked:
            if active:
                self.show_lockscreen_overlay()
            return
        if not self.focus_following_enabled():
            return
        if (
            not active
            and GLib.get_monotonic_time() < self._startup_active_guard_until
        ):
            return
        self.auto_show.handle_active(active)

    def refresh_auto_show(self) -> None:
        """Re-check the desktop focus state after startup or a setting change."""
        self.auto_show.cancel()
        if self._screen_locked or not self.focus_following_enabled():
            return
        if not self.desktop.capabilities.focus_reporting:
            return
        self.desktop.refresh_focus_state(self.on_refreshed_focus)

    def on_refreshed_focus(self, active: bool) -> None:
        if self._screen_locked or not self.focus_following_enabled():
            return
        if active:
            self.auto_show.handle_active(True)

    def _is_current_normal_window(self, window: Any) -> bool:
        return self.window is None or window is self.window

    def on_normal_window_shown(self, window: Any) -> None:
        if not self._is_current_normal_window(window):
            return
        self._last_configure_signature = None
        if not self.auto_show.applying:
            self.auto_show.cancel_hide()

    def on_normal_window_hidden(self, window: Any) -> None:
        if not self._is_current_normal_window(window):
            return
        self._last_configure_signature = None
        if not self.auto_show.applying:
            self.auto_show.cancel_show()

    def on_normal_window_mapped(self, window: Any, event: Any) -> bool:
        if not self._is_current_normal_window(window):
            return False
        self._last_configure_signature = None
        self.auto_show.set_window_visible(True)
        self.desktop.set_keyboard_visible(True)
        return False

    def on_normal_window_unmapped(self, window: Any, event: Any) -> bool:
        if not self._is_current_normal_window(window):
            return False
        self._last_configure_signature = None
        self.auto_show.set_window_visible(False)
        self.desktop.set_keyboard_visible(False)
        return False

    def on_normal_window_configure(self, window: Any, event: Any) -> bool:
        if not self._is_current_normal_window(window):
            return False
        if not window.get_visible() or not window.get_mapped():
            self._last_configure_signature = None
            return False
        signature = (
            window.pos_x,
            window.pos_y,
            window.width,
            window.height,
        )
        previous = self._last_configure_signature
        self._last_configure_signature = signature
        if previous is not None and signature != previous:
            # Moving/resizing our own window is direct user interaction and
            # can transiently clear text focus on some compositors.
            self.auto_show.notify_own_activity()
        return False

    def set_screen_locked(self, locked: bool) -> None:
        locked = bool(locked)
        if self.window is not None:
            self.window.appearance_ui.clear_profile_override()
        if locked == self._screen_locked:
            if locked:
                self.show_lockscreen_overlay()
            return

        self._screen_locked = locked
        if locked:
            self.auto_show.cancel()
            self.desktop.set_keyboard_visible(False)
            if self.window is not None:
                self._normal_visibility_before_lock = self.window.get_visible()
            else:
                self._normal_visibility_before_lock = False
            self.show_lockscreen_overlay()
            return

        self.hide_lockscreen_overlay()
        self.desktop.deactivate_keyboard()
        if self.window is not None:
            if self._normal_visibility_before_lock and not self.window.get_visible():
                self.show_normal_window(force=True)
            elif not self._normal_visibility_before_lock and self.window.get_visible():
                self.window.hide()
            if self.window.get_visible():
                self.desktop.set_keyboard_visible(True)
        self.refresh_auto_show()

    def build_normal_window(
        self, backend: Any = None, keyboard_settings: Any = None
    ) -> Any:
        if self.panel_backend is None:
            self.panel_backend = self.desktop.create_panel_backend()
        window = self.window_factory(
            role="normal",
            backend=backend,
            keyboard_settings=keyboard_settings,
            panel_backend=self.panel_backend,
            dictionaries=self.dictionaries,
            desktop_backend=self.desktop,
            settings_ui=self.settings_ui,
        )
        if self.settings_ui is None:
            self.settings_ui = window.settings_ui
        window.connect("destroy", lambda w: w.settings_io.save_settings())
        window.connect("destroy", self.on_window_destroy)
        window.connect("configure-event", window.on_resize)
        window.connect("configure-event", self.on_normal_window_configure)
        window.connect("show", self.on_normal_window_shown)
        window.connect("hide", self.on_normal_window_hidden)
        window.connect("map-event", self.on_normal_window_mapped)
        window.connect("unmap-event", self.on_normal_window_unmapped)
        self.sync_shell_indicator(window)
        return window

    def get_or_create_normal_window(
        self, backend: Any = None, keyboard_settings: Any = None
    ) -> Any:
        if self.window is None:
            self.window = self.build_normal_window(
                backend=backend,
                keyboard_settings=keyboard_settings,
            )
        return self.window

    def restore_floating_window_geometry(self, window: Any) -> bool:
        """Restore saved floating size and position on a mapped/rebuilt window."""
        if window is None or window.panel_mode.is_docked:
            return False
        changed = False
        if window.width > 0 and window.height > 0:
            window.resize(window.width, window.height)
            changed = True
        position_saved = bool(
            window.position_saved
            or window.config_pos_x
            or window.config_pos_y
        )
        if position_saved:
            window.move(window.config_pos_x, window.config_pos_y)
            changed = True
        return changed

    def ensure_window(self) -> Any:
        window = self.get_or_create_normal_window()
        self.restore_floating_window_geometry(window)
        self.show_normal_window()
        return window

    def show_normal_window(self, force: bool = False) -> None:
        if self._screen_locked:
            return
        window = self.get_or_create_normal_window()
        if window.panel_mode.is_docked:
            window.panel_mode.apply_dock_monitor_policy()
        else:
            # Mapping a hidden top-level window again may let the window
            # manager fall back to stale placement hints (often 0, 0 on
            # GNOME/XWayland). Re-apply the saved floating geometry on every
            # show, not only after a rebuild.
            self.restore_floating_window_geometry(window)
        window.show_all()
        if not window.panel_mode.is_docked:
            window.present()
        window.panel_mode.request_keep_above()
        if not force and window.start_minimized:
            window.hide()
            window.panel_mode.update_active_tracking(False)
        window.tray.update_tray_menu()

    def hide_normal_window_for_focus(self) -> None:
        window = self.window
        if window is None:
            return
        window.hide()
        window.panel_mode.update_active_tracking(False)
        window.tray.update_tray_menu()

    def control_show(self) -> bool:
        if self._screen_locked:
            return False
        window = self.get_or_create_normal_window()
        if not window.get_visible():
            self.show_normal_window(force=True)
        else:
            window.present()
        return bool(window.get_visible())

    def control_hide(self) -> bool:
        window = self.window
        if window is None or not window.get_visible():
            return True
        self.hide_normal_window_for_focus()
        return True

    def control_toggle(self) -> bool:
        window = self.window
        if window is not None and window.get_visible():
            return self.control_hide()
        return self.control_show()

    def control_open_settings(self) -> bool:
        window = self.window
        if window is None:
            window = self.ensure_window()
        window.settings_ui.open_settings_dialog()
        return True

    def control_quit(self) -> bool:
        GLib.idle_add(self.quit_from_control)
        return True

    def quit_from_control(self) -> bool:
        window = self.window
        if window is not None:
            try:
                window.tray.on_tray_quit(None)
                return False
            except Exception:
                logger.debug("Tray quit failed", exc_info=True)
        self._quit_app()
        return False

    def control_visible(self) -> bool:
        window = self.window
        return bool(window is not None and window.get_visible())

    def enable_tray(self) -> None:
        window = self.get_or_create_normal_window()
        if not window.tray_icon_enabled:
            window.tray.set_tray_icon_enabled(True)
        elif window.tray.tray_icon is None:
            window.tray.create_tray_icon()
        window.tray.update_tray_menu()

    def rebuild_normal_window(
        self,
        profile_override: Any = None,
        preview_original_mode: Any = None,
        force_show: bool = False,
    ) -> None:
        """Recreate the normal window so a placement change takes effect.

        ``gtk_layer_init_for_window`` can only be called before a window is
        mapped, so switching between floating and docked mode needs a new
        top-level window. The input backend and the shared settings survive.

        The replacement is built *before* the old window is destroyed so
        window-dependent state never observes a transient moment with no
        normal window.
        """
        old = self.window
        if old is None or old.exiting:
            return
        was_visible = old.get_visible()
        backend = old.input.backend
        keyboard_settings = old.keyboard_settings
        old.settings_io.save_settings()
        old.tray.clear_tray_icon()
        try:
            old.panel_mode.release_dock()
        except Exception:
            logger.debug(
                "Could not release dock on window rebuild", exc_info=True
            )

        window = self.build_normal_window(
            backend=backend,
            keyboard_settings=keyboard_settings,
        )
        if profile_override is not None:
            window.appearance_profile_override = profile_override
            window.appearance_preview_original_mode = preview_original_mode
            window.appearance_ui.apply_active_profile(sync_controls=False)
        self.window = window
        self._recreating_window = True
        try:
            old._suppress_hide_preview_cleanup = True
            old.hide()
            old.destroy()
        finally:
            self._recreating_window = False

        # The old window's destroy handler stopped the tracker shared by the
        # backend; the new window must restart it.
        window.panel_mode._active_tracking_started = False
        window.panel_mode.update_active_tracking()
        self.restore_floating_window_geometry(window)
        settings_ui = self.settings_ui
        if settings_ui is not None and hasattr(settings_ui, "rebind_host"):
            settings_ui.rebind_host(window)
        if (force_show or was_visible) and not self._screen_locked:
            self.show_normal_window(force=True)
        else:
            window.hide()
        window.tray.update_tray_menu()
        self.refresh_auto_show()

    def show_lockscreen_overlay(self) -> None:
        if not self._screen_locked:
            return
        if not self.desktop.capabilities.lockscreen_overlay:
            return
        state_window = self.get_or_create_normal_window()
        if self.lockscreen_window is None:
            self.lockscreen_window = self.window_factory(
                role="lockscreen",
                backend=state_window.input.backend,
                on_lockscreen_close=self.on_lockscreen_close,
                keyboard_settings=state_window.keyboard_settings,
                dictionaries=self.dictionaries,
                desktop_backend=self.desktop,
                settings_ui=self.settings_ui,
            )
            self.lockscreen_window.connect(
                "destroy", self.on_lockscreen_window_destroy
            )
            self.desktop.attach_lockscreen_window(self.lockscreen_window)
        self.lockscreen_window.refresh_settings_ui()
        self.lockscreen_window.panel_mode.place_at_bottom_full_width(
            state_window.lockscreen_height
        )
        self.lockscreen_window.show_all()
        self.desktop.force_activate_keyboard()

    def hide_lockscreen_overlay(self) -> None:
        if self.lockscreen_window is not None:
            self.lockscreen_window.hide()
            self.lockscreen_window.theme.remove_css_provider()

    def on_lockscreen_close(self) -> None:
        if self.window is not None:
            self.window.settings_io.save_settings()
            self.window.exiting = True
            self.window.tray.clear_tray_icon()
            self.window.hide()
        lockscreen_window = self.lockscreen_window
        if lockscreen_window is not None:
            lockscreen_window.exiting = True
        self.hide_lockscreen_overlay()
        GLib.idle_add(self.finish_lockscreen_close, lockscreen_window)

    def finish_lockscreen_close(self, lockscreen_window: Any) -> bool:
        if lockscreen_window is not None:
            lockscreen_window.destroy()
        if self.window is not None:
            self.window.destroy()
        self.desktop.clear_keyboard_state_sync()
        self._quit_app()
        return False

    def on_lockscreen_window_destroy(self, window: Any) -> None:
        if self.lockscreen_window is window:
            self.lockscreen_window = None

    def activate(self) -> None:
        # The first activation honors "Start Minimized"; activating an
        # already-running instance is an explicit request to show the window.
        if self.window is None:
            self.ensure_window()
        else:
            self.show_normal_window(force=True)
        self.refresh_auto_show()

    def on_window_destroy(self, window: Any) -> None:
        if self.window is window:
            self.window = None
        if self._recreating_window:
            return
        self.auto_show.cancel()
        self.auto_show.set_window_visible(False)
        self._quit_app()
