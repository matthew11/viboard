"""Lazy import and eviction of swipe algorithm implementations."""

from __future__ import annotations

import importlib
import logging
import sys

from . import GestureAlgorithmSpec, get_algorithm_spec, normalize_algorithm_id
from .base import GestureAlgorithm

logger = logging.getLogger(__name__)


def _remove_module(spec: GestureAlgorithmSpec) -> None:
    module = sys.modules.pop(spec.module, None)
    if module is None:
        return
    parent_name, _, attribute = spec.module.rpartition(".")
    parent = sys.modules.get(parent_name)
    if parent is not None and getattr(parent, attribute, None) is module:
        delattr(parent, attribute)


def load_algorithm(algorithm_id: str) -> tuple[str, GestureAlgorithm]:
    """Import and instantiate one registered algorithm.

    Returns ``(algorithm_id, instance)``.  On failure the partially imported
    module is removed before the exception propagates, so a failed attempt
    does not leave module state behind.
    """
    normalized_id = normalize_algorithm_id(algorithm_id)
    spec = get_algorithm_spec(normalized_id)
    try:
        module = importlib.import_module(spec.module)
        algorithm_class = getattr(module, spec.class_name)
        instance = algorithm_class()
        if not isinstance(instance, GestureAlgorithm):
            raise TypeError(
                f"{spec.class_name} must inherit from GestureAlgorithm"
            )
        for method_name in ("decode", "reset", "close"):
            if not callable(getattr(instance, method_name, None)):
                raise TypeError(
                    f"{spec.class_name} is missing {method_name}()"
                )
    except Exception:
        _remove_module(spec)
        raise
    return normalized_id, instance


def evict_algorithm_module(algorithm_id: str) -> None:
    """Best-effort removal of an algorithm module from memory.

    The instance must already have been closed and dropped by the caller.
    Python cannot force native extensions to unload; ``close()`` remains the
    deterministic place to release large data.
    """
    try:
        spec = get_algorithm_spec(normalize_algorithm_id(algorithm_id))
    except KeyError:
        return
    _remove_module(spec)
