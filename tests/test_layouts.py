"""Tests for layout discovery, validation and selection helpers."""

import json

import pytest

from viboard import layouts


def valid_layout(**overrides):
    layout = {
        "id": "t",
        "label": "Test",
        "rows": [["a", "b"], ["c"]],
        "keys": {
            "a": {"label": "A", "width": 2, "alternatives": ["Á", "À"]},
            "b": {"label": "B", "shifted": "!", "height": 2},
            "c": {"shape": [{"dx": 0, "dy": 0, "width": 2, "height": 1}]},
        },
        "key_map": {"a": "KEY_A", "F13": "KEY_F13"},
        "language": "t",
        "variant": "default",
    }
    layout.update(overrides)
    return layout


def write_layout(tmp_path, layout, name="layout.json"):
    path = tmp_path / name
    path.write_text(json.dumps(layout), encoding="utf-8")
    return str(path)


def test_load_keyboard_layout_flattens_keys(tmp_path):
    path = write_layout(tmp_path, valid_layout())
    config = layouts.load_keyboard_layout(path)

    assert config["id"] == "t"
    assert config["rows"] == [["a", "b"], ["c"]]
    assert config["labels"] == {"a": "A", "b": "B"}
    assert config["shifted"] == {"b": "!"}
    assert config["key_widths"] == {"a": 2}
    assert config["key_heights"] == {"b": 2}
    assert config["key_shapes"] == {
        "c": [{"dx": 0, "dy": 0, "width": 2, "height": 1}]
    }
    assert config["alternatives"] == {"a": ("Á", "À")}
    assert config["key_map"] == {"a": "KEY_A", "F13": "KEY_F13"}


def test_load_keyboard_layout_preserves_hidden_alternatives(tmp_path):
    layout = valid_layout(
        keys={
            "a": {"label": "A"},
            "b": {"label": "B"},
            "c": {"label": "C"},
            "1": {"label": "1", "shifted": "!"},
        },
        hidden_alternatives={"a": ["1"]},
        alternative_include=["hidden"],
    )
    config = layouts.load_keyboard_layout(write_layout(tmp_path, layout))
    assert config["hidden_alternatives"] == {"a": ("1",)}
    assert config["alternative_include"] == ("hidden",)


def test_hidden_alternatives_validation():
    base_keys = {
        "a": {"label": "A"},
        "b": {"label": "B"},
        "c": {"label": "C"},
        "1": {"label": "1"},
    }
    valid = valid_layout(
        keys=base_keys,
        hidden_alternatives={"a": ["1"]},
        alternative_include=["hidden"],
    )
    assert layouts.validate_keyboard_layout(valid, "test.json") is None

    for bad in (
        [],
        "a",
        {"a": []},
        {"a": "1"},
        {"a": [""]},
        {"a": [1]},
        {"x": ["1"]},
        {"a": ["b"]},
        {"a": ["z"]},
    ):
        with pytest.raises(ValueError):
            layouts.validate_keyboard_layout(
                valid_layout(
                    keys=base_keys,
                    hidden_alternatives=bad,
                ),
                "test.json",
            )


def test_hidden_alternatives_accept_default_key_map_entries():
    layout = valid_layout(
        keys={"a": {"label": "A"}, "b": {"label": "B"}, "c": {"label": "C"}},
        hidden_alternatives={"a": ["F1"]},
        alternative_include=["hidden"],
    )
    assert layouts.validate_keyboard_layout(layout, "test.json") is None


def test_key_visibility_rules_validate_and_build_effective_layout(tmp_path):
    layout = valid_layout(
        rows=[["a", "b"], ["c", "d"]],
        keys={
            "a": {"label": "A"},
            "b": {"label": "B"},
            "c": {
                "label": "C",
                "visible_when": {"row": "number_row", "hidden": True},
            },
            "d": {
                "label": "D",
                "visible_when": {"row": "number_row", "hidden": False},
            },
        },
        hidden_alternatives={"d": ["c"]},
        row_settings={
            "0": {
                "id": "number_row",
                "label": "Number row",
                "hideable": True,
            }
        },
    )
    path = write_layout(tmp_path, layout)
    config = layouts.load_keyboard_layout(path)
    assert config["visible_when"] == {
        "c": (("number_row", True),),
        "d": (("number_row", False),),
    }

    visible = layouts.build_effective_layout(config, ())
    assert visible.rows == (("a", "b"), ("d",))
    assert visible.visible_keys == frozenset({"a", "b", "d"})

    hidden = layouts.build_effective_layout(config, {"number_row"})
    assert hidden.rows == (("c",),)
    assert hidden.visible_keys == frozenset({"c"})
    assert hidden.all_rows == (("a", "b"), ("c",))


