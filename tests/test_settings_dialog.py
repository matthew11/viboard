"""Tests for the tabbed settings dialog and its extra controls."""

from helpers import pump


def test_settings_dialog_has_five_tabs(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    notebook = keyboard.settings_ui.settings_notebook
    assert notebook is not None
    assert notebook.get_n_pages() == 5
    labels = [
        notebook.get_tab_label_text(notebook.get_nth_page(index))
        for index in range(notebook.get_n_pages())
    ]
    assert labels == ["General", "Typing", "Layout", "Appearance", "System"]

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


def test_theme_combobox_has_no_placeholder(keyboard):
    from viboard.constants import COLOR_CHOICES

    keyboard.settings_ui.open_settings_dialog()
    pump()

    combo = keyboard.settings_ui.color_combobox
    assert combo is not None
    model = combo.get_model()
    labels = [model[index][0] for index in range(len(model))]
    assert "Change Background" not in labels
    assert labels == [label for label, _color in COLOR_CHOICES]
    assert combo.get_active_text() == "Onboard Droid Theme"

    combo.set_active(1)
    pump()
    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == COLOR_CHOICES[1][1][1]

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_opacity_scale_shares_the_header_adjustment(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    scale = keyboard.settings_ui.settings_opacity_scale
    assert scale is not None
    assert scale.get_adjustment() is keyboard.header_ui.opacity_adjustment

    scale.set_value(0.55)
    pump()

    assert keyboard.header_ui.opacity_scale.get_value() == 0.55
    assert keyboard.theme.opacity == "0.55"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_dialog_exposes_value_display_controls(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    altgr_check = keyboard.settings_ui.settings_altgr_values_check
    assert altgr_check is not None
    assert altgr_check.get_active() is False

    shifted_combo = keyboard.settings_ui.settings_shifted_values_combo
    assert shifted_combo is not None
    assert shifted_combo.get_active_id() == "off"

    altgr_check.set_active(True)
    pump()
    assert keyboard.show_altgr_values is True

    shifted_combo.set_active_id("non_letters")
    pump()
    assert keyboard.show_shifted_values == "non_letters"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_display_controls_sync_from_keyboard_state(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    keyboard.grid_ui.set_show_altgr_values(True)
    keyboard.grid_ui.set_show_shifted_values("all")
    pump()

    assert keyboard.settings_ui.settings_altgr_values_check.get_active() is True
    assert keyboard.settings_ui.settings_shifted_values_combo.get_active_id() == "all"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_lockscreen_height_control(keyboard):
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


def test_settings_auto_visibility_master_controls_the_group(
    keyboard, monkeypatch
):
    from viboard import settings_dialog as settings_dialog_module

    monkeypatch.setattr(
        settings_dialog_module, "supports_focus_reporting", lambda: True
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
