"""GUI tests for the theme manager and editor dialogs."""

import json
from pathlib import Path

import pytest
from helpers import pump

from viboard.gtk import Gdk, Gtk
from viboard.ui.theme_library import DEFAULT_THEME_ID
from viboard.ui.theme_manager import ThemeEditorDialog


def _open_manager(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()
    keyboard.settings_ui.on_manage_themes_clicked(None)
    pump()
    return keyboard.settings_ui.theme_manager_dialog


def test_theme_manager_lists_system_themes_and_selector(keyboard):
    manager = _open_manager(keyboard)
    library = keyboard.theme_library
    assert manager.theme_combo.get_active_id() == DEFAULT_THEME_ID
    assert manager.theme_combo.get_model() is not None
    rows = manager.list_box.get_children()
    assert len(rows) == len(library.all_themes())
    assert manager.edit_button.get_sensitive() is False
    assert manager.delete_button.get_sensitive() is False
    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_theme_manager_copies_preset_and_updates_selector_and_header(
    keyboard,
):
    manager = _open_manager(keyboard)
    manager.theme_combo.set_active_id("pink")
    manager.on_copy_clicked(None)
    pump()

    library = keyboard.theme_library
    # The original preset still wins find_matching; find the user copy by name.
    matches = [
        theme for theme in library.all_themes()
        if theme.name == "Pink copy"
    ]
    assert len(matches) == 1
    copied = matches[0]
    assert copied.id.startswith("user-")
    assert copied.id in library.selector_ids()
    assert keyboard.header_ui.theme_menu_items[copied.id].get_label() == (
        "Pink copy"
    )
    assert (
        keyboard.settings_ui.appearance_theme_combos["floating_portrait"]
        .get_active_id()
        == DEFAULT_THEME_ID
    )
    document = json.loads(
        Path(keyboard.THEMES_FILE).read_text(encoding="utf-8")
    )
    assert document["themes"][copied.id]["name"] == "Pink copy"
    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_theme_editor_creates_custom_theme_and_refreshes_ui(make_keyboard):
    keyboard = make_keyboard()
    manager = _open_manager(keyboard)
    saved = []
    editor = ThemeEditorDialog(
        keyboard.theme_library,
        theme=None,
        on_saved=saved.append,
        parent=manager.dialog,
    )
    editor.name_entry.set_text("Glass Candidate")
    editor.style_combo.set_active_id("enhanced")
    color_button = editor._param_widgets["bg_color"][1]
    rgba = Gdk.RGBA()
    rgba.red = 10 / 255.0
    rgba.green = 20 / 255.0
    rgba.blue = 30 / 255.0
    rgba.alpha = 1.0
    color_button.set_rgba(rgba)
    blur_check = editor._param_widgets["backdrop_blur"][1]
    assert isinstance(blur_check, Gtk.CheckButton)
    assert blur_check.get_active() is False
    blur_check.set_active(True)
    for key, expected in (
        ("background_opacity", 1.0),
        ("key_opacity", 1.0),
        ("header_opacity", 1.0),
    ):
        spin = editor._param_widgets[key][1]
        assert isinstance(spin, Gtk.SpinButton)
        assert spin.get_value() == pytest.approx(expected)
    editor._param_widgets["background_opacity"][1].set_value(0.6)
    editor._param_widgets["key_opacity"][1].set_value(0.8)
    editor._param_widgets["header_opacity"][1].set_value(0.7)
    editor.on_response(editor.dialog, Gtk.ResponseType.OK)
    pump()

    assert len(saved) == 1
    theme = saved[0]
    assert theme.name == "Glass Candidate"
    assert theme.style == "enhanced"
    assert theme.params["bg_color"] == "10,20,30"
    assert theme.params["backdrop_blur"] is True
    assert theme.params["background_opacity"] == 0.6
    assert theme.params["key_opacity"] == 0.8
    assert theme.params["header_opacity"] == 0.7
    assert theme.id in keyboard.theme_library.selector_ids()
    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_theme_manager_deletes_unused_user_theme(make_keyboard):
    keyboard = make_keyboard()
    theme = keyboard.theme_library.create_theme(
        "Temporary", "enhanced", {"bg_color": "1,2,3"}
    )
    manager = _open_manager(keyboard)
    manager.refresh()
    manager.theme_combo.set_active_id(theme.id)
    manager.update_buttons()
    assert manager.delete_button.get_sensitive() is True
    manager.on_delete_clicked(None)
    pump()
    assert keyboard.theme_library.get(theme.id) is None
    assert theme.id not in keyboard.theme_library.selector_ids()
    assert theme.id not in keyboard.header_ui.theme_menu_items
    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_theme_manager_reorders_and_hides_selector_entries(keyboard):
    manager = _open_manager(keyboard)
    library = keyboard.theme_library
    original = library.selector_ids()
    manager.on_move_clicked(None, original[1], -1)
    assert library.selector_ids()[:2] == [original[1], original[0]]
    check = Gtk.CheckButton()
    check.set_active(False)
    manager.on_selector_toggled(check, original[1])
    assert original[1] not in library.selector_ids()
    assert original[1] not in keyboard.header_ui.theme_menu_items
    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_deleting_used_theme_falls_back_profiles(make_keyboard):
    keyboard = make_keyboard()
    theme = keyboard.theme_library.create_theme(
        "In Use", "enhanced", {"bg_color": "40,50,60"}
    )
    appearance_ui = keyboard.appearance_ui
    assert appearance_ui.set_theme(appearance_ui.active_mode(), theme.id)
    assert appearance_ui.theme_usage_count(theme.id) >= 1
    still_exists = keyboard.theme_library.delete_theme(theme.id)
    assert still_exists is False
    changed = appearance_ui.replace_theme_references(
        theme.id, DEFAULT_THEME_ID
    )
    assert changed >= 1
    assert keyboard.theme_id == DEFAULT_THEME_ID
    assert all(
        data["theme"] != theme.id
        for data in keyboard.appearance.values()
    )


def test_theme_row_click_previews_without_toggling_checkbox_or_profile(
    make_keyboard,
):
    keyboard = make_keyboard()
    appearance_ui = keyboard.appearance_ui
    assert appearance_ui.set_theme(appearance_ui.active_mode(), "black")
    manager = _open_manager(keyboard)
    library = keyboard.theme_library
    selector_before = library.selector_ids()
    assert keyboard.theme_id == "black"

    # The row has a separate checkbox and a clickable theme-name button.
    first_row_box = manager.list_box.get_children()[0].get_child()
    checkbox = first_row_box.get_children()[0]
    assert isinstance(checkbox, Gtk.CheckButton)
    assert checkbox.get_active() is True

    manager.preview_buttons["red"].emit("clicked")
    pump()

    assert keyboard.theme_id == "red"
    assert keyboard.header_ui.theme_selector.get_label() == "Red"
    assert library.selector_ids() == selector_before
    assert checkbox.get_active() is True
    assert (
        appearance_ui.get_mode(appearance_ui.active_mode())["theme"]
        == "black"
    )
    assert (
        keyboard.config["settings"]["appearance"][
            appearance_ui.active_mode()
        ]["theme"]
        == "black"
    )

    manager.dialog.destroy()
    pump()

    assert keyboard.theme_id == "black"
    assert keyboard.header_ui.theme_selector.get_label() == "Black"
    assert (
        appearance_ui.get_mode(appearance_ui.active_mode())["theme"]
        == "black"
    )
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_theme_row_checkbox_only_changes_selector_without_preview(make_keyboard):
    keyboard = make_keyboard()
    appearance_ui = keyboard.appearance_ui
    appearance_ui.set_theme(appearance_ui.active_mode(), "black")
    manager = _open_manager(keyboard)
    first_row_box = manager.list_box.get_children()[0].get_child()
    checkbox = first_row_box.get_children()[0]
    assert isinstance(checkbox, Gtk.CheckButton)
    assert checkbox.get_active() is True

    checkbox.set_active(False)
    pump()

    assert "onboard" not in keyboard.theme_library.selector_ids()
    assert keyboard.theme_id == "black"
    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_disabled_theme_keeps_row_position_while_dialog_is_open(make_keyboard):
    keyboard = make_keyboard()
    manager = _open_manager(keyboard)
    order_before = list(manager.preview_buttons)
    assert order_before[:3] == ["onboard", "black", "red"]

    # Toggle off the second row via its checkbox.
    second_row_box = manager.list_box.get_children()[1].get_child()
    checkbox = second_row_box.get_children()[0]
    assert checkbox.get_active() is True
    checkbox.set_active(False)
    pump()

    assert manager.library.selector_ids()[:2] == ["onboard", "red"]
    assert list(manager.preview_buttons) == order_before
    assert manager.list_box.get_children()[1].get_child().get_children()[0].get_active() is False

    # Re-enable it: it still stays in its original row position.
    checkbox = manager.list_box.get_children()[1].get_child().get_children()[0]
    checkbox.set_active(True)
    pump()
    assert "black" in manager.library.selector_ids()
    assert list(manager.preview_buttons) == order_before

    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_moving_enabled_theme_keeps_disabled_rows_in_place(make_keyboard):
    keyboard = make_keyboard()
    manager = _open_manager(keyboard)
    order_before = list(manager.preview_buttons)
    second_checkbox = (
        manager.list_box.get_children()[1].get_child().get_children()[0]
    )
    second_checkbox.set_active(False)
    pump()
    assert list(manager.preview_buttons) == order_before

    # Move "red" up ahead of "onboard": disabled "black" stays between rows.
    manager.on_move_clicked(None, "red", -1)
    pump()
    order_after = list(manager.preview_buttons)
    assert manager.library.selector_ids()[:2] == ["red", "onboard"]
    assert order_after[0] == "red"
    assert order_after[1] == "black"
    assert order_after[2] == "onboard"

    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_theme_editor_live_preview_does_not_save_until_save(make_keyboard):
    keyboard = make_keyboard()
    theme = keyboard.theme_library.create_theme(
        "Live Preview",
        "enhanced",
        {"bg_color": "10,20,30", "background_opacity": 1.0},
    )
    appearance_ui = keyboard.appearance_ui
    active_mode = appearance_ui.active_mode()
    appearance_ui.set_theme(active_mode, theme.id)
    pump()
    original_params = dict(theme.params)
    themes_path = Path(keyboard.THEMES_FILE)
    saved_before = themes_path.read_text(encoding="utf-8")
    original_css = keyboard.theme.css_provider.to_string()

    manager = _open_manager(keyboard)
    manager.theme_combo.set_active_id(theme.id)
    manager.on_edit_clicked(None)
    pump()
    editor = manager.editor
    assert editor is not None

    background_spin = editor._param_widgets["background_opacity"][1]
    background_spin.set_value(0.5)
    pump()

    assert keyboard.theme._preview is not None
    assert keyboard.theme.css_provider.to_string() != original_css
    # Library and themes.json are untouched until Save.
    assert keyboard.theme_library.get(theme.id).params[
        "background_opacity"
    ] == original_params["background_opacity"]
    assert themes_path.read_text(encoding="utf-8") == saved_before

    # Cancel discards the preview and restores the active theme CSS.
    editor.on_response(editor.dialog, Gtk.ResponseType.CANCEL)
    pump()
    assert keyboard.theme._preview is None
    assert keyboard.theme.css_provider.to_string() == original_css
    assert keyboard.theme_library.get(theme.id).params[
        "background_opacity"
    ] == original_params["background_opacity"]
    assert themes_path.read_text(encoding="utf-8") == saved_before

    # Editing and pressing Save persists and keeps the previewed appearance.
    editor = ThemeEditorDialog(
        keyboard.theme_library,
        theme=keyboard.theme_library.get(theme.id),
        on_saved=lambda saved: keyboard.theme.apply_css(),
        parent=manager.dialog,
        host=keyboard,
    )
    editor._param_widgets["background_opacity"][1].set_value(0.5)
    pump()
    assert keyboard.theme.css_provider.to_string() != original_css
    editor.on_response(editor.dialog, Gtk.ResponseType.OK)
    pump()

    assert keyboard.theme_library.get(theme.id).params[
        "background_opacity"
    ] == 0.5
    assert themes_path.read_text(encoding="utf-8") != saved_before
    assert keyboard.theme._preview is None
    assert keyboard.theme.css_provider.to_string() != original_css

    manager.dialog.destroy()
    keyboard.settings_ui.settings_dialog.destroy()
    pump()
