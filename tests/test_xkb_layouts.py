"""Tests for importing layouts from the system XKB configuration."""

import functools
import json
import os

import pytest

from viboard import key_templates, layouts
from viboard.platform import xkb_layouts


@functools.lru_cache(maxsize=None)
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


def test_generate_layouts_defaults_to_compact():
    _require_xkb()
    generated = xkb_layouts.generate_layouts("de", "de")
    assert set(generated) == {"compact"}
    layouts.validate_keyboard_layout(generated["compact"], "<generated>")
    with pytest.raises(ValueError):
        xkb_layouts.generate_layouts("de", "de", styles=())


def test_generate_layouts_returns_requested_styles():
    _require_xkb()
    generated = xkb_layouts.generate_layouts(
        "de",
        "de",
        styles=("full", "full-numpad", "compact", "mini"),
    )
    assert set(generated) == {"full", "full-numpad", "compact", "mini"}
    for style, data in generated.items():
        assert data["variant"] == f"xkb-{style}"
        assert data["language"] == "de"
        assert data["generated"]["source"] == "xkb"
        assert data["generated"]["style"] == style
        assert data["generated"]["arrangement"] == "iso105"
        assert data["label"].endswith(", generated)")
        layouts.validate_keyboard_layout(data, "<generated>")
        assert list(data).index("generated") < list(data).index("rows")

    full = generated["full"]
    full_numpad = generated["full-numpad"]
    compact = generated["compact"]
    mini = generated["mini"]
    assert len(full["rows"]) == 6
    assert len(full_numpad["rows"]) == 6
    assert len(compact["rows"]) == 5
    assert len(mini["rows"]) == 4
    assert "F1" in full["rows"][0]
    assert "F1" in full_numpad["rows"][0]
    assert "Shift_R" in full["keys"]
    assert "Shift_R" not in compact["keys"]
    assert "Shift_R" not in mini["keys"]
    assert "PageUp" in compact["keys"]
    assert "PageDown" in compact["keys"]
    assert "PageUp" in mini["keys"]
    assert "PageDown" in mini["keys"]
    assert "KP_Plus" not in full["keys"]
    assert "KP_Plus" in full_numpad["keys"]
    assert full["keys"]["\\"]["width"] == 2
    assert full_numpad["keys"]["\\"]["width"] == 2
    assert full["keys"]["Enter"]["width"] == 3
    assert full["keys"]["Enter"]["shape"] == [
        {"dx": 0, "dy": 0, "width": 3, "height": 1},
        {"dx": 1, "dy": 1, "width": 2, "height": 1},
    ]
    assert "F1" not in {key for row in compact["rows"] for key in row}
    assert "F1" not in compact["keys"]
    assert compact["hidden_alternatives"]["1"] == ["F1"]
    assert compact["hidden_alternatives"]["0"] == ["F10"]
    assert compact["hidden_alternatives"]["-"] == ["F11"]
    assert compact["hidden_alternatives"]["="] == ["F12"]
    assert "1" in mini["keys"]
    assert "1" not in {key for row in mini["rows"] for key in row}
    assert mini["hidden_alternatives"]["Q"] == ["1", "F1"]
    assert mini["hidden_alternatives"]["P"] == ["0", "F10"]
    assert mini["hidden_alternatives"]["Tab"] == ["Esc", "F11"]
    assert mini["hidden_alternatives"]["Backspace"] == ["F12", "Del"]
    assert compact["hidden_alternatives"]["Backspace"] == ["Del"]
    assert compact["hidden_alternatives"]["BackspaceAlt"] == ["\\", "Del"]
    assert compact["hidden_alternatives"]["Tab"] == ["Esc"]
    assert compact["hidden_alternatives"]["PageUp"] == ["Home"]
    assert compact["hidden_alternatives"]["PageDown"] == ["End"]
    assert mini["hidden_alternatives"]["PageUp"] == ["Home"]
    assert mini["hidden_alternatives"]["PageDown"] == ["End"]
    assert "F12" not in mini["keys"]
    assert mini["alternative_include"] == ["all_accents", "hidden"]
    assert compact["alternative_include"] == [
        "all_accents",
        "altgr",
        "altgr_shift",
        "rare_letters",
        "hidden",
    ]
    assert "alternative_include" not in full
    assert "alternative_include" not in full_numpad
    assert "alternatives" not in mini["keys"]["Q"]
    expected_full_row_settings = {
        "0": {
            "id": "function_row",
            "label": "Function row",
            "hideable": True,
            "gap_bottom": 50,
        }
    }
    assert full["row_settings"] == expected_full_row_settings
    assert full_numpad["row_settings"] == expected_full_row_settings
    assert compact["row_settings"] == {
        "0": {
            "id": "number_row",
            "label": "Number row",
            "hideable": True,
        },
        "1": {
            "takeover_rows": [
                {"id": "number_row", "offset": 0},
            ],
        },
    }
    assert "row_settings" not in mini

    # Default sizes are implied by KEY_WIDTHS and are not written.
    assert "width" not in full["keys"]["Q"]
    assert "width" not in full["keys"].get("Space", {})
    assert full["keys"]["`"]["width"] == 2
    assert full["keys"]["Backspace"]["width"] == 4
    assert "width" not in full["keys"]["LSGT"]
    assert "width" not in compact["keys"]["Ctrl_L"]
    assert compact["keys"]["Space"]["width"] == 13
    assert compact["keys"]["BackspaceAlt"]["width"] == 4
    assert compact["keys"]["Enter"]["shape"] == [
        {
            "dx": 3,
            "dy": -1,
            "width": 2,
            "height": 1,
            "visible_when": {"row": "number_row", "hidden": False},
        },
        {"dx": 0, "dy": 0, "width": 5, "height": 1},
    ]


