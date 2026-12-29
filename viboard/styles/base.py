"""Shared descriptions for theme styles and their parameters."""

from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class FeedbackStyle:
    """Theme-derived colours for Cairo-drawn gesture feedback."""

    stroke_rgb: tuple = (117, 235, 255)
    stroke_alpha: float = 0.72
    halo_rgb: tuple | None = None
    halo_alpha: float = 0.32
    halo_width_scale: float = 1.8


DEFAULT_FEEDBACK_STYLE = FeedbackStyle()


def default_feedback_style(_params):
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
    normalize_params: Callable[[dict], dict] = field(
        default=lambda raw: dict(raw) if isinstance(raw, dict) else {}
    )
    resolve_tokens: Callable[[dict, float], dict] = field(
        default=lambda params, opacity: {}
    )
    resolve_effects: Callable[[dict], dict] = field(
        default=lambda params: {}
    )
    resolve_feedback: Callable[[dict], FeedbackStyle] = field(
        default=default_feedback_style
    )

    @property
    def default_params(self):
        return {
            spec.key: spec.default for spec in self.params_schema
        }
