"""Tests for the reusable warning banner and the input-backend warning."""

import json

import pytest

from viboard import input_backends
from viboard.gtk import Gtk
from viboard.input_backends import (
    InputBackend,
    InputBackendUnavailable,
    NullInputBackend,
    UInputBackend,
)
from viboard.platform.desktop import DesktopCapabilities, GenericDesktopBackend
from viboard.ui.warning_banner import WarningBanner


def test_warning_banner_shows_message_and_detail(gtk):
    banner = WarningBanner()

    banner.show_warning(
        "Key output is disabled",
        detail="Install the backend, then restart.",
        dismissible=False,
    )

    assert banner.is_showing()
    assert "Key output is disabled" in banner.message_label.get_text()
    assert banner.detail_label.get_text() == "Install the backend, then restart."
    assert banner.detail_label.get_visible()
    assert not banner.close_button.get_visible()


def test_dismissible_warning_banner_can_be_closed(gtk):
    banner = WarningBanner()
    banner.show_warning("Something happened", dismissible=True)

    assert banner.close_button.get_visible()

    banner.close_button.emit("clicked")

    assert not banner.is_showing()


def test_non_dismissible_warning_banner_has_no_close_button(gtk):
    banner = WarningBanner()
    banner.show_warning("Key output is disabled", dismissible=False)

    assert not banner.close_button.get_visible()


def test_dismiss_callback_runs_when_the_user_closes_the_banner(gtk):
    banner = WarningBanner()
    calls = []
    banner.show_warning(
        "Something happened",
        dismissible=True,
        on_dismiss=lambda: calls.append("dismissed"),
    )

    banner.close_button.emit("clicked")

    assert not banner.is_showing()
    assert calls == ["dismissed"]


def test_programmatic_hide_does_not_call_the_dismiss_callback(gtk):
    banner = WarningBanner()
    calls = []
    banner.show_warning(
        "Something happened",
        dismissible=True,
        on_dismiss=lambda: calls.append("dismissed"),
    )

    banner.hide_warning()

    assert not banner.is_showing()
    assert calls == []


def test_immediate_hide_removes_the_banner_widget(gtk):
    banner = WarningBanner()
    banner.show_warning("Something happened", dismissible=True)
    assert banner.get_visible()

    banner.hide_warning(immediate=True)

    assert not banner.is_showing()
    assert not banner.get_visible()


def test_window_show_all_does_not_reveal_a_dismissed_banner(gtk):
    window = Gtk.OffscreenWindow()
    banner = WarningBanner()
    window.add(banner)

    banner.show_warning("Something happened", dismissible=True)
    banner.close_button.emit("clicked")

    window.show_all()

    assert not banner.is_showing()
    window.destroy()


def test_disabled_backend_exposes_status():
    backend = NullInputBackend("python-uinput is not installed", hint="Install it")

    assert backend.available is False
    assert backend.status_message == "python-uinput is not installed"
    assert backend.hint == "Install it"


def test_uinput_backend_reports_a_missing_module(monkeypatch):
    monkeypatch.setattr(input_backends, "uinput", None)

    with pytest.raises(InputBackendUnavailable) as info:
        input_backends.UInputBackend()

    assert "python-uinput" in info.value.reason
    assert "apt install" in info.value.hint


def test_keyboard_warns_when_backend_is_disabled(make_keyboard):
    keyboard = make_keyboard(
        backend=NullInputBackend(
            "python-uinput is not installed",
            hint="Install it with: sudo apt install python3-uinput",
        )
    )

    banner = keyboard.warning_banner
    assert banner is not None
    assert banner.is_showing()
    assert "python-uinput is not installed" in banner.message_label.get_text()
    assert "sudo apt install" in banner.detail_label.get_text()
    assert not banner.close_button.get_visible()


