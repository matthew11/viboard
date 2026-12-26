"""Data-driven header-bar layout and widget registry.

A mode's header configuration lives under
``settings.appearance[mode].header``. The registry below defines which items
exist, which sides accept them, and whether they may appear more than once.
Parsing is deliberately forgiving: an invalid or partially unknown
configuration falls back to the built-in defaults instead of leaving the
window without a usable header.
"""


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


HEADER_FEATURE_POPUP_SURFACES = "popup_surfaces"
HEADER_FEATURE_NEW_WINDOWS = "new_windows"
HEADER_FEATURE_EXTERNAL_URIS = "external_uris"
HEADER_FEATURE_WINDOW_DOCKING = "window_docking"
HEADER_FEATURE_FOCUS_DRIVEN_VISIBILITY = "focus_driven_visibility"

NORMAL_HEADER_FEATURES = frozenset(
    {
        HEADER_FEATURE_POPUP_SURFACES,
        HEADER_FEATURE_NEW_WINDOWS,
        HEADER_FEATURE_EXTERNAL_URIS,
        HEADER_FEATURE_WINDOW_DOCKING,
        HEADER_FEATURE_FOCUS_DRIVEN_VISIBILITY,
    }
)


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
        "lockscreen_allowed": False,
        "requires": (HEADER_FEATURE_FOCUS_DRIVEN_VISIBILITY,),
    },
    "dock_bottom": {
        "label": "Dock to bottom",
        "description": "Dock the keyboard to the bottom screen edge",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
        "lockscreen_allowed": False,
        "requires": (HEADER_FEATURE_WINDOW_DOCKING,),
    },
    "dock_top": {
        "label": "Dock to top",
        "description": "Dock the keyboard to the top screen edge",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
        "lockscreen_allowed": False,
        "requires": (HEADER_FEATURE_WINDOW_DOCKING,),
    },
    "layout_selector": {
        "label": "Layout selector",
        "description": "Choose the active keyboard layout",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
        "requires": (HEADER_FEATURE_POPUP_SURFACES,),
    },
    "theme_selector": {
        "label": "Theme selector",
        "description": "Choose the keyboard colour theme",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
        "requires": (HEADER_FEATURE_POPUP_SURFACES,),
    },
    "reload_layout": {
        "label": "Reload layout",
        "description": "Reload the active keyboard layout from disk",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
        "options": {
            "rediscover_layouts": {
                "type": "bool",
                "label": "Rediscover layouts",
                "default": False,
                "hint": (
                    "Also rescan the language layout directories for new "
                    "or removed layout files"
                ),
            },
        },
    },
    "close": {
        "label": "Close",
        "description": "Hide the keyboard window",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": False,
    },
    "key": {
        "label": "Key",
        "description": "Send a configured keyboard key, with optional alternatives",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": True,
        "options": {
            "key": {
                "type": "str",
                "label": "Key",
                "default": "Esc",
                "hint": (
                    "Key name (Tab, Esc, Enter, Backspace, F1, "
                    "arrows, ...) or a single character"
                ),
            },
            "label": {
                "type": "str",
                "label": "Label",
                "default": "",
                "hint": "Text shown on the button. Empty uses the key label.",
            },
            "width": {
                "type": "int",
                "label": "Width",
                "min": 0,
                "max": 400,
                "step": 10,
                "default": 0,
                "unit": "px",
                "hint": "0 = automatic",
            },
            "alternatives": {
                "type": "key_list",
                "label": "Alternatives",
                "default": [],
                "hint": (
                    "Long-press choices. Each has a key and an optional "
                    "label."
                ),
            },
        },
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
        "lockscreen_allowed": False,
        "requires": (
            HEADER_FEATURE_POPUP_SURFACES,
            HEADER_FEATURE_NEW_WINDOWS,
            HEADER_FEATURE_EXTERNAL_URIS,
        ),
    },
    "title": {
        "label": "Title",
        "description": "Keyboard title in the centre",
        "sections": {HEADER_SECTION_CENTER},
        "allow_multiple": False,
        "options": {
            "show": {
                "type": "bool",
                "label": "Show title",
                "default": True,
                "hint": "Show the title in the centre of the header",
            },
            "text": {
                "type": "str",
                "label": "Title text",
                "default": "",
                "hint": (
                    "Leave empty to use the application name. Pango markup "
                    "such as <b>bold</b> and <i>italic</i> is supported."
                ),
            },
        },
    },
    "separator": {
        "label": "Separator",
        "description": "Visible vertical divider between controls",
        "sections": {HEADER_SECTION_LEFT, HEADER_SECTION_RIGHT},
        "allow_multiple": True,
        "options": {
            "style": {
                "type": "choice",
                "label": "Style",
                "choices": (
                    "subtle",
                    "strong",
                    "accent",
                    "dashed",
                    "dotted",
                ),
                "choice_labels": {
                    "subtle": "Subtle line",
                    "strong": "Strong line",
                    "accent": "Accent colour",
                    "dashed": "Dashed",
                    "dotted": "Dotted",
                },
                "default": "subtle",
                "hint": "Visual style of the divider line",
            },
            "thickness": {
                "type": "int",
                "label": "Thickness",
                "min": 1,
                "max": 8,
                "step": 1,
                "default": 2,
                "unit": "px",
                "hint": "Width of the divider line",
            },
        },
    },
    "spacer": {
        "label": "Spacer",
        "description": "Invisible gap; 0 fills the available space",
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


def header_item_lockscreen_allowed(item_id):
    """Return whether an item may ever be configured on the lock screen."""
    spec = HEADER_ITEM_REGISTRY.get(item_id)
    if spec is None:
        return False
    return bool(spec.get("lockscreen_allowed", True))


def header_item_requirements(item_id):
    """Return the capability tags needed to render an item."""
    spec = HEADER_ITEM_REGISTRY.get(item_id)
    if spec is None:
        return frozenset()
    return frozenset(spec.get("requires", ()))


def header_item_available(
    item_id, lockscreen=False, lockscreen_features=()
):
    """Return whether an item can be rendered in the current context."""
    if item_id not in HEADER_ITEM_REGISTRY:
        return False
    if lockscreen:
        if not header_item_lockscreen_allowed(item_id):
            return False
        features = frozenset(lockscreen_features or ())
    else:
        features = NORMAL_HEADER_FEATURES
    return header_item_requirements(item_id) <= features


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
    if option_type == "str":
        if not isinstance(value, str):
            return default
        normalized = value.strip()
        return normalized or default
    if option_type == "key_list":
        if not isinstance(value, list):
            return []
        normalized = []
        for entry in value:
            if isinstance(entry, str):
                entry = {"key": entry}
            if not isinstance(entry, dict):
                continue
            key = entry.get("key")
            if not isinstance(key, str):
                continue
            key = key.strip()
            if not key:
                continue
            label = entry.get("label", "")
            if not isinstance(label, str):
                label = ""
            label = label.strip()
            item = {"key": key}
            if label:
                item["label"] = label
            if item not in normalized:
                normalized.append(item)
        return normalized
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


def default_header_mode_layout(lockscreen=False):
    layout = {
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
    if lockscreen:
        return _filter_lockscreen_layout(layout)
    return layout


def _filter_lockscreen_layout(layout):
    for section in HEADER_SECTIONS:
        entries = layout.get(section)
        if isinstance(entries, list):
            layout[section] = [
                entry
                for entry in entries
                if isinstance(entry, dict)
                and header_item_lockscreen_allowed(entry.get("id"))
            ]
    return layout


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


def normalize_header_mode(raw, lockscreen=False):
    default = default_header_mode_layout(lockscreen=lockscreen)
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
    if lockscreen:
        # The lock-screen header and its close button are mandatory so the
        # overlay always has a visible way to dismiss the keyboard.
        layout["enabled"] = True
        layout["show_close"] = True
        _filter_lockscreen_layout(layout)
    return layout
