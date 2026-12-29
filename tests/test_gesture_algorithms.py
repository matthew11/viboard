"""Pure tests for the gesture algorithm contract and shared decoders."""

import sys

import pytest
from gesture_helpers import make_key, make_layout, trace_for_centers

from viboard.gesture_algorithms import (
    algorithm_specs,
    get_algorithm_spec,
    normalize_algorithm_id,
)
from viboard.gesture_algorithms.base import GestureAlgorithm
from viboard.gesture_algorithms.loader import (
    evict_algorithm_module,
    load_algorithm,
)
from viboard.gesture_model import (
    GestureLexicon,
    GestureMorphology,
    GestureRequest,
)

SHAPE_MODULE = "viboard.gesture_algorithms.shape_match"
CONTOUR_MODULE = "viboard.gesture_algorithms.contour_match"


def shape_algorithm():
    from viboard.gesture_algorithms.shape_match import ShapeMatchAlgorithm

    return ShapeMatchAlgorithm()


def contour_algorithm():
    from viboard.gesture_algorithms.contour_match import ContourMatchAlgorithm

    return ContourMatchAlgorithm()


ALGORITHMS = [
    pytest.param(shape_algorithm, id="shape-match"),
    pytest.param(contour_algorithm, id="contour-match"),
]


def test_registry_metadata_does_not_import_algorithm_modules():
    sys.modules.pop(SHAPE_MODULE, None)
    sys.modules.pop(CONTOUR_MODULE, None)
    specs = algorithm_specs()
    assert specs
    assert get_algorithm_spec("shape-match").display_name == "Shape Match"
    assert get_algorithm_spec("contour-match").display_name == "Contour Match"
    assert SHAPE_MODULE not in sys.modules
    assert CONTOUR_MODULE not in sys.modules
    assert normalize_algorithm_id("unknown") == "shape-match"
    assert normalize_algorithm_id(" Shape_Match ") == "shape-match"
    assert normalize_algorithm_id(" Contour_Match ") == "contour-match"


@pytest.mark.parametrize(
    "algorithm_id,module_name,class_name,attribute_name",
    [
        pytest.param(
            "shape-match",
            SHAPE_MODULE,
            "ShapeMatchAlgorithm",
            "shape_match",
            id="shape-match",
        ),
        pytest.param(
            "contour-match",
            CONTOUR_MODULE,
            "ContourMatchAlgorithm",
            "contour_match",
            id="contour-match",
        ),
    ],
)
def test_loader_imports_and_evicts_the_selected_algorithm(
    algorithm_id, module_name, class_name, attribute_name
):
    sys.modules.pop(module_name, None)
    loaded_id, algorithm = load_algorithm(algorithm_id)
    assert loaded_id == algorithm_id
    assert module_name in sys.modules
    assert algorithm.__class__.__name__ == class_name

    algorithm.close()
    del algorithm
    evict_algorithm_module(loaded_id)
    assert module_name not in sys.modules
    assert not hasattr(
        sys.modules["viboard.gesture_algorithms"],
        attribute_name,
    )


def test_algorithms_follow_the_abstract_algorithm_contract():
    from viboard.gesture_algorithms.contour_match import (
        ContourMatchAlgorithm,
    )
    from viboard.gesture_algorithms.shape_match import ShapeMatchAlgorithm

    assert issubclass(ShapeMatchAlgorithm, GestureAlgorithm)
    assert issubclass(ContourMatchAlgorithm, GestureAlgorithm)
    assert isinstance(ShapeMatchAlgorithm(), GestureAlgorithm)
    assert isinstance(ContourMatchAlgorithm(), GestureAlgorithm)

    class IncompleteAlgorithm(GestureAlgorithm):
        def decode(self, request: GestureRequest) -> list[str]:
            return []

    with pytest.raises(TypeError):
        IncompleteAlgorithm()


def test_loader_rejects_algorithm_without_the_abstract_contract(monkeypatch):
    import importlib

    class DuckAlgorithm:
        def decode(self, request):
            return []

        def reset(self):
            pass

        def close(self):
            pass

    fake_module = type(
        "FakeModule",
        (),
        {"ShapeMatchAlgorithm": DuckAlgorithm},
    )()
    monkeypatch.setattr(
        importlib,
        "import_module",
        lambda name, *args, **kwargs: fake_module,
    )
    sys.modules.pop(SHAPE_MODULE, None)
    try:
        with pytest.raises(TypeError, match="must inherit"):
            load_algorithm("shape-match")
    finally:
        sys.modules.pop(SHAPE_MODULE, None)


