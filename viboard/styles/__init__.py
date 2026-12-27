"""Theme style registry.

A style describes *what* a theme looks like (its parameter schema and the
semantic CSS tokens derived from those parameters).  A renderer is responsible
for *how* those tokens are painted.
"""

from .enhanced import STYLE as ENHANCED_STYLE
from .onboard import STYLE as ONBOARD_STYLE

_STYLES = {
    style.id: style
    for style in (ONBOARD_STYLE, ENHANCED_STYLE)
}

DEFAULT_STYLE_ID = "onboard"


def get_style(style_id):
    """Return the style for *style_id*, or None when unknown."""
    return _STYLES.get(str(style_id))


def has_style(style_id):
    return get_style(style_id) is not None


def all_styles():
    return tuple(_STYLES.values())


def style_ids():
    return tuple(_STYLES)


__all__ = [
    "DEFAULT_STYLE_ID",
    "all_styles",
    "get_style",
    "has_style",
    "style_ids",
]
