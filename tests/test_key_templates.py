"""Tests for the shared physical keyboard geometry templates."""

import json

import pytest

from viboard import key_templates


@pytest.mark.parametrize(
    "name", ["full", "full-numpad", "compact", "mini"]
)
@pytest.mark.parametrize(
    "arrangement",
    [
        key_templates.ARRANGEMENT_ANSI104,
        key_templates.ARRANGEMENT_ISO105,
    ],
)
def test_templates_validate_and_render(name, arrangement):
    template = key_templates.get_template(name, arrangement=arrangement)
    assert key_templates.validate_template(template) is True
    rows, geometry = key_templates.render_template(template)
    assert len(rows) == template.rows
    assert all(len(row) for row in rows)
    assert set(geometry) == {placement.key for placement in template.placements}
    assert all(
        width <= template.width for width, _height in geometry.values()
    )


def test_template_arrangement_is_normalized_and_validated():
    assert key_templates.normalize_arrangement(None) == "iso105"
    assert key_templates.normalize_arrangement("ANSI 104") == "ansi104"
    assert key_templates.normalize_arrangement("iso-105") == "iso105"
    assert key_templates.normalize_arrangement("unknown") == "iso105"
    with pytest.raises(ValueError):
        key_templates.get_template("full", arrangement="unknown")


def test_full_template_omits_numpad():
    template = key_templates.full_template()
    geometry = {
        placement.key: (placement.width, placement.height)
        for placement in template.placements
    }
    assert geometry["Esc"] == (2, 1)
    assert "KP_Plus" not in geometry
    assert "KP_Enter" not in geometry
    assert "NumLock" not in geometry
    rows, _geometry = key_templates.render_template(template)
    assert len(rows) == 6
    assert "F12" in rows[0]
    assert "KP_Enter" not in rows[4]
    assert template.width == 37
    assert rows[0][:8] == [
        "Esc",
        " ",
        " ",
        "F1",
        "F2",
        "F3",
        "F4",
        " ",
    ]
    assert rows[0][12] == " "
    assert rows[0][13] == "F9"
    assert rows[0][17] == " "
    assert rows[0][18] == "PrintScreen"
    assert rows[0][19] == "ScrollLock"
    assert rows[0][20] == "Pause"
    assert rows[0][-1] == "Pause"
    assert rows[1][-1] == "PageUp"
    assert rows[2][-1] == "PageDown"
    assert rows[5][-1] == "→"
    assert template.row_settings == {
        0: {
            "id": "function_row",
            "label": "Function row",
            "hideable": True,
            "gap_bottom": 50,
        }
    }

    placements = {placement.key: placement for placement in template.placements}
    assert placements["F1"].col == placements["2"].col == 4
    assert (placements["↑"].row, placements["↑"].col) == (4, 33)
    assert placements["End"].col == 33
    assert (placements["→"].row, placements["→"].col) == (5, 35)
    assert placements["PageDown"].col == 35
    assert placements["←"].col == 31
    assert placements["Delete"].col == 31
    assert placements["↓"].col == 33
    assert placements["PrintScreen"].col == placements["Insert"].col == 31
    assert placements["ScrollLock"].col == placements["Home"].col == 33
    assert placements["Pause"].col == placements["PageUp"].col == 35
    assert (
        placements["Insert"].col
        - (placements["Backspace"].col + placements["Backspace"].width)
        == 1
    )
    assert (
        placements["PageUp"].col + placements["PageUp"].width
        == 37
    )
    assert placements["Shift_R"].col == 25
    assert placements["Shift_R"].width == 5
    assert placements["Shift_L"].width == 3
    assert placements["LSGT"].col == 3
    assert placements["LSGT"].width == 2
    assert (placements["Enter"].row, placements["Enter"].col) == (2, 27)
    assert placements["Enter"].width == 3
    assert template.shapes["Enter"] == (
        (0, 0, 3, 1),
        (1, 1, 2, 1),
    )
    assert (placements["\\"].row, placements["\\"].col) == (3, 26)
    assert placements["\\"].width == 2
    assert "\\" not in rows[2]
    assert "\\" in rows[3]
    assert "Enter" in rows[2]
    assert "LSGT" in rows[4]
    assert placements["Space"].col == 9
    assert placements["Space"].width == 12
    for key in ("Ctrl_L", "Super_L", "Alt_L", "Alt_R", "Super_R", "Ctrl_R"):
        assert placements[key].width == 3
    assert (
        placements["Ctrl_R"].col + placements["Ctrl_R"].width
        == placements["Shift_R"].col + placements["Shift_R"].width
        == placements["Enter"].col + placements["Enter"].width
        == 30
    )


