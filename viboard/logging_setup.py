"""Application logging setup and best-effort error helpers."""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager

LOGGER_NAME = "viboard"
DEFAULT_LOG_LEVEL = "INFO"
LOG_FORMAT = "%(levelname)s: %(message)s"
_HANDLER_NAME = "viboard-stderr"


def _resolve_level(level: str | int | None) -> int:
    if isinstance(level, int):
        return level
    raw = level if level is not None else os.environ.get("VIBOARD_LOG_LEVEL")
    if raw is None:
        raw = DEFAULT_LOG_LEVEL
    if isinstance(raw, int):
        return raw
    name = str(raw).strip().upper()
    resolved = getattr(logging, name, None)
    if isinstance(resolved, int):
        return resolved
    return logging.INFO


def configure_logging(level: str | int | None = None) -> logging.Logger:
    """Configure the ``viboard`` logger once and return it.

    Without an explicit level the ``VIBOARD_LOG_LEVEL`` environment variable is
    used (default INFO). Unknown level names fall back to INFO.
    """
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(_resolve_level(level))
    if not any(
        handler.get_name() == _HANDLER_NAME for handler in logger.handlers
    ):
        handler = logging.StreamHandler(sys.stderr)
        handler.set_name(_HANDLER_NAME)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(handler)
    return logger


@contextmanager
def best_effort(
    description: str,
    *,
    logger: logging.Logger,
    level: int = logging.DEBUG,
) -> Iterator[None]:
    """Run an optional operation, logging any failure without raising."""
    try:
        yield
    except Exception:
        logger.log(level, "%s failed", description, exc_info=True)
