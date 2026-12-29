import json
import logging
import math
import os
from collections import namedtuple
from dataclasses import dataclass
from typing import Any

from .constants import DEFAULT_KEYBOARD_LAYOUT
from .keymaps import DEFAULT_KEY_MAP

logger = logging.getLogger(__name__)

KeyAlternative = namedtuple("KeyAlternative", "key_event label")


SYSTEM_LAYOUT_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "languages"
)
USER_LAYOUT_DIR = os.path.join(os.path.expanduser("~"), ".config/viboard/languages")

REQUIRED_LAYOUT_FIELDS = ("id", "label", "rows")
KEY_ATTRIBUTE_FIELDS = (
    "label",
    "shifted",
    "width",
    "height",
    "shape",
    "altgr",
    "altgr_shift",
    "alternatives",
    "visible_when",
)

ALTERNATIVE_INCLUDE_GROUPS = (
    "accents",
    "all_accents",
    "digit_shift",
    "altgr",
    "altgr_shift",
    "rare_letters",
    "shift",
    "hidden",
)


def get_layout_directories(user_layout_dir: Any = USER_LAYOUT_DIR) -> Any:
    return (SYSTEM_LAYOUT_DIR, user_layout_dir)


def _fallback_layout_id(path: Any) -> Any:
    """Derive a stable layout id from the file path when metadata is unusable."""
    parent = os.path.basename(os.path.dirname(path))
    name = os.path.splitext(os.path.basename(path))[0]
    if parent == "layouts":
        language = os.path.basename(os.path.dirname(os.path.dirname(path)))
        if language:
            return language if name == "default" else f"{language}-{name}"
    return name


def _fallback_layout_metadata(path: Any) -> Any:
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
        "generated": None,
    }


def _extract_layout_metadata(path: Any) -> Any:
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
        "generated": layout.get("generated"),
    }


def discover_layouts(user_layout_dir: Any = USER_LAYOUT_DIR) -> Any:
    """Discover available keyboard layouts and return lightweight metadata only.

    The full layout content (rows, keys, shifted map, key_map, ...) is intentionally
    not kept in memory. It is loaded from disk on demand via load_keyboard_layout().
    Invalid files are still listed so their loading error can be shown to the user.
    """
    layouts = {}
    for languages_dir in get_layout_directories(user_layout_dir):
        if not os.path.isdir(languages_dir):
            continue

        for language_name in sorted(os.listdir(languages_dir)):
            layouts_dir = os.path.join(
                languages_dir, language_name, "layouts"
            )
            if not os.path.isdir(layouts_dir):
                continue

            for filename in sorted(os.listdir(layouts_dir)):
                if not filename.endswith(".json"):
                    continue

                path = os.path.join(layouts_dir, filename)
                if not os.path.isfile(path):
                    continue

                try:
                    metadata = _extract_layout_metadata(path)
                except (OSError, ValueError) as exc:
                    logger.warning(
                        "Could not load keyboard layout %s (%s).",
                        path,
                        exc,
                    )
                    metadata = _fallback_layout_metadata(path)

                layouts[metadata["id"]] = metadata

    if not layouts:
        searched_dirs = ", ".join(get_layout_directories(user_layout_dir))
        raise RuntimeError(f"No keyboard layouts found. Checked: {searched_dirs}")

    return layouts


def discover_language_metadata(user_layout_dir: Any = USER_LAYOUT_DIR) -> Any:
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
                logger.warning(
                    "Could not load language metadata %s (%s).",
                    metadata_path,
                    exc,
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
                "xkb_layout": metadata.get("xkb_layout"),
                "xkb_variant": metadata.get("xkb_variant"),
            }

    return metadata_by_language


