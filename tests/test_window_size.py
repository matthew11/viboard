"""Tests for the keyboard window's resizing behaviour."""


def test_window_has_no_fixed_minimum_size(keyboard):
    # The window should let GTK derive its minimum from the child widgets so
    # that the user can shrink it below the default 480x370 size.
    assert keyboard.get_size_request() == (-1, -1)
    assert keyboard.get_resizable()
