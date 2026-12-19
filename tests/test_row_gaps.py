"""Tests for per-row vertical gaps."""

from helpers import pump, pump_until, visible_border_box


def install_gaps(keyboard, gaps):
    keyboard.show_all()
    pump()

    config = dict(keyboard.layouts.get_layout_config())
    settings = []
    for index, setting in enumerate(config["row_settings"]):
        item = dict(setting)
        top, bottom = gaps.get(index, (0, 0))
        item["gap_top"] = top
        item["gap_bottom"] = bottom
        settings.append(item)
    config["row_settings"] = tuple(settings)
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.hidden_row_ids = set()
    keyboard.grid_ui.rebuild_keyboard_grid()
    pump()
    keyboard.grid_ui.apply_row_gaps()
    pump()
    return config


def expected_key_height(keyboard, total_percent):
    height = keyboard.grid_ui.grid.get_allocated_height()
    row_count = len(keyboard.layouts.get_active_key_rows())
    return max(1, int(height / (row_count + total_percent / 100.0)))


def test_row_gaps_shrink_all_keys_and_add_between_rows(keyboard):
    install_gaps(keyboard, {0: (0, 50), 1: (25, 0)})

    key_height = expected_key_height(keyboard, 75)
    for button in keyboard.grid_ui.key_buttons.values():
        assert button.get_row_height() == key_height

    assert abs(
        keyboard.grid_ui.key_buttons["`"].get_margin_bottom()
        - key_height * 0.5
    ) <= 1
    assert abs(
        keyboard.grid_ui.key_buttons["Tab"].get_margin_top()
        - key_height * 0.25
    ) <= 1


def test_hidden_row_gaps_are_ignored(keyboard):
    config = install_gaps(keyboard, {0: (50, 50), 1: (0, 0)})
    settings = list(config["row_settings"])
    settings[0] = {**settings[0], "hideable": True}
    config["row_settings"] = tuple(settings)
    keyboard.layouts._active_layout_config = config

    assert keyboard.layouts.set_row_hidden(settings[0]["id"], True) is True
    pump()

    visible = keyboard.layouts.get_visible_row_settings()
    assert visible[0]["id"] == settings[1]["id"]
    assert "`" not in keyboard.grid_ui.key_buttons


def test_shape_join_suppresses_gap_at_boundary(keyboard):
    keyboard.show_all()
    pump()

    config = dict(keyboard.layouts.get_layout_config())
    config["rows"] = [["a", "Enter"], ["b", "c"]]
    config["labels"] = {"a": "A", "b": "B", "c": "C", "Enter": "Enter"}
    config["key_shapes"] = {
        "Enter": [
            {"dx": 0, "dy": 0, "width": 1, "height": 1},
            {"dx": 0, "dy": 1, "width": 1, "height": 1},
        ]
    }
    config["key_map"] = {}
    config["row_settings"] = (
        {
            "id": "r0",
            "label": "R0",
            "hideable": False,
            "takeover_rows": (),
            "gap_top": 0,
            "gap_bottom": 50,
        },
        {
            "id": "r1",
            "label": "R1",
            "hideable": False,
            "takeover_rows": (),
            "gap_top": 50,
            "gap_bottom": 0,
        },
    )
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.hidden_row_ids = set()
    keyboard.grid_ui.rebuild_keyboard_grid()
    pump()

    gui = keyboard.grid_ui
    assert 0 in gui._suppressed_row_boundaries()
    _key_height, top_px, bottom_px = gui._row_gap_metrics(
        config["row_settings"], gui.grid.get_allocated_height()
    )
    assert bottom_px[0] == 0
    assert top_px[1] == 0


def test_apply_row_gaps_is_idempotent(keyboard, monkeypatch):
    install_gaps(keyboard, {0: (0, 50)})

    gui = keyboard.grid_ui
    gui.apply_row_gaps()
    pump()
    assert gui.apply_row_gaps() is False

    last_height = gui._row_gap_last_height
    assert last_height is not None
    calls = []
    original = gui._row_gap_metrics

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(gui, "_row_gap_metrics", counted)

    assert gui.apply_row_gaps(last_height) is False
    assert calls == []


