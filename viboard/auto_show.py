"""Automatic show/hide of the normal window based on desktop text focus."""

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

    def __init__(self, app):
        self.app = app
        self._show_timer_id = None
        self._hide_timer_id = None
        self._applying = False
        self._popup_open = False
        self._last_popup_closed_at = None
        self._last_own_activity_at = None
        self._popup_watch_id = None

    @property
    def applying(self):
        """True while the controller itself is changing window visibility."""
        return self._applying

    def cancel(self):
        self.cancel_show()
        self.cancel_hide()

    def _focus_reporting_enabled(self):
        desktop = getattr(self.app, "desktop", None)
        return bool(
            desktop is not None
            and desktop.capabilities.focus_reporting
        )

    def _enabled(self):
        window = getattr(self.app, "window", None)
        return bool(getattr(window, "auto_visibility_enabled", True))

    def set_enabled(self, enabled):
        """Apply the automatic-visibility kill switch immediately."""
        if not enabled:
            self.cancel()
            self._stop_popup_watch()
            return
        window = getattr(self.app, "window", None)
        if window is not None and window.get_visible():
            self.set_window_visible(True)

    def set_window_visible(self, visible):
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
                self._popup_open = self._has_open_popup()
                self._popup_watch_id = GLib.timeout_add(
                    POPUP_WATCH_INTERVAL_MS, self._watch_popups
                )
        else:
            self._stop_popup_watch()

    def _stop_popup_watch(self):
        if self._popup_watch_id is not None:
            GLib.source_remove(self._popup_watch_id)
            self._popup_watch_id = None
        self._popup_open = False
        self._last_popup_closed_at = None
        self._last_own_activity_at = None

    def notify_own_activity(self):
        """Note direct interaction with the keyboard's own window.

        Dragging or resizing the window can make a compositor report a
        transient text-focus loss. Treat it like a popup interaction so the
        keyboard does not disappear while the user is moving it.
        """
        self._last_own_activity_at = GLib.get_monotonic_time()
        self.cancel_hide()

    def _watch_popups(self):
        if self._popup_watch_id is None:
            return GLib.SOURCE_REMOVE
        if self._has_open_popup():
            if not self._popup_open:
                self._popup_open = True
            self.cancel_hide()
        elif self._popup_open:
            self._popup_open = False
            self._last_popup_closed_at = GLib.get_monotonic_time()
        return GLib.SOURCE_CONTINUE

    def _in_ui_settle(self):
        return (
            self._last_popup_closed_at is not None
            and GLib.get_monotonic_time() - self._last_popup_closed_at
            < UI_SETTLE_MS * 1000
        )

    def _in_own_activity_settle(self):
        return (
            self._last_own_activity_at is not None
            and GLib.get_monotonic_time() - self._last_own_activity_at
            < OWN_ACTIVITY_SETTLE_MS * 1000
        )

    def cancel_show(self):
        if self._show_timer_id is not None:
            GLib.source_remove(self._show_timer_id)
            self._show_timer_id = None

    def cancel_hide(self):
        if self._hide_timer_id is not None:
            GLib.source_remove(self._hide_timer_id)
            self._hide_timer_id = None

    def handle_active(self, active):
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
            if not getattr(window, "auto_show_on_focus", False):
                self.cancel_show()
                return
            self.cancel_hide()
            if not window.get_visible():
                self._schedule_show()
            return

        self.cancel_show()
        if (
            self._has_open_popup()
            or self._in_ui_settle()
            or self._in_own_activity_settle()
        ):
            # The focus loss was caused by one of the keyboard's own popups
            # or by moving/resizing the keyboard itself, not by the text
            # field. Discard it instead of scheduling a hide.
            self.cancel_hide()
            return
        if self._should_hide(window):
            self._schedule_hide()

    def _should_hide(self, window):
        return bool(getattr(window, "auto_hide_enabled", True))

    def _schedule_show(self):
        self.cancel_show()
        self._show_timer_id = GLib.timeout_add(SHOW_DELAY_MS, self._show_now)

    def _schedule_hide(self):
        self.cancel_hide()
        self._hide_timer_id = GLib.timeout_add(HIDE_DELAY_MS, self._hide_now)

    def _show_now(self):
        self._show_timer_id = None
        window = self.app.window
        if (
            not self._enabled()
            or window is None
            or self.app.screen_locked
            or not getattr(window, "auto_show_on_focus", False)
            or window.get_visible()
        ):
            return GLib.SOURCE_REMOVE
        self._applying = True
        try:
            self.app.show_normal_window(force=True)
        finally:
            self._applying = False
        return GLib.SOURCE_REMOVE

    def _hide_now(self):
        self._hide_timer_id = None
        window = self.app.window
        if not self._enabled() or window is None or self.app.screen_locked:
            return GLib.SOURCE_REMOVE
        if not window.get_visible():
            return GLib.SOURCE_REMOVE
        if not self._should_hide(window):
            return GLib.SOURCE_REMOVE
        if self._has_open_popup():
            # Dropdowns (the layout selector, header menu, settings combos)
            # temporarily take focus away from the text field. Retry until
            # the popup closes; a returning focus cancels this timer.
            self._popup_open = True
            self._schedule_hide()
            return GLib.SOURCE_REMOVE
        if self._in_own_activity_settle():
            # The window is moving/resizing: keep it visible and re-check
            # after the activity settle interval.
            self._schedule_hide()
            return GLib.SOURCE_REMOVE
        if self._in_ui_settle():
            # The KWin deactivation caused by the popup can arrive slightly
            # after the popup has already closed. Keep the keyboard visible
            # until the focus state has settled.
            self._schedule_hide()
            return GLib.SOURCE_REMOVE
        self._applying = True
        try:
            self.app.hide_normal_window_for_focus()
        finally:
            self._applying = False
        return GLib.SOURCE_REMOVE

    def _has_open_popup(self):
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
