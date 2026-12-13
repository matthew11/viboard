"""Data-driven header-bar layout and widget registry.

The config stores the normalized layout object in ``settings.json``. Floating
and docked modes have independent layouts. The registry below defines which
items exist, which sides accept them, and whether they may appear more than
once. Parsing is deliberately forgiving: an invalid or partially unknown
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

# The configured height is a minimum: GTK grows the bar when its controls need
# more room.  The bounds are only a sanity check on the stored value, they are
# deliberately independent of the items in the layout so the height keeps
# working when the header contents become editable.
HEADER_HEIGHT_DEFAULT = 48
HEADER_HEIGHT_MIN = 16
HEADER_HEIGHT_MAX = 400
HEADER_HEIGHT_STEP = 2


def normalize_header_height(value):
    """Return a valid minimum header height in pixels."""
    if isinstance(value, bool):
        return HEADER_HEIGHT_DEFAULT
    try:
        height = int(round(float(value)))
    except (TypeError, ValueError):
        return HEADER_HEIGHT_DEFAULT
    return max(HEADER_HEIGHT_MIN, min(HEADER_HEIGHT_MAX, height))


HEADER_ITEM_REGISTRY = {
    "layout_lock": {
        "label": "Layout lock",
        "description": "Pin the current layout and ignore screen rotation",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "key_repeat": {
        "label": "Key repeat",
        "description": "Hold a key to repeat it",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "auto_visibility": {
        "label": "Automatic visibility",
        "description": "Show and hide on text input focus",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "dock_bottom": {
        "label": "Dock to bottom",
        "description": "Dock the keyboard to the bottom screen edge",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "dock_top": {
        "label": "Dock to top",
        "description": "Dock the keyboard to the top screen edge",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "layout_selector": {
        "label": "Layout selector",
        "description": "Choose the active keyboard layout",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "theme_selector": {
        "label": "Theme selector",
        "description": "Choose the keyboard colour theme",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "close": {
        "label": "Close",
        "description": "Hide the keyboard window",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "opacity": {
        "label": "Opacity slider",
        "description": "Change the keyboard opacity",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
        "options": {
            "width": {
                "type": "int",
                "label": "Width",
                "min": 0,
                "max": 400,
                "step": 10,
                "default": 0,
                "unit": "px",
                "hint": "0 = automatic (fill available space)",
            },
            "show_icon": {
                "type": "bool",
                "label": "Show icon",
                "default": True,
                "hint": "Show the opacity symbol next to the slider",
            },
        },
    },
    "menu": {
        "label": "Menu",
        "description": "Open the Viboard menu",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "title": {
        "label": "Title",
        "description": "Keyboard title in the centre",
        "sections": {HEADER_SECTION_CENTER},
        "allow_multiple": False,
    },
    "separator": {
        "label": "Separator",
        "description": "Vertical divider between controls",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": True,
    },
    "spacer": {
        "label": "Spacer",
        "description": "Pushes the neighbouring items apart",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": True,
        "options": {
            "width": {
                "type": "int",
                "label": "Width",
                "min": 0,
                "max": 400,
                "step": 10,
                "default": 0,
                "unit": "px",
                "hint": "0 = expand to fill the available space",
            },
        },
    },
}

HEADER_ITEM_SECTIONS = {
    item_id: spec["sections"]
    for item_id, spec in HEADER_ITEM_REGISTRY.items()
}


def normalize_option_value(descriptor, value):
    """Validate one option value against its registry descriptor."""
    option_type = descriptor.get("type")
    default = descriptor.get("default")
    if option_type == "int":
        if isinstance(value, bool):
            return default
        try:
            number = int(round(float(value)))
        except (TypeError, ValueError):
            return default
        minimum = descriptor.get("min")
        maximum = descriptor.get("max")
        if minimum is not None:
            number = max(minimum, number)
        if maximum is not None:
            number = min(maximum, number)
        return number
    if option_type == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in ("1", "true", "yes", "on"):
                return True
            if normalized in ("0", "false", "no", "off"):
                return False
        return default
    if option_type == "choice":
        if value in descriptor.get("choices", ()):
            return value
        return default
    return default


def normalize_item_options(item_id, options):
    """Validate stored options and drop values equal to the defaults."""
    spec = HEADER_ITEM_REGISTRY.get(item_id)
    if spec is None or not isinstance(options, dict):
        return {}
    normalized = {}
    for key, descriptor in spec.get("options", {}).items():
        if key not in options:
            continue
        value = normalize_option_value(descriptor, options[key])
        if value == descriptor.get("default"):
            continue
        normalized[key] = value
    return normalized


def get_item_option(item, key):
    """Return an item's option value or its registry default."""
    spec = HEADER_ITEM_REGISTRY.get(item.get("id"))
    if spec is None:
        return None
    descriptor = spec.get("options", {}).get(key)
    if descriptor is None:
        return None
    options = item.get("options")
    if isinstance(options, dict) and key in options:
        return options[key]
    return descriptor.get("default")


def _item(item_id):
    return {"id": item_id, "options": {}}


def _default_mode_layout():
    return {
        "enabled": True,
        "show_close": True,
        "height": HEADER_HEIGHT_DEFAULT,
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
        spec = HEADER_ITEM_REGISTRY.get(item_id)
        if spec is None or section not in spec["sections"]:
            continue
        if not spec["allow_multiple"]:
            if item_id in seen:
                continue
            seen.add(item_id)
        item["options"] = normalize_item_options(
            item_id, item.get("options")
        )
        normalized.append(item)
    return normalized


def _normalize_mode(raw):
    default = _default_mode_layout()
    if not isinstance(raw, dict):
        return default
    layout = {
        "enabled": bool(raw.get("enabled", True)),
        "show_close": bool(raw.get("show_close", True)),
        "height": normalize_header_height(
            raw.get("height", HEADER_HEIGHT_DEFAULT)
        ),
    }
    seen = set()
    for section in HEADER_SECTIONS:
        # A missing section inherits the defaults; an explicit empty list
        # clears it. This keeps partial configs (for example only changing
        # show_close) from accidentally removing every control.
        entries = raw[section] if section in raw else default[section]
        layout[section] = _normalize_section(entries, section, seen)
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