def test_generated_layouts_omit_default_labels_and_empty_keys():
    _require_xkb()
    generated = xkb_layouts.generate_layouts(
        "de",
        "de",
        styles=("full", "full-numpad", "compact", "mini"),
    )
    for data in generated.values():
        for key, attributes in data["keys"].items():
            assert attributes
            assert attributes.get("label") != key
    assert "Esc" not in generated["full"]["keys"]
    assert "F1" not in generated["compact"]["keys"]
    assert "F12" not in generated["mini"]["keys"]


def test_generated_compact_swaps_backslash_for_backspace_when_number_row_is_hidden():
    _require_xkb()
    compact = xkb_layouts.generate_layouts(
        "cs", "cz", styles=("compact",)
    )["compact"]
    assert compact["rows"][1][-2:] == ["\\", "BackspaceAlt"]
    assert compact["keys"]["\\"]["visible_when"] == {
        "row": "number_row",
        "hidden": False,
    }
    assert compact["keys"]["BackspaceAlt"] == {
        "label": "⭠",
        "width": 4,
        "visible_when": {"row": "number_row", "hidden": True},
    }
    assert compact["hidden_alternatives"]["BackspaceAlt"] == ["\\", "Del"]
    full = xkb_layouts.generate_layouts(
        "cs", "cz", styles=("full",)
    )["full"]
    assert "BackspaceAlt" not in full["keys"]
    assert "visible_when" not in full["keys"]["\\"]


def test_mini_declares_hidden_alternatives_and_accent_groups():
    _require_xkb()
    mini = xkb_layouts.generate_layouts(
        "hu", "hu", styles=("mini",)
    )["mini"]
    assert mini["alternative_include"] == ["all_accents", "hidden"]
    assert mini["hidden_alternatives"]["Q"] == ["1", "F1"]
    assert mini["hidden_alternatives"]["P"] == ["`", "F10"]
    assert mini["hidden_alternatives"]["Tab"] == ["Esc", "F11"]
    assert mini["hidden_alternatives"]["Backspace"] == ["F12", "Del"]
    assert mini["hidden_alternatives"]["."] == [
        ",",
        ";",
        "'",
        "/",
        "[",
        "]",
        "\\",
        "LSGT",
        "-",
        "=",
        "`",
    ]
    assert "," not in mini["hidden_alternatives"]
    assert "/" not in mini["hidden_alternatives"]
    assert "'" in mini["keys"]
    visible = {key for row in mini["rows"] for key in row}
    assert "'" not in visible
    assert "," not in visible
    assert "/" not in visible
    assert "." in visible


def test_layout_json_keeps_one_row_per_line():
    _require_xkb()
    generated = xkb_layouts.generate_layouts("de", "de")["compact"]
    text = xkb_layouts._format_layout_json(generated)
    assert text.endswith("\n")
    assert '["Tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"' in text
    assert "        \"Tab\",\n" not in text
    assert '    "1": ["F1"],\n    "2": ["F2"],' in text
    assert '    "1": [\n' not in text
    assert json.loads(text) == generated