def test_rapid_resize_keeps_row_heights_consistent(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    pump()
    install_gaps(
        keyboard,
        {index: (10, 20) for index in range(len(keyboard.layouts.get_active_key_rows()))},
    )

    gui = keyboard.grid_ui
    heights = [481, 587, 249, 700, 324, 618]
    for index, height in enumerate(heights):
        keyboard.resize(480, height)
        if index % 2 == 0:
            pump()
    pump()

    for button, placement in gui.key_button_placements:
        if placement["height"] == 1:
            assert button.get_allocation().height == button.get_row_height()


def _install_shaped_enter(keyboard, rows, shape):
    keyboard.show_all()
    pump()

    config = dict(keyboard.layouts.get_layout_config())
    config["rows"] = rows
    config["labels"] = {
        "a": "A",
        "b": "B",
        "e": "E",
        "Enter": "Enter",
    }
    config["key_shapes"] = {"Enter": list(shape)}
    config["key_map"] = {}
    config["row_settings"] = tuple(
        {
            "id": f"r{index}",
            "label": f"R{index}",
            "hideable": False,
            "takeover_rows": (),
            "gap_top": 0,
            "gap_bottom": 0,
        }
        for index in range(len(rows))
    )
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.hidden_row_ids = set()
    keyboard.grid_ui.rebuild_keyboard_grid()
    pump()
    gui = keyboard.grid_ui
    pump_until(
        lambda: all(
            button.get_mapped()
            and button.get_allocation().width > 1
            and button.get_allocation().height > 1
            for button in gui.key_join_gaps.get("Enter", [])
        )
    )
    return gui


def test_shape_join_gap_fills_vertical_seam_for_both_l_orientations(keyboard):
    for shape, expected_top_col in (
        (
            [
                {"dx": 0, "dy": -1, "width": 1, "height": 1},
                {"dx": 0, "dy": 0, "width": 2, "height": 1},
            ],
            "left",
        ),
        (
            [
                {"dx": 1, "dy": -1, "width": 1, "height": 1},
                {"dx": 0, "dy": 0, "width": 2, "height": 1},
            ],
            "right",
        ),
    ):
        gui = _install_shaped_enter(
            keyboard, [["a"], ["e", "Enter"]], shape
        )
        enter_buttons = {
            placement["row"]: button
            for button, placement in gui.key_button_placements
            if placement["key"] == "Enter"
        }
        upper = enter_buttons[0]
        lower = enter_buttons[1]
        neighbor_above = gui.key_buttons["a"]
        neighbor_below = gui.key_buttons["e"]
        gap_buttons = gui.key_join_gaps["Enter"]
        assert len(gap_buttons) == 1
        reference = gui.join_layer
        upper_box = visible_border_box(upper, reference)
        lower_box = visible_border_box(lower, reference)
        gap_box = visible_border_box(gap_buttons[0], reference)
        above_box = visible_border_box(neighbor_above, reference)
        below_box = visible_border_box(neighbor_below, reference)

        # Outer edges stay aligned with the neighboring keys in each row;
        # only the intersection of the two parts is bridged.
        assert upper_box[3] == above_box[3]
        assert lower_box[1] == below_box[1]
        assert gap_box[0] == max(upper_box[0], lower_box[0])
        assert gap_box[2] == min(upper_box[2], lower_box[2])
        assert gap_box[1] == upper_box[3]
        assert gap_box[3] == lower_box[1]
        assert gap_box[3] - gap_box[1] == 2
        if expected_top_col == "left":
            assert gap_box[0] == lower_box[0]
            assert gap_box[2] < lower_box[2]
        else:
            assert gap_box[2] == lower_box[2]
            assert gap_box[0] > lower_box[0]


def test_shape_join_gap_supports_wide_top_with_narrow_bottom_part(keyboard):
    gui = _install_shaped_enter(
        keyboard,
        [["Enter"], []],
        [
            {"dx": 0, "dy": 0, "width": 2, "height": 1},
            {"dx": 1, "dy": 1, "width": 1, "height": 1},
        ],
    )
    enter_buttons = {
        placement["row"]: button
        for button, placement in gui.key_button_placements
        if placement["key"] == "Enter"
    }
    upper = enter_buttons[0]
    lower = enter_buttons[1]
    gap_buttons = gui.key_join_gaps["Enter"]
    assert len(gap_buttons) == 1
    reference = gui.join_layer
    upper_box = visible_border_box(upper, reference)
    lower_box = visible_border_box(lower, reference)
    gap_box = visible_border_box(gap_buttons[0], reference)

    assert gap_box[0] == max(upper_box[0], lower_box[0])
    assert gap_box[2] == min(upper_box[2], lower_box[2])
    assert gap_box[1] == upper_box[3]
    assert gap_box[3] == lower_box[1]
    assert gap_box[0] == lower_box[0]
    assert gap_box[2] == lower_box[2]
    assert gap_box[2] == upper_box[2]
    assert gap_box[0] > upper_box[0]
