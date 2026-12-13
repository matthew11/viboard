"""Integration tests for XKB-generated layouts and the settings action."""

import os

import pytest

from helpers import pump

from viboard import xkb_layouts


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
    for layout_id in ids.values():
        assert layout_id in keyboard.layouts.keyboard_layouts
    assert "cs" in keyboard.layouts.language_metadata
    assert keyboard.layouts.language_metadata["cs"]["xkb_layout"] == "cz"
    path = os.path.join(
        keyboard.CONFIG_DIR, "languages", "cs", "layouts", "xkb-cz-full.json"
    )
    assert os.path.isfile(path)

    packaged = keyboard.layouts.find_packaged_layout("cs", "cz", "")
    assert packaged == "xkb-cz-full"
    assert "generated" in keyboard.layouts.keyboard_layouts["xkb-cz-full"]["label"].lower()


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
    assert keyboard.layouts.keyboard_layout == "xkb-cz-full"
    assert "xkb-cz-compact" in keyboard.layouts.keyboard_layouts
    assert "xkb-cz-mini" in keyboard.layouts.keyboard_layouts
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

    keyboard.layouts._apply_layout("xkb-cz-mini")
    assert "1" in keyboard.layouts.get_key_alternatives("Q")
    key_event, _modifiers = keyboard.input.character_to_key_event("1")
    assert key_event == "1"

    keyboard.layouts._apply_layout("xkb-cz-compact")
    assert "\\" in keyboard.layouts.get_key_alternatives("Q")

    keyboard.layouts._apply_layout("xkb-cz-full")
    assert keyboard.layouts.get_key_alternatives("Q") == ()
    assert "KP_Plus" in keyboard.grid_ui.key_buttons
    assert "F1" in keyboard.grid_ui.key_buttons


def test_detected_known_language_unknown_variant_generates(keyboard):
    _require_xkb()

    keyboard.language_detector._apply_detected_language(("de", "nodeadkeys"))
    pump()

    assert keyboard.language == "de"
    assert keyboard.layouts.keyboard_layout.startswith("xkb-de-nodeadkeys")
    assert keyboard.generated_layout_warning.is_showing() is True


def test_regenerate_button_updates_the_current_language(keyboard):
    _require_xkb()

    keyboard.layouts.set_keyboard_layout("de")
    keyboard.settings_ui.open_settings_dialog()
    pump()

    button = keyboard.settings_ui.settings_regenerate_xkb_button
    status = keyboard.settings_ui.settings_generated_layout_status
    assert button is not None
    assert status is not None

    button.clicked()
    pump()

    assert "Regenerated" in status.get_text()
    assert "3 layouts" in status.get_text()
    assert "xkb-de-full" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-compact" in keyboard.layouts.keyboard_layouts
    assert "xkb-de-mini" in keyboard.layouts.keyboard_layouts

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_generated_mini_numbers_follow_the_layout(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts("hu", "hu")
    keyboard.layouts._apply_layout("xkb-hu-mini")
    key_event, _modifiers = keyboard.input.character_to_key_event("0")
    assert key_event == "`"
    assert "0" in keyboard.layouts.get_key_alternatives("P")
    assert "á" in keyboard.layouts.get_key_alternatives("A")
    assert "é" in keyboard.layouts.get_key_alternatives("E")
    assert "í" in keyboard.layouts.get_key_alternatives("I")
    assert {"ó", "ö", "ő"}.issubset(
        set(keyboard.layouts.get_key_alternatives("O"))
    )
    assert {"ú", "ü", "ű"}.issubset(
        set(keyboard.layouts.get_key_alternatives("U"))
    )

    keyboard.layouts.ensure_generated_layouts("cs", "cz")
    keyboard.layouts._apply_layout("xkb-cz-mini")
    key_event, modifiers = keyboard.input.character_to_key_event("0")
    assert key_event == "0"
    assert modifiers["Shift_L"] is True
    assert "0" in keyboard.layouts.get_key_alternatives("P")


def test_hu_full_builds_with_function_and_numpad_keys(keyboard):
    keyboard.layouts.set_keyboard_layout("hu-full")
    pump()

    assert keyboard.layouts.keyboard_layout == "hu-full"
    assert "F1" in keyboard.grid_ui.key_buttons
    assert "KP_Plus" in keyboard.grid_ui.key_buttons
    assert "KP_Enter" in keyboard.grid_ui.key_buttons
    assert "LSGT" in keyboard.grid_ui.key_buttons
    assert keyboard.layouts.get_active_row_settings()[0]["gap_bottom"] == 50
    gaps = keyboard.grid_ui._gap_placements
    assert any(gap["col"] == 30 for gap in gaps)
    assert any(gap["col"] == 37 for gap in gaps)

    assert keyboard.input.character_to_key_event("ö")[0] == "0"
    assert keyboard.input.character_to_key_event("í")[0] == "LSGT"


def test_regenerate_generated_language_keeps_the_selected_variant(keyboard):
    _require_xkb()

    keyboard.layouts.ensure_generated_layouts("cs", "cz")
    keyboard.layouts._apply_layout("xkb-cz-mini")
    message = keyboard.layouts.regenerate_current_language()
    pump()

    assert "Regenerated 3 layouts" in message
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
