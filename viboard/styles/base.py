"""Shared descriptions for theme styles and their parameters."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

RGB = tuple[int, int, int]
StyleParams = dict[str, Any]


@dataclass(frozen=True)
class FeedbackStyle:
    """Theme-derived colours for Cairo-drawn gesture feedback."""

    stroke_rgb: RGB = (117, 235, 255)
    stroke_alpha: float = 0.72
    halo_rgb: RGB | None = None
    halo_alpha: float = 0.32
    halo_width_scale: float = 1.8


DEFAULT_FEEDBACK_STYLE = FeedbackStyle()


def default_feedback_style(_params: Mapping[str, Any]) -> FeedbackStyle:
    return DEFAULT_FEEDBACK_STYLE


@dataclass(frozen=True)
class ParamSpec:
    """Description of one editable style parameter."""

    key: str
    kind: str
    label: str
    default: object
    help: str = ""
    choices: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    step: float | None = None


@dataclass(frozen=True)
class StyleSpec:
    """A theme style: parameter schema, normalizer and token resolver."""

    id: str
    name: str
    description: str
    params_schema: tuple[ParamSpec, ...] = ()
    normalize_params: Callable[[Any], StyleParams] = field(
        default=lambda raw: dict(raw) if isinstance(raw, dict) else {}
    )
    resolve_tokens: Callable[[StyleParams, float], dict[str, str]] = field(
        default=lambda params, opacity: {}
    )
    resolve_effects: Callable[[StyleParams], dict[str, Any]] = field(
        default=lambda params: {}
    )
    resolve_feedback: Callable[[StyleParams], FeedbackStyle] = field(
        default=default_feedback_style
    )

    @property
    def default_params(self) -> StyleParams:
        return {
            spec.key: spec.default for spec in self.params_schema
        }
