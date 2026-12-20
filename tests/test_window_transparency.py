"""Tests for X11 composited-window transparency setup."""

from viboard.window import VirtualKeyboard


class FakeScreen:
    def __init__(self, composited, visual):
        self.composited = composited
        self.visual = visual

    def is_composited(self):
        return self.composited

    def get_rgba_visual(self):
        return self.visual


class FakeWindow:
    def __init__(self, display_name, composited, visual):
        self.display = type(display_name, (), {})()
        self.screen = FakeScreen(composited, visual)
        self.visual = None
        self.app_paintable = None
        self.composited_x11_transparency = None

    def get_display(self):
        return self.display

    def get_screen(self):
        return self.screen

    def set_visual(self, visual):
        self.visual = visual

    def set_app_paintable(self, value):
        self.app_paintable = value


def test_composited_x11_window_uses_rgba_visual():
    visual = object()
    window = FakeWindow("X11Display", composited=True, visual=visual)

    VirtualKeyboard.setup_composited_transparency(window)

    assert window.visual is visual
    assert window.composited_x11_transparency is True
    # CSD/window backgrounds are painted by GTK CSS; app-paintable would
    # skip the CSS background entirely.
    assert window.app_paintable is None


def test_non_composited_x11_window_keeps_default_visual():
    window = FakeWindow("X11Display", composited=False, visual=object())

    VirtualKeyboard.setup_composited_transparency(window)

    assert window.visual is None
    assert window.app_paintable is None
    assert window.composited_x11_transparency is False


def test_x11_window_without_rgba_visual_keeps_defaults():
    window = FakeWindow("X11Display", composited=True, visual=None)

    VirtualKeyboard.setup_composited_transparency(window)

    assert window.visual is None
    assert window.app_paintable is None
    assert window.composited_x11_transparency is False


def test_wayland_window_does_not_override_visual():
    window = FakeWindow("WaylandDisplay", composited=True, visual=object())

    VirtualKeyboard.setup_composited_transparency(window)

    assert window.visual is None
    assert window.app_paintable is None
    assert window.composited_x11_transparency is False