@pytest.mark.parametrize(
    "rule",
    [
        [],
        "number_row",
        {"row": "", "hidden": True},
        {"row": "number_row"},
        {"row": "number_row", "hidden": "yes"},
        {"row": "missing", "hidden": True},
    ],
)
def test_invalid_key_visibility_rules_are_rejected(rule):
    layout = valid_layout(
        keys={"a": {"label": "A", "visible_when": rule}},
        row_settings={"0": {"id": "number_row"}},
    )
    with pytest.raises(ValueError):
        layouts.validate_keyboard_layout(layout, "test.json")


def test_load_keyboard_layout_default_row_settings(tmp_path):
    path = write_layout(tmp_path, valid_layout())
    config = layouts.load_keyboard_layout(path)

    assert config["row_settings"] == (
        {
            "id": "row_0",
            "label": "Row 1",
            "hideable": False,
            "takeover_rows": (),
            "gap_top": 0,
            "gap_bottom": 0,
        },
        {
            "id": "row_1",
            "label": "Row 2",
            "hideable": False,
            "takeover_rows": (),
            "gap_top": 0,
            "gap_bottom": 0,
        },
    )


def test_load_keyboard_layout_normalizes_row_settings(tmp_path):
    path = write_layout(
        tmp_path,
        valid_layout(
            row_settings={
                "0": {
                    "id": "letters",
                    "label": "Letters",
                    "hideable": True,
                },
                "1": {"label": "Numbers"},
            }
        ),
    )
    config = layouts.load_keyboard_layout(path)

    assert config["row_settings"] == (
        {
            "id": "letters",
            "label": "Letters",
            "hideable": True,
            "takeover_rows": (),
            "gap_top": 0,
            "gap_bottom": 0,
        },
        {
            "id": "row_1",
            "label": "Numbers",
            "hideable": False,
            "takeover_rows": (),
            "gap_top": 0,
            "gap_bottom": 0,
        },
    )


def test_load_keyboard_layout_normalizes_takeover_rows(tmp_path):
    path = write_layout(
        tmp_path,
        valid_layout(
            rows=[["a"], ["b"], ["c"]],
            row_settings={
                "0": {"id": "source", "hideable": True},
                "1": {
                    "id": "middle",
                    "hideable": True,
                    "takeover_rows": ["source"],
                },
                "2": {
                    "id": "target",
                    "takeover_rows": [
                        "middle",
                        {"id": "source", "offset": 2},
                    ],
                },
            },
        ),
    )
    config = layouts.load_keyboard_layout(path)

    assert config["row_settings"][1]["takeover_rows"] == (
        {"id": "source", "offset": 0},
    )
    assert config["row_settings"][2]["takeover_rows"] == (
        {"id": "middle", "offset": 0},
        {"id": "source", "offset": 2},
    )


def test_load_keyboard_layout_normalizes_row_gaps(tmp_path):
    path = write_layout(
        tmp_path,
        valid_layout(
            row_settings={
                "0": {"gap_top": 12.5, "gap_bottom": 0},
                "1": {"gap_bottom": 50},
            }
        ),
    )
    config = layouts.load_keyboard_layout(path)

    assert config["row_settings"][0]["gap_top"] == 12.5
    assert config["row_settings"][0]["gap_bottom"] == 0
    assert config["row_settings"][1]["gap_top"] == 0
    assert config["row_settings"][1]["gap_bottom"] == 50


def test_invalid_row_gaps_raise():
    for field in ("gap_top", "gap_bottom"):
        for bad in ("10", True, -1, float("nan"), float("inf")):
            with pytest.raises(ValueError):
                layouts.validate_keyboard_layout(
                    valid_layout(row_settings={"0": {field: bad}}),
                    "test.json",
                )


def test_invalid_takeover_rows_raise():
    def layout_with_takeover(takeover_rows):
        return valid_layout(
            rows=[["a"], ["b"], ["c"]],
            row_settings={
                "0": {"id": "source", "hideable": True},
                "1": {"id": "other"},
                "2": {"id": "target", "takeover_rows": takeover_rows},
            },
        )

    for bad in (
        "source",
        [],
        [123],
        [""],
        [{"id": ""}],
        [{"offset": 1}],
        [{"id": "source", "offset": "1"}],
        [{"id": "source", "offset": True}],
        ["source", {"id": "source", "offset": 1}],
        ["missing"],
        ["other"],
        ["target"],
    ):
        with pytest.raises(ValueError):
            layouts.validate_keyboard_layout(
                layout_with_takeover(bad), "test.json"
            )


