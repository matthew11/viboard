"""Data-driven header-bar layout.

The config stores the normalized layout object in ``settings.json``. The
current release keeps the same header in every mode, but the on-disk format
already supports per-mode layouts, optional items and future item options.
Parsing is deliberately forgiving: an invalid or partially unknown
configuration falls back to the built-in defaults instead of leaving the
window without a usable header.
"""

import json


HEADER_SECTION_LEFT = "left"
HEADER_SECTION_CENTER = "center"
HEADER_SECTION_RIGHT = "right"
HEADER_SECTIONS = (
    HEADER_SECTION_LEFT,
    HEADER_SECTION_CENTER,
    HEADER_SECTION_RIGHT,
)

HEADER_LAYOUT_FLOATING = "floating"
HEADER_LAYOUT_DOCKED = "docked"
HEADER_LAYOUT_MODES = (HEADER_LAYOUT_FLOATING, HEADER_LAYOUT_DOCKED)

HEADER_ITEM_SECTIONS = {
    "layout_lock": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
    "key_repeat": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
    "auto_visibility": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
    "layout_selector": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
    "opacity": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
    "menu": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
    "title": {HEADER_SECTION_CENTER},
    "separator": set(HEADER_SECTIONS),
    "spacer": set(HEADER_SECTIONS),
}


def _item(item_id):
    return {"id": item_id, "options": {}}


def _default_mode_layout():
    return {
        "enabled": True,
        "show_close": True,
        # Lists are stored in visual left-to-right order.  The builder packs
        # the right side in reverse because Gtk.HeaderBar's pack_end()
        # prepends each new child.
        "left": [
            _item("layout_lock"),
            _item("key_repeat"),
            _item("auto_visibility"),
            _item("layout_selector"),
        ],
        "center": [_item("title")],
        "right": [_item("opacity"), _item("menu")],
    }


def default_header_layouts():
    return {
        HEADER_LAYOUT_FLOATING: _default_mode_layout(),
        HEADER_LAYOUT_DOCKED: _default_mode_layout(),
    }


def header_layout_mode(window_mode):
    if str(window_mode).startswith("dock"):
        return HEADER_LAYOUT_DOCKED
    return HEADER_LAYOUT_FLOATING


def normalize_item(entry):
    """Normalize ``"menu"`` or ``{"id": "menu"}`` to a dict."""
    if isinstance(entry, str):
        item_id = entry.strip()
        options = {}
    elif isinstance(entry, dict):
        item_id = str(entry.get("id", "")).strip()
        if "options" in entry:
            options = entry.get("options")
            # Older versions wrapped the options dict in itself on every
            # save; unwrap those layers while reading.
            while (
                isinstance(options, dict)
                and set(options) == {"options"}
                and isinstance(options["options"], dict)
            ):
                options = options["options"]
            if not isinstance(options, dict):
                options = {}
        else:
            options = {
                key: value
                for key, value in entry.items()
                if key != "id"
            }
    else:
        return None
    if not item_id:
        return None
    return {"id": item_id, "options": options}


def _normalize_section(entries, section, seen):
    if not isinstance(entries, list):
        return []
    normalized = []
    for entry in entries:
        item = normalize_item(entry)
        if item is None:
            continue
        item_id = item["id"]
        if item_id in seen:
            continue
        allowed = HEADER_ITEM_SECTIONS.get(item_id)
        if allowed is None or section not in allowed:
            continue
        seen.add(item_id)
        normalized.append(item)
    return normalized


def _normalize_mode(raw):
    default = _default_mode_layout()
    if not isinstance(raw, dict):
        return default
    layout = {
        "enabled": bool(raw.get("enabled", True)),
        "show_close": bool(raw.get("show_close", True)),
    }
    seen = set()
    for section in HEADER_SECTIONS:
        # A missing section inherits the defaults; an explicit empty list
        # clears it. This keeps partial configs (for example only changing
        # show_close) from accidentally removing every control.
        entries = raw[section] if section in raw else default[section]
        layout[section] = _normalize_section(entries, section, seen)

    # Layouts saved before the automatic-visibility button existed contain
    # exactly the old default left section. Insert the new item so existing
    # installations see it without losing a customised layout.
    left_ids = [item["id"] for item in layout["left"]]
    if left_ids == ["layout_lock", "key_repeat", "layout_selector"]:
        layout["left"].insert(2, _item("auto_visibility"))
    return layout


def parse_header_layout(raw):
    """Parse the stored header layout object, falling back to defaults."""
    defaults = default_header_layouts()
    if isinstance(raw, dict):
        data = raw
    elif not raw or not str(raw).strip():
        return defaults
    else:
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return defaults
    if not isinstance(data, dict):
        return defaults
    modes = data.get("modes", data)
    if not isinstance(modes, dict):
        return defaults
    layouts = {}
    for mode in HEADER_LAYOUT_MODES:
        layouts[mode] = _normalize_mode(modes.get(mode))
    return layouts


def dump_header_layout(layouts):
    """Serialize layouts as the JSON object stored in settings.json."""
    return {"version": 1, "modes": layouts}


def layout_for_mode(layouts, window_mode):
    key = header_layout_mode(window_mode)
    return layouts.get(key) or _default_mode_layout()
