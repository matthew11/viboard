import json
import os

from .constants import DEFAULT_KEYBOARD_LAYOUT


SYSTEM_LAYOUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "languages")
USER_LAYOUT_DIR = os.path.join(os.path.expanduser("~"), ".config/viboard/languages")

REQUIRED_LAYOUT_FIELDS = ("id", "label", "rows")
KEY_ATTRIBUTE_FIELDS = (
    "label",
    "shifted",
    "width",
    "height",
    "shape",
    "altgr",
    "alternatives",
)

ALTERNATIVE_INCLUDE_GROUPS = (
    "accents",
    "digit_shift",
    "altgr",
    "altgr_shift",
    "rare_letters",
    "shift",
)
AUTO_ALTERNATIVE_SOURCES = ("altgr", "shifted")


def get_layout_directories(user_layout_dir=USER_LAYOUT_DIR):
    return (SYSTEM_LAYOUT_DIR, user_layout_dir)


def _fallback_layout_id(path):
    """Derive a stable layout id from the file path when metadata is unusable."""
    parent = os.path.basename(os.path.dirname(path))
    name = os.path.splitext(os.path.basename(path))[0]
    if parent == "layouts":
        language = os.path.basename(os.path.dirname(os.path.dirname(path)))
        if language:
            return language if name == "default" else f"{language}-{name}"
    return name


def _fallback_layout_metadata(path):
    layout_id = _fallback_layout_id(path)
    if "-" in layout_id:
        language, variant = layout_id.split("-", 1)
    else:
        language, variant = layout_id, "default"
    return {
        "id": layout_id,
        "label": layout_id.replace("-", " ").title(),
        "order": None,
        "language": language,
        "variant": variant,
        "path": path,
    }


def _extract_layout_metadata(path):
    """Read lightweight metadata without validating the full layout content.

    Full validation happens lazily in load_keyboard_layout() so that an invalid
    layout can still be selected and its error reported in the UI.
    """
    with open(path, "r", encoding="utf-8") as layout_file:
        layout = json.load(layout_file)

    if not isinstance(layout, dict):
        raise ValueError("layout must be a JSON object")

    layout_id = layout.get("id")
    label = layout.get("label")
    if not isinstance(layout_id, str) or not layout_id:
        layout_id = _fallback_layout_id(path)
    if not isinstance(label, str) or not label:
        label = layout_id

    return {
        "id": layout_id,
        "label": label,
        "order": layout.get("order"),
        "language": layout.get("language", "en"),
        "variant": layout.get("variant", "default"),
        "path": path,
    }


def discover_layouts(user_layout_dir=USER_LAYOUT_DIR):
    """Discover available keyboard layouts and return lightweight metadata only.

    The full layout content (rows, keys, shifted map, key_map, ...) is intentionally
    not kept in memory. It is loaded from disk on demand via load_keyboard_layout().
    Invalid files are still listed so their loading error can be shown to the user.
    """
    layouts = {}
    for layout_dir in get_layout_directories(user_layout_dir):
        if not os.path.isdir(layout_dir):
            continue

        for root, dirs, files in os.walk(layout_dir):
            for filename in files:
                if not filename.endswith(".json") or filename == "metadata.json":
                    continue

                path = os.path.join(root, filename)
                try:
                    metadata = _extract_layout_metadata(path)
                except (OSError, ValueError) as exc:
                    print(f"Warning: Could not load keyboard layout {path} ({exc}).")
                    metadata = _fallback_layout_metadata(path)

                layouts[metadata["id"]] = metadata

    if not layouts:
        searched_dirs = ", ".join(get_layout_directories(user_layout_dir))
        raise RuntimeError(f"No keyboard layouts found. Checked: {searched_dirs}")

    return layouts


