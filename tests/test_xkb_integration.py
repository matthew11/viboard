"""Integration tests for XKB-generated layouts and the settings action."""

import functools
import os

import pytest

from helpers import pump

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


def test_swedish_xkb_code_maps_to_the_packaged_swedish_layout(keyboard):
    _require_xkb()

    keyboard.language_detector._apply_detected_language(("se", ""))
    pump()

    assert keyboard.language == "sv"
    assert keyboard.layouts.keyboard_layout == "sv"
    assert keyboard.generated_layout_warning.is_showing() is False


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


def test_detected_packaged_layout_does_not_generate_or_warn(keyboard):
    _require_xkb()

    keyboard.language_detector._apply_detected_language(("de", ""))
    pump()

    assert keyboard.language == "de"
    assert keyboard.layouts.keyboard_layout == "de"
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

    # Switching to a packaged layout clears the notice.
    keyboard.language_detector._apply_detected_language(("de", ""))
    pump()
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

    keyboard.layouts.set_keyboard_layout("de")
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
        lambda styles: True,
    )

    button.clicked()
    pump()

    assert "Regenerated" in status.get_text()
    assert "1 layout" in status.get_text()
    assert "xkb-de-compact" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-full" not in keyboard.layouts.keyboard_layouts
    assert "xkb-de-full-numpad" not in keyboard.layouts.keyboard_layouts
    assert "xkb-de-mini" not in keyboard.layouts.keyboard_layouts

    checks["full"].set_active(True)
    checks["full-numpad"].set_active(True)
    checks["mini"].set_active(True)
    button.clicked()
    pump()

    assert "4 layouts" in status.get_text()
    assert "xkb-de-full" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-full-numpad" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-compact" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-mini" in keyboard.layouts.keyboard_layouts

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_regenerate_button_can_be_cancelled_before_overwriting(
    keyboard, monkeypatch
):
    _require_xkb()

    keyboard.layouts.set_keyboard_layout("de")
    keyboard.settings_ui.open_settings_dialog()
    pump()

    asked = []

    def confirm(styles):
        asked.append(styles)
        return False

    monkeypatch.setattr(
        keyboard.settings_ui, "confirm_regenerate_xkb_layouts", confirm
    )
    button = keyboard.settings_ui.settings_regenerate_xkb_button
    status = keyboard.settings_ui.settings_generated_layout_status
    button.clicked()
    pump()

    assert asked == [("compact",)]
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
    assert "full" in calls["secondary"].lower()
    assert "compact" in calls["secondary"].lower()
    assert "manual changes" in calls["secondary"].lower()
    assert (
        calls["default"] == settings_dialog.Gtk.ResponseType.CANCEL
    )
    assert calls["destroyed"] is True


def test_regenerate_button_requires_a_selected_variant(keyboard):
    _require_xkb()

    keyboard.layouts.set_keyboard_layout("de")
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
    keyboard.layouts.set_keyboard_layout("fr")
    keyboard.input.update_modifier("Shift_L", True)
    pump()

    # The French 2 key shows "é" unshifted but its Shift level is "2"; the
    # explicit level must win over the automatic uppercase label.
    assert keyboard.grid_ui.get_button_label("2") == "2"

    keyboard.input.update_modifier("Shift_L", False)
    pump()
    assert keyboard.grid_ui.get_button_label("2") == "é"
