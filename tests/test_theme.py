"""Tests for the remaining theme presets and unknown-theme fallback."""

from viboard import theme as theme_module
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


def test_theme_join_css_flattens_seams_and_rounds_unjoined_corners(keyboard):
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()

    join_start = css.index("button.join-top")
    join_css = css[join_start - 40 : join_start + 1800]
    assert "background-image: none;" in join_css
    assert "box-shadow: none;" in join_css
    for corner, radius in (
        ("join-top-left", "border-top-left-radius: 0"),
        ("join-top-right", "border-top-right-radius: 0"),
        ("join-bottom-left", "border-bottom-left-radius: 0"),
        ("join-bottom-right", "border-bottom-right-radius: 0"),
    ):
        corner_rule = css.index(f"button.{corner} {{")
        assert radius in css[corner_rule : corner_rule + 100]
    side_rule = css.index("button.join-top {\n  border-top-width")
    side_end = css.index("}", side_rule)
    side_css = css[side_rule:side_end]
    assert "border-top-width: 0" in side_css
    assert "margin-top" not in side_css
    assert "border-top-left-radius" not in side_css
    assert "border-top-right-radius" not in side_css
    bottom_rule = css.index("button.join-bottom {\n  border-bottom-width: 0")
    bottom_end = css.index("}", bottom_rule)
    assert "margin-bottom" not in css[bottom_rule:bottom_end]
    gap_rule = css.index("button.join-gap {\n")
    gap_end = css.index("}", gap_rule)
    gap_css = css[gap_rule:gap_end]
    for declaration in (
        "margin-left: 0",
        "margin-right: 0",
        "margin-top: 0",
        "margin-bottom: 0",
        "padding-left: 0",
        "padding-right: 0",
        "padding-top: 0",
        "padding-bottom: 0",
        "border-top-width: 0",
        "border-bottom-width: 0",
        "border-top-left-radius: 0",
        "border-top-right-radius: 0",
        "border-bottom-left-radius: 0",
        "border-bottom-right-radius: 0",
        "background-image: none",
        "box-shadow: none",
    ):
        assert declaration in gap_css
    assert "border-left-width: 0" not in gap_css
    assert "border-right-width: 0" not in gap_css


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
        keyboard.config["settings"]["appearance"]["floating_portrait"][
            "style_variant"
        ]
        == "enhanced"
    )
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["bg_color"]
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
        "floating_portrait", "left", "theme_selector"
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


def test_modifier_palette_meets_contrast_for_all_themes(keyboard):
    for _label, choice in COLOR_CHOICES:
        if isinstance(choice, tuple):
            keyboard.style_variant = "enhanced"
            keyboard.bg_color = choice[1]
        else:
            keyboard.style_variant = "onboard"
            keyboard.bg_color = choice

        palette = keyboard.theme.get_modifier_state_palette()
        key_rgb = palette["key_rgb"]
        ratio = theme_module.contrast_ratio

        assert ratio(palette["oneshot_border"], key_rgb) >= 3.0
        assert ratio(palette["oneshot_text"], palette["oneshot_bg"]) >= 4.5
        assert ratio(palette["locked_bg"], key_rgb) >= 3.0
        assert ratio(palette["locked_text"], palette["locked_bg"]) >= 4.5
        assert ratio(palette["direct_border"], key_rgb) >= 3.0
        assert ratio(palette["direct_text"], palette["direct_hatch_bg"]) >= 4.5
        assert ratio(palette["direct_text"], key_rgb) >= 4.5
        assert palette["oneshot_bg"] != key_rgb
        assert palette["locked_bg"] != key_rgb


def test_modifier_state_css_uses_theme_colors(keyboard):
    keyboard.style_variant = "enhanced"
    keyboard.bg_color = "255,0,0"
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()
    palette = keyboard.theme.get_modifier_state_palette()

    assert "194, 40, 40" not in css
    assert "active-command-modifier" not in css
    assert "active-modifier" not in css
    assert "locked-modifier" not in css
    assert "direct-modifier" not in css
    assert "button.modifier-oneshot" in css
    assert "button.modifier-locked" in css
    assert "button.modifier-direct-locked" in css
    assert ".modifier-oneshot#header-key-button" in css
    assert ".modifier-locked#header-key-button" in css
    assert ".modifier-direct-locked#header-key-button" in css

    for name in (
        "oneshot_border",
        "oneshot_bg",
        "oneshot_text",
        "locked_bg",
        "locked_text",
        "direct_border",
        "direct_text",
    ):
        red, green, blue = palette[name]
        assert f"rgb({red},{green},{blue})" in css

    assert "repeating-linear-gradient" in css
    assert "dashed" in css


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

def test_theme_clears_solid_csd_decoration_only_for_composited_x11(keyboard):
    keyboard.composited_x11_transparency = False
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()
    assert "#viboard-main.solid-csd decoration" not in css

    keyboard.composited_x11_transparency = True
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()
    assert "#viboard-main.solid-csd decoration {" in css
    rule_start = css.index("#viboard-main.solid-csd decoration {")
    rule = css[rule_start : css.index("}", rule_start)]
    assert "background-color: rgba(0,0,0,0)" in rule
    assert "border-top-style: none" in rule
    assert "box-shadow: none" in rule

def test_warning_banner_css_follows_theme_opacity(keyboard):
    keyboard.theme.opacity = "0.50"
    keyboard.theme.apply_css()
    css = keyboard.theme.css_provider.to_string()
    banner_start = css.index("#viboard-main #warning-banner {")
    banner_rule = css[banner_start : css.index("}", banner_start)]
    assert "rgba(255,193,7,0.48)" in banner_rule
    assert "rgba(120,80,0,0.275)" in banner_rule

    label_start = css.index("#viboard-main #warning-banner label {")
    label_rule = css[label_start : css.index("}", label_start)]
    assert "rgba(32,26,8,0.5)" in label_rule
