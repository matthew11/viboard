"""Integration tests for XKB-generated layouts and the settings action."""

import functools
import json
import os

import pytest

from helpers import pump, pump_until, visible_border_box

from viboard import xkb_layouts
from viboard.layouts import KeyAlternative


@functools.lru_cache(maxsize=None)
def _require_xkb():
    try:
        if not xkb_layouts.available_layouts():
            pytest.skip("xkeyboard-config rules are not installed")
        xkb_layouts.generate_layouts("de", "de")
    except (xkb_layouts.XkbUnavailable, OSError) as exc:
        pytest.skip(f"XKB generation is unavailable: {exc}")


def _prepare_generated_language(
    keyboard, language, xkb_layout, styles=("full",)
):
    keyboard.layouts.ensure_generated_layouts(
        language, xkb_layout, styles=styles
    )
    keyboard.layouts.set_keyboard_layout(f"xkb-{xkb_layout}-{styles[0]}")


def test_generated_language_appears_in_settings(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts("cs", "cz")
    keyboard.settings_ui.open_settings_dialog()
    pump()

    combo = keyboard.settings_ui.language_combo
    assert combo is not None
    assert combo.set_active_id("cs") is True

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_swedish_xkb_code_maps_to_the_generated_swedish_layout(keyboard):
    _require_xkb()

    keyboard.language_detector._apply_detected_language(("se", ""))
    pump()

    assert keyboard.language == "sv"
    assert keyboard.layouts.keyboard_layout == "xkb-se-compact"
    assert "xkb-se-compact" in keyboard.layouts.keyboard_layouts
    assert keyboard.generated_layout_warning.is_showing() is True


def test_ensure_generated_layouts_registers_czech(keyboard):
    _require_xkb()

    ids, generated = keyboard.layouts.ensure_generated_layouts("cs", "cz")
    assert generated is True
    assert set(ids) == {"compact"}
    for layout_id in ids.values():
        assert layout_id in keyboard.layouts.keyboard_layouts
    assert "cs" in keyboard.layouts.language_metadata
    assert keyboard.layouts.language_metadata["cs"]["xkb_layout"] == "cz"
    assert (
        keyboard.layouts.language_metadata["cs"]["default_portrait"]
        == "xkb-compact"
    )
    path = os.path.join(
        keyboard.CONFIG_DIR,
        "languages",
        "cs",
        "layouts",
        "xkb-cz-compact.json",
    )
    assert os.path.isfile(path)
    for missing_style in ("full", "full-numpad"):
        assert not os.path.isfile(
            os.path.join(
                keyboard.CONFIG_DIR,
                "languages",
                "cs",
                "layouts",
                f"xkb-cz-{missing_style}.json",
            )
        )

    packaged = keyboard.layouts.find_packaged_layout("cs", "cz", "")
    assert packaged == "xkb-cz-compact"
    assert (
        "generated"
        in keyboard.layouts.keyboard_layouts["xkb-cz-compact"]["label"].lower()
    )


def test_layout_detection_failure_shows_actionable_warning(keyboard):
    keyboard.language_detector._apply_detected_language((None, ""))
    pump()

    banner = keyboard.generated_layout_warning
    assert banner.is_showing() is True
    assert "Could not detect" in banner.message_label.get_text()
    detail = banner.detail_label.get_text()
    assert "English fallback layout" in detail
    assert "Settings → Layout" in detail
    assert "~/.config/viboard/languages/<language>/layouts/" in detail
    assert "desktop reports" in detail
    assert banner.close_button.get_visible() is True
    assert keyboard.language == "en"
    assert keyboard.layouts.keyboard_layout == "en"


def test_layout_generation_failure_shows_actionable_warning(keyboard, monkeypatch):
    monkeypatch.setattr(
        keyboard.language_detector,
        "resolve_xkb_language",
        lambda layout, variant=None: "de",
    )

    def fail(*args, **kwargs):
        raise xkb_layouts.XkbUnavailable("libxkbcommon is not installed")

    monkeypatch.setattr(
        keyboard.layouts, "ensure_generated_layouts", fail
    )
    keyboard.language_detector._apply_detected_language(("de", ""))
    pump()

    banner = keyboard.generated_layout_warning
    assert banner.is_showing() is True
    assert "Could not generate layout for de" in banner.message_label.get_text()
    assert "libxkbcommon is not installed" in banner.message_label.get_text()
    detail = banner.detail_label.get_text()
    for expected in (
        "libxkbcommon",
        "xkeyboard-config (xkb-data)",
        "python3-uinput",
        "/usr/share/X11/xkb",
        "~/.config/viboard/languages/<language>/layouts/",
        "English fallback layout",
    ):
        assert expected in detail
    assert banner.close_button.get_visible() is True
    assert keyboard.language == "en"
    assert keyboard.layouts.keyboard_layout == "en"


def test_layout_import_failure_warning_is_hidden_on_lockscreen(make_keyboard):
    lockscreen = make_keyboard(role="lockscreen")
    lockscreen.language_detector._apply_detected_language((None, ""))
    pump()

    assert lockscreen.generated_layout_warning.is_showing() is False


def test_detected_us_uses_packaged_english_fallback_without_warning(keyboard):
    _require_xkb()

    keyboard.language_detector._apply_detected_language(("us", ""))
    pump()

    assert keyboard.language == "en"
    assert keyboard.layouts.keyboard_layout == "en"
    assert keyboard.generated_layout_warning.is_showing() is False


def test_detected_unknown_language_generates_and_warns(keyboard):
    _require_xkb()

    keyboard.language_detector._apply_detected_language(("cz", ""))
    pump()

    assert keyboard.language == "cs"
    assert keyboard.layouts.keyboard_layout == "xkb-cz-compact"
    assert "xkb-cz-compact" in keyboard.layouts.keyboard_layouts
    assert "xkb-cz-full" not in keyboard.layouts.keyboard_layouts
    assert "xkb-cz-full-numpad" not in keyboard.layouts.keyboard_layouts
    assert "xkb-cz-mini" not in keyboard.layouts.keyboard_layouts
    assert keyboard.generated_layout_warning.is_showing() is True

    # A second detection of the same layout must not hide the notice that has
    # not been dismissed yet.
    keyboard.language_detector._apply_detected_language(("cz", ""))
    pump()
    assert keyboard.generated_layout_warning.is_showing() is True

    # Switching to the packaged English fallback clears the notice.
    keyboard.language_detector._apply_detected_language(("us", ""))
    pump()
    assert keyboard.language == "en"
    assert keyboard.layouts.keyboard_layout == "en"
    assert keyboard.generated_layout_warning.is_showing() is False

    keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("full", "full-numpad", "mini")
    )
    keyboard.layouts._apply_layout("xkb-cz-mini")
    assert "1" in keyboard.layouts.get_key_alternatives("Q")
    key_event, _modifiers = keyboard.input.character_to_key_event("1")
    assert key_event == "1"

    keyboard.layouts._apply_layout("xkb-cz-compact")
    assert "\\" in keyboard.layouts.get_key_alternatives("Q")

    keyboard.layouts._apply_layout("xkb-cz-full")
    assert keyboard.layouts.get_key_alternatives("Q") == ()
    assert "KP_Plus" not in keyboard.grid_ui.key_buttons
    assert "F1" in keyboard.grid_ui.key_buttons

    keyboard.layouts._apply_layout("xkb-cz-full-numpad")
    assert "KP_Plus" in keyboard.grid_ui.key_buttons
    assert "F1" in keyboard.grid_ui.key_buttons


