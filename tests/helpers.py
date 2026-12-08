"""Shared helpers for the GUI test suite."""


def pump():
    """Run pending GTK main-loop iterations so idle callbacks and allocation run."""
    from gi.repository import Gtk

    while Gtk.events_pending():
        Gtk.main_iteration()