def _normalize_visible_when(raw: Any, key: Any, valid_row_ids: Any = None) -> Any:
    """Normalize a key's visibility rule to ``((row_id, hidden), ...)``."""
    conditions = [raw] if isinstance(raw, dict) else raw
    if not isinstance(conditions, list) or not conditions:
        raise ValueError(
            f"keys visible_when for {key} must be an object or a non-empty list"
        )
    normalized = []
    for condition in conditions:
        if not isinstance(condition, dict):
            raise ValueError(
                f"keys visible_when for {key} must contain objects"
            )
        row_id = condition.get("row")
        hidden = condition.get("hidden")
        if not isinstance(row_id, str) or not row_id:
            raise ValueError(
                f"keys visible_when row for {key} must be a non-empty string"
            )
        if not isinstance(hidden, bool):
            raise ValueError(
                f"keys visible_when hidden for {key} must be a boolean"
            )
        if valid_row_ids is not None and row_id not in valid_row_ids:
            raise ValueError(
                f"keys visible_when for {key} references unknown row: {row_id}"
            )
        normalized.append((row_id, hidden))
    return tuple(normalized)


def _flatten_key_attributes(keys: Any) -> Any:
    labels = {}
    shifted = {}
    key_widths = {}
    key_heights = {}
    key_shapes = {}
    altgr = {}
    altgr_shift = {}
    alternatives = {}
    visible_when = {}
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
            shape_parts = []
            for part in attributes["shape"]:
                normalized_part = dict(part)
                if "visible_when" in normalized_part:
                    normalized_part["visible_when"] = _normalize_visible_when(
                        normalized_part["visible_when"], key
                    )
                shape_parts.append(normalized_part)
            key_shapes[key] = shape_parts
        if "altgr" in attributes:
            altgr[key] = attributes["altgr"]
        if "altgr_shift" in attributes:
            altgr_shift[key] = attributes["altgr_shift"]
        if "alternatives" in attributes:
            alternatives[key] = tuple(attributes["alternatives"])
        if "visible_when" in attributes:
            visible_when[key] = _normalize_visible_when(
                attributes["visible_when"], key
            )
    return (
        labels,
        shifted,
        key_widths,
        key_heights,
        key_shapes,
        altgr,
        altgr_shift,
        alternatives,
        visible_when,
    )


def _default_row_setting(index: Any) -> Any:
    return {
        "id": f"row_{index}",
        "label": f"Row {index + 1}",
        "hideable": False,
        "takeover_rows": (),
        "gap_top": 0,
        "gap_bottom": 0,
    }


def _parse_row_setting_index(key: Any, row_count: int) -> int:
    if (
        not isinstance(key, str)
        or not key.isascii()
        or not key.isdigit()
        or str(int(key)) != key
    ):
        raise ValueError("row_settings keys must be row indices")
    index = int(key)
    if index < 0 or index >= row_count:
        raise ValueError("row_settings keys must be valid row indices")
    return index


def _validate_row_setting_scalars(key: Any, attributes: dict[str, Any]) -> tuple[Any, Any, Any]:
    row_id = attributes.get("id")
    if row_id is not None and (not isinstance(row_id, str) or not row_id):
        raise ValueError(
            f"row_settings id for row {key} must be a non-empty string"
        )
    label = attributes.get("label")
    if label is not None and (not isinstance(label, str) or not label):
        raise ValueError(
            f"row_settings label for row {key} must be a non-empty string"
        )
    hideable = attributes.get("hideable")
    if hideable is not None and not isinstance(hideable, bool):
        raise ValueError(
            f"row_settings hideable for row {key} must be a boolean"
        )
    return row_id, label, hideable


def _apply_row_setting_gaps(
    key: Any, attributes: dict[str, Any], setting: dict[str, Any]
) -> None:
    for field in ("gap_top", "gap_bottom"):
        value = attributes.get(field)
        if value is None:
            continue
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(
                f"row_settings {field} for row {key} must be a "
                "non-negative finite number"
            )
        setting[field] = value


