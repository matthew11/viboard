"""Shared pytest fixtures for the viboard test suite.

The suite is split into pure-logic tests (layouts, settings parsing) and GUI
tests that build a real :class:`viboard.ui.window.VirtualKeyboard`. Hardware and
desktop integration points (uinput, the tray icon, system language detection,
Hunspell preloading) are replaced with lightweight fakes so the tests run
without root privileges, a physical keyboard or a system tray.
"""

import configparser
import json
import os
import sys

import pytest
from helpers import pump, write_test_language_package

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

DEFAULT_CONFIG = """\
[DEFAULT]
bg_color = 0,0,0
opacity = 0.90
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


def config_data_from_text(config_text=None):
    """Build settings.json data for tests.

    Tests may pass JSON/dict data or the compact INI snippets used by the
    pre-JSON suite. The latter are converted here so the production reader can
    stay JSON-only.
    """
    if config_text is None:
        config_text = DEFAULT_CONFIG
    if isinstance(config_text, dict):
        return config_text
    text = config_text.strip()
    if text.startswith("{"):
        return json.loads(text)

    parser = configparser.ConfigParser()
    parser.read_string(config_text)
    languages = {}
    for section in parser.sections():
        preferences = {}
        for orientation in ("portrait", "landscape"):
            layout_key = parser.get(
                section, f"layout_{orientation}", fallback=None
            )
            if layout_key:
                preferences[orientation] = layout_key
        if preferences:
            languages[section] = {"layout_preferences": preferences}
    return {
        "version": 1,
        "settings": dict(parser.defaults()),
        "languages": languages,
    }


from viboard.input_backends import InputBackend


class FakeInputBackend(InputBackend):
    """Captures the key map applied by the window and swallows key events."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__()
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
    write_test_language_package(config_dir)
    monkeypatch.setenv("HOME", str(home))
    return config_dir


@pytest.fixture
def make_keyboard(isolated_home, gtk, monkeypatch):
    """Factory that builds a VirtualKeyboard with the desktop bits stubbed out."""
    from viboard.keyboard_input import KeyboardInputController
    from viboard.language_detection import LanguageDetectionController
    from viboard.layout_controller import LayoutController
    from viboard.platform.desktop import GenericDesktopBackend
    from viboard.ui import window
    from viboard.ui.suggestion_bar import SuggestionBarController
    from viboard.ui.tray import TrayController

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
    # Keep the default test monitor deterministic; orientation tests override
    # this method explicitly.
    monkeypatch.setattr(
        LayoutController, "get_screen_orientation", lambda self: "portrait"
    )

    created = []

    def _make(config_text=None, **kwargs):
        config_file = isolated_home / "settings.json"
        data = config_data_from_text(config_text)
        config_file.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        kwargs.setdefault("desktop_backend", GenericDesktopBackend())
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


def pytest_collection_modifyitems(config, items):
    """Mark tests that build a real GTK keyboard window."""
    gui_fixtures = {"keyboard", "make_keyboard"}
    for item in items:
        if gui_fixtures.intersection(item.fixturenames):
            item.add_marker(pytest.mark.gui)
