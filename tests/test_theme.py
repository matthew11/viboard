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
        assert not label.startswith("Enhanced ")


def test_theme_combo_index_matches_active_preset(keyboard):
    assert keyboard.theme.get_color_active_index() == 0

    keyboard.style_variant = "enhanced"
    keyboard.bg_color = "1,2,3"
    assert keyboard.theme.get_color_active_index() == -1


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
    assert "-gtk-icon-source: none" in css
    assert "tooltip {" in css
    assert "tooltip label" in css
    assert "#opacity-scale trough" in css
    assert "#opacity-scale highlight" in css
    assert "#opacity-scale slider" in css
    assert "#opacity-scale value" in css


def test_unknown_theme_falls_back_and_shows_warning(make_keyboard):
    keyboard = make_keyboard(
        "[DEFAULT]\n"
        "style_variant = classic\n"
        "language = en\n"
        "auto_layout = False\n"
    )
    pump()

    assert keyboard.style_variant == "onboard"
    assert keyboard.theme_warning_banner.is_showing() is True
    assert "Unknown theme" in (
        keyboard.theme_warning_banner.message_label.get_text()
    )