def test_full_template_ansi104_geometry():
    template = key_templates.full_template(
        arrangement=key_templates.ARRANGEMENT_ANSI104
    )
    placements = {placement.key: placement for placement in template.placements}
    assert "LSGT" not in placements
    assert placements["Shift_L"].col == 0
    assert placements["Shift_L"].width == 4
    assert placements["Shift_R"].col == 24
    assert placements["Shift_R"].width == 6
    assert (placements["\\"].row, placements["\\"].col) == (2, 27)
    assert placements["\\"].width == 3
    assert (placements["Enter"].row, placements["Enter"].col) == (3, 26)
    assert placements["Enter"].width == 4
    assert template.shapes == {}
    rows, _geometry = key_templates.render_template(template)
    assert "LSGT" not in rows[4]
    assert "\\" in rows[2]
    assert "\\" not in rows[3]
    assert "Enter" in rows[3]


def test_full_numpad_template_contains_numpad_shapes():
    template = key_templates.full_numpad_template()
    geometry = {
        placement.key: (placement.width, placement.height)
        for placement in template.placements
    }
    assert geometry["Esc"] == (2, 1)
    assert geometry["KP_Plus"] == (2, 2)
    assert geometry["KP_Enter"] == (2, 2)
    assert geometry["KP_0"] == (4, 1)
    rows, _geometry = key_templates.render_template(template)
    assert len(rows) == 6
    assert "F12" in rows[0]
    assert "KP_Enter" in rows[4]
    assert template.width == 46
    assert rows[0][18] == "PrintScreen"
    assert rows[0][19] == "ScrollLock"
    assert rows[0][20] == "Pause"
    assert template.row_settings == {
        0: {
            "id": "function_row",
            "label": "Function row",
            "hideable": True,
            "gap_bottom": 50,
        }
    }

    placements = {placement.key: placement for placement in template.placements}
    assert placements["F1"].col == placements["2"].col == 4
    assert (placements["↑"].row, placements["↑"].col) == (4, 33)
    assert placements["End"].col == 33
    assert (placements["→"].row, placements["→"].col) == (5, 35)
    assert placements["PageDown"].col == 35
    assert placements["←"].col == 31
    assert placements["Delete"].col == 31
    assert placements["↓"].col == 33
    assert placements["PrintScreen"].col == placements["Insert"].col == 31
    assert placements["ScrollLock"].col == placements["Home"].col == 33
    assert placements["Pause"].col == placements["PageUp"].col == 35
    assert (
        placements["Insert"].col
        - (placements["Backspace"].col + placements["Backspace"].width)
        == 1
    )
    assert (
        placements["NumLock"].col
        - (placements["PageUp"].col + placements["PageUp"].width)
        == 1
    )
    assert placements["LSGT"].col == 3
    assert template.shapes["Enter"] == (
        (0, 0, 3, 1),
        (1, 1, 2, 1),
    )
    assert (
        placements["Ctrl_R"].col + placements["Ctrl_R"].width
        == placements["Shift_R"].col + placements["Shift_R"].width
        == placements["Enter"].col + placements["Enter"].width
        == 30
    )


def test_compact_template_has_no_function_row_or_numpad():
    template = key_templates.compact_template()
    keys = {placement.key for placement in template.placements}
    assert "F1" not in keys
    assert "KP_Plus" not in keys
    assert "Backspace" in keys
    assert "Space" in keys
    assert template.row_settings == {
        0: {
            "id": "number_row",
            "label": "Number row",
            "hideable": True,
        },
        1: {
            "takeover_rows": [
                {"id": "number_row", "offset": 0},
            ],
        },
    }


@pytest.mark.parametrize(
    "arrangement",
    [
        key_templates.ARRANGEMENT_ISO105,
        key_templates.ARRANGEMENT_ANSI104,
    ],
)
def test_compact_template_replaces_right_shift_with_page_keys(arrangement):
    include_lsgt = arrangement == key_templates.ARRANGEMENT_ISO105
    template = key_templates.compact_template(arrangement=arrangement)
    placements = {placement.key: placement for placement in template.placements}
    assert template.width == 31
    assert "Shift_R" not in placements
    assert placements["Shift_L"].col == 0
    assert placements["Shift_L"].width == (3 if include_lsgt else 5)
    if include_lsgt:
        assert placements["LSGT"].col == 3
    else:
        assert "LSGT" not in placements
    assert placements["Z"].col == 5
    assert placements[","].col == 19
    assert placements["/"].col == 23
    assert placements["PageUp"].col == 25
    assert placements["↑"].col == 27
    assert placements["PageDown"].col == 29
    assert (
        placements["PageDown"].col + placements["PageDown"].width == 31
    )
    assert placements["Backspace"].col == 26
    assert placements["Backspace"].width == 5
    assert placements["\\"].col == 27
    assert placements["\\"].width == 2
    assert placements["Enter"].col == 26
    assert placements["Enter"].width == 5
    assert template.shapes["Enter"] == (
        (3, -1, 2, 1, {"row": "number_row", "hidden": False}),
        (0, 0, 5, 1),
    )
    rows, _geometry = key_templates.render_template(template)
    assert rows[1][-1] == "\\"
    assert placements["Ctrl_L"].width == 2
    assert placements["Super_L"].col == 2
    assert placements["Alt_L"].col == 4
    assert placements["Space"].col == 6
    assert placements["Space"].width == 13
    assert placements["Alt_R"].col == 19
    assert placements["Super_R"].col == 21
    assert placements["Ctrl_R"].col == 23
    assert placements["←"].col == 25
    assert placements["↓"].col == 27
    assert placements["→"].col == 29
    assert (
        placements["→"].col + placements["→"].width == 31
    )


