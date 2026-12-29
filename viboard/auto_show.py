"""Automatic show/hide of the normal window based on desktop text focus."""
from typing import Any

from .gtk import GLib, Gtk

SHOW_DELAY_MS = 100
HIDE_DELAY_MS = 250
# How long a focus loss keeps being ignored after one of the keyboard's own
# popups (combo dropdown, menu, dialog) closes. The KWin active=false signal
# caused by the popup can be processed after the popup is already gone.
UI_SETTLE_MS = 500
# How long a focus loss keeps being ignored after the user moves or resizes
# the keyboard window itself. Compositors can report a transient focus loss
# while an own window is being grabbed/moved.
OWN_ACTIVITY_SETTLE_MS = 500
POPUP_WATCH_INTERVAL_MS = 100


class AutoShowController:
    """Translate the desktop text-focus state into visibility changes."""

    def __init__(
        self,
        app: Any,
        *,
        show_delay_ms: int = SHOW_DELAY_MS,
        hide_delay_ms: int = HIDE_DELAY_MS,
        clock=None,
        popup_probe=None,
    ) -> None:
        self.app = app
        self.show_delay_ms = int(show_delay_ms)
        self.hide_delay_ms = int(hide_delay_ms)
        self._clock = clock or GLib.get_monotonic_time
        self._popup_probe = popup_probe
        self._show_timer_id = None
        self._hide_timer_id = None
        self._applying = False
        self._popup_open = False
        self._last_popup_closed_at = None
        self._last_own_activity_at = None
        self._popup_watch_id = None

    @property
    def applying(self) -> Any:
        """True while the controller itself is changing window visibility."""
        return self._applying

    @property
    def show_pending(self) -> bool:
        """Whether a delayed automatic show is scheduled."""
        return self._show_timer_id is not None

    @property
    def hide_pending(self) -> bool:
        """Whether a delayed automatic hide is scheduled."""
        return self._hide_timer_id is not None

    @property
    def popup_watcher_active(self) -> bool:
        """Whether the GTK popup watcher timeout is active."""
        return self._popup_watch_id is not None

    @property
    def popup_open(self) -> bool:
        """Whether the controller currently considers one of its popups open."""
        return self._popup_open

    def cancel(self) -> None:
        self.cancel_show()
        self.cancel_hide()

    def _focus_reporting_enabled(self) -> Any:
        desktop = self.app.desktop
        return bool(
            desktop is not None
            and desktop.capabilities.focus_reporting
        )

    def _enabled(self) -> Any:
        window = self.app.window
        return bool(window is None or window.auto_visibility_enabled)

    def set_enabled(self, enabled: Any) -> None:
        """Apply the automatic-visibility kill switch immediately."""
        if not enabled:
            self.cancel()
            self._stop_popup_watch()
            return
        window = self.app.window
        if window is not None and window.get_visible():
            self.set_window_visible(True)

    def set_window_visible(self, visible: Any) -> None:
        """Watch for the keyboard's own popups while it is visible.

        A dropdown/menu takes keyboard focus while it is open, which makes KWin
        report ``active=false``. Watching GTK grabs here keeps that transient
        state from being confused with real text-focus loss. The watcher is
        deliberately generic: every GtkMenu/ComboBox popup and dialog uses a
        GTK grab, so new dropdowns do not need their own wiring.
        """
        if visible:
            if (
                self._popup_watch_id is None
                and self._enabled()
                and self._focus_reporting_enabled()
            ):
                self._popup_open = self.has_open_popup()
                self._popup_watch_id = GLib.timeout_add(
                    POPUP_WATCH_INTERVAL_MS, self.refresh_popup_state
                )
        else:
            self._stop_popup_watch()

    def _stop_popup_watch(self) -> None:
        if self._popup_watch_id is not None:
            GLib.source_remove(self._popup_watch_id)
            self._popup_watch_id = None
        self._popup_open = False
        self._last_popup_closed_at = None
        self._last_own_activity_at = None

    def notify_own_activity(self) -> None:
        """Note direct interaction with the keyboard's own window.

        Dragging or resizing the window can make a compositor report a
        transient text-focus loss. Treat it like a popup interaction so the
        keyboard does not disappear while the user is moving it.
        """
        self._last_own_activity_at = self._clock()
        self.cancel_hide()

    def refresh_popup_state(self) -> Any:
        """Poll the current popup state and update timers/settle tracking."""
        if self._popup_watch_id is None:
            return GLib.SOURCE_REMOVE
        if self.has_open_popup():
            if not self._popup_open:
                self._popup_open = True
            self.cancel_hide()
        elif self._popup_open:
            self._popup_open = False
            self._last_popup_closed_at = self._clock()
        return GLib.SOURCE_CONTINUE

    def in_ui_settle(self) -> bool:
        """Whether a recently closed popup still suppresses focus-loss hides."""
        return (
            self._last_popup_closed_at is not None
            and self._clock() - self._last_popup_closed_at
            < UI_SETTLE_MS * 1000
        )

    def in_own_activity_settle(self) -> bool:
        """Whether recent own-window movement still suppresses focus-loss hides."""
        return (
            self._last_own_activity_at is not None
            and self._clock() - self._last_own_activity_at
            < OWN_ACTIVITY_SETTLE_MS * 1000
        )

    def cancel_show(self) -> None:
        if self._show_timer_id is not None:
            GLib.source_remove(self._show_timer_id)
            self._show_timer_id = None

    def cancel_hide(self) -> None:
        if self._hide_timer_id is not None:
            GLib.source_remove(self._hide_timer_id)
            self._hide_timer_id = None

    def handle_active(self, active: Any) -> None:
        if not self._enabled():
            self.cancel()
            return
        if not self._focus_reporting_enabled() or self.app.screen_locked:
            self.cancel()
            return

        window = self.app.window
        if window is None:
            return

        if active:
            if not window.auto_show_on_focus:
                self.cancel_show()
                return
            self.cancel_hide()
            if not window.get_visible():
                self._schedule_show()
            return

        self.cancel_show()
        if (
            self.has_open_popup()
            or self.in_ui_settle()
            or self.in_own_activity_settle()
        ):
            # The focus loss was caused by one of the keyboard's own popups
            # or by moving/resizing the keyboard itself, not by the text
            # field. Discard it instead of scheduling a hide.
            self.cancel_hide()
            return
        if self._should_hide(window):
            self._schedule_hide()

    def _should_hide(self, window: Any) -> Any:
        return bool(window.auto_hide_enabled)

    def _schedule_show(self) -> None:
        self.cancel_show()
        self._show_timer_id = GLib.timeout_add(self.show_delay_ms, self.show_now)

    def _schedule_hide(self) -> None:
        self.cancel_hide()
        self._hide_timer_id = GLib.timeout_add(self.hide_delay_ms, self.hide_now)

    def show_now(self) -> Any:
        """Run the scheduled show if still appropriate."""
        self._show_timer_id = None
        window = self.app.window
        if (
            not self._enabled()
            or window is None
            or self.app.screen_locked
            or not window.auto_show_on_focus
            or window.get_visible()
        ):
            return GLib.SOURCE_REMOVE
        self._applying = True
        try:
            self.app.show_normal_window(force=True)
        finally:
            self._applying = False
        return GLib.SOURCE_REMOVE

    def hide_now(self) -> Any:
        """Run the scheduled hide if still appropriate."""
        self._hide_timer_id = None
        window = self.app.window
        if not self._enabled() or window is None or self.app.screen_locked:
            return GLib.SOURCE_REMOVE
        if not window.get_visible():
            return GLib.SOURCE_REMOVE
        if not self._should_hide(window):
            return GLib.SOURCE_REMOVE
        if self.has_open_popup():
            # Dropdowns (the layout selector, header menu, settings combos)
            # temporarily take focus away from the text field. Retry until
            # the popup closes; a returning focus cancels this timer.
            self._popup_open = True
            self._schedule_hide()
            return GLib.SOURCE_REMOVE
        if self.in_own_activity_settle() or self.in_ui_settle():
            # The window is moving/resizing or a popup just closed: keep the
            # keyboard visible and re-check after the settle interval.
            self._schedule_hide()
            return GLib.SOURCE_REMOVE
        self._applying = True
        try:
            self.app.hide_normal_window_for_focus()
        finally:
            self._applying = False
        return GLib.SOURCE_REMOVE

    def has_open_popup(self) -> bool:
        """Return whether a GTK grab or visible menu/dialog counts as a popup."""
        if self._popup_probe is not None:
            return bool(self._popup_probe())
        grab = Gtk.grab_get_current()
        if isinstance(grab, (Gtk.MenuShell, Gtk.Popover, Gtk.Dialog)):
            return True
        window = self.app.window
        for toplevel in Gtk.Window.list_toplevels():
            if toplevel is window or not toplevel.get_visible():
                continue
            if isinstance(toplevel, (Gtk.Menu, Gtk.Dialog)):
                return True
        return False