def test_detected_known_language_unknown_variant_generates(keyboard):
    _require_xkb()

    keyboard.language_detector._apply_detected_language(("de", "nodeadkeys"))
    pump()

    assert keyboard.language == "de"
    assert keyboard.layouts.keyboard_layout.startswith("xkb-de-nodeadkeys")
    assert keyboard.generated_layout_warning.is_showing() is True


def test_regenerate_button_updates_the_current_language(keyboard, monkeypatch):
    _require_xkb()

    _prepare_generated_language(keyboard, "de", "de", styles=("mini",))
    keyboard.settings_ui.open_settings_dialog()
    pump()

    button = keyboard.settings_ui.settings_regenerate_xkb_button
    status = keyboard.settings_ui.settings_generated_layout_status
    checks = keyboard.settings_ui.settings_generated_layout_checks
    assert button is not None
    assert status is not None
    assert set(checks) == {"full", "full-numpad", "compact", "mini"}
    assert {style for style, check in checks.items() if check.get_active()} == {
        "compact"
    }
    monkeypatch.setattr(
        keyboard.settings_ui,
        "confirm_regenerate_xkb_layouts",
        lambda styles, arrangement=None: True,
    )

    button.clicked()
    pump()

    assert "Regenerated" in status.get_text()
    assert "1 layout" in status.get_text()
    assert "xkb-de-compact" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-full" not in keyboard.layouts.keyboard_layouts
    assert "xkb-de-full-numpad" not in keyboard.layouts.keyboard_layouts
    assert "xkb-de-mini" in keyboard.layouts.keyboard_layouts

    checks["full"].set_active(True)
    checks["full-numpad"].set_active(True)
    checks["mini"].set_active(True)
    button.clicked()
    pump()

    assert "4 layouts" in status.get_text()
    assert "ISO 105" in status.get_text()
    assert "xkb-de-full" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-full-numpad" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-compact" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-mini" in keyboard.layouts.keyboard_layouts

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_layout_arrangement_control_selects_generation_format(
    keyboard, isolated_home, monkeypatch
):
    _require_xkb()

    _prepare_generated_language(keyboard, "de", "de", styles=("full",))
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    combo = settings_ui.settings_generated_arrangement_combo
    assert combo is not None
    assert combo.get_active_id() == "iso105"
    assert keyboard.xkb_arrangement == "iso105"

    combo.set_active_id("ansi104")
    pump()
    assert keyboard.xkb_arrangement == "ansi104"
    assert keyboard.config["settings"]["xkb_arrangement"] == "ansi104"

    asked = []

    def confirm(styles, arrangement=None):
        asked.append((styles, arrangement))
        return True

    monkeypatch.setattr(
        settings_ui, "confirm_regenerate_xkb_layouts", confirm
    )
    button = settings_ui.settings_regenerate_xkb_button
    status = settings_ui.settings_generated_layout_status
    button.clicked()
    pump()

    assert asked == [(("compact",), "ansi104")]
    assert "ANSI 104" in status.get_text()
    path = (
        isolated_home
        / "languages"
        / "de"
        / "layouts"
        / "xkb-de-compact.json"
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["generated"]["arrangement"] == "ansi104"
    assert "LSGT" not in data["keys"]
    assert data["keys"]["Shift_L"]["width"] == 5

    combo.set_active_id("iso105")
    pump()
    button.clicked()
    pump()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["generated"]["arrangement"] == "iso105"
    assert "LSGT" in data["keys"]
    assert data["keys"]["Shift_L"]["width"] == 3

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_generated_arrangement_combo is None


def test_auto_generated_layouts_follow_arrangement_setting(
    keyboard, isolated_home
):
    _require_xkb()

    keyboard.xkb_arrangement = "ansi104"
    ids, generated = keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("compact",)
    )
    assert generated is True
    assert ids == {"compact": "xkb-cz-compact"}
    path = (
        isolated_home
        / "languages"
        / "cs"
        / "layouts"
        / "xkb-cz-compact.json"
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["generated"]["arrangement"] == "ansi104"
    assert "LSGT" not in data["keys"]
    assert data["keys"]["Shift_L"]["width"] == 5


def test_regenerate_button_can_be_cancelled_before_overwriting(
    keyboard, monkeypatch
):
    _require_xkb()

    _prepare_generated_language(keyboard, "de", "de", styles=("full",))
    keyboard.settings_ui.open_settings_dialog()
    pump()

    asked = []

    def confirm(styles, arrangement=None):
        asked.append((styles, arrangement))
        return False

    monkeypatch.setattr(
        keyboard.settings_ui, "confirm_regenerate_xkb_layouts", confirm
    )
    button = keyboard.settings_ui.settings_regenerate_xkb_button
    status = keyboard.settings_ui.settings_generated_layout_status
    button.clicked()
    pump()

    assert asked == [(("compact",), "iso105")]
    assert "cancelled" in status.get_text().lower()
    assert "xkb-de-compact" not in keyboard.layouts.keyboard_layouts

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_regenerate_confirmation_warns_about_overwriting(
    keyboard, monkeypatch
):
    from viboard import settings_dialog

    calls = {}

    class FakeDialog:
        def __init__(self, **kwargs):
            calls["text"] = kwargs.get("text")

        def add_buttons(self, *args):
            calls["buttons"] = args

        def set_default_response(self, response):
            calls["default"] = response

        def format_secondary_text(self, text):
            calls["secondary"] = text

        def run(self):
            return settings_dialog.Gtk.ResponseType.CANCEL

        def destroy(self):
            calls["destroyed"] = True

    monkeypatch.setattr(
        settings_dialog.Gtk, "MessageDialog", FakeDialog
    )
    controller = keyboard.settings_ui
    assert (
        controller.confirm_regenerate_xkb_layouts(("full", "compact"))
        is False
    )
    assert "overwrite" in calls["text"].lower()
    assert "iso 105" in calls["secondary"].lower()
    assert "full" in calls["secondary"].lower()
    assert "compact" in calls["secondary"].lower()
    assert "manual changes" in calls["secondary"].lower()
    assert (
        calls["default"] == settings_dialog.Gtk.ResponseType.CANCEL
    )
    assert calls["destroyed"] is True


def test_regenerate_button_requires_a_selected_variant(keyboard):
    _require_xkb()

    _prepare_generated_language(keyboard, "de", "de", styles=("full",))
    keyboard.settings_ui.open_settings_dialog()
    pump()

    button = keyboard.settings_ui.settings_regenerate_xkb_button
    status = keyboard.settings_ui.settings_generated_layout_status
    checks = keyboard.settings_ui.settings_generated_layout_checks
    for check in checks.values():
        check.set_active(False)

    button.clicked()
    pump()

    assert "Select at least one" in status.get_text()
    assert "xkb-de-compact" not in keyboard.layouts.keyboard_layouts

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_generated_iso_full_layout_renders_l_shaped_enter(keyboard):
    _require_xkb()

    keyboard.xkb_arrangement = "iso105"
    keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("full",)
    )
    keyboard.layouts._apply_layout("xkb-cz-full")
    pump()

    assert keyboard.layouts.current_layout_error is None
    assert "Enter" in keyboard.grid_ui.key_buttons
    assert "LSGT" in keyboard.grid_ui.key_buttons
    assert "\\" in keyboard.grid_ui.key_buttons
    placements = keyboard.grid_ui.get_key_placements()
    enter_parts = sorted(
        (p["row"], p["col"], p["width"], p["height"])
        for p in placements
        if p["key"] == "Enter"
    )
    assert enter_parts == [(2, 27, 3, 1), (3, 28, 2, 1)]
    slash = next(p for p in placements if p["key"] == "\\")
    assert (slash["row"], slash["col"], slash["width"]) == (3, 26, 2)
    lsgt = next(p for p in placements if p["key"] == "LSGT")
    assert (lsgt["row"], lsgt["col"], lsgt["width"]) == (4, 3, 2)


