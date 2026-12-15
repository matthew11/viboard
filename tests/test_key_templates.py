"""Tests for the shared physical keyboard geometry templates."""

import json

import pytest

from viboard import key_templates, layouts


@pytest.mark.parametrize(
    "name", ["full", "full-numpad", "compact", "mini"]
)
@pytest.mark.parametrize("include_lsgt", [True, False])
def test_templates_validate_and_render(name, include_lsgt):
    template = key_templates.get_template(name, include_lsgt=include_lsgt)
    assert key_templates.validate_template(template) is True
    rows, geometry = key_templates.render_template(template)
    assert len(rows) == template.rows
    assert all(len(row) for row in rows)
    assert set(geometry) == {placement.key for placement in template.placements}
    assert all(
        width <= template.width for width, _height in geometry.values()
    )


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
    assert template.row_settings == {0: {"gap_bottom": 50}}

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
    assert placements["Enter"].col == 26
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
    assert template.row_settings == {0: {"gap_bottom": 50}}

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


@pytest.mark.parametrize("name", ["compact", "full", "full-numpad"])
def test_main_block_last_key_reaches_the_enter_column(name):
    template = key_templates.get_template(name)
    placements = {placement.key: placement for placement in template.placements}
    last_key = placements["\\"]
    assert last_key.width == 3
    assert last_key.col == 27
    assert last_key.col + last_key.width == 30
    assert placements["Enter"].col + placements["Enter"].width == 30


def test_mini_template_hides_numbers_and_punctuation():
    template = key_templates.mini_template()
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


def test_hu_full_uses_the_full_template():
    discovered = layouts.discover_layouts(
        user_layout_dir="/nonexistent-viboard-user-layouts"
    )
    config = layouts.load_keyboard_layout(discovered["hu-full"]["path"])
    assert len(config["rows"]) == 6
    assert "F1" in config["rows"][0]
    assert "KP_Plus" not in config["key_heights"]
    assert "KP_Enter" not in config["key_heights"]
    assert config["labels"]["`"] == "0"
    assert "LSGT" not in config["key_widths"]
    assert config["altgr_shift"]
    assert config["row_settings"][0]["gap_bottom"] == 50


def test_hu_full_numpad_uses_the_full_numpad_template():
    discovered = layouts.discover_layouts(
        user_layout_dir="/nonexistent-viboard-user-layouts"
    )
    config = layouts.load_keyboard_layout(
        discovered["hu-full-numpad"]["path"]
    )
    assert len(config["rows"]) == 6
    assert "F1" in config["rows"][0]
    assert config["key_heights"]["KP_Plus"] == 2
    assert config["key_heights"]["KP_Enter"] == 2
    assert config["row_settings"][0]["gap_bottom"] == 50
