"""Registry metadata for gesture decoding algorithms.

Only strings live here so that listing or validating algorithms never imports
their implementation modules.  The active algorithm is imported lazily by
:mod:`viboard.gesture_algorithms.loader` and its module is evicted again when
the algorithm is unloaded.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GestureAlgorithmSpec:
    id: str
    display_name: str
    description: str
    module: str
    class_name: str


DEFAULT_GESTURE_ALGORITHM_ID = "shape-match"

GESTURE_ALGORITHMS = (
    GestureAlgorithmSpec(
        id=DEFAULT_GESTURE_ALGORITHM_ID,
        display_name="Shape Match",
        description=(
            "Dictionary template paths matched against the traced swipe "
            "geometry and crossed-key route."
        ),
        module=f"{__package__}.shape_match",
        class_name="ShapeMatchAlgorithm",
    ),
    GestureAlgorithmSpec(
        id="contour-match",
        display_name="Contour Match",
        description=(
            "Corner-weighted contour matching that accepts intermediate "
            "crossed keys between intended letters."
        ),
        module=f"{__package__}.contour_match",
        class_name="ContourMatchAlgorithm",
    ),
)

_SPECS_BY_ID = {spec.id: spec for spec in GESTURE_ALGORITHMS}


def algorithm_specs() -> tuple[GestureAlgorithmSpec, ...]:
    return GESTURE_ALGORITHMS


def get_algorithm_spec(algorithm_id: str) -> GestureAlgorithmSpec:
    spec = _SPECS_BY_ID.get(algorithm_id)
    if spec is None:
        raise KeyError(algorithm_id)
    return spec


def has_algorithm(algorithm_id: str) -> bool:
    return algorithm_id in _SPECS_BY_ID


def normalize_algorithm_id(value: object) -> str:
    if isinstance(value, str):
        value = value.strip().lower().replace("_", "-")
    if value in _SPECS_BY_ID:
        return value
    return DEFAULT_GESTURE_ALGORITHM_ID