def test_generated_mini_digits_follow_the_layout(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("mini",)
    )
    keyboard.layouts._apply_layout("xkb-cz-mini")
    key_event, modifiers = keyboard.input.character_to_key_event("0")
    assert key_event == "0"
    assert modifiers["Shift_L"] is True
    assert "0" in keyboard.layouts.get_key_alternatives("P")


def test_generated_compact_and_mini_expose_function_key_alternatives(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("compact", "mini")
    )
    keyboard.layouts._apply_layout("xkb-cz-compact")
    assert keyboard.layouts.get_row_key_alternatives("1") == (
        KeyAlternative("F1", "F1"),
    )
    assert keyboard.layouts.get_row_key_alternatives("=") == (
        KeyAlternative("F12", "F12"),
    )
    assert keyboard.layouts.get_row_key_alternatives("Tab") == (
        KeyAlternative("Esc", "Esc"),
    )
    assert keyboard.layouts.get_row_key_alternatives("Backspace") == (
        KeyAlternative("Del", "Del"),
    )
    assert keyboard.layouts.get_row_key_alternatives("PageUp") == (
        KeyAlternative("Home", "Home"),
    )
    assert keyboard.layouts.get_row_key_alternatives("PageDown") == (
        KeyAlternative("End", "End"),
    )
    assert "F1" in [
        label
        for label, _value in keyboard.layouts.get_alternatives_for_press("1")
    ]

    keyboard.layouts._apply_layout("xkb-cz-mini")
    assert "1" in keyboard.layouts.get_key_alternatives("Q")
    assert "2" in keyboard.layouts.get_key_alternatives("W")
    assert "0" in keyboard.layouts.get_key_alternatives("P")
    assert keyboard.layouts.get_row_key_alternatives("Q") == (
        KeyAlternative("F1", "F1"),
    )
    assert keyboard.layouts.get_row_key_alternatives("PageUp") == (
        KeyAlternative("Home", "Home"),
    )
    assert keyboard.layouts.get_row_key_alternatives("PageDown") == (
        KeyAlternative("End", "End"),
    )
    assert keyboard.layouts.get_row_key_alternatives("P") == (
        KeyAlternative("F10", "F10"),
    )
    assert keyboard.layouts.get_row_key_alternatives("Tab") == (
        KeyAlternative("Esc", "Esc"),
        KeyAlternative("F11", "F11"),
    )
    assert keyboard.layouts.get_row_key_alternatives("Backspace") == (
        KeyAlternative("F12", "F12"),
        KeyAlternative("Del", "Del"),
    )


