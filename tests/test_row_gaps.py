"""Tests for per-row vertical gaps."""

from helpers import pump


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


def test_apply_row_gaps_is_idempotent(keyboard):
    install_gaps(keyboard, {0: (0, 50)})

    gui = keyboard.grid_ui
    gui.apply_row_gaps()
    pump()

    assert gui.apply_row_gaps() is False


def test_rapid_resize_keeps_row_heights_consistent(keyboard):
    keyboard.layouts.set_keyboard_layout("hu")
    pump()
    install_gaps(
        keyboard,
        {index: (10, 20) for index in range(len(keyboard.layouts.get_active_key_rows()))},
    )

    gui = keyboard.grid_ui
    heights = [
        481,
        587,
        249,
        696,
        475,
        273,
        380,
        335,
        600,
        700,
        472,
        609,
        324,
        475,
        233,
        441,
        637,
        506,
        406,
        618,
    ]
    for index, height in enumerate(heights):
        keyboard.resize(480, height)
        if index % 2 == 0:
            pump()
    pump()

    for button, placement in gui.key_button_placements:
        if placement["height"] == 1:
            assert button.get_allocation().height == button.get_row_height()


def test_apply_row_gaps_skips_unchanged_height(keyboard, monkeypatch):
    install_gaps(keyboard, {0: (0, 50)})

    gui = keyboard.grid_ui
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
