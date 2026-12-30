"""Property-based tests for layout validators and affix expansion."""

import string

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from viboard import key_templates, layouts
from viboard.dictionary.hunspell_affix import AffixLimitExceeded, HunspellAffix
from viboard.dictionary.morphology import ExpansionBudget

JSON_SCALARS = (
    st.none()
    | st.booleans()
    | st.integers(min_value=-4, max_value=8)
    | st.text(max_size=8)
)
JSON_VALUES = st.recursive(
    JSON_SCALARS,
    lambda children: (
        st.lists(children, max_size=3)
        | st.dictionaries(st.text(max_size=6), children, max_size=3)
    ),
    max_leaves=8,
)

SMALL_KEYS = st.sampled_from(["a", "b", "1", "Enter", " "])
SMALL_VALUES = (
    st.none()
    | st.booleans()
    | st.integers(min_value=-3, max_value=8)
    | st.text(max_size=6)
)
KEY_ATTRIBUTE_VALUES = st.dictionaries(
    st.sampled_from(
        [
            "label",
            "shifted",
            "width",
            "height",
            "alternatives",
            "hidden",
            "shape",
            "visible_when",
            "key_map",
        ]
    ),
    st.one_of(
        SMALL_VALUES,
        st.lists(SMALL_VALUES, max_size=3),
        st.dictionaries(st.text(max_size=4), SMALL_VALUES, max_size=2),
    ),
    max_size=4,
)


@pytest.fixture(scope="module")
def affix_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("affix") / "prop.aff"
    path.write_text(
        "SET UTF-8\n"
        "SFX A Y 2\n"
        "SFX A 0 s [a-z]\n"
        "SFX A 0 es .\n"
        "PFX P Y 2\n"
        "PFX P 0 re [a-z]\n"
        "PFX P 0 un .\n",
        encoding="utf-8",
    )
    return str(path)


@settings(max_examples=50, deadline=None)
@given(layout=JSON_VALUES)
def test_validate_keyboard_layout_never_crashes_on_arbitrary_json(layout):
    try:
        result = layouts.validate_keyboard_layout(layout, "generated.json")
    except ValueError:
        return
    assert result is None


@settings(max_examples=60, deadline=None)
@given(
    rows=st.lists(
        st.lists(SMALL_KEYS, max_size=4),
        max_size=3,
    ),
    keys=st.dictionaries(SMALL_KEYS, KEY_ATTRIBUTE_VALUES, max_size=3),
    key_map=st.dictionaries(SMALL_KEYS, SMALL_VALUES, max_size=3),
    row_settings=st.one_of(
        st.none(),
        st.lists(
            st.one_of(
                st.none(),
                st.dictionaries(
                    st.sampled_from(
                        ["id", "label", "hideable", "takeover_rows"]
                    ),
                    st.one_of(
                        SMALL_VALUES,
                        st.lists(SMALL_VALUES, max_size=2),
                    ),
                    max_size=3,
                ),
            ),
            max_size=3,
        ),
    ),
    hidden_alternatives=st.dictionaries(
        SMALL_KEYS,
        st.one_of(
            SMALL_VALUES,
            st.lists(st.one_of(SMALL_KEYS, SMALL_VALUES), max_size=3),
        ),
        max_size=2,
    ),
)
def test_validate_keyboard_layout_structured_input_reports_value_errors(
    rows, keys, key_map, row_settings, hidden_alternatives
):
    layout = {
        "id": "generated",
        "label": "Generated",
        "rows": rows,
        "keys": keys,
        "key_map": key_map,
        "row_settings": row_settings,
        "hidden_alternatives": hidden_alternatives,
    }
    try:
        result = layouts.validate_keyboard_layout(layout, "generated.json")
    except ValueError:
        return
    assert result is None


TEMPLATE_KEYS = st.sampled_from(["a", "b", "c", "1", "Enter", ""])
TEMPLATE_PLACEMENTS = st.lists(
    st.builds(
        key_templates.Placement,
        key=TEMPLATE_KEYS,
        row=st.integers(min_value=-2, max_value=4),
        col=st.integers(min_value=-2, max_value=8),
        width=st.integers(min_value=-1, max_value=5),
        height=st.integers(min_value=-1, max_value=4),
    ),
    max_size=5,
)
TEMPLATE_SHAPES = st.dictionaries(
    TEMPLATE_KEYS,
    st.lists(
        st.tuples(
            st.integers(min_value=-2, max_value=3),
            st.integers(min_value=-2, max_value=3),
            st.integers(min_value=-1, max_value=4),
            st.integers(min_value=-1, max_value=4),
        ),
        max_size=3,
    ),
    max_size=3,
)