def discover_language_metadata(user_layout_dir=USER_LAYOUT_DIR):
    """Read per-language metadata from languages/<language>/metadata.json.

    Missing or invalid metadata files are skipped. The returned mapping is keyed
    by language id and carries the default portrait/landscape variant names,
    which the window uses to pick an orientation-specific layout.
    """
    metadata_by_language = {}
    for layout_dir in get_layout_directories(user_layout_dir):
        if not os.path.isdir(layout_dir):
            continue

        for entry in sorted(os.listdir(layout_dir)):
            language_dir = os.path.join(layout_dir, entry)
            metadata_path = os.path.join(language_dir, "metadata.json")
            if not os.path.isfile(metadata_path):
                continue

            try:
                with open(metadata_path, "r", encoding="utf-8") as metadata_file:
                    metadata = json.load(metadata_file)
            except (OSError, ValueError) as exc:
                print(
                    f"Warning: Could not load language metadata "
                    f"{metadata_path} ({exc})."
                )
                continue

            if not isinstance(metadata, dict):
                continue

            language = metadata.get("id")
            if not isinstance(language, str) or not language:
                language = entry

            metadata_by_language[language] = {
                "id": language,
                "label": metadata.get("label", language),
                "system_codes": metadata.get("system_codes", []),
                "default_portrait": metadata.get("default_portrait"),
                "default_landscape": metadata.get("default_landscape"),
            }

    return metadata_by_language


def _flatten_key_attributes(keys):
    labels = {}
    shifted = {}
    key_widths = {}
    key_heights = {}
    key_shapes = {}
    altgr = {}
    alternatives = {}
    for key, attributes in keys.items():
        if "label" in attributes:
            labels[key] = attributes["label"]
        if "shifted" in attributes:
            shifted[key] = attributes["shifted"]
        if "width" in attributes:
            key_widths[key] = attributes["width"]
        if "height" in attributes:
            key_heights[key] = attributes["height"]
        if "shape" in attributes:
            key_shapes[key] = attributes["shape"]
        if "altgr" in attributes:
            altgr[key] = attributes["altgr"]
        if "alternatives" in attributes:
            alternatives[key] = tuple(attributes["alternatives"])
    return (
        labels,
        shifted,
        key_widths,
        key_heights,
        key_shapes,
        altgr,
        alternatives,
    )


def _validate_key_shapes(parts, path):
    if not isinstance(parts, list) or not parts:
        raise ValueError("key_shapes values must be non-empty lists")
    covered = set()
    for part in parts:
        if not isinstance(part, dict):
            raise ValueError("key_shapes parts must be objects")
        values = []
        for field in ("dx", "dy", "width", "height"):
            value = part.get(field)
            minimum = 0 if field in ("dx", "dy") else 1
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value < minimum
            ):
                raise ValueError(
                    "key_shapes part fields must be integer coordinates and positive sizes"
                )
            values.append(value)
        dx, dy, part_width, part_height = values
        for row in range(dy, dy + part_height):
            for col in range(dx, dx + part_width):
                if (row, col) in covered:
                    raise ValueError("key_shapes parts must not overlap")
                covered.add((row, col))


def load_keyboard_layout(path):
    with open(path, "r", encoding="utf-8") as layout_file:
        layout = json.load(layout_file)

    validate_keyboard_layout(layout, path)
    keys = layout.get("keys")
    (
        labels,
        shifted,
        key_widths,
        key_heights,
        key_shapes,
        altgr,
        alternatives,
    ) = _flatten_key_attributes(keys or {})
    return {
        "id": layout["id"],
        "label": layout["label"],
        "order": layout.get("order"),
        "rows": layout["rows"],
        "language": layout.get("language", "en"),
        "variant": layout.get("variant", "default"),
        "labels": labels,
        "shifted": shifted,
        "key_widths": key_widths,
        "key_heights": key_heights,
        "key_shapes": key_shapes,
        "altgr": altgr,
        "alternatives": alternatives,
        "key_map": layout.get("key_map", {}),
        "alternative_include": tuple(layout.get("alternative_include", ())),
        "auto_alternatives": tuple(layout.get("auto_alternatives", ())),
    }


