"""Shared helpers for the GUI test suite."""

import time


def pump():
    """Run pending GTK main-loop iterations so idle callbacks and allocation run."""
    from gi.repository import Gtk

    while Gtk.events_pending():
        Gtk.main_iteration()


def pump_until(predicate, timeout_ms=1000):
    """Pump GTK until ``predicate()`` is true or the timeout expires."""
    from gi.repository import Gtk

    deadline = time.monotonic() + timeout_ms / 1000.0
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration()
        if predicate():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.001)
