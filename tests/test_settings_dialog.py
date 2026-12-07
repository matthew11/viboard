"""Tests for the tabbed settings dialog and its extra controls."""

from viboard.gtk import Gtk


def pump():
    while Gtk.events_pending():
        Gtk.main_iteration()


def test_settings_dialog_has_five_tabs(keyboard):
    keyboard.open_settings_dialog()
    pump()

    notebook = keyboard.settings_notebook
    assert notebook is not None
    assert notebook.get_n_pages() == 5
    labels = [
        notebook.get_tab_label_text(notebook.get_nth_page(index))
        for index in range(notebook.get_n_pages())
    ]
    assert labels == ["General", "Typing", "Layout", "Appearance", "System"]

    keyboard.settings_dialog.destroy()
    pump()


def test_settings_layout_lock_checkbox_syncs_with_tray_state(keyboard):
    keyboard.open_settings_dialog()
    pump()

    check = keyboard.settings_layout_lock_check
    assert check is not None
    assert check.get_active() is False

    check.set_active(True)
    pump()
    assert keyboard.layout_lock is True

    keyboard.set_layout_lock(False)
    pump()
    assert check.get_active() is False

    keyboard.settings_dialog.destroy()
    pump()


def test_settings_opacity_scale_shares_the_header_adjustment(keyboard):
    keyboard.open_settings_dialog()
    pump()

    scale = keyboard.settings_opacity_scale
    assert scale is not None
    assert scale.get_adjustment() is keyboard.opacity_adjustment

    scale.set_value(0.55)
    pump()

    assert keyboard.opacity_scale.get_value() == 0.55
    assert keyboard.opacity == "0.55"

    keyboard.settings_dialog.destroy()
    pump()


def test_settings_dialog_exposes_value_display_controls(keyboard):
    keyboard.open_settings_dialog()
    pump()

    altgr_check = keyboard.settings_altgr_values_check
    assert altgr_check is not None
    assert altgr_check.get_active() is False

    shifted_combo = keyboard.settings_shifted_values_combo
    assert shifted_combo is not None
    assert shifted_combo.get_active_id() == "off"

    altgr_check.set_active(True)
    pump()
    assert keyboard.show_altgr_values is True

    shifted_combo.set_active_id("non_letters")
    pump()
    assert keyboard.show_shifted_values == "non_letters"

    keyboard.settings_dialog.destroy()
    pump()


def test_display_controls_sync_from_keyboard_state(keyboard):
    keyboard.open_settings_dialog()
    pump()

    keyboard.set_show_altgr_values(True)
    keyboard.set_show_shifted_values("all")
    pump()

    assert keyboard.settings_altgr_values_check.get_active() is True
    assert keyboard.settings_shifted_values_combo.get_active_id() == "all"

    keyboard.settings_dialog.destroy()
    pump()