def test_row_settings_ignore_unknown_fields(tmp_path):
    path = write_layout(
        tmp_path,
        valid_layout(row_settings={"0": {"future_option": "value"}}),
    )
    config = layouts.load_keyboard_layout(path)

    assert config["row_settings"][0] == {
        "id": "row_0",
        "label": "Row 1",
        "hideable": False,
        "takeover_rows": (),
        "gap_top": 0,
        "gap_bottom": 0,
    }


def test_invalid_row_settings_raise():
    for bad in (
        [],
        "row_0",
        {"x": {}},
        {"00": {}},
        {"-1": {}},
        {"2": {}},
        {"0": []},
        {"0": {"id": ""}},
        {"0": {"id": 3}},
        {"0": {"label": ""}},
        {"0": {"label": 3}},
        {"0": {"hideable": "yes"}},
        {"0": {"id": "same"}, "1": {"id": "same"}},
        {"1": {"id": "row_0"}},
    ):
        with pytest.raises(ValueError):
            layouts.validate_keyboard_layout(
                valid_layout(row_settings=bad), "test.json"
            )


def without_fields(layout, *fields):
    return {key: value for key, value in layout.items() if key not in fields}


INVALID_LAYOUTS = [
    pytest.param(
        lambda: without_fields(valid_layout(), "id"), id="missing-id"
    ),
    pytest.param(
        lambda: without_fields(valid_layout(), "label"), id="missing-label"
    ),
    pytest.param(
        lambda: without_fields(valid_layout(), "rows"), id="missing-rows"
    ),
    pytest.param(lambda: valid_layout(rows=[]), id="empty-rows"),
    pytest.param(lambda: valid_layout(rows=[["a", 3]]), id="non-string-key"),
    pytest.param(lambda: valid_layout(order="first"), id="invalid-order"),
    pytest.param(
        lambda: valid_layout(keys={"a": {"shifted": 123}}),
        id="invalid-shifted",
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"width": 0}}), id="invalid-width"
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"height": "2"}}),
        id="invalid-height",
    ),
    pytest.param(
        lambda: valid_layout(key_map={"a": 123}), id="invalid-key-map-value"
    ),
    pytest.param(
        lambda: valid_layout(key_map={"a": ""}), id="empty-key-map-value"
    ),
    pytest.param(
        lambda: valid_layout(key_map={"a": ["KEY_A", 3]}),
        id="invalid-key-map-fallback",
    ),
    pytest.param(
        lambda: valid_layout(alternative_include="accents"),
        id="include-as-string",
    ),
    pytest.param(
        lambda: valid_layout(alternative_include=[]), id="include-empty"
    ),
    pytest.param(
        lambda: valid_layout(alternative_include=["accents", 3]),
        id="include-non-string",
    ),
    pytest.param(
        lambda: valid_layout(alternative_include=["does-not-exist"]),
        id="include-unknown",
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"altgr": ""}}), id="empty-altgr"
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"altgr": 3}}), id="invalid-altgr"
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"alternatives": "Á"}}),
        id="alternatives-as-string",
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"alternatives": []}}),
        id="alternatives-empty",
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"alternatives": ["Á", 3]}}),
        id="alternatives-non-string",
    ),
    pytest.param(
        lambda: valid_layout(keys={"a": {"alternatives": [""]}}),
        id="alternatives-empty-string",
    ),
    pytest.param(
        lambda: valid_layout(
            keys={
                "a": {
                    "shape": [
                        {"dx": 0, "dy": 0, "width": 2, "height": 1},
                        {"dx": 1, "dy": 0, "width": 1, "height": 1},
                    ]
                }
            }
        ),
        id="overlapping-shape",
    ),
]


@pytest.mark.parametrize("make_layout", INVALID_LAYOUTS)
def test_invalid_layout_raises(make_layout):
    with pytest.raises(ValueError):
        layouts.validate_keyboard_layout(make_layout(), "test.json")