@settings(max_examples=60, deadline=None)
@given(
    name=st.text(max_size=8),
    rows=st.integers(min_value=-1, max_value=5),
    width=st.integers(min_value=-1, max_value=10),
    placements=TEMPLATE_PLACEMENTS,
    hidden=st.lists(TEMPLATE_KEYS, max_size=4),
    hidden_alternatives=st.dictionaries(
        TEMPLATE_KEYS,
        st.lists(TEMPLATE_KEYS, max_size=3),
        max_size=3,
    ),
    shapes=TEMPLATE_SHAPES,
    row_settings=st.dictionaries(
        st.integers(min_value=-2, max_value=5),
        st.dictionaries(
            st.sampled_from(["id", "label", "hideable", "gap_bottom"]),
            SMALL_VALUES,
            max_size=3,
        ),
        max_size=3,
    ),
)
def test_validate_template_never_crashes_on_generated_inputs(
    name,
    rows,
    width,
    placements,
    hidden,
    hidden_alternatives,
    shapes,
    row_settings,
):
    template = key_templates.Template(
        name=name,
        rows=rows,
        width=width,
        placements=tuple(placements),
        hidden=tuple(hidden),
        hidden_alternatives={
            key: tuple(value) for key, value in hidden_alternatives.items()
        },
        shapes={
            key: tuple(value) for key, value in shapes.items()
        },
        row_settings=row_settings,
    )
    try:
        result = key_templates.validate_template(template)
    except ValueError:
        return
    assert result is True


@settings(max_examples=80, deadline=None)
@given(
    word=st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=6),
    flags=st.sampled_from(
        [
            (ord("A"),),
            (ord("P"),),
            (ord("A"), ord("P")),
            (),
        ]
    ),
    max_word_length=st.integers(min_value=1, max_value=8),
    max_forms=st.integers(min_value=1, max_value=4),
    max_steps=st.one_of(
        st.none(), st.integers(min_value=1, max_value=6)
    ),
)
def test_expand_word_respects_limits_and_keeps_stem(
    affix_path,
    word,
    flags,
    max_word_length,
    max_forms,
    max_steps,
):
    affix = HunspellAffix(affix_path)
    normalize = str.lower

    try:
        forms = affix.derive_forms(
            word,
            flags,
            normalize,
            budget=ExpansionBudget(
                max_word_length=max_word_length,
                max_forms=max_forms,
                max_steps=max_steps,
            ),
            raise_on_limit=False,
        )
    except AffixLimitExceeded:
        pytest.fail("raise_on_limit=False must not raise")

    assert word in forms
    for form in forms:
        assert form == word or len(form) <= max_word_length
    if flags == (ord("A"),):
        assert len(forms) <= max_forms + 1
    elif flags == (ord("P"),):
        assert len(forms) <= max_forms + 2


@settings(max_examples=50, deadline=None)
@given(
    word=st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=6),
    flags=st.sampled_from(
        [
            (ord("A"),),
            (ord("P"),),
            (ord("A"), ord("P")),
        ]
    ),
    cancel_after=st.integers(min_value=0, max_value=4),
)
def test_expand_word_cancellation_keeps_base_word(
    affix_path, word, flags, cancel_after
):
    affix = HunspellAffix(affix_path)
    calls = 0

    def cancelled():
        nonlocal calls
        calls += 1
        return calls > cancel_after

    forms = affix.derive_forms(
        word,
        flags,
        str.lower,
        cancelled=cancelled,
    )

    assert word in forms


@settings(max_examples=40, deadline=None)
@given(
    word=st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=5),
    flags=st.sampled_from([(ord("A"),), (ord("P"),)]),
    max_forms=st.integers(min_value=1, max_value=3),
)
def test_expand_word_raising_limit_returns_error_or_valid_forms(
    affix_path, word, flags, max_forms
):
    affix = HunspellAffix(affix_path)
    try:
        forms = affix.derive_forms(
            word,
            flags,
            str.lower,
            budget=ExpansionBudget(max_forms=max_forms),
        )
    except AffixLimitExceeded:
        return
    assert word in forms
    limit = max_forms + 1 if flags == (ord("A"),) else max_forms + 2
    assert len(forms) <= limit