def _parse_takeover_rows(key: Any, takeover_rows: Any) -> tuple[Any, ...]:
    if not isinstance(takeover_rows, list) or not takeover_rows:
        raise ValueError(
            f"row_settings takeover_rows for row {key} must be a "
            "non-empty list"
        )
    parsed = []
    seen = set()
    for reference in takeover_rows:
        reference_id: Any
        offset: Any
        if isinstance(reference, str):
            reference_id = reference
            offset = 0
        elif isinstance(reference, dict):
            reference_id = reference.get("id")
            offset = reference.get("offset", 0)
        else:
            raise ValueError(
                f"row_settings takeover_rows for row {key} must "
                "contain strings or objects"
            )
        if not isinstance(reference_id, str) or not reference_id:
            raise ValueError(
                f"row_settings takeover_rows for row {key} must use "
                "non-empty ids"
            )
        if not isinstance(offset, int) or isinstance(offset, bool):
            raise ValueError(
                f"row_settings takeover_rows offset for row {key} "
                "must be an integer"
            )
        if reference_id in seen:
            raise ValueError(
                f"row_settings takeover_rows for row {key} must not "
                "repeat ids"
            )
        seen.add(reference_id)
        parsed.append({"id": reference_id, "offset": offset})
    return tuple(parsed)


def _validate_row_settings_references(settings: list[dict[str, Any]]) -> None:
    ids = [setting["id"] for setting in settings]
    if len(ids) != len(set(ids)):
        raise ValueError("row_settings ids must be unique")
    settings_by_id = {setting["id"]: setting for setting in settings}
    for setting in settings:
        for reference in setting["takeover_rows"]:
            reference_id = reference["id"]
            target = settings_by_id.get(reference_id)
            if target is None:
                raise ValueError(
                    f"unknown takeover_rows id: {reference_id}"
                )
            if target is setting:
                raise ValueError("takeover_rows must not reference the same row")
            if not target["hideable"]:
                raise ValueError(
                    f"takeover_rows source must be hideable: {reference_id}"
                )


def _normalize_row_settings(raw_settings: Any, row_count: Any) -> Any:
    """Return row metadata aligned with the rows array.

    Layouts may declare settings only for some rows; every missing row gets a
    generated id/label and is not hideable by default. The returned tuple is
    indexed exactly like ``rows`` so consumers do not have to deal with the
    string keys required by JSON.
    """
    settings = [_default_row_setting(index) for index in range(row_count)]
    if raw_settings is None:
        return tuple(settings)
    if not isinstance(raw_settings, dict):
        raise ValueError("row_settings must be an object")

    seen_indices = set()
    for key, attributes in raw_settings.items():
        index = _parse_row_setting_index(key, row_count)
        if index in seen_indices:
            raise ValueError("row_settings keys must be unique")
        seen_indices.add(index)
        if not isinstance(attributes, dict):
            raise ValueError(f"row_settings values must be objects for row: {key}")
        row_id, label, hideable = _validate_row_setting_scalars(key, attributes)
        _apply_row_setting_gaps(key, attributes, settings[index])
        takeover_rows = attributes.get("takeover_rows")
        if takeover_rows is not None:
            settings[index]["takeover_rows"] = _parse_takeover_rows(
                key, takeover_rows
            )
        if row_id is not None:
            settings[index]["id"] = row_id
        if label is not None:
            settings[index]["label"] = label
        if hideable is not None:
            settings[index]["hideable"] = hideable

    _validate_row_settings_references(settings)
    return tuple(settings)




@dataclass(frozen=True)
class EffectiveLayout:
    """Layout view after row hide state and key visibility rules."""

    rows: tuple
    row_settings: tuple
    all_rows: tuple
    all_row_settings: tuple
    visible_keys: frozenset
    key_shapes: dict


def _visible_when_matches(conditions: Any, hidden_row_ids: Any) -> bool:
    if isinstance(conditions, dict):
        conditions = [conditions]
    for condition in conditions or ():
        if isinstance(condition, dict):
            row_id = condition.get("row")
            expected_hidden = condition.get("hidden")
        else:
            row_id, expected_hidden = condition
        if (row_id in hidden_row_ids) != expected_hidden:
            return False
    return True


def _filter_layout_row(
    row: Any, visible_when: Any, hidden_row_ids: frozenset[str]
) -> tuple[Any, ...]:
    filtered = []
    for key in row:
        if not key.isspace():
            conditions = visible_when.get(key)
            if conditions and not all(
                (row_id in hidden_row_ids) == expected_hidden
                for row_id, expected_hidden in conditions
            ):
                continue
        filtered.append(key)
    return tuple(filtered)