def test_keyboard_converts_backend_failure_to_a_warning(make_keyboard, monkeypatch):
    import viboard.ui.window as window_module

    def fail_to_start():
        raise InputBackendUnavailable(
            "python-uinput is not installed",
            "Install it with: sudo apt install python3-uinput",
        )

    monkeypatch.setattr(window_module, "UInputBackend", fail_to_start)
    monkeypatch.setattr(
        window_module, "NullInputBackend", input_backends.NullInputBackend
    )

    keyboard = make_keyboard()

    assert keyboard.input.backend.available is False
    assert keyboard.warning_banner.is_showing()
    assert "python-uinput" in keyboard.warning_banner.message_label.get_text()


def test_keyboard_hides_the_warning_for_a_working_backend(keyboard):
    assert keyboard.warning_banner is not None
    assert not keyboard.warning_banner.is_showing()
    assert not keyboard.sandbox_window_rule_warning.is_showing()


def test_sandbox_window_rule_warning_shows_on_first_launch_once(
    make_keyboard, isolated_home
):
    class SandboxDesktop(GenericDesktopBackend):
        capabilities = DesktopCapabilities(support_export=True)

    keyboard = make_keyboard(desktop_backend=SandboxDesktop())
    banner = keyboard.sandbox_window_rule_warning

    assert banner.is_showing() is True
    assert "Desktop support is not installed" in (
        banner.message_label.get_text()
    )
    assert "Settings → System → Desktop support" in (
        banner.detail_label.get_text()
    )
    assert keyboard.sandbox_kwin_rule_notice_seen is True
    data = json.loads((isolated_home / "settings.json").read_text())
    assert data["settings"]["sandbox_kwin_rule_notice_seen"] is True

    banner.close_button.emit("clicked")
    assert banner.is_showing() is False

    second = make_keyboard(
        (isolated_home / "settings.json").read_text(),
        desktop_backend=SandboxDesktop(),
    )
    assert second.sandbox_window_rule_warning.is_showing() is False


def test_lockscreen_skips_sandbox_window_rule_warning(make_keyboard):
    class SandboxDesktop(GenericDesktopBackend):
        capabilities = DesktopCapabilities(support_export=True)

    keyboard = make_keyboard(
        role="lockscreen", desktop_backend=SandboxDesktop()
    )

    assert keyboard.sandbox_window_rule_warning.is_showing() is False
    assert keyboard.sandbox_kwin_rule_notice_seen is False


def test_keyboard_warns_when_no_key_symbols_are_resolved(make_keyboard, monkeypatch):
    import viboard.layout_controller as layout_module

    monkeypatch.setattr(layout_module, "merge_key_map", lambda config: {})

    keyboard = make_keyboard()

    assert keyboard.warning_banner.is_showing()
    assert "no key symbols" in keyboard.warning_banner.message_label.get_text()
    assert not keyboard.warning_banner.close_button.get_visible()


def test_keyboard_warns_when_it_receives_keyboard_focus(keyboard):
    banner = keyboard.focus_warning_banner
    assert banner is not None
    assert banner.is_showing() is False

    keyboard.on_window_focus_in(keyboard, None)

    assert banner.is_showing() is True
    assert "received keyboard focus" in banner.message_label.get_text()
    detail = banner.detail_label.get_text()
    assert "must never take focus" in detail
    assert "only expected case" in detail
    assert "desktop support" in detail
    assert "Click the text field" not in detail
    assert "empty background area" not in detail
    assert "Settings → System → Desktop support" in detail
    assert banner.close_button.get_visible() is False

    keyboard.on_window_focus_out(keyboard, None)
    assert banner.is_showing() is False

    # A later focus gain shows the warning again.
    keyboard.on_window_focus_in(keyboard, None)
    assert banner.is_showing() is True


def test_input_backends_follow_the_abstract_contract():
    assert issubclass(NullInputBackend, InputBackend)
    assert issubclass(UInputBackend, InputBackend)
    assert issubclass(input_backends.NullInputBackend, InputBackend)

    class IncompleteBackend(InputBackend):
        pass

    with pytest.raises(TypeError):
        IncompleteBackend()
