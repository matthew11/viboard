#!/usr/bin/env python3
"""Render Viboard screenshots without touching the desktop.

The script builds real :class:`viboard.ui.window.VirtualKeyboard` instances but
never maps them.  Every window is moved into a :class:`Gtk.OffscreenWindow`
and painted into a pixbuf, so private windows on the running desktop can not
end up in a screenshot.

Usage::

    python3 scripts/capture-screenshots.py
    python3 scripts/capture-screenshots.py --only main-onboard --only themes
    python3 scripts/capture-screenshots.py --list

The generated PNGs are written to ``screenshots/``.  Hardware integration
(uinput, the tray icon, focus detection and Hunspell preloading) is stubbed out
the same way as in the GUI test suite.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCREENSHOTS_DIR = REPO_ROOT / "screenshots"

# Keep every generated configuration away from the real user profile.  This has
# to happen before viboard is imported because the dictionary search paths are
# expanded at import time.
CAPTURE_HOME = tempfile.mkdtemp(prefix="viboard-screenshots-")
os.environ["HOME"] = CAPTURE_HOME
os.environ["XDG_CONFIG_HOME"] = os.path.join(CAPTURE_HOME, ".config")

sys.path.insert(0, str(REPO_ROOT))

import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

from viboard.constants import (  # noqa: E402
    MODIFIER_DIRECT_LOCKED,
    MODIFIER_LOCKED,
    MODIFIER_ONESHOT,
)
from viboard.dictionary.dictionaries import HunspellDictionary  # noqa: E402
from viboard.gesture_model import TraceSample  # noqa: E402
from viboard.input_backends import InputBackend  # noqa: E402
from viboard.keyboard_input import KeyboardInputController  # noqa: E402
from viboard.language_detection import LanguageDetectionController  # noqa: E402
from viboard.layout_controller import LayoutController  # noqa: E402
from viboard.platform import xkb_layouts  # noqa: E402
from viboard.platform.backdrop import BackdropBackend  # noqa: E402
from viboard.platform.desktop import (  # noqa: E402
    DesktopBackend,
    DesktopCapabilities,
    DesktopSupportStatus,
    SupportExportInfo,
)
from viboard.platform.panel import PanelBackend  # noqa: E402
from viboard.ui import window as window_module  # noqa: E402
from viboard.ui.appearance import default_appearance  # noqa: E402
from viboard.ui.suggestion_bar import SuggestionBarController  # noqa: E402
from viboard.ui.tray import TrayController  # noqa: E402

# ---------------------------------------------------------------------------
# Test-suite style stubs: no hardware, no tray, no desktop probing.
# ---------------------------------------------------------------------------

class FakeInputBackend(InputBackend):
    """Swallow injected key events; screenshots do not need a real uinput."""

    def __init__(self, *args, **kwargs):
        super().__init__()

    def set_key_map(self, key_map):
        self.key_map = dict(key_map)

    def emit_key(self, key_label, modifiers):
        pass

    def press(self, *args, **kwargs):
        pass

    def release(self, *args, **kwargs):
        pass


class _NoopBackdrop(BackdropBackend):
    def set_region(self, rects):
        return True

    def clear(self):
        return True

    def close(self):
        pass


class CapturePanelBackend(PanelBackend):
    name = "capture"
    available = True
    reason = None
    manages_window_geometry = False

    def resolve_monitor(self, policy, last_output=None):
        return None, None

    def attach(self, window, edge, height, monitor=None):
        return True

    def set_monitor(self, window, monitor):
        return True

    def set_height(self, window, height):
        return True


class CaptureDesktopBackend(DesktopBackend):
    """A KDE-like desktop backend so all capabilities are visible off-screen."""

    name = "kde"
    capabilities = DesktopCapabilities(
        focus_reporting=True,
        support_install=True,
        support_export=True,
        lockscreen_overlay=True,
        docked_panel=True,
        keyboard_visibility_sync=True,
        shell_indicator=False,
        backdrop_blur=True,
    )

    def get_support_status(self):
        return DesktopSupportStatus(
            "active",
            "KWin window rule is installed",
            "Viboard keeps itself above other windows and out of the task bar.",
        )

    def get_support_export_info(self):
        return SupportExportInfo(
            dialog_title="Export KWin Window Rule",
            default_filename="viboard.kwinrule",
            filter_name="KWin Rules (*.kwinrule)",
            pattern="*.kwinrule",
            help_title="KWin window rule exported",
            suffix=".kwinrule",
        )

    def create_backdrop_blur(self, window):
        return _NoopBackdrop()

    def create_panel_backend(self):
        return CapturePanelBackend()

    def detect_layout(self):
        return ("hu", "")


_ORIGINAL_ENABLE_GESTURE_TYPING = KeyboardInputController.enable_gesture_typing

window_module.UInputBackend = FakeInputBackend
window_module.NullInputBackend = FakeInputBackend
TrayController.create_tray_icon = lambda self: None
KeyboardInputController.enable_gesture_typing = lambda self, **kwargs: None
SuggestionBarController.preload_suggestions = lambda self: False
LanguageDetectionController.detect_system_language = lambda self: None
LayoutController.get_screen_orientation = lambda self: "landscape"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def pump(limit=800):
    """Run the main loop until the queue is empty, with a hard iteration cap."""
    Gtk.main_iteration_do(False)
    count = 0
    while Gtk.events_pending() and count < limit:
        Gtk.main_iteration()
        count += 1
    return count


def _settings(
    *,
    theme="onboard",
    opacity="1.00",
    show_altgr_values=False,
    show_shifted_values="off",
    key_font_family="",
    appearance=None,
    header_layout=None,
    **overrides,
):
    """Return a complete settings dict with sensible screenshot defaults."""
    profiles = default_appearance()
    for profile_key, profile in profiles.items():
        profile["theme"] = theme
        profile["opacity"] = (
            "1.00" if profile_key.startswith("lockscreen") else opacity
        )
        profile["show_altgr_values"] = bool(show_altgr_values)
        profile["show_shifted_values"] = show_shifted_values
        profile["key_font_family"] = key_font_family
    if appearance:
        for profile_key, values in appearance.items():
            if profile_key not in profiles or not isinstance(values, dict):
                continue
            for key, value in values.items():
                profiles[profile_key][key] = copy.deepcopy(value)
    if header_layout is not None:
        for profile_key, header in header_layout.items():
            if profile_key in profiles:
                profiles[profile_key]["header"] = copy.deepcopy(header)

    settings = {
        "appearance": profiles,
        "text_prediction_enabled": False,
        "gesture_enabled": True,
        "gesture_visual_feedback_enabled": True,
        "gesture_algorithm": "shape-match",
        "start_minimized": False,
        "tray_icon_enabled": False,
        "gnome_indicator_enabled": True,
        "layout_lock": False,
        "key_repeat_enabled": True,
        "key_repeat_interval_ms": 100,
        "lockscreen_height": 370,
        "window_mode": "floating",
        "xkb_arrangement": "iso105",
        "dock_height": 320,
        "dock_resize_handle_height": 14,
        "dock_monitor": "built_in",
        "dock_last_output": "",
        "hold_priority": "alternatives",
        "alternatives_enabled": True,
        "modifier_single_action": "oneshot",
        "modifier_double_action": "panel",
        "modifier_long_action": "locked",
        "modifier_long_press_delay_ms": 400,
        "language": "en",
        "auto_layout": False,
        "auto_show_on_focus": True,
        "auto_hide_enabled": True,
        "auto_visibility_enabled": True,
    }
    settings.update(overrides)
    return {"version": 1, "settings": settings, "languages": {}}


def _header_item(item_id, options=None):
    return {"id": item_id, "options": dict(options or {})}


def _header_layout(
    show_close=True,
    height=46,
    theme_selector=False,
    include_key_item=False,
    title_text=None,
):
    left = [
        _header_item("layout_lock"),
        _header_item("key_repeat"),
        _header_item("auto_visibility"),
        _header_item("layout_selector"),
    ]
    if include_key_item:
        left.append(_header_item("key", {"key": "Esc", "label": "Esc"}))
    title_options = {"text": title_text} if title_text else {}
    center = [_header_item("title", title_options)]
    floating_right = (
        ([_header_item("theme_selector")] if theme_selector else [])
        + [_header_item("opacity"), _header_item("menu")]
    )
    floating = {
        "enabled": True,
        "show_close": show_close,
        "height": height,
        "left": list(left),
        "center": copy.deepcopy(center),
        "right": floating_right,
    }
    docked_left = [
        _header_item("layout_lock"),
        _header_item("key_repeat"),
        _header_item("auto_visibility"),
        _header_item("layout_selector"),
    ]
    docked = {
        "enabled": True,
        "show_close": False,
        "height": 40,
        "left": docked_left,
        "center": copy.deepcopy(center),
        "right": [
            _header_item("theme_selector"),
            _header_item("opacity"),
            _header_item("menu"),
        ],
    }
    # The real lock-screen backend cannot open popup surfaces, so only
    # controls that work on the overlay are included here.
    lockscreen = {
        "enabled": True,
        "show_close": True,
        "height": 44,
        "left": [_header_item("layout_lock"), _header_item("key_repeat")],
        "center": copy.deepcopy(center),
        "right": [_header_item("opacity")],
    }
    return {
        "floating_portrait": copy.deepcopy(floating),
        "floating_landscape": copy.deepcopy(floating),
        "docked_portrait": copy.deepcopy(docked),
        "docked_landscape": copy.deepcopy(docked),
        "lockscreen_portrait": copy.deepcopy(lockscreen),
        "lockscreen_landscape": copy.deepcopy(lockscreen),
    }


def _prepare_generated_language(
    language,
    xkb_layout,
    styles=("compact",),
    arrangement="iso105",
):
    """Write generated XKB layouts into the isolated capture config."""
    generated = xkb_layouts.generate_layouts(
        language,
        xkb_layout,
        styles=styles,
        arrangement=arrangement,
    )
    description = xkb_layouts.description_for(xkb_layout, None, language)
    languages_dir = Path(CAPTURE_HOME) / ".config" / "viboard" / "languages"
    xkb_layouts.write_generated_layouts(
        str(languages_dir),
        language,
        xkb_layout,
        "",
        generated,
        description=description,
        write_metadata=True,
    )


def _language_config(language, layout_key, layout_states=None):
    entry = {
        "layout_preferences": {
            "portrait": layout_key,
            "landscape": layout_key,
        }
    }
    if layout_states:
        entry["layout_states"] = layout_states
    return {language: entry}


def _write_config(config):
    config_dir = Path(CAPTURE_HOME) / ".config" / "viboard"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "settings.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _make_keyboard(config, **kwargs):
    _write_config(config)
    kwargs.setdefault("desktop_backend", CaptureDesktopBackend())
    keyboard = window_module.VirtualKeyboard(**kwargs)
    pump()
    return keyboard


def _apply_suggestions(keyboard, language, system_codes, word):
    """Load a real Hunspell word list and show suggestions for ``word``."""
    engine = HunspellDictionary(language, tuple(system_codes))
    engine.ensure_loaded()
    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.suggestions_ui.suggestion_engine = engine
    keyboard.suggestions_ui.current_word = word
    revealer = keyboard.suggestions_ui.suggestion_revealer
    if revealer is not None:
        revealer.set_reveal_child(True)
    keyboard.suggestions_ui.update_suggestion_bar_visibility()
    keyboard.suggestions_ui.update_suggestions()
    pump()


def _detach(widget):
    """Remove ``widget`` from its current container."""
    old_parent = widget.get_parent()
    if old_parent is not None and isinstance(old_parent, Gtk.Container):
        old_parent.remove(widget)


def _offscreen(widget, name, width, height, headerbar=None):
    """Put ``widget`` into an OffscreenWindow and give it an exact size."""
    offscreen = Gtk.OffscreenWindow()
    offscreen.set_name(name)
    if headerbar is not None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.pack_start(headerbar, False, False, 0)
        outer.pack_start(widget, True, True, 0)
        target = outer
    else:
        target = widget
    offscreen.add(target)
    target.set_size_request(width, height)
    offscreen.show_all()
    pump()
    # Offscreen windows never map, so the child widgets can keep the styles
    # they resolved before the keyboard's CSS provider was registered.  Touch
    # the screen CSS once to force a full style re-resolution.
    dummy = Gtk.CssProvider()
    dummy.load_from_data(b"headerbar { }")
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        dummy,
        Gtk.STYLE_PROVIDER_PRIORITY_USER + 1,
    )
    pump()
    Gtk.StyleContext.remove_provider_for_screen(
        Gdk.Screen.get_default(), dummy
    )
    pump()
    stack = [target]
    while stack:
        widget = stack.pop()
        widget.unset_state_flags(Gtk.StateFlags.BACKDROP)
        widget.queue_draw()
        if isinstance(widget, Gtk.Container):
            stack.extend(widget.get_children())
    pump()
    return offscreen


def _capture_pixbuf(offscreen, path):
    pixbuf = offscreen.get_pixbuf()
    if pixbuf is None:
        raise RuntimeError("GTK did not render an offscreen pixbuf")
    pixbuf.savev(str(path), "png", [], [])
    return pixbuf


def _render_transparent_widget(widget, width, height):
    """Render an overlay popup on its own, with a fully transparent window."""
    screen = Gdk.Screen.get_default()
    provider = Gtk.CssProvider()
    provider.load_from_data(
        b"#viboard-main{background-color:transparent;"
        b"background-image:none;border:0;box-shadow:none;}"
    )
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2
    )
    offscreen = None
    try:
        _detach(widget)
        widget.set_no_show_all(False)
        offscreen = Gtk.OffscreenWindow()
        offscreen.set_name("viboard-main")
        offscreen.add(widget)
        widget.set_size_request(width, height)
        offscreen.show_all()
        widget.show_all()
        pump()
        path = Path(CAPTURE_HOME) / "overlay-popup.png"
        _capture_pixbuf(offscreen, path)
        return Image.open(path).convert("RGBA")
    finally:
        Gtk.StyleContext.remove_provider_for_screen(screen, provider)
        if offscreen is not None:
            offscreen.destroy()
        pump()


def _destroy_offscreen(offscreen, keyboard=None):
    offscreen.destroy()
    pump()
    if keyboard is not None:
        keyboard.destroy()
        pump()


def _gradient(width, height, top, bottom):
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(
            int(round(top[i] * (1.0 - ratio) + bottom[i] * ratio))
            for i in range(3)
        )
        draw.line((0, y, width, y), fill=color)
    return image


def _decorate(
    source,
    out_path,
    *,
    padding=28,
    dark=None,
    top=(34, 39, 52),
    bottom=(13, 16, 23),
):
    """Composite a transparent keyboard render on a soft gradient card."""
    keyboard = Image.open(source).convert("RGBA")
    if dark is None:
        dark = sum(keyboard.getpixel((0, 0))[:3]) < 300
    if not dark:
        top, bottom = (238, 241, 247), (206, 213, 226)
    width = keyboard.width + padding * 2
    height = keyboard.height + padding * 2
    background = _gradient(width, height, top, bottom).convert("RGBA")

    # Soft drop shadow made from the keyboard's own alpha channel.
    alpha = keyboard.getchannel("A")
    shadow = Image.new("RGBA", keyboard.size, (0, 0, 0, 0))
    shadow.putalpha(alpha.point(lambda value: int(value * 0.35)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    background.alpha_composite(shadow, (padding, padding + 7))

    background.alpha_composite(keyboard, (padding, padding))
    output = background.convert("RGB")
    output.save(out_path, optimize=True)
    return output


def _font(size):
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    )
    for candidate in candidates:
        if os.path.exists(candidate):
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Keyboard scenarios
# ---------------------------------------------------------------------------


def main_onboard():
    config = _settings(
        language="en",
        text_prediction_enabled=True,
        header_layout=_header_layout(show_close=True),
    )
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (960, 430)
    keyboard.layouts.set_keyboard_layout("en")
    pump()
    _apply_suggestions(keyboard, "en", ["en_US"], "wor")
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)  # detach from the keyboard window
    offscreen = _offscreen(content, "viboard-main", 960, 430)
    out = SCREENSHOTS_DIR / "viboard-main-onboard.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=True)
    return out


def main_lavender():
    _prepare_generated_language("hu", "hu", styles=("compact",))
    config = _settings(
        language="hu",
        theme="lavender",
        text_prediction_enabled=True,
        gesture_enabled=True,
        gesture_visual_feedback_enabled=True,
        header_layout=_header_layout(show_close=True, theme_selector=True),
    )
    config["languages"] = _language_config("hu", "xkb-hu-compact")
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (960, 420)
    keyboard.layouts.set_keyboard_layout("xkb-hu-compact")
    pump()
    _apply_suggestions(keyboard, "hu", ["hu_HU"], "kösz")
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 960, 420)
    out = SCREENSHOTS_DIR / "viboard-main-lavender.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=False)
    return out


def alternatives():
    _prepare_generated_language("hu", "hu", styles=("compact",))
    config = _settings(language="hu", theme="onboard")
    config["languages"] = _language_config("hu", "xkb-hu-compact")
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (960, 420)
    keyboard.layouts.set_keyboard_layout("xkb-hu-compact")
    keyboard.header_ui.use_content_header(True)
    pump()
    popup = keyboard.input.ensure_alternatives_popup()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 960, 420)

    out = SCREENSHOTS_DIR / "viboard-alternatives.png"
    _capture_pixbuf(offscreen, out)

    button = keyboard.grid_ui.key_buttons.get("O")
    options = keyboard.layouts.get_alternatives_for_press("O")
    if button is None or not options:
        _destroy_offscreen(offscreen, keyboard)
        raise RuntimeError("Hungarian generated layout has no O alternatives")
    popup.show_options(button, "O", options, char_mode=True)
    pump()
    overlay_offset = popup.overlay.translate_coordinates(content, 0, 0) or (0, 0)
    popup_x, popup_y = popup.popup_position
    popup_width = popup.grid.get_allocated_width()
    popup_height = popup.grid.get_allocated_height()
    overlay_image = _render_transparent_widget(
        popup.grid, popup_width, popup_height
    )
    base = Image.open(out).convert("RGBA")
    base.alpha_composite(
        overlay_image,
        (
            int(overlay_offset[0] + popup_x),
            int(overlay_offset[1] + popup_y),
        ),
    )
    base.save(out, optimize=True)

    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=True)
    return out


def modifier_options():
    config = _settings(language="en", theme="onboard")
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (960, 400)
    keyboard.layouts.set_keyboard_layout("en")
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 960, 400)

    out = SCREENSHOTS_DIR / "viboard-modifier-options.png"
    _capture_pixbuf(offscreen, out)

    key_event = "Shift_L"
    button = keyboard.grid_ui.key_buttons.get(key_event)
    if button is not None:
        keyboard.input._modifier_press_widget = button
        keyboard.input._modifier_press_key = key_event
        keyboard.input.modifier_states[key_event] = "oneshot"
        keyboard.input.show_modifier_options(key_event)
        pump()
        panel_popup = keyboard.input.modifier_options_popover
        panel = panel_popup.panel
        allocation = panel.get_allocation()
        overlay_offset = panel_popup.overlay.translate_coordinates(
            content, 0, 0
        ) or (0, 0)
        if panel_popup._panel_size_handler is not None:
            panel.disconnect(panel_popup._panel_size_handler)
            panel_popup._panel_size_handler = None
        pad = 10
        panel_image = _render_transparent_widget(
            panel, allocation.width + pad * 2, allocation.height + pad * 2
        )
        base = Image.open(out).convert("RGBA")
        base.alpha_composite(
            panel_image,
            (
                int(overlay_offset[0] + allocation.x - pad),
                int(overlay_offset[1] + allocation.y - pad),
            ),
        )
        base.save(out, optimize=True)

    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=True)
    return out


def _render_gesture_keyboard(theme_id, raw_path):
    width, height = 960, 430
    config = _settings(
        language="en",
        theme=theme_id,
        text_prediction_enabled=True,
        gesture_enabled=True,
        gesture_visual_feedback_enabled=True,
        header_layout=_header_layout(show_close=True, theme_selector=True),
    )
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (width, height)
    keyboard.layouts.set_keyboard_layout("en")
    pump()

    engine = HunspellDictionary("en", ("en_US",))
    engine.ensure_loaded()
    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.suggestions_ui.suggestion_engine = engine
    _ORIGINAL_ENABLE_GESTURE_TYPING(
        keyboard.input, sync_controls=False, save=False
    )
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", width, height)

    controller = keyboard.input.gesture_controller
    word = "hello"
    centers = []
    for letter in word.upper():
        button = keyboard.grid_ui.key_buttons.get(letter)
        if button is None:
            continue
        x, y = controller.translate_widget_point_to_overlay(button)
        allocation = button.get_allocation()
        centers.append(
            (
                x + allocation.width / 2.0,
                y + allocation.height / 2.0,
            )
        )

    samples = []
    for index in range(len(centers) - 1):
        x0, y0 = centers[index]
        x1, y1 = centers[index + 1]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        arch = 10.0 if index % 2 == 0 else -10.0
        for step in range(10):
            t = step / 10.0
            offset = arch * math.sin(math.pi * t)
            samples.append(
                TraceSample(
                    x0 + dx * t + nx * offset,
                    y0 + dy * t + ny * offset,
                    index * 100.0 + t * 100.0,
                )
            )
    if centers:
        samples.append(
            TraceSample(centers[-1][0], centers[-1][1], len(centers) * 100.0)
        )

    controller.show_gesture_feedback(
        [(sample.x, sample.y) for sample in samples], immediate=True
    )
    layout = controller.ensure_layout_snapshot()
    suggestions = controller._decode_gesture(samples, layout, "h")
    if suggestions:
        formatted = [controller.apply_word_case(item) for item in suggestions]
        keyboard.suggestions_ui.current_word = formatted[0]
        keyboard.suggestions_ui.suggestion_override = formatted[:5]
    else:
        keyboard.suggestions_ui.current_word = "hello"
        keyboard.suggestions_ui.suggestion_override = [
            "hello",
            "hell",
            "help",
            "held",
            "helm",
        ]
    revealer = keyboard.suggestions_ui.suggestion_revealer
    if revealer is not None:
        revealer.set_reveal_child(True)
    keyboard.suggestions_ui.update_suggestion_bar_visibility()
    keyboard.suggestions_ui.update_suggestions()
    controller.queue_overlay_draw()
    pump()

    _capture_pixbuf(offscreen, raw_path)
    _destroy_offscreen(offscreen, keyboard)
    return Image.open(raw_path).convert("RGBA")


def gesture_typing():
    raw_path = Path(CAPTURE_HOME) / "gesture-typing-lavender.png"
    frame = _render_gesture_keyboard("lavender", raw_path)
    out = SCREENSHOTS_DIR / "viboard-gesture-typing.png"
    frame.save(out, optimize=True)
    raw_path.unlink(missing_ok=True)
    _decorate(out, out, dark=False)

    gif_frames = []
    gif_path = SCREENSHOTS_DIR / "viboard-gesture-typing.gif"
    for _label, theme_id in THEME_GALLERY:
        raw_path = Path(CAPTURE_HOME) / f"gesture-typing-{theme_id}.png"
        frame = _render_gesture_keyboard(theme_id, raw_path)
        background = _gradient(
            frame.width, frame.height, (26, 30, 41), (11, 13, 19)
        ).convert("RGBA")
        background.alpha_composite(frame, (0, 0))
        gif_frames.append(
            background.convert("P", palette=Image.ADAPTIVE, colors=256)
        )
        raw_path.unlink(missing_ok=True)
    gif_frames[0].save(
        gif_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=1400,
        loop=0,
        optimize=False,
        disposal=2,
    )
    return out, gif_path


def modifier_states():
    config = _settings(
        language="en",
        theme="onboard",
        header_layout=_header_layout(show_close=True),
    )
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (960, 400)
    keyboard.layouts.set_keyboard_layout("en")
    keyboard.input.set_modifier_state("Shift_L", MODIFIER_ONESHOT)
    keyboard.input.set_modifier_state("Ctrl_L", MODIFIER_LOCKED)
    keyboard.input.set_modifier_state("Alt_L", MODIFIER_DIRECT_LOCKED)
    keyboard.input.set_caps_lock_active(True, update_system=False)
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 960, 400)
    out = SCREENSHOTS_DIR / "viboard-modifier-states.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=True)
    return out


def _glass_desktop(width=1280, height=760):
    canvas = _gradient(width, height, (255, 150, 86), (64, 62, 196))
    draw = ImageDraw.Draw(canvas)
    for cx, cy, radius, color in (
        (120, 110, 190, (247, 214, 80)),
        (1140, 150, 230, (255, 86, 158)),
        (90, 690, 210, (22, 196, 188)),
        (1170, 700, 190, (255, 166, 62)),
        (660, 40, 130, (138, 110, 255)),
    ):
        draw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            fill=color,
        )

    # A mock document behind the keyboard so that text and colours both stay
    # sharp outside the glass and become visibly blurred underneath it.
    window_box = (110, 80, 1170, 690)
    draw.rounded_rectangle(
        (window_box[0] + 12, window_box[1] + 18, window_box[2] + 12, window_box[3] + 18),
        radius=24,
        fill=(40, 34, 70),
    )
    draw.rounded_rectangle(window_box, radius=22, fill=(250, 250, 252))
    draw.rounded_rectangle(
        (window_box[0], window_box[1], window_box[2], window_box[1] + 54),
        radius=22,
        fill=(238, 240, 247),
    )
    draw.rectangle(
        (window_box[0], window_box[1] + 32, window_box[2], window_box[1] + 54),
        fill=(238, 240, 247),
    )
    for index, color in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        cx = window_box[0] + 34 + index * 30
        cy = window_box[1] + 27
        draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=color)
    title_font = _font(22)
    body_font = _font(20)
    heading_font = _font(34)
    draw.text(
        (window_box[0] + 130, window_box[1] + 15),
        "Project notes — background content",
        font=title_font,
        fill=(52, 57, 72),
    )
    draw.text(
        (window_box[0] + 42, window_box[1] + 92),
        "Sharp desktop content behind the glass keyboard",
        font=heading_font,
        fill=(30, 34, 48),
    )
    for row, line in enumerate(
        (
            "This text stays crisp above the floating keyboard.",
            "Through the glass you see the same colours and letter shapes softened by blur.",
            "The keyboard itself remains readable because its labels and keys are only translucent.",
        )
    ):
        draw.text(
            (window_box[0] + 44, window_box[1] + 144 + row * 34),
            line,
            font=body_font,
            fill=(76, 82, 100),
        )

    card_colors = (
        (255, 86, 130),
        (255, 170, 44),
        (26, 188, 182),
        (76, 116, 255),
        (166, 104, 255),
    )
    for index, color in enumerate(card_colors):
        x = window_box[0] + 44 + index * 200
        y = window_box[1] + 300
        draw.rounded_rectangle((x, y, x + 170, y + 120), radius=18, fill=color)
        draw.text(
            (x + 18, y + 20),
            f"{index + 1}",
            font=_font(34),
            fill=(255, 255, 255),
        )
        draw.text(
            (x + 18, y + 72),
            "blurred card",
            font=_font(17),
            fill=(255, 255, 255),
        )
    for row in range(4):
        y = window_box[1] + 460 + row * 34
        draw.rounded_rectangle(
            (window_box[0] + 44, y, window_box[0] + 44 + 900, y + 14),
            radius=7,
            fill=(222, 226, 238),
        )
    return canvas.convert("RGBA")


def glass_theme():
    config = _settings(
        language="en",
        theme="glass-slate",
        opacity="1.00",
        header_layout=_header_layout(show_close=True, theme_selector=True),
    )
    keyboard = _make_keyboard(config)
    width, height = 1000, 390
    keyboard.get_size = lambda: (width, height)
    keyboard.layouts.set_keyboard_layout("en")
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", width, height)
    raw_path = Path(CAPTURE_HOME) / "glass-keyboard.png"
    _capture_pixbuf(offscreen, raw_path)
    _destroy_offscreen(offscreen, keyboard)

    desktop = _glass_desktop(1280, 760)
    keyboard_image = Image.open(raw_path).convert("RGBA")
    x = (desktop.width - keyboard_image.width) // 2
    y = desktop.height - keyboard_image.height - 56

    blurred = desktop.filter(ImageFilter.GaussianBlur(16))
    mask = Image.new("L", desktop.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (x, y, x + keyboard_image.width - 1, y + keyboard_image.height - 1),
        radius=0,
        fill=255,
    )
    desktop = Image.composite(blurred, desktop, mask)
    desktop.alpha_composite(keyboard_image, (x, y))

    out = SCREENSHOTS_DIR / "viboard-glass.png"
    desktop.convert("RGB").save(out, optimize=True)
    raw_path.unlink(missing_ok=True)
    return out


def compact_rows():
    _prepare_generated_language("hu", "hu", styles=("compact",))
    config = _settings(
        language="hu",
        text_prediction_enabled=False,
        header_layout=_header_layout(show_close=True),
    )
    config["languages"] = _language_config(
        "hu",
        "xkb-hu-compact",
        {"xkb-hu-compact": {"rows": {"number_row": {"hidden": True}}}},
    )
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (900, 340)
    keyboard.layouts.set_keyboard_layout("xkb-hu-compact")
    pump()
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 900, 340)
    out = SCREENSHOTS_DIR / "viboard-compact-rows.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=True)
    return out


def lockscreen():
    _prepare_generated_language("hu", "hu", styles=("compact",))
    config = _settings(
        language="hu",
        theme="slate",
        lockscreen_height=370,
        text_prediction_enabled=False,
        header_layout=_header_layout(show_close=True),
    )
    config["languages"] = _language_config("hu", "xkb-hu-compact")
    keyboard = _make_keyboard(config, role="lockscreen")
    keyboard.get_size = lambda: (1240, 370)
    keyboard.layouts.set_keyboard_layout("xkb-hu-compact")
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 1240, 370)
    out = SCREENSHOTS_DIR / "viboard-lockscreen.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=True, top=(22, 25, 38), bottom=(7, 9, 15))
    return out


def docked():
    _prepare_generated_language("hu", "hu", styles=("compact",))
    config = _settings(
        language="hu",
        theme="slate",
        window_mode="dock_bottom",
        header_layout=_header_layout(show_close=False),
    )
    config["languages"] = _language_config("hu", "xkb-hu-compact")
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (1440, 360)
    keyboard.layouts.set_keyboard_layout("xkb-hu-compact")
    keyboard.header_ui.use_content_header(True)
    keyboard.panel_mode.dock_edge = "bottom"
    keyboard.panel_mode.install_resize_handle()
    pump()

    content = keyboard.get_child()
    if keyboard.header_ui.header is not None:
        keyboard.header_ui.header.set_has_window(False)
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 1440, 360)
    out = SCREENSHOTS_DIR / "viboard-docked.png"
    h = keyboard.header_ui.header
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)

    # Place the docked panel at the bottom of a plain workspace.
    panel = Image.open(out).convert("RGBA")
    desktop = _gradient(1440, 560, (43, 51, 74), (18, 22, 34)).convert("RGBA")
    desktop.alpha_composite(panel, (0, desktop.height - panel.height))
    desktop.convert("RGB").save(out, optimize=True)
    return out


def _capture_generated_layout(name, style, layout_key, width, height):
    _prepare_generated_language("hu", "hu", styles=(style,))
    config = _settings(
        language="hu",
        header_layout=_header_layout(show_close=True),
    )
    config["languages"] = _language_config("hu", layout_key)
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (width, height)
    keyboard.layouts.set_keyboard_layout(layout_key)
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", width, height)
    out = SCREENSHOTS_DIR / f"viboard-layout-{name}.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=True)
    return out


def layout_mini():
    return _capture_generated_layout(
        "mini", "mini", "xkb-hu-mini", 820, 350
    )


def layout_compact():
    return _capture_generated_layout(
        "compact", "compact", "xkb-hu-compact", 960, 400
    )


def layout_full():
    return _capture_generated_layout(
        "full", "full", "xkb-hu-full", 1120, 430
    )


def layout_full_numpad():
    return _capture_generated_layout(
        "full-numpad",
        "full-numpad",
        "xkb-hu-full-numpad",
        1360,
        430,
    )


def _render_generated_preview(layout_key, width, height):
    """Render one Hungarian XKB-generated layout into an RGBA image."""
    config = _settings(
        language="hu",
        header_layout=_header_layout(show_close=True),
    )
    config["languages"] = _language_config("hu", layout_key)
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (width, height)
    keyboard.layouts.set_keyboard_layout(layout_key)
    pump()
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", width, height)
    path = Path(CAPTURE_HOME) / f"generated-preview-{layout_key}.png"
    _capture_pixbuf(offscreen, path)
    _destroy_offscreen(offscreen, keyboard)
    image = Image.open(path).convert("RGBA")
    path.unlink(missing_ok=True)
    return image


def generated_layouts():
    """Gallery of the four generated Hungarian layout styles."""
    _prepare_generated_language(
        "hu",
        "hu",
        styles=("compact", "full", "full-numpad", "mini"),
    )
    specs = (
        ("Hungarian compact · ISO 105", "xkb-hu-compact", 900, 330),
        ("Hungarian full · ISO 105", "xkb-hu-full", 1000, 380),
        ("Hungarian full + numpad · ISO 105", "xkb-hu-full-numpad", 1240, 380),
        ("Hungarian mini · ISO 105", "xkb-hu-mini", 760, 310),
    )
    frames = [
        (
            label,
            _render_generated_preview(layout_key, width, height),
        )
        for label, layout_key, width, height in specs
    ]

    cell_width = 860
    cell_height = 400
    columns = 2
    rows = 2
    gap = 24
    width = columns * cell_width + (columns + 1) * gap
    height = rows * cell_height + (rows + 1) * gap
    canvas = _gradient(width, height, (32, 37, 49), (15, 18, 26)).convert("RGBA")
    draw = ImageDraw.Draw(canvas)
    label_font = _font(22)
    for index, (label, frame) in enumerate(frames):
        column = index % columns
        row = index // columns
        x = gap + column * (cell_width + gap)
        y = gap + row * (cell_height + gap)
        draw.rounded_rectangle(
            (x, y, x + cell_width, y + cell_height),
            radius=16,
            fill=(42, 48, 63, 255),
        )
        draw.text(
            (x + 24, y + 18),
            label,
            font=label_font,
            fill=(230, 234, 242),
        )
        scaled = frame.copy()
        scaled.thumbnail(
            (cell_width - 48, cell_height - 76), Image.LANCZOS
        )
        canvas.alpha_composite(
            scaled,
            (
                x + (cell_width - scaled.width) // 2,
                y + 60 + (cell_height - 76 - scaled.height) // 2,
            ),
        )

    out = SCREENSHOTS_DIR / "viboard-generated-layouts.png"
    canvas.convert("RGB").save(out, optimize=True)
    return out


# ---------------------------------------------------------------------------
# Settings dialog
# ---------------------------------------------------------------------------


def _settings_base_config(header_layout=None, **overrides):
    _prepare_generated_language("hu", "hu", styles=("compact",))
    if header_layout is None:
        header_layout = _header_layout(show_close=True)
    config = _settings(
        language="hu",
        text_prediction_enabled=True,
        gesture_enabled=True,
        gesture_visual_feedback_enabled=True,
        header_layout=header_layout,
        **overrides,
    )
    config["languages"] = _language_config("hu", "xkb-hu-compact")
    return config


def _find_settings_page(notebook, label):
    for index in range(notebook.get_n_pages()):
        page = notebook.get_nth_page(index)
        if notebook.get_tab_label_text(page) == label:
            return index
    raise RuntimeError(f"Settings tab not found: {label}")


def _capture_settings(name, page_label, size, config, prepare=None):
    keyboard = _make_keyboard(config)
    if prepare is not None:
        prepare(keyboard)

    # The settings dialog uses the desktop GTK theme, so switch to the light
    # Breeze variant for the screenshots and restore it afterwards.
    gtk_settings = Gtk.Settings.get_default()
    old_theme = gtk_settings.get_property("gtk-theme-name")
    old_dark = gtk_settings.get_property("gtk-application-prefer-dark-theme")
    gtk_settings.set_property("gtk-application-prefer-dark-theme", False)
    gtk_settings.set_property("gtk-theme-name", "Breeze")

    keyboard.settings_ui.open_settings_dialog()
    dialog = keyboard.settings_ui.settings_dialog
    dialog.hide()
    notebook = keyboard.settings_ui.settings_notebook
    notebook.set_current_page(_find_settings_page(notebook, page_label))

    child = dialog.get_child()
    _detach(child)

    header = Gtk.HeaderBar()
    header.set_title("Options for Viboard")
    # The action area already has a Close button; a CSD close icon can be hard
    # to see on some GTK themes and would be redundant.
    header.set_show_close_button(False)

    offscreen = _offscreen(
        child, "viboard-settings", size[0], size[1], headerbar=header
    )

    out = SCREENSHOTS_DIR / f"viboard-settings-{name}.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)

    gtk_settings.set_property("gtk-theme-name", old_theme)
    gtk_settings.set_property("gtk-application-prefer-dark-theme", old_dark)
    pump()
    _decorate(out, out, dark=False)
    return out


def settings_typing():
    return _capture_settings(
        "typing", "Typing", (760, 520), _settings_base_config()
    )


def settings_prediction():
    config = _settings_base_config()
    config["languages"]["hu"]["dictionary"] = {
        "source": "auto",
        "generation": "pre_generate",
        "pre_generate_limit": 500000,
        "forms": {
            "prefixes": True,
            "suffixes": True,
            "suffix_chains": True,
            "cross_product": True,
        },
    }

    def prepare(keyboard):
        engine = HunspellDictionary(
            "hu",
            ("hu_HU",),
            dictionary_config=config["languages"]["hu"]["dictionary"],
        )
        engine.ensure_loaded()
        keyboard.suggestions_ui.text_prediction_enabled = True
        keyboard.suggestions_ui.suggestion_engine = engine

    return _capture_settings(
        "prediction", "Prediction", (820, 820), config, prepare=prepare
    )


def settings_layout():
    return _capture_settings(
        "layout", "Layout", (800, 660), _settings_base_config()
    )


def settings_appearance():
    config = _settings_base_config(
        theme="lavender",
        opacity="0.95",
        show_altgr_values=True,
        show_shifted_values="non_letters",
        key_font_family="Noto Sans",
    )
    return _capture_settings(
        "appearance", "Appearance", (760, 560), config
    )


def settings_header():
    config = _settings_base_config(
        header_layout=_header_layout(
            show_close=True,
            include_key_item=True,
            title_text="<b>Viboard</b>",
        )
    )
    return _capture_settings(
        "header", "Header", (880, 840), config
    )


def settings_system():
    return _capture_settings(
        "system", "System", (760, 560), _settings_base_config()
    )


# ---------------------------------------------------------------------------
# Theme gallery and animation
# ---------------------------------------------------------------------------


THEME_GALLERY = [
    ("Onboard Droid", "onboard"),
    ("Black", "black"),
    ("Slate", "slate"),
    ("Blue", "blue"),
    ("Lavender", "lavender"),
    ("White", "white"),
]


def _render_theme(theme_id, path, width=760, height=340):
    config = _settings(language="en", theme=theme_id)
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (width, height)
    keyboard.layouts.set_keyboard_layout("en")
    keyboard.header_ui.use_content_header(True)
    pump()

    content = keyboard.get_child()
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", width, height)
    _capture_pixbuf(offscreen, path)
    _destroy_offscreen(offscreen, keyboard)
    return Image.open(path).convert("RGBA")


def themes_gallery():
    frames = []
    for label, theme_id in THEME_GALLERY:
        frame_path = SCREENSHOTS_DIR / f".theme-{label.lower().replace(' ', '-')}.png"
        frames.append((label, _render_theme(theme_id, frame_path)))
        frame_path.unlink(missing_ok=True)

    cell_width = 820
    cell_height = 420
    columns = 2
    rows = (len(frames) + columns - 1) // columns
    gap = 24
    width = columns * cell_width + (columns + 1) * gap
    height = rows * cell_height + (rows + 1) * gap
    canvas = _gradient(width, height, (32, 37, 49), (15, 18, 26)).convert("RGBA")
    draw = ImageDraw.Draw(canvas)
    label_font = _font(22)

    for index, (label, frame) in enumerate(frames):
        column = index % columns
        row = index // columns
        x = gap + column * (cell_width + gap)
        y = gap + row * (cell_height + gap)
        draw.rounded_rectangle(
            (x, y, x + cell_width, y + cell_height),
            radius=16,
            fill=(42, 48, 63, 255),
        )
        draw.text((x + 24, y + 18), label, font=label_font, fill=(230, 234, 242))
        scaled = frame.copy()
        scaled.thumbnail((cell_width - 48, cell_height - 76), Image.LANCZOS)
        canvas.alpha_composite(
            scaled,
            (x + (cell_width - scaled.width) // 2, y + 60),
        )

    out = SCREENSHOTS_DIR / "viboard-themes.png"
    canvas.convert("RGB").save(out, optimize=True)

    # Animated GIF: the same layout in every theme.
    gif_frames = []
    gif_path = SCREENSHOTS_DIR / "viboard-themes.gif"
    for _label, frame in frames:
        background = _gradient(frame.width, frame.height, (26, 30, 41), (11, 13, 19))
        background = background.convert("RGBA")
        background.alpha_composite(frame, (0, 0))
        gif_frames.append(
            background.convert("P", palette=Image.ADAPTIVE, colors=256)
        )
    gif_frames[0].save(
        gif_path,
        save_all=True,
        append_images=gif_frames[1:],
        duration=1400,
        loop=0,
        optimize=False,
        disposal=2,
    )
    return out, gif_path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


SCENARIOS = {
    "main-onboard": main_onboard,
    "main-lavender": main_lavender,
    "alternatives": alternatives,
    "modifier-options": modifier_options,
    "modifier-states": modifier_states,
    "gesture-typing": gesture_typing,
    "compact-rows": compact_rows,
    "lockscreen": lockscreen,
    "docked": docked,
    "glass": glass_theme,
    "layout-mini": layout_mini,
    "layout-compact": layout_compact,
    "layout-full": layout_full,
    "layout-full-numpad": layout_full_numpad,
    "generated-layouts": generated_layouts,
    "settings-typing": settings_typing,
    "settings-prediction": settings_prediction,
    "settings-layout": settings_layout,
    "settings-appearance": settings_appearance,
    "settings-header": settings_header,
    "settings-system": settings_system,
    "themes": themes_gallery,
}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        action="append",
        choices=sorted(SCENARIOS),
        help="render only this scenario (repeatable)",
    )
    parser.add_argument(
        "--output-dir",
        help="write screenshots to this directory instead of screenshots/",
    )
    parser.add_argument("--list", action="store_true", help="list scenarios")
    return parser.parse_args(argv)


def main(argv=None):
    global SCREENSHOTS_DIR
    args = parse_args(argv)
    if args.list:
        for name in sorted(SCENARIOS):
            print(name)
        return 0

    if args.output_dir:
        SCREENSHOTS_DIR = Path(args.output_dir).expanduser().resolve()
    Gtk.init([])
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    selected = args.only or list(SCENARIOS)
    for name in selected:
        print(f"Rendering {name}…", flush=True)
        result = SCENARIOS[name]()
        paths = result if isinstance(result, tuple) else (result,)
        for path in paths:
            try:
                shown = path.relative_to(REPO_ROOT)
            except ValueError:
                shown = path
            print(f"  wrote {shown}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        shutil.rmtree(CAPTURE_HOME, ignore_errors=True)
