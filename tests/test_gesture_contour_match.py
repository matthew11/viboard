"""Pure tests for the Contour Match gesture algorithm."""

import math

from gesture_helpers import make_key, make_layout, trace_for_centers

from viboard.gesture_model import GestureLexicon, GestureRequest


def contour_algorithm():
    from viboard.gesture_algorithms.contour_match import ContourMatchAlgorithm

    return ContourMatchAlgorithm()


def test_contour_match_accepts_two_letter_words():
    layout = make_layout(
        make_key("a", 0, 100),
        make_key("z", 100, 100),
    )
    request = GestureRequest(
        trace=trace_for_centers([(20, 120), (120, 120)]),
        layout=layout,
        lexicon=GestureLexicon(["az"], "hu"),
        start_char="a",
        limit=5,
    )

    assert contour_algorithm().decode(request) == ["az"]


def test_subsequence_miss_ratio_matches_reference_lcs():
    algorithm = contour_algorithm()

    def reference(candidate, observed):
        if not candidate:
            return 0.0
        if not observed:
            return 1.0
        previous = [0] * (len(observed) + 1)
        for candidate_char in candidate:
            current = [0]
            for index, observed_char in enumerate(observed, start=1):
                if candidate_char == observed_char:
                    current.append(previous[index - 1] + 1)
                else:
                    current.append(
                        max(previous[index], current[index - 1])
                    )
            previous = current
        matched = previous[-1]
        return (len(candidate) - matched) / len(candidate)

    cases = [
        (tuple("kávéban"), tuple("kávében")),
        (tuple("kávééban"), tuple("kávéban")),
        (tuple("abc"), tuple("acb")),
        (tuple("aaa"), tuple("aa")),
        (tuple("alma"), tuple("a")),
        ((), tuple("alma")),
        (tuple("alma"), ()),
        (tuple("magyarországon"), tuple("magyarorszagon")),
        (tuple("cat"), tuple("cxayt")),
        (tuple("cat"), tuple("cta")),
    ]
    for candidate, observed in cases:
        assert math.isclose(
            algorithm.subsequence_miss_ratio(candidate, observed),
            reference(candidate, observed),
        )

    # Switching the observed route must refresh the cached bit masks.
    assert algorithm.subsequence_miss_ratio(tuple("abc"), tuple("abc")) == 0.0
    assert algorithm.subsequence_miss_ratio(
        tuple("abc"), tuple("acb")
    ) == 1 / 3
    assert algorithm.subsequence_miss_ratio(
        tuple("cab"), tuple("abc")
    ) == 1 / 3


def test_turning_weights_favour_corners_and_endpoints():
    algorithm = contour_algorithm()
    corner_weights = algorithm.compute_turning_weights(
        [(0, 0), (10, 0), (10, 10)]
    )
    straight_weights = algorithm.compute_turning_weights(
        [(0, 0), (10, 0), (20, 0)]
    )

    assert corner_weights[0] == straight_weights[0] == 3.0
    assert corner_weights[-1] == straight_weights[-1] == 3.0
    assert corner_weights[1] > straight_weights[1]
    assert corner_weights[1] <= 2.5


def test_shape_normalization_is_translation_and_scale_invariant():
    algorithm = contour_algorithm()
    original = [(0, 0), (10, 0), (10, 10)]
    transformed = [(100 + 20 * x, -50 + 20 * y) for x, y in original]

    normalized_original = algorithm.normalize_shape(original)
    normalized_transformed = algorithm.normalize_shape(transformed)

    for first, second in zip(
        normalized_original, normalized_transformed, strict=False
    ):
        assert math.isclose(first[0], second[0], abs_tol=1e-9)
        assert math.isclose(first[1], second[1], abs_tol=1e-9)


def test_path_length_prefilter_limits_implausible_candidates():
    algorithm = contour_algorithm()

    assert algorithm.is_path_length_plausible(45, 100) is True
    assert algorithm.is_path_length_plausible(220, 100) is True
    assert algorithm.is_path_length_plausible(44, 100) is False
    assert algorithm.is_path_length_plausible(221, 100) is False
    assert algorithm.is_path_length_plausible(100, 0) is False