def test_generated_mini_merges_punctuation_keys(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("mini",)
    )
    keyboard.layouts._apply_layout("xkb-cz-mini")
    pump()

    assert "." in keyboard.grid_ui.key_buttons
    assert "," not in keyboard.grid_ui.key_buttons
    assert "/" not in keyboard.grid_ui.key_buttons
    assert keyboard.grid_ui.get_button_label(".") == "."
    punctuation_alternatives = keyboard.layouts.get_key_alternatives(".")
    assert "," in punctuation_alternatives
    assert ";" in punctuation_alternatives
    assert "-" in punctuation_alternatives

    assert keyboard.layouts.get_row_key_alternatives("PageUp") == (
        KeyAlternative("Home", "Home"),
    )
    assert keyboard.layouts.get_row_key_alternatives("PageDown") == (
        KeyAlternative("End", "End"),
    )


def test_generated_compact_all_accents_includes_visible_accents(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "de", "de", styles=("compact",)
    )
    keyboard.layouts._apply_layout("xkb-de-compact")
    pump()
    assert "ä" in keyboard.layouts.get_key_alternatives("A")

    config = dict(keyboard.layouts.get_layout_config())
    config["alternative_include"] = ("accents",)
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.invalidate_effective_layout()
    keyboard.layouts.refresh_key_alternatives()
    assert "ä" not in keyboard.layouts.get_key_alternatives("A")