def _visible_key_shapes(
    config: Any, hidden_row_ids: frozenset[str]
) -> dict[Any, Any]:
    key_shapes = {}
    for key, parts in (config.get("key_shapes") or {}).items():
        kept = [
            part
            for part in parts
            if "visible_when" not in part
            or _visible_when_matches(part["visible_when"], hidden_row_ids)
        ]
        if kept:
            key_shapes[key] = kept
    return key_shapes


def build_effective_layout(config: Any, hidden_row_ids: Any = ()) -> Any:
    """Return the active view of *config* for the current hidden row state."""
    hidden_row_ids = frozenset(hidden_row_ids or ())
    rows = config.get("rows") or ()
    row_settings = config.get("row_settings") or ()
    if len(row_settings) != len(rows):
        row_settings = tuple(
            _default_row_setting(index) for index in range(len(rows))
        )
    visible_when = config.get("visible_when") or {}

    all_rows = []
    all_row_settings = []
    for row, setting in zip(rows, row_settings, strict=False):
        all_rows.append(_filter_layout_row(row, visible_when, hidden_row_ids))
        all_row_settings.append(setting)

    visible_rows = []
    visible_row_settings = []
    for row, setting in zip(all_rows, all_row_settings, strict=False):
        if setting.get("id") in hidden_row_ids:
            continue
        visible_rows.append(row)
        visible_row_settings.append(setting)

    visible_keys = frozenset(
        key
        for row in visible_rows
        for key in row
        if not key.isspace()
    )
    return EffectiveLayout(
        rows=tuple(visible_rows),
        row_settings=tuple(visible_row_settings),
        all_rows=tuple(all_rows),
        all_row_settings=tuple(all_row_settings),
        visible_keys=visible_keys,
        key_shapes=_visible_key_shapes(config, hidden_row_ids),
    )




def _is_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_shape_part(
    part: Any, key: Any, valid_row_ids: Any
) -> tuple[Any, Any, Any, Any]:
    if not isinstance(part, dict):
        raise ValueError("key_shapes parts must be objects")
    if "visible_when" in part:
        _normalize_visible_when(
            part["visible_when"],
            f"{key} shape",
            valid_row_ids,
        )
    dx, dy, part_width, part_height = (
        part.get("dx"),
        part.get("dy"),
        part.get("width"),
        part.get("height"),
    )
    if (
        not isinstance(dx, int)
        or isinstance(dx, bool)
        or not isinstance(dy, int)
        or isinstance(dy, bool)
        or not isinstance(part_width, int)
        or isinstance(part_width, bool)
        or part_width < 1
        or not isinstance(part_height, int)
        or isinstance(part_height, bool)
        or part_height < 1
    ):
        raise ValueError(
            "key_shapes part fields must be integer offsets "
            "and positive sizes"
        )
    return dx, dy, part_width, part_height


def _mark_shape_cells(
    dx: int, dy: int, width: int, height: int, covered: set[tuple[int, int]]
) -> None:
    for row in range(dy, dy + height):
        for col in range(dx, dx + width):
            if (row, col) in covered:
                raise ValueError("key_shapes parts must not overlap")
            covered.add((row, col))


def _validate_key_shapes(
    parts: Any, path: Any, key: Any = "key", valid_row_ids: Any = None
) -> None:
    if not isinstance(parts, list) or not parts:
        raise ValueError("key_shapes values must be non-empty lists")
    covered: set[tuple[int, int]] = set()
    for part in parts:
        dx, dy, part_width, part_height = _validate_shape_part(
            part, key, valid_row_ids
        )
        _mark_shape_cells(dx, dy, part_width, part_height, covered)




