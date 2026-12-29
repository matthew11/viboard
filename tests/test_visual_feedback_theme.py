"""Tests for theme-derived gesture visual feedback colours."""

import pytest

from helpers import pump

from viboard.desktop import GenericDesktopBackend
from viboard.gesture import GestureTypingController
from viboard.styles import get_style
from viboard.styles.base import FeedbackStyle
from viboard.styles.colors import (
    adjust_rgb,
    contrast_ratio,
    parse_rgb_value,
)
from viboard.theme_library import ThemeLibrary


class FakeCairo:
    def __init__(self):
        self.events = []
        self.sources = []
        self.widths = []
        self.stroke_count = 0

    def set_line_cap(self, value):
        self.events.append(("cap", value))

    def set_line_join(self, value):
        self.events.append(("join", value))

    def move_to(self, x, y):
        self.events.append(("move", x, y))

    def line_to(self, x, y):
        self.events.append(("line", x, y))

    def set_source_rgba(self, red, green, blue, alpha):
        source = (red, green, blue, alpha)
        self.sources.append(source)
        self.events.append(("source", source))

    def set_line_width(self, width):
        self.widths.append(width)
        self.events.append(("width", width))

    def stroke(self):
        self.stroke_count += 1
        self.events.append(("stroke", None))


@pytest.fixture(scope="module")
def theme_library():
    return ThemeLibrary(user_path=None)


def test_onboard_feedback_preserves_default_cyan_style():
    feedback = get_style("onboard").resolve_feedback({})
    assert isinstance(feedback, FeedbackStyle)
    assert feedback.stroke_rgb == (117, 235, 255)
    assert feedback.stroke_alpha == pytest.approx(0.72)
    assert feedback.halo_rgb is None


def test_enhanced_feedback_contrasts_with_all_key_surfaces(theme_library):
    style = get_style("enhanced")
    colors = [
        theme.params["bg_color"]
        for theme in theme_library.all_themes()
        if theme.style == "enhanced"
    ]
    colors.extend(
        [
            "255,0,0",
            "0,255,0",
            "0,0,255",
            "255,255,255",
            "0,0,0",
            "128,128,128",
            "160,82,45",
            "120,120,40",
        ]
    )
    for bg_color in colors:
        params = style.normalize_params(
            {"bg_color": bg_color, "key_opacity": 0.5}
        )
        feedback = style.resolve_feedback(params)
        base = parse_rgb_value(bg_color)
        backgrounds = [
            adjust_rgb(base, offset)
            for offset in (18, 30, 48, 78)
        ]
        for background in backgrounds:
            ratio = contrast_ratio(feedback.stroke_rgb, background)
            assert ratio >= 2.49, (bg_color, feedback.stroke_rgb, background)
        assert feedback.halo_rgb is not None
        assert feedback.halo_rgb != feedback.stroke_rgb
        assert 1.0 < feedback.halo_width_scale
        assert 0.0 < feedback.halo_alpha < feedback.stroke_alpha


def test_theme_controller_feedback_style_follows_active_theme_and_preview(
    make_keyboard,
):
    keyboard = make_keyboard()
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()

    appearance_ui.set_theme(active, "red")
    pump()
    red_feedback = keyboard.theme.get_feedback_style()
    assert isinstance(red_feedback, FeedbackStyle)
    assert red_feedback.stroke_rgb != (117, 235, 255)

    assert keyboard.theme.preview_theme(
        "enhanced",
        {"bg_color": "255,255,255"},
    )
    preview_feedback = keyboard.theme.get_feedback_style()
    assert preview_feedback.stroke_rgb == (0, 0, 0)

    assert keyboard.theme.clear_preview() is True
    assert keyboard.theme.get_feedback_style() == red_feedback


def test_gesture_overlay_uses_theme_feedback_colours(make_keyboard):
    keyboard = make_keyboard()
    controller = GestureTypingController(
        keyboard, keyboard.grid_ui.grid_overlay
    )
    controller.visual_feedback_enabled = True
    controller.show_gesture_feedback(
        [(2.0, 3.0), (20.0, 30.0)], immediate=True
    )

    # Onboard: no halo, single stroke in the default cyan.
    cr = FakeCairo()
    assert controller.on_gesture_overlay_draw(None, cr) is False
    assert cr.stroke_count == 1
    assert len(cr.sources) == 1
    assert cr.sources[0] == pytest.approx((117 / 255, 235 / 255, 1.0, 0.72))
    assert [event[0] for event in cr.events if event[0] in ("move", "line")] == [
        "move",
        "line",
    ]

    # Enhanced theme: halo pass then themed main stroke.
    appearance_ui = keyboard.appearance_ui
    appearance_ui.set_theme(appearance_ui.active_mode(), "pink")
    pump()
    feedback = keyboard.theme.get_feedback_style()

    cr = FakeCairo()
    controller.on_gesture_overlay_draw(None, cr)
    assert cr.stroke_count == 2
    halo_source, main_source = cr.sources
    assert halo_source[:3] == pytest.approx(
        tuple(channel / 255 for channel in feedback.halo_rgb)
    )
    assert halo_source[3] == pytest.approx(feedback.halo_alpha)
    assert main_source[:3] == pytest.approx(
        tuple(channel / 255 for channel in feedback.stroke_rgb)
    )
    assert main_source[3] == pytest.approx(feedback.stroke_alpha)
    assert cr.widths[0] > cr.widths[1]