def test_generated_compact_has_l_shaped_enter_and_updated_widths(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("compact",)
    )
    keyboard.layouts._apply_layout("xkb-cz-compact")
    keyboard.show_all()
    pump()

    enter_placements = sorted(
        (
            placement["row"],
            placement["col"],
            placement["width"],
            placement["height"],
        )
        for _button, placement in keyboard.grid_ui.key_button_placements
        if placement["key"] == "Enter"
    )
    assert enter_placements == [(1, 29, 2, 1), (2, 26, 5, 1)]
    enter_parts = {
        (placement["row"], placement["col"]): placement
        for _button, placement in keyboard.grid_ui.key_button_placements
        if placement["key"] == "Enter"
    }
    top_part = enter_parts[(1, 29)]
    bottom_part = enter_parts[(2, 26)]
    assert top_part["joins"]["bottom"] is True
    assert top_part["joins"]["bottom-left"] is True
    assert top_part["joins"]["bottom-right"] is True
    assert top_part["joins"]["top-left"] is False
    assert top_part["joins"]["top-right"] is False
    assert bottom_part["joins"]["top"] is True
    assert bottom_part["joins"]["top-left"] is False
    assert bottom_part["joins"]["top-right"] is True
    assert bottom_part["joins"]["bottom-left"] is False
    assert bottom_part["joins"]["bottom-right"] is False
    assert "Enter" in keyboard.grid_ui.key_buttons
    enter_buttons = {
        placement["row"]: button
        for button, placement in keyboard.grid_ui.key_button_placements
        if placement["key"] == "Enter"
    }
    gap_buttons = keyboard.grid_ui.key_join_gaps["Enter"]
    assert len(gap_buttons) == 1

    def join_boxes():
        return (
            visible_border_box(
                gap_buttons[0], keyboard.grid_ui.join_layer
            ),
            visible_border_box(
                enter_buttons[1], keyboard.grid_ui.join_layer
            ),
            visible_border_box(
                enter_buttons[2], keyboard.grid_ui.join_layer
            ),
        )

    def join_gap_aligned():
        allocation = gap_buttons[0].get_allocation()
        if (
            not gap_buttons[0].get_mapped()
            or allocation.width <= 1
            or allocation.height <= 1
        ):
            return False
        gap, top, bottom = join_boxes()
        return gap[1] == top[3] and gap[3] == bottom[1]

    assert pump_until(join_gap_aligned)
    gap_box, top_box, bottom_box = join_boxes()
    assert gap_box[0] == max(top_box[0], bottom_box[0])
    assert gap_box[2] == min(top_box[2], bottom_box[2])
    assert gap_box[1] == top_box[3]
    assert gap_box[3] == bottom_box[1]
    assert gap_box[3] - gap_box[1] == 2
    assert keyboard.grid_ui.get_key_metrics("\\")[0] == 2
    assert keyboard.grid_ui.get_key_metrics("Backspace")[0] == 5
    assert keyboard.grid_ui.get_key_metrics("Space")[0] == 13
    assert keyboard.grid_ui.get_key_metrics("Ctrl_L")[0] == 2
    assert not any(
        gap["row"] == 1 and gap["col"] >= 29
        for gap in keyboard.grid_ui._gap_placements
    )

    assert keyboard.layouts.set_row_hidden("number_row", True) is True
    pump()
    hidden_enter_placements = sorted(
        (
            placement["row"],
            placement["col"],
            placement["width"],
            placement["height"],
        )
        for _button, placement in keyboard.grid_ui.key_button_placements
        if placement["key"] == "Enter"
    )
    assert hidden_enter_placements == [(1, 26, 5, 1)]
    assert keyboard.grid_ui.key_join_gaps.get("Enter", []) == []
    backspace_alternatives = [
        (placement["row"], placement["col"], placement["width"])
        for _button, placement in keyboard.grid_ui.key_button_placements
        if placement["key"] == "BackspaceAlt"
    ]
    assert backspace_alternatives == [(0, 27, 4)]
    assert keyboard.grid_ui.get_key_metrics("BackspaceAlt")[0] == 4

    assert keyboard.layouts.set_row_hidden("number_row", False) is True
    pump()
    restored_enter_placements = sorted(
        (
            placement["row"],
            placement["col"],
            placement["width"],
            placement["height"],
        )
        for _button, placement in keyboard.grid_ui.key_button_placements
        if placement["key"] == "Enter"
    )
    assert restored_enter_placements == [(1, 29, 2, 1), (2, 26, 5, 1)]