def test_generate_layouts_supports_ansi104_and_iso105_arrangements():
    _require_xkb()
    iso = xkb_layouts.generate_layouts(
        "hu", "hu", styles=("full",), arrangement="iso105"
    )["full"]
    assert iso["generated"]["arrangement"] == "iso105"
    assert iso["keys"]["LSGT"]["label"] == "í"
    assert "LSGT" in iso["rows"][4]
    assert iso["keys"]["\\"]["width"] == 2
    assert "\\" in iso["rows"][3]
    assert iso["keys"]["Enter"]["width"] == 3
    assert "shape" in iso["keys"]["Enter"]
    assert iso["keys"]["Shift_L"]["width"] == 3
    assert iso["keys"]["Shift_R"]["width"] == 5

    ansi = xkb_layouts.generate_layouts(
        "hu", "hu", styles=("full",), arrangement="ansi104"
    )["full"]
    assert ansi["generated"]["arrangement"] == "ansi104"
    assert "LSGT" not in ansi["keys"]
    assert all("LSGT" not in row for row in ansi["rows"])
    assert "í" not in {
        attributes.get("label")
        for attributes in ansi["keys"].values()
    }
    assert ansi["keys"]["\\"]["width"] == 3
    assert "\\" in ansi["rows"][2]
    assert "\\" not in ansi["rows"][3]
    assert ansi["keys"]["Enter"]["width"] == 4
    assert "shape" not in ansi["keys"]["Enter"]
    assert ansi["keys"]["Shift_L"]["width"] == 4
    assert ansi["keys"]["Shift_R"]["width"] == 6

    assert iso["id"] == ansi["id"] == "xkb-hu-full"
    assert iso["variant"] == ansi["variant"] == "xkb-full"
    with pytest.raises(ValueError):
        xkb_layouts.generate_layouts(
            "hu", "hu", arrangement="unknown"
        )


def test_write_generated_layouts_and_discover(tmp_path):
    _require_xkb()
    generated = xkb_layouts.generate_layouts(
        "cs",
        "cz",
        styles=("full", "full-numpad", "compact", "mini"),
    )
    written = xkb_layouts.write_generated_layouts(
        str(tmp_path),
        "cs",
        "cz",
        "",
        generated,
        description="Czech",
        write_metadata=True,
    )
    assert len(written) == 4
    for path in written:
        assert os.path.isfile(path)
    discovered = layouts.discover_layouts(
        user_layout_dir=str(tmp_path)
    )
    assert "xkb-cz-full" in discovered
    assert "xkb-cz-full-numpad" in discovered
    assert "xkb-cz-compact" in discovered
    assert "xkb-cz-mini" in discovered
    metadata = layouts.discover_language_metadata(
        user_layout_dir=str(tmp_path)
    )
    assert metadata["cs"]["label"] == "Czech"
    assert metadata["cs"]["xkb_layout"] == "cz"
    assert metadata["cs"]["default_portrait"] == "xkb-compact"
    with open(written[0], "r", encoding="utf-8") as source:
        stored = json.load(source)
    assert stored["generated"]["source"] == "xkb"
    assert stored["generated"]["layout"] == "cz"


def test_write_generated_layouts_writes_only_selected_styles(tmp_path):
    _require_xkb()
    generated = xkb_layouts.generate_layouts(
        "cs", "cz", styles=("mini",)
    )
    written = xkb_layouts.write_generated_layouts(
        str(tmp_path),
        "cs",
        "cz",
        "",
        generated,
        description="Czech",
        write_metadata=True,
    )
    assert len(written) == 1
    assert os.path.basename(written[0]) == "xkb-cz-mini.json"
    discovered = layouts.discover_layouts(
        user_layout_dir=str(tmp_path)
    )
    generated_ids = {
        layout_id
        for layout_id in discovered
        if layout_id.startswith("xkb-cz-")
    }
    assert generated_ids == {"xkb-cz-mini"}
    metadata = layouts.discover_language_metadata(
        user_layout_dir=str(tmp_path)
    )
    assert metadata["cs"]["default_portrait"] == "xkb-mini"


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
    expected_rows = {
        style: key_templates.render_template(
            key_templates.get_template(style)
        )[0]
        for style in ("full", "full-numpad")
    }
    expected_row_settings = {
        "0": {
            "id": "function_row",
            "label": "Function row",
            "hideable": True,
            "gap_bottom": 50,
        }
    }
    for language, layout in (("de", "de"), ("cs", "cz"), ("fr", "fr")):
        generated = xkb_layouts.generate_layouts(
            language,
            layout,
            styles=("full", "full-numpad"),
        )
        for style in ("full", "full-numpad"):
            data = generated[style]
            assert data["rows"] == expected_rows[style]
            assert data["row_settings"] == expected_row_settings
            assert data["keys"]["Ctrl_L"]["width"] == 3
            assert data["keys"]["Shift_R"]["width"] == 5
            assert data["keys"]["PrintScreen"]["label"] == "PrtSc"
        assert "KP_Plus" not in generated["full"]["keys"]
        assert "KP_Plus" in generated["full-numpad"]["keys"]


def test_generated_ids_are_deterministic():
    assert xkb_layouts.generated_layout_ids("cz") == {
        "full": "xkb-cz-full",
        "full-numpad": "xkb-cz-full-numpad",
        "compact": "xkb-cz-compact",
        "mini": "xkb-cz-mini",
    }
    assert xkb_layouts.generated_layout_ids("de", "nodeadkeys") == {
        "full": "xkb-de-nodeadkeys-full",
        "full-numpad": "xkb-de-nodeadkeys-full-numpad",
        "compact": "xkb-de-nodeadkeys-compact",
        "mini": "xkb-de-nodeadkeys-mini",
    }
