"""Shared pytest fixtures for the viboard test suite.

The suite is split into pure-logic tests (layouts, settings parsing) and GUI
tests that build a real :class:`viboard.ui.window.VirtualKeyboard`. Hardware and
desktop integration points (uinput, the tray icon, system language detection,
Hunspell preloading) are replaced with lightweight fakes so the tests run
without root privileges, a physical keyboard or a system tray.
"""

import json
import os
import sys

import pytest
from helpers import pump, write_test_language_package

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

DEFAULT_CONFIG = {
    "bg_color": "0,0,0",
    "opacity": "0.90",
    "style_variant": "onboard",
    "text_prediction_enabled": False,
    "start_minimized": False,
    "gesture_enabled": False,
    "gesture_visual_feedback_enabled": False,
    "language": "en",
    "auto_layout": False,
    "window_mode": "floating",
    "dock_height": 320,
    "dock_monitor": "built_in",
    "width": 480,
    "height": 370,
    "pos_x": 0,
    "pos_y": 0,
}


def config_data(raw=None):
    """Build settings.json data for tests from a dict or JSON string.

    A flat dict/JSON object is treated as settings values; a full config
    object with ``version``, ``settings`` and ``languages`` is passed through.
    """
    if raw is None:
        return {
            "version": 1,
            "settings": dict(DEFAULT_CONFIG),
            "languages": {},
        }
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, dict):
        raise TypeError("config data must be a dict or JSON object")
    if {"version", "settings", "languages"} <= raw.keys():
        return raw
    return {
        "version": 1,
        "settings": dict(raw),
        "languages": {},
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
def desktop_env(monkeypatch):
    """Isolate desktop/session environment variables for one test."""
    environment = {}
    monkeypatch.setattr(os, "environ", environment)
    return environment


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

    def _make(config=None, **kwargs):
        config_file = isolated_home / "settings.json"
        data = config_data(config)
        config_file.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        kwargs.setdefault("desktop_backend", GenericDesktopBackend())
        original_create_tray_icon = TrayController.create_tray_icon
        monkeypatch.setattr(
            TrayController, "create_tray_icon", lambda self: None
        )
        try:
            instance = window.VirtualKeyboard(**kwargs)
        finally:
            monkeypatch.setattr(
                TrayController,
                "create_tray_icon",
                original_create_tray_icon,
            )
        instance.tray.create_tray_icon = lambda: None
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