def load_keyboard_layout(path: Any) -> Any:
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
        altgr_shift,
        alternatives,
        visible_when,
    ) = _flatten_key_attributes(keys or {})
    return {
        "id": layout["id"],
        "label": layout["label"],
        "order": layout.get("order"),
        "rows": layout["rows"],
        "row_settings": _normalize_row_settings(
            layout.get("row_settings"), len(layout["rows"])
        ),
        "language": layout.get("language", "en"),
        "variant": layout.get("variant", "default"),
        "labels": labels,
        "shifted": shifted,
        "key_widths": key_widths,
        "key_heights": key_heights,
        "key_shapes": key_shapes,
        "altgr": altgr,
        "altgr_shift": altgr_shift,
        "alternatives": alternatives,
        "visible_when": visible_when,
        "key_map": layout.get("key_map", {}),
        "hidden_alternatives": {
            host: tuple(hidden_keys)
            for host, hidden_keys in layout.get(
                "hidden_alternatives", {}
            ).items()
        },
        "alternative_include": tuple(layout.get("alternative_include", ())),
        "generated": layout.get("generated"),
    }


def _validate_layout_required_fields(layout: Any) -> None:
    for field in REQUIRED_LAYOUT_FIELDS:
        if field not in layout:
            raise ValueError(f"missing required field: {field}")


def _validate_layout_identity(layout: Any) -> None:
    if not isinstance(layout["id"], str) or not layout["id"]:
        raise ValueError("id must be a non-empty string")
    if not isinstance(layout["label"], str) or not layout["label"]:
        raise ValueError("label must be a non-empty string")
    if not isinstance(layout["rows"], list) or not layout["rows"]:
        raise ValueError("rows must be a non-empty list")
    if "order" in layout and not isinstance(layout["order"], int):
        raise ValueError("order must be an integer")


def _validate_layout_rows(rows: Any) -> None:
    for row in rows:
        if not isinstance(row, list) or not row:
            raise ValueError("each row must be a non-empty list")
        for key in row:
            if not isinstance(key, str) or not key:
                raise ValueError("each key must be a non-empty string")


def _validate_layout_key_map(key_map: Any) -> None:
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


def _validate_layout_language_fields(layout: Any) -> None:
    if layout.get("language") is not None:
        if not isinstance(layout["language"], str) or not layout["language"]:
            raise ValueError("language must be a non-empty string")
    if layout.get("variant") is not None:
        if not isinstance(layout["variant"], str) or not layout["variant"]:
            raise ValueError("variant must be a non-empty string")


def _validate_alternative_include(alternative_include: Any) -> None:
    if alternative_include is None:
        return
    if (
        not isinstance(alternative_include, list)
        or not alternative_include
        or not all(
            isinstance(value, str) and value
            for value in alternative_include
        )
    ):
        raise ValueError(
            "alternative_include must be a non-empty list of non-empty strings"
        )
    for value in alternative_include:
        if value not in ALTERNATIVE_INCLUDE_GROUPS:
            raise ValueError(
                f"unknown alternative_include value: {value}"
            )


def _validate_key_string_fields(key: Any, attributes: dict[str, Any]) -> None:
    for field in ("label", "shifted", "altgr", "altgr_shift"):
        value = attributes.get(field)
        if value is not None and (not isinstance(value, str) or not value):
            raise ValueError(
                f"keys {field} for {key} must be a non-empty string"
            )


def _validate_key_dimensions(key: Any, attributes: dict[str, Any]) -> None:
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


def _validate_key_alternatives(key: Any, attributes: dict[str, Any]) -> None:
    alternatives = attributes.get("alternatives")
    if alternatives is None:
        return
    if not isinstance(alternatives, list) or not alternatives:
        raise ValueError(
            f"keys alternatives for {key} must be a non-empty list"
        )
    for alternative in alternatives:
        if not isinstance(alternative, str) or not alternative:
            raise ValueError(
                f"keys alternatives for {key} must be non-empty strings"
            )


def _validate_key_attributes(key: Any, attributes: Any, row_ids: Any) -> None:
    _validate_key_string_fields(key, attributes)
    _validate_key_dimensions(key, attributes)
    shape = attributes.get("shape")
    if shape is not None:
        _validate_key_shapes(shape, f"keys shape for {key}", key, row_ids)
    _validate_key_alternatives(key, attributes)
    if "visible_when" in attributes:
        _normalize_visible_when(attributes["visible_when"], key, row_ids)