@pytest.mark.parametrize(
    ("make_layout", "message"),
    [
        pytest.param(
            lambda: [],
            "layout must be a JSON object",
            id="non-object-root",
        ),
        pytest.param(
            lambda: valid_layout(id=""),
            "id must be a non-empty string",
            id="empty-id",
        ),
        pytest.param(
            lambda: valid_layout(id=3),
            "id must be a non-empty string",
            id="non-string-id",
        ),
        pytest.param(
            lambda: valid_layout(label=""),
            "label must be a non-empty string",
            id="empty-label",
        ),
        pytest.param(
            lambda: valid_layout(rows="ab"),
            "rows must be a non-empty list",
            id="rows-not-list",
        ),
        pytest.param(
            lambda: valid_layout(rows=[["a"], []]),
            "each row must be a non-empty list",
            id="empty-row",
        ),
        pytest.param(
            lambda: valid_layout(rows=[["a"], "bc"]),
            "each row must be a non-empty list",
            id="row-not-list",
        ),
        pytest.param(
            lambda: valid_layout(rows=[["a", ""]]),
            "each key must be a non-empty string",
            id="empty-key",
        ),
        pytest.param(
            lambda: valid_layout(key_map=[]),
            "key_map must be an object",
            id="key-map-not-object",
        ),
        pytest.param(
            lambda: valid_layout(key_map={"": "KEY_A"}),
            "key_map keys must be non-empty strings",
            id="empty-key-map-key",
        ),
        pytest.param(
            lambda: valid_layout(language=""),
            "language must be a non-empty string",
            id="empty-language",
        ),
        pytest.param(
            lambda: valid_layout(language=3),
            "language must be a non-empty string",
            id="non-string-language",
        ),
        pytest.param(
            lambda: valid_layout(variant=""),
            "variant must be a non-empty string",
            id="empty-variant",
        ),
        pytest.param(
            lambda: valid_layout(variant=3),
            "variant must be a non-empty string",
            id="non-string-variant",
        ),
        pytest.param(
            lambda: valid_layout(keys=[]),
            "keys must be an object",
            id="keys-not-object",
        ),
        pytest.param(
            lambda: valid_layout(keys={"": {}}),
            "keys keys must be non-empty strings",
            id="empty-keys-key",
        ),
        pytest.param(
            lambda: valid_layout(keys={"a": []}),
            "keys values must be objects for key: a",
            id="key-attributes-not-object",
        ),
        pytest.param(
            lambda: valid_layout(keys={"a": {"label": ""}}),
            "keys label for a must be a non-empty string",
            id="empty-key-label",
        ),
        pytest.param(
            lambda: valid_layout(keys={"a": {"label": 3}}),
            "keys label for a must be a non-empty string",
            id="non-string-key-label",
        ),
        pytest.param(
            lambda: valid_layout(keys={"a": {"altgr_shift": ""}}),
            "keys altgr_shift for a must be a non-empty string",
            id="empty-key-altgr-shift",
        ),
        pytest.param(
            lambda: valid_layout(keys={"a": {"altgr_shift": 3}}),
            "keys altgr_shift for a must be a non-empty string",
            id="non-string-key-altgr-shift",
        ),
        pytest.param(
            lambda: valid_layout(
                hidden_alternatives={"": ["1"]}
            ),
            "hidden_alternatives keys must be non-empty strings",
            id="empty-hidden-alternatives-host",
        ),
    ],
)
def test_layout_validation_error_messages(make_layout, message):
    with pytest.raises(ValueError) as exc_info:
        layouts.validate_keyboard_layout(make_layout(), "test.json")
    assert str(exc_info.value) == message


def test_invalid_json_raises(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ValueError):
        layouts.load_keyboard_layout(str(path))


def test_discover_packaged_layouts(tmp_path):
    found = layouts.discover_layouts(user_layout_dir=str(tmp_path / "none"))
    assert set(found) == {"en"}
    assert found["en"]["language"] == "en"
    assert found["en"]["variant"] == "default"
    assert found["en"]["path"].endswith(".json")
    assert found["en"]["generated"]["arrangement"] == "ansi104"
    assert found["en"]["generated"]["bundled"] is True
    config = layouts.load_keyboard_layout(found["en"]["path"])
    assert "LSGT" not in config["labels"]
    assert "LSGT" not in config["key_map"]
    assert config["labels"]["Q"] == "q"
    assert config["shifted"]["Q"] == "Q"


