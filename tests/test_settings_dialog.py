"""Tests for the tabbed settings dialog and its extra controls."""

from helpers import pump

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
    assert settings_ui.settings_header_mode_stack is None
    assert settings_ui.settings_header_mode_switcher is None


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
