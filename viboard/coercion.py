"""Small value coercion helpers shared by settings and layout parsing."""

from __future__ import annotations


def normalize_bool(value: object, default: bool = False) -> bool:
    """Return a boolean from common JSON/INI boolean representations."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ("1", "true", "yes", "on"):
            return True
        if normalized in ("0", "false", "no", "off"):
            return False
    return default