def test_hunspell_dictionary_implements_gesture_morphology():
    from viboard.dictionary.dictionaries import HunspellDictionary

    assert issubclass(HunspellDictionary, GestureMorphology)
    assert isinstance(HunspellDictionary(), GestureMorphology)


def test_loader_cleans_up_a_failed_import(monkeypatch):
    import importlib

    sys.modules.pop(SHAPE_MODULE, None)

    def fail_import(name, *args, **kwargs):
        raise ImportError("broken algorithm")

    monkeypatch.setattr(importlib, "import_module", fail_import)
    try:
        load_algorithm("shape-match")
    except ImportError:
        pass
    else:
        raise AssertionError("load_algorithm should have failed")
    assert SHAPE_MODULE not in sys.modules


@pytest.mark.parametrize("algorithm_factory", ALGORITHMS)
def test_algorithm_decodes_on_a_nonuniform_layout_with_timestamps(
    algorithm_factory,
):
    centers = {
        "c": (80.0, 180.0),
        "a": (24.0, 104.0),
        "t": (170.0, 76.0),
    }
    layout = make_layout(
        make_key("c", 60, 160, width=40, height=40),
        make_key("a", 8, 72, width=32, height=64),
        make_key("t", 150, 56, width=40, height=40),
    )
    request = GestureRequest(
        trace=trace_for_centers(
            (centers["c"], centers["a"], centers["t"]),
            with_time=True,
        ),
        layout=layout,
        lexicon=GestureLexicon(["cat", "car", "coat"], "en"),
        start_char="c",
        limit=5,
    )

    assert algorithm_factory().decode(request)[0] == "cat"


@pytest.mark.parametrize("algorithm_factory", ALGORITHMS)
def test_algorithm_decodes_accented_words(algorithm_factory):
    layout = make_layout(
        make_key("k", 0, 100),
        make_key("á", 100, 100),
        make_key("v", 200, 100),
        make_key("é", 300, 100),
    )
    request = GestureRequest(
        trace=trace_for_centers([(20, 120), (120, 120), (220, 120), (320, 120)]),
        layout=layout,
        lexicon=GestureLexicon(["kávé", "kave"], "hu"),
        start_char="k",
        limit=5,
    )

    assert algorithm_factory().decode(request) == ["kávé"]


@pytest.mark.parametrize("algorithm_factory", ALGORITHMS)
def test_algorithm_merges_morphology_candidates(algorithm_factory):
    letters = "kávéban"
    layout = make_layout(
        *[
            make_key(char, index * 100, 100)
            for index, char in enumerate(letters)
        ]
    )

    class Morphology(GestureMorphology):
        def gesture_candidates(
            self, observed_route, start_keys, end_keys, allowed_chars
        ):
            return ("kávéban",)

    request = GestureRequest(
        trace=trace_for_centers(
            [(20 + index * 100, 120) for index in range(len(letters))]
        ),
        layout=layout,
        lexicon=GestureLexicon(
            ["kávé"],
            "hu",
            morphology=Morphology(),
        ),
        start_char="k",
        limit=5,
    )

    assert algorithm_factory().decode(request)[0] == "kávéban"


@pytest.mark.parametrize("algorithm_factory", ALGORITHMS)
def test_algorithm_accepts_traces_without_timestamps(algorithm_factory):
    layout = make_layout(
        make_key("c", 60, 160),
        make_key("a", 8, 72),
        make_key("t", 150, 56),
    )
    request = GestureRequest(
        trace=trace_for_centers(
            ((80, 180), (24, 104), (170, 76)),
            with_time=False,
        ),
        layout=layout,
        lexicon=GestureLexicon(["cat"], "en"),
        start_char="c",
        limit=5,
    )

    assert algorithm_factory().decode(request) == ["cat"]


@pytest.mark.parametrize("algorithm_factory", ALGORITHMS)
def test_algorithm_reset_releases_derived_caches(algorithm_factory):
    layout = make_layout(
        make_key("c", 60, 160),
        make_key("a", 8, 72),
        make_key("t", 150, 56),
    )
    algorithm = algorithm_factory()
    request = GestureRequest(
        trace=trace_for_centers(((80, 180), (24, 104), (170, 76))),
        layout=layout,
        lexicon=GestureLexicon(["cat"], "en"),
        start_char="c",
        limit=5,
    )
    assert algorithm.decode(request) == ["cat"]
    assert algorithm.words_by_start_end

    algorithm.reset()

    assert algorithm.words_by_start_end == {}
    assert algorithm.word_route_cache == {}
    assert algorithm._indexed_lexicon is None
    assert algorithm._layout_source is None
