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
import json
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

from viboard import window as window_module  # noqa: E402
from viboard import xkb_layouts  # noqa: E402
from viboard.dictionary.dictionaries import HunspellDictionary  # noqa: E402
from viboard.keyboard_input import KeyboardInputController  # noqa: E402
from viboard.language_detection import LanguageDetectionController  # noqa: E402
from viboard.ui.appearance import default_appearance  # noqa: E402
from viboard.ui.suggestion_bar import SuggestionBarController  # noqa: E402
from viboard.ui.tray import TrayController  # noqa: E402

# ---------------------------------------------------------------------------
# Test-suite style stubs: no hardware, no tray, no desktop probing.
# ---------------------------------------------------------------------------

class FakeInputBackend:
    """Swallow injected key events; screenshots do not need a real uinput."""

    def __init__(self, *args, **kwargs):
        self.key_map = None

    def set_key_map(self, key_map):
        self.key_map = key_map

    def emit_key(self, key_event, modifiers=None, **kwargs):
        pass

    def press(self, *args, **kwargs):
        pass

    def release(self, *args, **kwargs):
        pass


window_module.UInputBackend = FakeInputBackend
window_module.NullInputBackend = FakeInputBackend
TrayController.create_tray_icon = lambda self: None
KeyboardInputController.enable_gesture_typing = lambda self, **kwargs: None
SuggestionBarController.preload_suggestions = lambda self: False
LanguageDetectionController.detect_system_language = lambda self: None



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


def _settings(**overrides):
    """Return a complete settings dict with sensible screenshot defaults."""
    header_layout = overrides.pop("header_layout", None)
    appearance_keys = (
        "style_variant",
        "bg_color",
        "opacity",
        "show_altgr_values",
        "show_shifted_values",
        "key_font_family",
    )
    appearance_values = {
        key: overrides.pop(key)
        for key in appearance_keys
        if key in overrides
    }
    appearance = default_appearance()
    for mode in ("floating", "docked"):
        appearance[mode].update(appearance_values)
        if header_layout is not None:
            appearance[mode]["header"] = header_layout[mode]

    settings = {
        "appearance": appearance,
        "text_prediction_enabled": False,
        "start_minimized": False,
        "tray_icon_enabled": False,
        "layout_lock": False,
        "key_repeat_enabled": True,
        "key_repeat_interval_ms": 100,
        "lockscreen_height": 370,
        "window_mode": "floating",
        "xkb_arrangement": "iso105",
        "dock_height": 320,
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


def _header_item(item_id):
    return {"id": item_id, "options": {}}


def _header_layout(show_close=True, height=46, theme_selector=False):
    left = [
        _header_item("layout_lock"),
        _header_item("key_repeat"),
        _header_item("auto_visibility"),
        _header_item("layout_selector"),
    ]
    floating_right = ([_header_item("theme_selector")] if theme_selector else []) + [
        _header_item("opacity"),
        _header_item("menu"),
    ]
    return {
        "floating": {
            "enabled": True,
            "show_close": show_close,
            "height": height,
            "left": list(left),
            "center": [_header_item("title")],
            "right": floating_right,
        },
        "docked": {
            "enabled": True,
            "show_close": False,
            "height": 40,
            "left": list(left),
            "center": [_header_item("title")],
            "right": [
                _header_item("theme_selector"),
                _header_item("opacity"),
                _header_item("menu"),
            ],
        },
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
    _apply_suggestions(keyboard, "en", ["en_US"], "you")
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
        style_variant="enhanced",
        bg_color="230,230,250",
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
    header = keyboard.header_ui.header
    _detach(content)
    offscreen = _offscreen(content, "viboard-main", 960, 420)
    out = SCREENSHOTS_DIR / "viboard-main-lavender.png"
    _capture_pixbuf(offscreen, out)
    _destroy_offscreen(offscreen, keyboard)
    _decorate(out, out, dark=False)
    return out


def alternatives():
    _prepare_generated_language("hu", "hu", styles=("compact",))
    config = _settings(language="hu", style_variant="onboard")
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
    config = _settings(language="en", style_variant="onboard")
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
        window_mode="dock_bottom",
        style_variant="enhanced",
        bg_color="51,65,85",
        header_layout=_header_layout(show_close=False),
    )
    config["languages"] = _language_config("hu", "xkb-hu-compact")
    keyboard = _make_keyboard(config)
    keyboard.get_size = lambda: (1440, 360)
    keyboard.layouts.set_keyboard_layout("xkb-hu-compact")
    keyboard.header_ui.use_content_header(True)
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


def _capture_settings(name, page_index, size=(700, 620)):
    _prepare_generated_language("hu", "hu", styles=("compact",))
    config = _settings(
        language="hu",
        text_prediction_enabled=True,
        gesture_enabled=True,
        gesture_visual_feedback_enabled=True,
    )
    config["languages"] = _language_config("hu", "xkb-hu-compact")
    keyboard = _make_keyboard(config)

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
    notebook.set_current_page(page_index)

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


def settings_general():
    return _capture_settings("general", 0, size=(700, 500))


def settings_typing():
    return _capture_settings("typing", 1, size=(700, 500))


def settings_layout():
    return _capture_settings("layout", 2, size=(720, 640))


def settings_header():
    return _capture_settings("header", 4, size=(760, 720))


# ---------------------------------------------------------------------------
# Theme gallery and animation
# ---------------------------------------------------------------------------


THEME_GALLERY = [
    ("Onboard Droid", {"style_variant": "onboard"}),
    ("Black", {"style_variant": "enhanced", "bg_color": "0,0,0"}),
    ("Slate", {"style_variant": "enhanced", "bg_color": "51,65,85"}),
    ("Blue", {"style_variant": "enhanced", "bg_color": "0,0,110"}),
    ("Lavender", {"style_variant": "enhanced", "bg_color": "230,230,250"}),
    ("White", {"style_variant": "enhanced", "bg_color": "255,255,255"}),
]


def _render_theme(theme_settings, path, width=760, height=340):
    config = _settings(language="en", **theme_settings)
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
    for label, theme in THEME_GALLERY:
        frame_path = SCREENSHOTS_DIR / f".theme-{label.lower().replace(' ', '-')}.png"
        frames.append((label, _render_theme(theme, frame_path)))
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
    "compact-rows": compact_rows,
    "lockscreen": lockscreen,
    "docked": docked,
    "layout-mini": layout_mini,
    "layout-compact": layout_compact,
    "layout-full": layout_full,
    "layout-full-numpad": layout_full_numpad,
    "generated-layouts": generated_layouts,
    "settings-general": settings_general,
    "settings-typing": settings_typing,
    "settings-layout": settings_layout,
    "settings-header": settings_header,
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
    parser.add_argument("--list", action="store_true", help="list scenarios")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.list:
        for name in sorted(SCENARIOS):
            print(name)
        return 0

    Gtk.init([])
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    selected = args.only or list(SCENARIOS)
    for name in selected:
        print(f"Rendering {name}…", flush=True)
        result = SCENARIOS[name]()
        if isinstance(result, tuple):
            for path in result:
                print(f"  wrote {path.relative_to(REPO_ROOT)}")
        else:
            print(f"  wrote {result.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        shutil.rmtree(CAPTURE_HOME, ignore_errors=True)
