"""Tests for takeover_rows key alternatives and transitive resolution."""

from viboard import window as window_module
from viboard.layouts import KeyAlternative

from helpers import pump


class FakeEvent:
    def __init__(self, button=1, x=5, y=5):
        self.button = button
        self.x = x
        self.y = y
        self.type = None


class RecordingBackend:
    def __init__(self):
        self.events = []
        self.key_map = {}

    def set_key_map(self, key_map):
        self.key_map = key_map

    def emit_key(self, key_event, modifiers=None):
        self.events.append((key_event, dict(modifiers or {})))

    def press(self, *args, **kwargs):
        pass

    def release(self, *args, **kwargs):
        pass


def patch_timers(monkeypatch):
    scheduled = []

    def fake_timeout_add(ms, callback, *args):
        scheduled.append((ms, callback, args))
        return len(scheduled)

    monkeypatch.setattr(window_module.GLib, "timeout_add", fake_timeout_add)
    monkeypatch.setattr(window_module.GLib, "source_remove", lambda source: True)
    return scheduled


def press(keyboard, key_event, x=5, y=5):
    widget = keyboard.grid_ui.key_buttons[key_event]
    keyboard.input.on_key_button_press_event(
        widget, FakeEvent(x=x, y=y), key_event
    )
    return widget


def release(keyboard, widget, key_event, x=5, y=5):
    keyboard.input.on_key_button_release_event(
        widget, FakeEvent(x=x, y=y), key_event
    )


def select_cell(popup, index):
    pump()
    cell = popup.cells[index]
    rect = popup._get_cell_rect(cell)
    assert rect is not None
    center = (rect[0] + rect[2] / 2.0, rect[1] + rect[3] / 2.0)
    return popup.update_selection(center)


def install_takeover_layout(
    keyboard,
    b_takeover=(("row_a", 0),),
    c_takeover=(("row_b", 0),),
):
    def references(items):
        return tuple(
            {"id": row_id, "offset": offset}
            for row_id, offset in items
        )

    config = dict(keyboard.layouts.get_layout_config())
    config["rows"] = [
        ["a", "b", "c"],
        ["d", "e", "f"],
        ["g", "h", "i"],
    ]
    config["labels"] = {key: key.upper() for key in "abcdefghi"}
    config["alternatives"] = {}
    config["alternative_include"] = ()
    config["auto_alternatives"] = ()
    config["altgr"] = {}
    config["key_map"] = {}
    config["row_settings"] = (
        {
            "id": "row_a",
            "label": "A",
            "hideable": True,
            "takeover_rows": (),
        },
        {
            "id": "row_b",
            "label": "B",
            "hideable": True,
            "takeover_rows": references(b_takeover),
        },
        {
            "id": "row_c",
            "label": "C",
            "hideable": False,
            "takeover_rows": references(c_takeover),
        },
    )
    keyboard.layouts._active_layout_config = config
    keyboard.layouts.hidden_row_ids = set()
    keyboard.layouts.refresh_layout_character_lookup()
    keyboard.grid_ui.rebuild_keyboard_grid()
    return config


def test_takeover_is_transitive_only_through_hidden_rows(keyboard):
    install_takeover_layout(keyboard)

    keyboard.layouts.hidden_row_ids = {"row_a", "row_b"}
    keyboard.layouts.refresh_row_key_alternatives()
    assert keyboard.layouts.get_row_key_alternatives("g") == (
        KeyAlternative("d", "D"),
        KeyAlternative("a", "A"),
    )
    assert keyboard.layouts.get_row_key_alternatives("h") == (
        KeyAlternative("e", "E"),
        KeyAlternative("b", "B"),
    )
    assert keyboard.layouts.has_key_alternatives("g") is True

    keyboard.layouts.hidden_row_ids = {"row_b"}
    keyboard.layouts.refresh_row_key_alternatives()
    assert keyboard.layouts.get_row_key_alternatives("g") == (
        KeyAlternative("d", "D"),
    )

    keyboard.layouts.hidden_row_ids = {"row_a"}
    keyboard.layouts.refresh_row_key_alternatives()
    assert keyboard.layouts.get_row_key_alternatives("g") == ()