def test_discover_uses_system_dir_and_reports_invalid_files(tmp_path, monkeypatch):
    system_dir = tmp_path / "languages"
    layouts_dir = system_dir / "xx" / "layouts"
    layouts_dir.mkdir(parents=True)
    (layouts_dir / "default.json").write_text(
        json.dumps(valid_layout(id="xx", language="xx")), encoding="utf-8"
    )
    (layouts_dir / "bad.json").write_text("{ broken", encoding="utf-8")
    (system_dir / "xx" / "metadata.json").write_text(
        json.dumps({"id": "xx", "label": "XX"}), encoding="utf-8"
    )
    monkeypatch.setattr(layouts, "SYSTEM_LAYOUT_DIR", str(system_dir))

    found = layouts.discover_layouts(user_layout_dir=str(tmp_path / "missing"))
    assert "xx" in found
    assert "xx-bad" in found  # invalid file is still listed for error reporting


def test_discover_only_reads_direct_json_files_in_layouts_dirs(
    tmp_path, monkeypatch
):
    system_dir = tmp_path / "languages"
    layouts_dir = system_dir / "xx" / "layouts"
    nested_dir = layouts_dir / "nested"
    nested_dir.mkdir(parents=True)
    (layouts_dir / "real.json").write_text(
        json.dumps(valid_layout(id="xx-real", language="xx")), encoding="utf-8"
    )
    (nested_dir / "nested.json").write_text(
        json.dumps(valid_layout(id="xx-nested", language="xx")), encoding="utf-8"
    )
    (system_dir / "xx" / "notes.json").write_text(
        json.dumps(valid_layout(id="xx-notes", language="xx")), encoding="utf-8"
    )
    (system_dir / "stray.json").write_text(
        json.dumps(valid_layout(id="stray", language="xx")), encoding="utf-8"
    )
    (system_dir / "xx" / "metadata.json").write_text(
        json.dumps({"id": "xx", "label": "XX"}), encoding="utf-8"
    )
    monkeypatch.setattr(layouts, "SYSTEM_LAYOUT_DIR", str(system_dir))

    discovered = layouts.discover_layouts(
        user_layout_dir=str(tmp_path / "missing")
    )
    assert set(discovered) == {"xx-real"}


def test_discover_language_metadata(tmp_path, monkeypatch):
    system_dir = tmp_path / "languages"
    language_dir = system_dir / "qq"
    language_dir.mkdir(parents=True)
    (language_dir / "metadata.json").write_text(
        json.dumps(
            {
                "id": "qq",
                "label": "Example",
                "system_codes": ["qq", "qq_QQ", "Example"],
                "default_portrait": "compact",
                "default_landscape": "full",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(layouts, "SYSTEM_LAYOUT_DIR", str(system_dir))

    metadata = layouts.discover_language_metadata(
        user_layout_dir=str(tmp_path / "none")
    )
    assert metadata["qq"]["default_portrait"] == "compact"
    assert metadata["qq"]["default_landscape"] == "full"
    assert metadata["qq"]["system_codes"] == ["qq", "qq_QQ", "Example"]


def test_discover_language_metadata_skips_invalid(tmp_path, monkeypatch):
    system_dir = tmp_path / "languages"
    (system_dir / "yy").mkdir(parents=True)
    (system_dir / "yy" / "metadata.json").write_text("{ broken", encoding="utf-8")
    monkeypatch.setattr(layouts, "SYSTEM_LAYOUT_DIR", str(system_dir))
    assert layouts.discover_language_metadata(
        user_layout_dir=str(tmp_path / "missing")
    ) == {}


def test_layout_choice_sorting(tmp_path, monkeypatch):
    system_dir = tmp_path / "languages" / "qq" / "layouts"
    system_dir.mkdir(parents=True)
    for layout_id, order in (("qq-second", 20), ("qq-first", 10)):
        (system_dir / f"{layout_id}.json").write_text(
            json.dumps(valid_layout(id=layout_id, language="qq", order=order)),
            encoding="utf-8",
        )
    monkeypatch.setattr(layouts, "SYSTEM_LAYOUT_DIR", str(tmp_path / "languages"))

    discovered = layouts.discover_layouts(user_layout_dir=str(tmp_path / "none"))
    choices = layouts.get_layout_choices(discovered)
    keys = [key for key, _label in choices]
    assert keys.index("qq-first") < keys.index("qq-second")


def test_get_default_layout_key(tmp_path):
    discovered = layouts.discover_layouts(user_layout_dir=str(tmp_path / "none"))
    assert layouts.get_default_layout_key(discovered) in discovered
    assert layouts.get_default_layout_key({"zz": discovered["en"]}) == "zz"
