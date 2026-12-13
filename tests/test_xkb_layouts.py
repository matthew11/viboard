"""Tests for importing layouts from the system XKB configuration."""

import json
import os

import pytest

from viboard import key_templates, layouts, xkb_layouts


def _require_xkb():
    try:
        if not xkb_layouts.available_layouts():
            pytest.skip("xkeyboard-config rules are not installed")
        xkb_layouts.generate_layouts("de", "de")
    except (xkb_layouts.XkbUnavailable, OSError) as exc:
        pytest.skip(f"XKB generation is unavailable: {exc}")


def test_resolve_language_maps_xkb_codes_to_iso_codes():
    _require_xkb()
    assert xkb_layouts.resolve_language("se") == "sv"
    assert xkb_layouts.resolve_language("cz") == "cs"
    assert xkb_layouts.resolve_language("gr") == "el"
    assert xkb_layouts.resolve_language("us") == "en"
    assert xkb_layouts.resolve_language("hu") == "hu"
    assert xkb_layouts.resolve_language("ara") == "ar"
    assert xkb_layouts.resolve_language("il") == "he"


def test_generate_layouts_returns_three_valid_styles():
    _require_xkb()
    generated = xkb_layouts.generate_layouts("de", "de")
    assert set(generated) == {"full", "compact", "mini"}
    for style, data in generated.items():
        assert data["variant"] == f"xkb-{style}"
        assert data["language"] == "de"
        assert data["generated"]["source"] == "xkb"
        assert data["generated"]["style"] == style
        assert data["label"].endswith(", generated)")
        layouts.validate_keyboard_layout(data, "<generated>")
        assert list(data).index("generated") < list(data).index("rows")

    full = generated["full"]
    compact = generated["compact"]
    mini = generated["mini"]
    assert len(full["rows"]) == 6
    assert len(compact["rows"]) == 5
    assert len(mini["rows"]) == 4
    assert "F1" in full["rows"][0]
    assert "KP_Plus" in full["keys"]
    assert "F1" not in compact["keys"]
    assert "1" in mini["keys"]
    assert "1" not in {key for row in mini["rows"] for key in row}
    assert mini["hidden_alternatives"]["Q"] == ["1"]
    assert mini["alternative_include"] == ["accents", "hidden"]
    assert compact["alternative_include"] == [
        "altgr",
        "altgr_shift",
        "rare_letters",
    ]
    assert "alternative_include" not in full
    assert "alternatives" not in mini["keys"]["Q"]
    assert full["row_settings"] == {"0": {"gap_bottom": 50}}
    assert "row_settings" not in compact
    assert "row_settings" not in mini

    # Default sizes are implied by KEY_WIDTHS and are not written.
    assert "width" not in full["keys"]["Q"]
    assert "width" not in full["keys"].get("Space", {})
    assert full["keys"]["`"]["width"] == 2
    assert full["keys"]["Backspace"]["width"] == 4
    assert "width" not in full["keys"]["LSGT"]


def test_mini_declares_hidden_alternatives_and_accent_groups():
    _require_xkb()
    mini = xkb_layouts.generate_layouts("hu", "hu")["mini"]
    assert mini["alternative_include"] == ["accents", "hidden"]
    assert mini["hidden_alternatives"]["Q"] == ["1"]
    assert mini["hidden_alternatives"]["P"] == ["`"]
    assert mini["hidden_alternatives"][","] == [";", "'"]
    assert "'" in mini["keys"]
    visible = {key for row in mini["rows"] for key in row}
    assert "'" not in visible


def test_layout_json_keeps_one_row_per_line():
    _require_xkb()
    generated = xkb_layouts.generate_layouts("de", "de")["compact"]
    text = xkb_layouts._format_layout_json(generated)
    assert text.endswith("\n")
    assert '["Tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"' in text
    assert "        \"Tab\",\n" not in text
    assert json.loads(text) == generated


def test_generate_layouts_uses_lsgt_when_the_keymap_defines_it():
    _require_xkb()
    generated = xkb_layouts.generate_layouts("hu", "hu")
    assert "LSGT" in generated["full"]["keys"]
    assert generated["full"]["keys"]["LSGT"]["label"] == "í"


def test_write_generated_layouts_and_discover(tmp_path):
    _require_xkb()
    generated = xkb_layouts.generate_layouts("cs", "cz")
    written = xkb_layouts.write_generated_layouts(
        str(tmp_path),
        "cs",
        "cz",
        "",
        generated,
        description="Czech",
        write_metadata=True,
    )
    assert len(written) == 3
    for path in written:
        assert os.path.isfile(path)
    discovered = layouts.discover_layouts(
        user_layout_dir=str(tmp_path)
    )
    assert "xkb-cz-full" in discovered
    assert "xkb-cz-compact" in discovered
    assert "xkb-cz-mini" in discovered
    metadata = layouts.discover_language_metadata(
        user_layout_dir=str(tmp_path)
    )
    assert metadata["cs"]["label"] == "Czech"
    assert metadata["cs"]["xkb_layout"] == "cz"
    assert metadata["cs"]["default_portrait"] == "xkb-full"
    with open(written[0], "r", encoding="utf-8") as source:
        stored = json.load(source)
    assert stored["generated"]["source"] == "xkb"
    assert stored["generated"]["layout"] == "cz"


def test_variant_language_does_not_claim_the_base_layout_code(tmp_path):
    _require_xkb()
    generated = xkb_layouts.generate_layouts("ca", "es", "cat")
    xkb_layouts.write_generated_layouts(
        str(tmp_path),
        "ca",
        "es",
        "cat",
        generated,
        description="Catalan",
        write_metadata=True,
    )
    metadata = layouts.discover_language_metadata(
        user_layout_dir=str(tmp_path)
    )
    assert metadata["ca"]["xkb_layout"] == "es"
    assert "ca" in metadata["ca"]["system_codes"]
    assert "es" not in metadata["ca"]["system_codes"]


def test_full_geometry_is_shared_across_languages():
    _require_xkb()
    expected_rows, _geometry = key_templates.render_template(
        key_templates.full_template()
    )
    for language, layout in (("de", "de"), ("cs", "cz"), ("fr", "fr")):
        generated = xkb_layouts.generate_layouts(language, layout)["full"]
        assert generated["rows"] == expected_rows
        assert generated["row_settings"] == {"0": {"gap_bottom": 50}}
        assert generated["keys"]["Ctrl_L"]["width"] == 3
        assert generated["keys"]["Shift_R"]["width"] == 5
        assert generated["keys"]["PrintScreen"]["label"] == "PrtSc"


def test_generated_ids_are_deterministic():
    assert xkb_layouts.generated_layout_ids("cz") == {
        "full": "xkb-cz-full",
        "compact": "xkb-cz-compact",
        "mini": "xkb-cz-mini",
    }
    assert xkb_layouts.generated_layout_ids("de", "nodeadkeys") == {
        "full": "xkb-de-nodeadkeys-full",
        "compact": "xkb-de-nodeadkeys-compact",
        "mini": "xkb-de-nodeadkeys-mini",
    }