def validate_keyboard_layout(layout, path):
    if not isinstance(layout, dict):
        raise ValueError("layout must be a JSON object")

    for field in REQUIRED_LAYOUT_FIELDS:
        if field not in layout:
            raise ValueError(f"missing required field: {field}")

    if not isinstance(layout["id"], str) or not layout["id"]:
        raise ValueError("id must be a non-empty string")
    if not isinstance(layout["label"], str) or not layout["label"]:
        raise ValueError("label must be a non-empty string")
    if not isinstance(layout["rows"], list) or not layout["rows"]:
        raise ValueError("rows must be a non-empty list")
    if "order" in layout and not isinstance(layout["order"], int):
        raise ValueError("order must be an integer")

    for row in layout["rows"]:
        if not isinstance(row, list) or not row:
            raise ValueError("each row must be a non-empty list")
        for key in row:
            if not isinstance(key, str) or not key:
                raise ValueError("each key must be a non-empty string")

    if "key_map" in layout:
        key_map = layout["key_map"]
        if not isinstance(key_map, dict):
            raise ValueError("key_map must be an object")
        for key, value in key_map.items():
            if not isinstance(key, str) or not key:
                raise ValueError("key_map keys must be non-empty strings")
            if isinstance(value, str):
                if not value:
                    raise ValueError("key_map values must be non-empty strings")
                continue
            if (
                not isinstance(value, list)
                or not value
                or not all(isinstance(item, str) and item for item in value)
            ):
                raise ValueError(
                    "key_map values must be non-empty strings or lists of them"
                )

    if layout.get("language") is not None:
        if not isinstance(layout["language"], str) or not layout["language"]:
            raise ValueError("language must be a non-empty string")
    if layout.get("variant") is not None:
        if not isinstance(layout["variant"], str) or not layout["variant"]:
            raise ValueError("variant must be a non-empty string")

    for field in ("alternative_include", "auto_alternatives"):
        values = layout.get(field)
        if values is None:
            continue
        if (
            not isinstance(values, list)
            or not values
            or not all(isinstance(value, str) and value for value in values)
        ):
            raise ValueError(
                f"{field} must be a non-empty list of non-empty strings"
            )
        if field == "alternative_include":
            allowed = ALTERNATIVE_INCLUDE_GROUPS
        else:
            allowed = AUTO_ALTERNATIVE_SOURCES
        for value in values:
            if value not in allowed:
                raise ValueError(
                    f"unknown {field} value: {value}"
                )

    keys = layout.get("keys")
    if keys is not None:
        if not isinstance(keys, dict):
            raise ValueError("keys must be an object")
        for key, attributes in keys.items():
            if not isinstance(key, str) or not key:
                raise ValueError("keys keys must be non-empty strings")
            if not isinstance(attributes, dict):
                raise ValueError(f"keys values must be objects for key: {key}")
            label = attributes.get("label")
            if label is not None and (not isinstance(label, str) or not label):
                raise ValueError(f"keys label for {key} must be a non-empty string")
            shifted = attributes.get("shifted")
            if shifted is not None and (not isinstance(shifted, str) or not shifted):
                raise ValueError(
                    f"keys shifted for {key} must be a non-empty string"
                )
            altgr = attributes.get("altgr")
            if altgr is not None and (not isinstance(altgr, str) or not altgr):
                raise ValueError(
                    f"keys altgr for {key} must be a non-empty string"
                )
            for field in ("width", "height"):
                value = attributes.get(field)
                if value is None:
                    continue
                if (
                    not isinstance(value, int)
                    or isinstance(value, bool)
                    or value < 1
                ):
                    raise ValueError(
                        f"keys {field} for {key} must be positive integers"
                    )
            shape = attributes.get("shape")
            if shape is not None:
                _validate_key_shapes(shape, f"keys shape for {key}")

            alternatives = attributes.get("alternatives")
            if alternatives is not None:
                if not isinstance(alternatives, list) or not alternatives:
                    raise ValueError(
                        f"keys alternatives for {key} must be a non-empty list"
                    )
                for alternative in alternatives:
                    if not isinstance(alternative, str) or not alternative:
                        raise ValueError(
                            f"keys alternatives for {key} must be non-empty strings"
                        )


def get_layout_choices(layouts):
    choices = []
    for layout_id, layout in layouts.items():
        choices.append((layout_id, layout["label"], layout.get("order")))
    sorted_choices = sorted(choices, key=get_layout_choice_sort_key)
    return tuple((layout_id, label) for layout_id, label, _order in sorted_choices)


def get_layout_choice_sort_key(choice):
    layout_id, label, order = choice
    if isinstance(order, int):
        return (0, order, label.lower(), layout_id)
    if layout_id == DEFAULT_KEYBOARD_LAYOUT:
        return (1, 0, "", "")
    return (1, 1, label.lower(), layout_id)


def get_default_layout_key(layouts):
    if DEFAULT_KEYBOARD_LAYOUT in layouts:
        return DEFAULT_KEYBOARD_LAYOUT
    return next(iter(layouts))