def test_generated_compact_number_row_is_hideable_with_takeover(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "cs", "cz", styles=("compact",)
    )
    keyboard.layouts._apply_layout("xkb-cz-compact")
    pump()

    assert keyboard.layouts.get_row_visibility_options() == (
        {
            "id": "number_row",
            "label": "Number row",
            "hidden": False,
        },
    )
    assert keyboard.layouts.get_row_key_alternatives("Q") == ()
    assert "\\" in keyboard.grid_ui.key_buttons
    assert "Backspace" in keyboard.grid_ui.key_buttons
    assert "BackspaceAlt" not in keyboard.grid_ui.key_buttons
    visible_effective = keyboard.layouts.get_effective_layout()
    assert keyboard.layouts.get_effective_layout() is visible_effective

    assert keyboard.layouts.set_row_hidden("number_row", True) is True
    pump()

    hidden_effective = keyboard.layouts.get_effective_layout()
    assert hidden_effective is not visible_effective
    assert keyboard.layouts.get_effective_layout() is hidden_effective
    assert "1" not in keyboard.grid_ui.key_buttons
    assert "Q" in keyboard.grid_ui.key_buttons
    assert "\\" not in keyboard.grid_ui.key_buttons
    assert "Backspace" not in keyboard.grid_ui.key_buttons
    assert "BackspaceAlt" in keyboard.grid_ui.key_buttons
    assert keyboard.layouts.get_key_alternatives("BackspaceAlt")
    q_alternatives = keyboard.layouts.get_row_key_alternatives("Q")
    assert [item.key_event for item in q_alternatives] == ["1", "F1"]
    bracket_alternatives = keyboard.layouts.get_row_key_alternatives("]")
    assert [item.key_event for item in bracket_alternatives] == ["=", "F12"]

    assert keyboard.layouts.set_row_hidden("number_row", False) is True
    pump()
    assert "1" in keyboard.grid_ui.key_buttons
    assert "\\" in keyboard.grid_ui.key_buttons
    assert "Backspace" in keyboard.grid_ui.key_buttons
    assert "BackspaceAlt" not in keyboard.grid_ui.key_buttons
    assert keyboard.layouts.get_row_key_alternatives("Q") == ()