def test_mini_template_uses_page_keys_instead_of_right_shift():
    template = key_templates.mini_template()
    placements = {placement.key: placement for placement in template.placements}
    assert template.width == 26
    assert "Shift_R" not in placements
    assert "Super_R" not in placements
    assert "Ctrl_R" not in placements
    assert "," not in placements
    assert "/" not in placements
    assert "," in template.hidden
    assert "/" in template.hidden
    assert placements["Tab"].width == 2
    assert placements["Q"].col == 2
    assert placements["P"].col == 20
    assert placements["Backspace"].col == 22
    assert placements["Backspace"].width == 4
    assert (
        placements["Backspace"].col + placements["Backspace"].width == 26
    )
    assert placements["CapsLock"].col == 0
    assert placements["CapsLock"].width == 3
    assert placements["A"].col == 3
    assert placements["Enter"].col == 21
    assert placements["Enter"].width == 5
    assert placements["Enter"].col + placements["Enter"].width == 26
    assert placements["Shift_L"].col == 0
    assert placements["Shift_L"].width == 4
    assert placements["Z"].col == 4
    assert placements["."].col == 18
    assert placements["."].width == 2
    assert placements["PageUp"].row == 2
    assert placements["PageUp"].col == 20
    assert placements["↑"].row == 2
    assert placements["↑"].col == 22
    assert placements["PageDown"].row == 2
    assert placements["PageDown"].col == 24
    assert placements["Alt_R"].col == 18
    assert placements["←"].col == 20
    assert placements["←"].width == 2
    assert placements["↓"].col == 22
    assert placements["↓"].width == 2
    assert placements["→"].col == 24
    assert placements["→"].width == 2
    assert placements["→"].col + placements["→"].width == 26
    assert template.hidden_alternatives["."] == (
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
    )
    ansi = key_templates.mini_template(
        arrangement=key_templates.ARRANGEMENT_ANSI104
    )
    assert "LSGT" in ansi.hidden
    assert "LSGT" in ansi.hidden_alternatives["."]


@pytest.mark.parametrize(
    ("name", "arrangement"),
    [
        ("compact", key_templates.ARRANGEMENT_ANSI104),
        ("compact", key_templates.ARRANGEMENT_ISO105),
        ("full", key_templates.ARRANGEMENT_ANSI104),
        ("full", key_templates.ARRANGEMENT_ISO105),
        ("full-numpad", key_templates.ARRANGEMENT_ANSI104),
        ("full-numpad", key_templates.ARRANGEMENT_ISO105),
    ],
)
def test_main_block_arrangement_geometry(name, arrangement):
    template = key_templates.get_template(name, arrangement=arrangement)
    placements = {placement.key: placement for placement in template.placements}
    last_key = placements["\\"]
    if name == "compact":
        assert (last_key.row, last_key.col) == (1, 27)
        assert last_key.width == 2
        assert last_key.col + last_key.width == 29
        assert placements["Enter"].col == 26
        assert placements["Enter"].width == 5
        assert placements["Enter"].col + placements["Enter"].width == 31
    elif arrangement == key_templates.ARRANGEMENT_ANSI104:
        assert (last_key.row, last_key.col) == (2, 27)
        assert last_key.width == 3
        assert last_key.col + last_key.width == 30
        assert placements["Enter"].col == 26
        assert placements["Enter"].width == 4
        assert placements["Enter"].col + placements["Enter"].width == 30
    else:
        assert (last_key.row, last_key.col) == (3, 26)
        assert last_key.width == 2
        assert last_key.col + last_key.width == 28
        assert placements["Enter"].col == 27
        assert placements["Enter"].width == 3
        assert placements["Enter"].col + placements["Enter"].width == 30
    assert ("LSGT" in placements) == (
        arrangement == key_templates.ARRANGEMENT_ISO105
    )


def test_mini_template_hides_numbers_and_punctuation():
    template = key_templates.mini_template()
    assert template.width == 26
    rows, _geometry = key_templates.render_template(template)
    visible = {key for row in rows for key in row if key != " "}
    assert len(rows) == 4
    for hidden in ("1", "2", "3", "0", ";", "[", "\\", "'"):
        assert hidden in template.hidden
        assert hidden not in visible
    assert "Q" in template.hidden_alternatives
    assert "1" in template.hidden_alternatives["Q"]


def test_templates_reject_overlaps():
    template = key_templates.Template(
        name="broken",
        rows=1,
        width=4,
        placements=(
            key_templates.Placement("A", 0, 0, 2),
            key_templates.Placement("B", 0, 1, 2),
        ),
    )
    with pytest.raises(ValueError):
        key_templates.validate_template(template)