def _validate_layout_key_attributes(keys: Any, row_ids: Any) -> None:
    if not isinstance(keys, dict):
        raise ValueError("keys must be an object")
    for key, attributes in keys.items():
        if not isinstance(key, str) or not key:
            raise ValueError("keys keys must be non-empty strings")
        if not isinstance(attributes, dict):
            raise ValueError(f"keys values must be objects for key: {key}")
        _validate_key_attributes(key, attributes, row_ids)


def _hidden_alternative_key_sets(
    layout: Any, keys: Any
) -> tuple[set[Any], set[Any], set[Any]]:
    visible_keys = {key for row in layout["rows"] for key in row}
    conditional_keys = {
        key
        for key, attributes in (keys or {}).items()
        if "visible_when" in attributes
    }
    known_keys = (
        set(keys or {})
        | set(layout.get("key_map", {}))
        | set(DEFAULT_KEY_MAP)
    )
    return visible_keys, conditional_keys, known_keys


def _validate_hidden_alternative_key(
    host: Any,
    hidden_key: Any,
    visible_keys: set[Any],
    conditional_keys: set[Any],
    known_keys: set[Any],
) -> None:
    if not isinstance(hidden_key, str) or not hidden_key:
        raise ValueError(
            f"hidden_alternatives for {host} must contain "
            "non-empty strings"
        )
    if hidden_key in visible_keys and hidden_key not in conditional_keys:
        raise ValueError(f"hidden_alternatives key is visible: {hidden_key}")
    if hidden_key not in known_keys:
        raise ValueError(f"hidden_alternatives key is unknown: {hidden_key}")


def _validate_hidden_alternatives(layout: Any, keys: Any) -> None:
    hidden_alternatives = layout.get("hidden_alternatives")
    if hidden_alternatives is None:
        return
    if not isinstance(hidden_alternatives, dict):
        raise ValueError("hidden_alternatives must be an object")
    visible_keys, conditional_keys, known_keys = (
        _hidden_alternative_key_sets(layout, keys)
    )
    for host, hidden in hidden_alternatives.items():
        if not isinstance(host, str) or not host:
            raise ValueError(
                "hidden_alternatives keys must be non-empty strings"
            )
        if host not in visible_keys:
            raise ValueError(
                f"hidden_alternatives host is not a visible key: {host}"
            )
        if not isinstance(hidden, list) or not hidden:
            raise ValueError(
                f"hidden_alternatives for {host} must be a non-empty list"
            )
        for hidden_key in hidden:
            _validate_hidden_alternative_key(
                host,
                hidden_key,
                visible_keys,
                conditional_keys,
                known_keys,
            )




def validate_keyboard_layout(layout: Any, path: Any) -> None:
    if not isinstance(layout, dict):
        raise ValueError("layout must be a JSON object")

    _validate_layout_required_fields(layout)
    _validate_layout_identity(layout)
    _validate_layout_rows(layout["rows"])

    row_settings = _normalize_row_settings(
        layout.get("row_settings"), len(layout["rows"])
    )
    row_ids = {setting["id"] for setting in row_settings}

    if "key_map" in layout:
        _validate_layout_key_map(layout["key_map"])
    _validate_layout_language_fields(layout)
    _validate_alternative_include(layout.get("alternative_include"))

    keys = layout.get("keys")
    if keys is not None:
        _validate_layout_key_attributes(keys, row_ids)
    _validate_hidden_alternatives(layout, keys)


def get_layout_choices(layouts: Any) -> Any:
    choices = []
    for layout_id, layout in layouts.items():
        choices.append((layout_id, layout["label"], layout.get("order")))
    sorted_choices = sorted(choices, key=get_layout_choice_sort_key)
    return tuple((layout_id, label) for layout_id, label, _order in sorted_choices)


def get_layout_choice_sort_key(choice: Any) -> Any:
    layout_id, label, order = choice
    if isinstance(order, int):
        return (0, order, label.lower(), layout_id)
    if layout_id == DEFAULT_KEYBOARD_LAYOUT:
        return (1, 0, "", "")
    return (1, 1, label.lower(), layout_id)


def get_default_layout_key(layouts: Any) -> Any:
    if DEFAULT_KEYBOARD_LAYOUT in layouts:
        return DEFAULT_KEYBOARD_LAYOUT
    return next(iter(layouts))