def test_takeover_offsets_add_along_the_chain(keyboard):
    install_takeover_layout(
        keyboard,
        b_takeover=(("row_a", 1),),
        c_takeover=(("row_b", 1),),
    )

    keyboard.layouts.hidden_row_ids = {"row_a", "row_b"}
    keyboard.layouts.refresh_row_key_alternatives()

    assert keyboard.layouts.get_row_key_alternatives("g") == (
        KeyAlternative("e", "E"),
        KeyAlternative("c", "C"),
    )


def test_spacers_do_not_consume_takeover_positions(keyboard):
    config = install_takeover_layout(keyboard)
    config["rows"] = [
        ["a", " ", "b", "c"],
        ["d", "e", "f", "g"],
    ]
    config["labels"] = {key: key.upper() for key in "abcdefg"}
    config["row_settings"] = (
        {
            "id": "row_a",
            "label": "A",
            "hideable": True,
            "takeover_rows": (),
        },
        {
            "id": "row_c",
            "label": "C",
            "hideable": False,
            "takeover_rows": ({"id": "row_a", "offset": 0},),
        },
    )

    keyboard.layouts.hidden_row_ids = {"row_a"}
    keyboard.layouts.refresh_row_key_alternatives()

    assert keyboard.layouts.get_row_key_alternatives("d") == (
        KeyAlternative("a", "A"),
    )
    assert keyboard.layouts.get_row_key_alternatives("e") == (
        KeyAlternative("b", "B"),
    )
    assert keyboard.layouts.get_row_key_alternatives("f") == (
        KeyAlternative("c", "C"),
    )
    assert keyboard.layouts.get_row_key_alternatives("g") == ()


def test_takeover_cycles_stop_at_visited_rows(keyboard):
    config = install_takeover_layout(keyboard)
    settings = list(config["row_settings"])
    settings[0] = {
        **settings[0],
        "takeover_rows": ({"id": "row_b", "offset": 0},),
    }
    config["row_settings"] = tuple(settings)

    keyboard.layouts.hidden_row_ids = {"row_a", "row_b"}
    keyboard.layouts.refresh_row_key_alternatives()

    assert keyboard.layouts.get_row_key_alternatives("g") == (
        KeyAlternative("d", "D"),
        KeyAlternative("a", "A"),
    )


def test_char_and_takeover_alternatives_are_merged(keyboard):
    install_takeover_layout(keyboard)
    keyboard.layouts.hidden_row_ids = {"row_b"}
    keyboard.layouts.refresh_row_key_alternatives()
    keyboard.layouts.key_alternatives = {"g": ("ğ",)}

    options = keyboard.layouts.get_alternatives_for_press("g")

    assert options[0] == ("ğ", "ğ")
    assert options[-1] == ("D", KeyAlternative("d", "D"))


def test_hiding_rows_updates_takeover_alternatives(keyboard):
    install_takeover_layout(keyboard)

    assert keyboard.layouts.set_row_hidden("row_b", True) is True
    assert keyboard.layouts.get_row_key_alternatives("g") == (
        KeyAlternative("d", "D"),
    )

    assert keyboard.layouts.set_row_hidden("row_a", True) is True
    assert keyboard.layouts.get_row_key_alternatives("g") == (
        KeyAlternative("d", "D"),
        KeyAlternative("a", "A"),
    )


def test_takeover_alternative_emits_the_hidden_key(keyboard, monkeypatch):
    install_takeover_layout(keyboard)
    keyboard.layouts.hidden_row_ids = {"row_b"}
    keyboard.layouts.refresh_row_key_alternatives()

    backend = RecordingBackend()
    keyboard.input.backend = backend
    patch_timers(monkeypatch)

    widget = press(keyboard, "g")
    assert keyboard.input.show_alternatives_for_press("g") is False
    popup = keyboard.input.alternatives_popup
    assert popup is not None
    assert popup.values[0] == KeyAlternative("d", "D")

    selected = select_cell(popup, 0)
    assert selected == KeyAlternative("d", "D")

    release(keyboard, widget, "g")
    assert [event[0] for event in backend.events] == ["d"]
