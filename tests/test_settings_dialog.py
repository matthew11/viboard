"""Tests for the tabbed settings dialog and its extra controls."""

import pytest

from helpers import pump

from viboard.constants import COLOR_CHOICES
from viboard.gtk import Gtk


def test_settings_dialog_has_the_required_tabs(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    notebook = keyboard.settings_ui.settings_notebook
    assert notebook is not None
    labels = {
        notebook.get_tab_label_text(notebook.get_nth_page(index))
        for index in range(notebook.get_n_pages())
    }
    assert {
        "General",
        "Typing",
        "Layout",
        "Appearance",
        "Header",
        "System",
    } <= labels

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_auto_hide_checkbox_toggles_the_setting(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    check = keyboard.settings_ui.settings_auto_hide_check
    assert check is not None
    assert check.get_active() is True

    check.set_active(False)
    pump()
    assert keyboard.auto_hide_enabled is False
    assert keyboard.config["settings"]["auto_hide_enabled"] is False

    keyboard.auto_hide_enabled = True
    keyboard.settings_ui.sync_display_controls()
    pump()
    assert check.get_active() is True

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_tray_icon_checkbox_controls_the_icon(keyboard, monkeypatch):
    from viboard.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=True
    )
    calls = []
    monkeypatch.setattr(
        keyboard.tray, "create_tray_icon", lambda: calls.append("create")
    )
    monkeypatch.setattr(
        keyboard.tray, "clear_tray_icon", lambda warning=None: calls.append("clear")
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    tray_check = keyboard.settings_ui.settings_tray_icon_check
    start_minimized_check = keyboard.settings_ui.settings_start_minimized_check
    assert tray_check is not None
    assert tray_check.get_active() is True
    assert start_minimized_check is not None
    assert start_minimized_check.get_sensitive() is True

    tray_check.set_active(False)
    pump()
    assert keyboard.tray_icon_enabled is False
    assert calls == ["clear"]
    assert start_minimized_check.get_sensitive() is True

    tray_check.set_active(True)
    pump()
    assert keyboard.tray_icon_enabled is True
    assert calls == ["clear", "create"]
    assert start_minimized_check.get_sensitive() is True

    keyboard.tray.set_tray_icon_enabled(False)
    pump()
    assert tray_check.get_active() is False
    assert calls == ["clear", "create", "clear"]

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_layout_lock_checkbox_syncs_with_tray_state(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    check = keyboard.settings_ui.settings_layout_lock_check
    assert check is not None
    assert check.get_active() is False

    check.set_active(True)
    pump()
    assert keyboard.layout_lock is True

    keyboard.header_ui.set_layout_lock(False)
    pump()
    assert check.get_active() is False

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_opacity_scale_syncs_with_the_header(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    scale = keyboard.settings_ui.settings_opacity_scale
    assert scale is not None

    scale.set_value(0.55)
    pump()

    assert keyboard.header_ui.opacity_scale.get_value() == 0.55
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.appearance["floating"]["opacity"] == "0.55"

    keyboard.header_ui.opacity_scale.set_value(0.70)
    pump()

    assert scale.get_value() == 0.70
    assert keyboard.appearance["floating"]["opacity"] == "0.70"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_display_controls_stay_in_sync(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    altgr_check = keyboard.settings_ui.settings_altgr_values_check
    shifted_combo = keyboard.settings_ui.settings_shifted_values_combo
    assert altgr_check.get_active() is False
    assert shifted_combo.get_active_id() == "off"

    altgr_check.set_active(True)
    shifted_combo.set_active_id("non_letters")
    pump()
    assert keyboard.show_altgr_values is True
    assert keyboard.show_shifted_values == "non_letters"

    keyboard.grid_ui.set_show_altgr_values(False)
    keyboard.grid_ui.set_show_shifted_values("all")
    pump()
    assert altgr_check.get_active() is False
    assert shifted_combo.get_active_id() == "all"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_lockscreen_height_control(keyboard):
    from viboard.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        lockscreen_overlay=True
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    spin = keyboard.settings_ui.settings_lockscreen_height
    assert spin is not None
    assert spin.get_value() == 370

    spin.set_value(450)
    pump()
    assert keyboard.lockscreen_height == 450

    keyboard.set_lockscreen_height(400)
    pump()
    assert spin.get_value() == 400

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_header_controls_are_wired(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    spins = settings_ui.settings_header_height_spins
    assert set(spins) == {"floating", "docked"}
    assert spins["floating"].get_value() == 48
    assert spins["docked"].get_value() == 48

    spins["floating"].set_value(80)
    pump()
    assert header_ui.get_header_height("floating") == 80
    assert header_ui.get_header_height("docked") == 48

    spins["docked"].set_value(120)
    pump()
    assert header_ui.get_header_height("floating") == 80
    assert header_ui.get_header_height("docked") == 120

    header_ui.set_header_height("floating", 64)
    settings_ui.sync_header_controls()
    pump()
    assert spins["floating"].get_value() == 64

    checks = settings_ui.settings_header_show_close_checks
    assert set(checks) == {"floating", "docked"}
    assert checks["floating"].get_active() is True
    assert checks["docked"].get_active() is True

    checks["floating"].set_active(False)
    pump()
    assert header_ui.get_header_show_close("floating") is False
    assert header_ui.header.get_show_close_button() is False
    assert header_ui.get_header_show_close("docked") is True

    header_ui.set_header_show_close("floating", True)
    settings_ui.sync_header_controls()
    pump()
    assert checks["floating"].get_active() is True

    right_list = settings_ui.settings_header_item_lists[
        ("floating", "right")
    ]
    right_list.select_row(right_list.get_children()[0])
    pump()
    width_spin = settings_ui.settings_header_option_controls[
        ("floating", "width")
    ]
    assert isinstance(width_spin, Gtk.SpinButton)
    width_spin.set_value(160)
    pump()
    assert header_ui.get_header_items("floating", "right")[0]["options"] == {
        "width": 160
    }
    assert header_ui.opacity_control.get_property("width-request") == 160

    show_icon_check = settings_ui.settings_header_option_controls[
        ("floating", "show_icon")
    ]
    assert isinstance(show_icon_check, Gtk.CheckButton)
    show_icon_check.set_active(False)
    pump()
    assert header_ui.opacity_icon.get_visible() is False
    assert header_ui.get_header_items("floating", "right")[0]["options"] == {
        "width": 160,
        "show_icon": False,
    }

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_height_spins == {}
    assert settings_ui.settings_header_show_close_checks == {}
    assert settings_ui.settings_header_enabled_checks == {}
    assert settings_ui.settings_header_mode_stack is None
    assert settings_ui.settings_header_mode_switcher is None


def test_settings_header_enabled_checkbox_per_mode(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    checks = settings_ui.settings_header_enabled_checks
    assert set(checks) == {"floating", "docked"}
    assert checks["floating"].get_active() is True
    assert checks["docked"].get_active() is True

    checks["floating"].set_active(False)
    pump()

    assert header_ui.get_header_enabled("floating") is False
    assert keyboard.get_titlebar() is None
    assert header_ui.get_header_enabled("docked") is True
    assert (
        keyboard.config["settings"]["appearance"]["floating"]["header"][
            "enabled"
        ]
        is False
    )

    header_ui.set_header_enabled("floating", True)
    settings_ui.sync_header_controls()
    pump()
    assert checks["floating"].get_active() is True

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_enabled_checks == {}


def test_settings_header_mode_stack_follows_the_active_mode(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    stack = keyboard.settings_ui.settings_header_mode_stack
    switcher = keyboard.settings_ui.settings_header_mode_switcher
    assert stack is not None
    assert switcher is not None
    assert switcher.get_stack() is stack
    assert len(stack.get_children()) == 2
    assert stack.get_visible_child_name() == "floating"

    stack.set_visible_child_name("docked")
    pump()
    assert stack.get_visible_child_name() == "docked"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()

    keyboard.window_mode = "dock_bottom"
    keyboard.settings_ui.open_settings_dialog()
    pump()
    assert (
        keyboard.settings_ui.settings_header_mode_stack.get_visible_child_name()
        == "docked"
    )

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def _header_add_menu_labels(button):
    labels = []
    for item in button.get_popup().get_children():
        if isinstance(item, Gtk.SeparatorMenuItem):
            continue
        if isinstance(item, Gtk.MenuItem):
            labels.append((item.get_label(), item))
    return labels


def test_settings_header_editor_lists_and_edits_items(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    lists = settings_ui.settings_header_item_lists
    assert set(lists) == {
        ("floating", "left"),
        ("floating", "right"),
        ("docked", "left"),
        ("docked", "right"),
    }
    assert len(lists[("floating", "left")].get_children()) == 4
    assert len(lists[("floating", "right")].get_children()) == 2
    assert len(lists[("docked", "left")].get_children()) == 4

    add_button = settings_ui.settings_header_add_buttons[
        ("floating", "right")
    ]
    menu_items = dict(_header_add_menu_labels(add_button))

    assert "Title" not in menu_items
    assert "Separator" in menu_items
    assert "Spacer" in menu_items
    assert menu_items["Layout lock"].get_sensitive() is False
    assert menu_items["Separator"].get_sensitive() is True

    menu_items["Separator"].activate()
    pump()
    right = header_ui.get_header_items("floating", "right")
    assert [item["id"] for item in right] == ["opacity", "menu", "separator"]
    assert (
        len(
            settings_ui.settings_header_item_lists[
                ("floating", "right")
            ].get_children()
        )
        == 3
    )

    settings_ui.on_settings_header_item_up(None, "floating", "right", 2)
    assert [
        item["id"] for item in header_ui.get_header_items(
            "floating", "right"
        )
    ] == ["opacity", "separator", "menu"]

    settings_ui.on_settings_header_item_move_side(
        None, "floating", "right", 1
    )
    assert "separator" in [
        item["id"] for item in header_ui.get_header_items(
            "floating", "left"
        )
    ]
    assert "separator" not in [
        item["id"] for item in header_ui.get_header_items(
            "floating", "right"
        )
    ]

    left_index = [
        item["id"] for item in header_ui.get_header_items("floating", "left")
    ].index("separator")
    settings_ui.on_settings_header_item_remove(
        None, "floating", "left", left_index
    )
    assert "separator" not in [
        item["id"] for item in header_ui.get_header_items(
            "floating", "left"
        )
    ]

    assert [
        item["id"] for item in header_ui.get_header_items("docked", "right")
    ] == ["opacity", "menu"]

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_item_lists == {}
    assert settings_ui.settings_header_add_buttons == {}
    assert settings_ui.settings_header_options_boxes == {}
    assert settings_ui.settings_header_option_controls == {}


def test_settings_appearance_tab_has_mode_stack(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    stack = settings_ui.settings_appearance_mode_stack
    switcher = settings_ui.settings_appearance_mode_switcher
    assert stack is not None
    assert switcher is not None
    assert switcher.get_stack() is stack
    assert len(stack.get_children()) == 2
    assert stack.get_visible_child_name() == "floating"
    assert set(settings_ui.appearance_theme_combos) == {
        "floating",
        "docked",
    }
    assert set(settings_ui.appearance_opacity_adjustments) == {
        "floating",
        "docked",
    }
    assert set(settings_ui.appearance_opacity_scales) == {
        "floating",
        "docked",
    }
    assert set(settings_ui.appearance_altgr_checks) == {
        "floating",
        "docked",
    }
    assert set(settings_ui.appearance_shifted_combos) == {
        "floating",
        "docked",
    }
    assert set(settings_ui.appearance_font_buttons) == {
        "floating",
        "docked",
    }
    assert set(settings_ui.appearance_font_reset_buttons) == {
        "floating",
        "docked",
    }

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.appearance_theme_combos == {}
    assert settings_ui.appearance_opacity_adjustments == {}
    assert settings_ui.appearance_opacity_scales == {}
    assert settings_ui.appearance_altgr_checks == {}
    assert settings_ui.appearance_shifted_combos == {}
    assert settings_ui.appearance_font_buttons == {}
    assert settings_ui.appearance_font_reset_buttons == {}
    assert settings_ui.settings_appearance_mode_stack is None
    assert settings_ui.settings_appearance_mode_switcher is None


def test_settings_appearance_stack_opens_active_mode(keyboard):
    keyboard.window_mode = "dock_bottom"
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    assert (
        settings_ui.settings_appearance_mode_stack.get_visible_child_name()
        == "docked"
    )
    assert (
        settings_ui.settings_header_mode_stack.get_visible_child_name()
        == "docked"
    )

    settings_ui.settings_dialog.destroy()
    pump()


def _select_combo_label(combo, label):
    model = combo.get_model()
    for index in range(len(model)):
        if model[index][0] == label:
            combo.set_active(index)
            return
    raise AssertionError(f"Missing combo item {label!r}")


def test_settings_appearance_controls_edit_modes_independently(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    docked_label, docked_color = COLOR_CHOICES[1]
    _select_combo_label(
        settings_ui.appearance_theme_combos["docked"], docked_label
    )
    pump()

    assert keyboard.style_variant == "onboard"
    assert keyboard.bg_color == "0,0,0"
    assert keyboard.appearance["docked"]["style_variant"] == "enhanced"
    assert keyboard.appearance["docked"]["bg_color"] == docked_color[1]
    assert keyboard.appearance["floating"]["style_variant"] == "onboard"

    settings_ui.appearance_opacity_adjustments["docked"].set_value(0.40)
    pump()
    assert keyboard.theme.opacity == "0.90"
    assert keyboard.appearance["docked"]["opacity"] == "0.40"
    assert settings_ui.appearance_opacity_adjustments[
        "floating"
    ].get_value() == pytest.approx(0.90)

    settings_ui.appearance_altgr_checks["docked"].set_active(True)
    pump()
    assert keyboard.show_altgr_values is False
    assert keyboard.appearance["docked"]["show_altgr_values"] is True

    settings_ui.appearance_shifted_combos["docked"].set_active_id(
        "non_letters"
    )
    pump()
    assert keyboard.show_shifted_values == "off"
    assert keyboard.appearance["docked"]["show_shifted_values"] == (
        "non_letters"
    )

    floating_label, floating_color = COLOR_CHOICES[2]
    _select_combo_label(
        settings_ui.appearance_theme_combos["floating"], floating_label
    )
    pump()
    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == floating_color[1]
    assert keyboard.header_ui.theme_selector.get_label() == floating_label

    settings_ui.appearance_opacity_adjustments["floating"].set_value(0.55)
    pump()
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.header_ui.opacity_adjustment.get_value() == pytest.approx(
        0.55
    )

    settings_ui.appearance_altgr_checks["floating"].set_active(True)
    pump()
    assert keyboard.show_altgr_values is True

    settings_ui.appearance_shifted_combos["floating"].set_active_id("all")
    pump()
    assert keyboard.show_shifted_values == "all"

    settings_ui.settings_dialog.destroy()
    pump()


def test_settings_appearance_font_controls_edit_modes_independently(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    floating_button = settings_ui.appearance_font_buttons["floating"]
    docked_button = settings_ui.appearance_font_buttons["docked"]
    floating_reset = settings_ui.appearance_font_reset_buttons["floating"]
    default_family = settings_ui._font_family_from_button(floating_button)

    floating_button.set_font("DejaVu Serif")
    floating_button.emit("font-set")
    pump()
    assert keyboard.key_font_family == "DejaVu Serif"
    assert keyboard.appearance["floating"]["key_font_family"] == "DejaVu Serif"
    assert keyboard.appearance["docked"]["key_font_family"] == ""
    assert (
        settings_ui._font_family_from_button(floating_button)
        == "DejaVu Serif"
    )

    docked_button.set_font("DejaVu Sans Mono")
    docked_button.emit("font-set")
    pump()
    assert keyboard.key_font_family == "DejaVu Serif"
    assert keyboard.appearance["docked"]["key_font_family"] == (
        "DejaVu Sans Mono"
    )
    assert keyboard.appearance["floating"]["key_font_family"] == "DejaVu Serif"

    floating_reset.clicked()
    pump()
    assert keyboard.key_font_family == ""
    assert keyboard.appearance["floating"]["key_font_family"] == ""
    assert (
        settings_ui._font_family_from_button(floating_button)
        == default_family
    )

    settings_ui.settings_dialog.destroy()
    pump()


def test_settings_gnome_indicator_toggle_requires_extension_support(
    keyboard, monkeypatch
):
    from viboard.desktop import DesktopCapabilities

    calls = []
    monkeypatch.setattr(
        keyboard.desktop,
        "set_shell_indicator_visible",
        lambda visible: calls.append(visible),
        raising=False,
    )
    keyboard.desktop.capabilities = DesktopCapabilities(
        shell_indicator=False
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    check = keyboard.settings_ui.settings_gnome_indicator_check
    assert check is not None
    assert check.get_active() is True
    assert check.get_sensitive() is False

    keyboard.settings_ui.settings_dialog.destroy()
    pump()

    keyboard.desktop.capabilities = DesktopCapabilities(
        shell_indicator=True
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()
    check = keyboard.settings_ui.settings_gnome_indicator_check
    assert check.get_sensitive() is True
    assert "Requires the Viboard GNOME Shell Integration" in (
        check.get_tooltip_text()
    )

    check.set_active(False)
    pump()
    assert keyboard.gnome_indicator_enabled is False
    assert calls == [False]
    assert (
        keyboard.config["settings"]["gnome_indicator_enabled"] is False
    )

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_support_status_shows_backend_state(keyboard):
    from viboard.desktop import (
        DesktopCapabilities,
        DesktopSupportStatus,
    )

    keyboard.desktop.capabilities = DesktopCapabilities(
        support_install=True, support_export=True
    )
    keyboard.desktop.get_support_status = lambda: DesktopSupportStatus(
        "active",
        "GNOME Shell extension v1 is active",
        "GNOME Shell integration is connected.",
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    button = keyboard.settings_ui.support_button
    assert button.get_label() == "Install / Repair Desktop Support"
    assert button.get_sensitive() is True
    status_label = keyboard.settings_ui.support_status_label
    assert "GNOME Shell extension v1 is active" in status_label.get_text()
    assert "connected" in status_label.get_text()

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_sandbox_window_rule_button_exports_rule(
    keyboard, monkeypatch, tmp_path
):
    from viboard import desktop_kde
    from viboard.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        support_export=True
    )
    exported = []
    monkeypatch.setattr(
        keyboard.desktop,
        "export_support_script",
        lambda path: exported.append(path) or desktop_kde.export_kwin_rule(path),
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    button = keyboard.settings_ui.support_button
    assert button.get_label() == "Export Desktop Support…"
    assert button.get_sensitive() is True

    target = tmp_path / "viboard.kwinrule"
    opened_help = []
    monkeypatch.setattr(
        keyboard.settings_ui,
        "choose_support_export_path",
        lambda: str(target),
    )
    monkeypatch.setattr(
        keyboard.settings_ui,
        "show_support_export_help",
        lambda path: opened_help.append(path),
    )

    button.clicked()
    pump()

    assert exported == [str(target)]
    assert opened_help == [str(target)]
    assert target.exists()

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_auto_visibility_master_controls_the_group(
    keyboard, monkeypatch
):
    from viboard.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=True
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    master = keyboard.settings_ui.settings_auto_visibility_check
    show = keyboard.settings_ui.settings_auto_show_check
    hide = keyboard.settings_ui.settings_auto_hide_check
    assert master is not None
    assert master.get_active() is True
    assert show.get_sensitive() is True
    assert hide.get_sensitive() is True

    master.set_active(False)
    pump()

    assert keyboard.auto_visibility_enabled is False
    assert keyboard.config["settings"]["auto_visibility_enabled"] is False
    assert show.get_sensitive() is False
    assert hide.get_sensitive() is False

    keyboard.auto_visibility_enabled = True
    keyboard.settings_ui.sync_display_controls()
    pump()

    assert master.get_active() is True
    assert show.get_sensitive() is True
    assert hide.get_sensitive() is True

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_header_title_controls(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    checks = settings_ui.settings_header_title_checks
    entries = settings_ui.settings_header_title_entries
    assert set(checks) == {"floating", "docked"}
    assert set(entries) == {"floating", "docked"}
    assert checks["floating"].get_active() is True
    assert checks["docked"].get_active() is True
    assert entries["floating"].get_text() == ""
    assert entries["docked"].get_text() == ""

    checks["floating"].set_active(False)
    pump()
    assert header_ui.get_header_title_visible("floating") is False
    assert header_ui.header.get_custom_title() is None
    assert header_ui.get_header_title_visible("docked") is True
    assert (
        keyboard.config["settings"]["appearance"]["floating"]["header"][
            "center"
        ][0]["options"]["show"]
        is False
    )

    entries["floating"].set_text("Home keys")
    pump()
    assert header_ui.get_header_title_text("floating") == "Home keys"
    assert header_ui.header.get_custom_title() is None
    assert (
        keyboard.config["settings"]["appearance"]["floating"]["header"][
            "center"
        ][0]["options"]["text"]
        == "Home keys"
    )

    checks["floating"].set_active(True)
    pump()
    assert header_ui.get_header_title_visible("floating") is True
    assert header_ui.header.get_custom_title() is header_ui.title_label
    assert header_ui.title_label.get_text() == "Home keys"

    header_ui.set_header_title_text("floating", "Outside")
    settings_ui.sync_header_controls()
    pump()
    assert entries["floating"].get_text() == "Outside"
    header_ui.set_header_title_visible("floating", False)
    settings_ui.sync_header_controls()
    pump()
    assert checks["floating"].get_active() is False

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_title_checks == {}
    assert settings_ui.settings_header_title_entries == {}


def test_settings_header_title_markup(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    entries = settings_ui.settings_header_title_entries
    assert entries["floating"].get_text() == ""
    entries["floating"].set_text("<b>Hello</b>")
    pump()

    assert header_ui.get_header_title_text("floating") == "<b>Hello</b>"
    assert header_ui.title_label.get_text() == "Hello"
    attributes = header_ui.title_label.get_attributes()
    assert "weight bold" in attributes.to_string()
    assert (
        keyboard.config["settings"]["appearance"]["floating"]["header"][
            "center"
        ][0]["options"]["text"]
        == "<b>Hello</b>"
    )
    assert header_ui.get_header_title_text("docked") == ""

    header_ui.set_header_title_text("floating", "<i>Outside</i>")
    settings_ui.sync_header_controls()
    pump()
    assert entries["floating"].get_text() == "<i>Outside</i>"
    attributes = header_ui.title_label.get_attributes()
    assert "style italic" in attributes.to_string()

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_title_entries == {}

def test_settings_auto_visibility_explains_why_focus_reporting_is_unavailable(
    keyboard,
):
    from viboard.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=False
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    group = keyboard.settings_ui.settings_auto_visibility_group
    master = keyboard.settings_ui.settings_auto_visibility_check
    show = keyboard.settings_ui.settings_auto_show_check
    hide = keyboard.settings_ui.settings_auto_hide_check
    assert master.get_sensitive() is False
    assert show.get_sensitive() is False
    assert hide.get_sensitive() is False

    for widget in (group, master, show, hide):
        tooltip = widget.get_tooltip_text()
        assert tooltip is not None
        assert "does not report text input focus changes" in tooltip
        assert "KDE Plasma" in tooltip
        assert "manual show/hide still works" in tooltip

    keyboard.settings_ui.settings_dialog.destroy()
    pump()

def test_settings_disabled_controls_explain_unavailability(keyboard):
    from viboard.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities()
    keyboard.panel_mode.panel_backend = type(
        "UnavailablePanelBackend",
        (),
        {"available": False, "reason": "test"},
    )()
    keyboard.settings_ui.open_settings_dialog()
    pump()

    settings_ui = keyboard.settings_ui
    visual_feedback = settings_ui.settings_visual_feedback_check
    assert visual_feedback.get_sensitive() is False
    tooltip = visual_feedback.get_tooltip_text()
    assert "Touch Typing is disabled" in tooltip
    assert "Enable Touch Typing" in tooltip

    lockscreen_height = settings_ui.settings_lockscreen_height
    assert lockscreen_height.get_sensitive() is False
    tooltip = lockscreen_height.get_tooltip_text()
    assert "does not support the lock-screen overlay" in tooltip
    assert "KDE Plasma Wayland" in tooltip

    support_button = settings_ui.support_button
    assert support_button.get_sensitive() is False
    tooltip = support_button.get_tooltip_text()
    assert "Desktop support actions are unavailable" in tooltip
    assert "KDE Plasma" in tooltip
    assert "GNOME Shell extension" in tooltip

    placement = settings_ui.settings_window_mode_combo
    tooltip = placement.get_tooltip_text()
    assert "Docked mode is unavailable" in tooltip
    assert "window will stay floating" in tooltip

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_visual_feedback_tooltip_restores_when_touch_typing_enabled(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    visual_feedback = keyboard.settings_ui.settings_visual_feedback_check
    assert "Touch Typing is disabled" in visual_feedback.get_tooltip_text()

    keyboard.input.gesture_enabled = True
    keyboard.settings_ui.sync_visual_feedback_controls()
    pump()

    assert visual_feedback.get_sensitive() is True
    assert "Requires Touch Typing" in visual_feedback.get_tooltip_text()
    assert "Touch Typing is disabled" not in visual_feedback.get_tooltip_text()

    keyboard.settings_ui.settings_dialog.destroy()
    pump()
