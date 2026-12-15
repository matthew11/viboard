"""Tests for the remaining theme presets and unknown-theme fallback."""

from viboard.constants import (
    COLOR_CHOICES,
    ENHANCED_BACKGROUND_PRESET,
    ONBOARD_BACKGROUND_PRESET,
)

from helpers import pump


def test_color_choices_only_contain_onboard_and_enhanced_themes():
    assert COLOR_CHOICES[0] == (
        "Onboard Droid Theme",
        ONBOARD_BACKGROUND_PRESET,
    )

    labels = [label for label, _color in COLOR_CHOICES]
    assert len(labels) == len(set(labels))

    for label, color in COLOR_CHOICES[1:]:
        assert isinstance(color, tuple)
        assert len(color) == 2
        assert color[0] == ENHANCED_BACKGROUND_PRESET


def test_theme_combo_index_matches_active_preset(keyboard):
    assert keyboard.theme.get_color_active_index() == 0

    keyboard.style_variant = "enhanced"
    keyboard.bg_color = "1,2,3"
    assert keyboard.theme.get_color_active_index() == -1


def test_header_theme_selector_matches_theme_choices(keyboard):
    selector = keyboard.header_ui.theme_selector
    menu = keyboard.header_ui.theme_selector_menu
    labels = [label for label, _color in COLOR_CHOICES]

    assert selector.get_label() == "Onboard"
    assert "viboard-menu" in menu.get_style_context().list_classes()
    assert set(keyboard.header_ui.theme_menu_items) == set(labels)
    assert [
        item.get_label() for item in menu.get_children()
    ] == labels
    assert (
        keyboard.header_ui.theme_menu_items[
            "Onboard Droid Theme"
        ].get_active()
        is True
    )


def test_header_theme_selector_changes_theme_and_syncs_settings(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    target_label, target_color = COLOR_CHOICES[1]
    item = keyboard.header_ui.theme_menu_items[target_label]
    item.activate()
    pump()

    assert keyboard.style_variant == "enhanced"
    assert keyboard.bg_color == target_color[1]
    assert keyboard.header_ui.theme_selector.get_label() == target_label
    assert item.get_active() is True
    assert (
        keyboard.header_ui.theme_menu_items[
            "Onboard Droid Theme"
        ].get_active()
        is False
    )
    assert (
        keyboard.settings_ui.color_combobox.get_active_text()
        == target_label
    )
    assert (
        keyboard.config["settings"]["appearance"]["floating"][
            "style_variant"
        ]
        == "enhanced"
    )
    assert (
        keyboard.config["settings"]["appearance"]["floating"]["bg_color"]
        == target_color[1]
    )

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_theme_combo_syncs_header_selector(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    target_label, _target_color = COLOR_CHOICES[2]
    keyboard.settings_ui.color_combobox.set_active(2)
    pump()

    assert keyboard.header_ui.theme_selector.get_label() == target_label
    assert (
        keyboard.header_ui.theme_menu_items[target_label].get_active()
        is True
    )

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_theme_selector_can_be_added_to_header(keyboard):
    assert keyboard.header_ui.add_header_item(
        "floating", "left", "theme_selector"
    )
    assert (
        keyboard.header_ui.theme_selector.get_parent()
        is keyboard.header_ui.header
    )


def test_theme_css_styles_viboard_menus(keyboard):
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()

    assert "#header-title" in css
    assert "menu.viboard-menu" in css
    assert "menu.viboard-menu menuitem" in css
    assert "menu.viboard-menu menuitem:hover" in css
    hover_start = css.index("menu.viboard-menu menuitem:hover")
    assert "rgb(0,202,203)" in css[hover_start : hover_start + 400].lower()
    assert "menu.viboard-menu menuitem radio:checked" in css
    assert "menu.viboard-menu menuitem image" in css
    assert "menu.viboard-menu menuitem:hover image" in css
    assert "-gtk-icon-source: none" in css
    assert "tooltip {" in css
    assert "tooltip label" in css
    assert "#opacity-scale trough" in css
    assert "#opacity-scale highlight" in css
    assert "#opacity-scale slider" in css
    assert "#opacity-scale value" in css


def test_theme_css_uses_the_active_mode_header_height(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        'appearance = {"floating":{"header":{"height":80}},'
        '"docked":{"header":{"height":120}}}\n'
    )

    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()
    assert "min-height: 80px" in css
    assert "min-width: 78px" in css
    assert "min-height: 120px" not in css
    assert "min-width: 118px" not in css

    keyboard.window_mode = "dock_top"
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()
    assert "min-height: 120px" in css
    assert "min-width: 118px" in css
    assert "min-height: 80px" not in css
    assert "min-width: 78px" not in css


def test_theme_css_styles_dock_buttons(keyboard):
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()

    assert "#dock-bottom-button" in css
    assert "#dock-top-button" in css
    assert "#close-keyboard-button" in css
    assert "#dock-bottom-button.checked" in css
    assert "#dock-top-button.checked" in css
    assert "#header-key-button.checked" in css
    assert "#header-separator" in css
    assert "header-separator-subtle" in css
    assert "header-separator-strong" in css
    assert "header-separator-accent" in css
    assert "header-separator-dashed" in css
    assert "header-separator-dotted" in css


def test_unknown_theme_falls_back_and_shows_warning(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        'appearance = {"floating":{"style_variant":"classic"}}\n'
        "language = en\n"
        "auto_layout = False\n"
    )
    pump()

    assert keyboard.style_variant == "onboard"
    assert keyboard.theme_warning_banner.is_showing() is True
    assert "Unknown theme" in (
        keyboard.theme_warning_banner.message_label.get_text()
    )