def test_generated_full_function_row_is_hideable(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "de", "de", styles=("full",)
    )
    keyboard.layouts._apply_layout("xkb-de-full")
    pump()

    assert keyboard.layouts.get_row_visibility_options() == (
        {
            "id": "function_row",
            "label": "Function row",
            "hidden": False,
        },
    )
    assert "F1" in keyboard.grid_ui.key_buttons

    assert keyboard.layouts.set_row_hidden("function_row", True) is True
    pump()
    assert "F1" not in keyboard.grid_ui.key_buttons
    assert len(keyboard.layouts.get_active_key_rows()) == 5

    assert keyboard.layouts.set_row_hidden("function_row", False) is True
    pump()
    assert "F1" in keyboard.grid_ui.key_buttons
    assert len(keyboard.layouts.get_active_key_rows()) == 6


def test_regenerate_generated_language_keeps_the_selected_variant(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts(
        "cs",
        "cz",
        styles=("full", "full-numpad", "compact", "mini"),
    )
    keyboard.layouts._apply_layout("xkb-cz-mini")
    message = keyboard.layouts.regenerate_current_language()
    pump()

    assert "Regenerated 1 layout" in message
    assert keyboard.layouts.keyboard_layout == "xkb-cz-mini"


def test_shift_label_prefers_the_explicit_shift_level(keyboard):
    _require_xkb()
    _prepare_generated_language(keyboard, "fr", "fr", styles=("compact",))
    keyboard.input.update_modifier("Shift_L", True)
    pump()

    # The French 2 key shows "é" unshifted but its Shift level is "2"; the
    # explicit level must win over the automatic uppercase label.
    assert keyboard.grid_ui.get_button_label("2") == "2"

    keyboard.input.update_modifier("Shift_L", False)
    pump()
    assert keyboard.grid_ui.get_button_label("2") == "é"
