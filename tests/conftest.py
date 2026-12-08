"""Shared pytest fixtures for the viboard test suite.

The suite is split into pure-logic tests (layouts, settings parsing) and GUI
tests that build a real :class:`viboard.window.VirtualKeyboard`. Hardware and
desktop integration points (uinput, the tray icon, system language detection,
Hunspell preloading) are replaced with lightweight fakes so the tests run
without root privileges, a physical keyboard or a system tray.
"""

import os
import sys

import pytest

from helpers import pump

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

DEFAULT_CONFIG = """\
[DEFAULT]
bg_color = 0,0,0
opacity = 0.90
text_color = white
style_variant = onboard
text_prediction_enabled = False
start_minimized = False
gesture_enabled = False
gesture_visual_feedback_enabled = False
language = en
auto_layout = False
window_mode = floating
dock_height = 320
dock_monitor = built_in
width = 480
height = 370
pos_x = 0
pos_y = 0
"""


class FakeInputBackend:
    """Captures the key map applied by the window and swallows key events."""

    def __init__(self, *args, **kwargs):
        self.key_map = None
        self.events = []

    def set_key_map(self, key_map):
        self.key_map = key_map

    def emit_key(self, key_event, modifiers=None, **kwargs):
        self.events.append((key_event, dict(modifiers or {})))

    def press(self, *args, **kwargs):
        pass

    def release(self, *args, **kwargs):
        pass


@pytest.fixture(scope="session")
def gtk():
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check([])[0]:
        pytest.skip("no display available for GTK")
    return Gtk


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    """Point HOME at a temporary directory with an empty viboard config dir."""
    home = tmp_path / "home"
    config_dir = home / ".config" / "viboard"
    config_dir.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    return config_dir


@pytest.fixture
def make_keyboard(isolated_home, gtk, monkeypatch):
    """Factory that builds a VirtualKeyboard with the desktop bits stubbed out."""
    from viboard import window
    from viboard.keyboard_input import KeyboardInputController
    from viboard.language_detection import LanguageDetectionController
    from viboard.suggestion_bar import SuggestionBarController
    from viboard.tray import TrayController

    monkeypatch.setattr(window, "UInputBackend", FakeInputBackend)
    monkeypatch.setattr(window, "NullInputBackend", FakeInputBackend)
    monkeypatch.setattr(TrayController, "create_tray_icon", lambda self: None)
    monkeypatch.setattr(
        KeyboardInputController, "enable_gesture_typing", lambda self, **kwargs: None
    )
    monkeypatch.setattr(
        SuggestionBarController, "preload_suggestions", lambda self: False
    )
    monkeypatch.setattr(
        LanguageDetectionController,
        "detect_system_language",
        lambda self: None,
    )

    created = []

    def _make(config_text=None, **kwargs):
        config_file = isolated_home / "settings.conf"
        if config_text is not None:
            config_file.write_text(config_text, encoding="utf-8")
        else:
            config_file.write_text(DEFAULT_CONFIG, encoding="utf-8")
        instance = window.VirtualKeyboard(**kwargs)
        pump()
        created.append(instance)
        return instance

    yield _make

    for instance in created:
        # Transient dialogs are not destroyed together with their parent.
        if instance.settings_ui.settings_dialog is not None:
            instance.settings_ui.settings_dialog.destroy()
        instance.destroy()
        pump()


@pytest.fixture
def keyboard(make_keyboard):
    return make_keyboard()
