"""Shared descriptions for theme styles and their parameters."""

from dataclasses import dataclass, field
from typing import Callable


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

    @property
    def default_params(self):
        return {
            spec.key: spec.default for spec in self.params_schema
        }
