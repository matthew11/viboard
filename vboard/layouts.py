import json
import os

from .constants import DEFAULT_KEYBOARD_LAYOUT


SYSTEM_LAYOUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "layouts")
USER_LAYOUT_DIR = os.path.expanduser("~/.config/vboard/layouts")
REQUIRED_LAYOUT_FIELDS = ("id", "label", "rows")


def get_layout_directories(user_layout_dir=USER_LAYOUT_DIR):
    return (SYSTEM_LAYOUT_DIR, user_layout_dir)


def load_keyboard_layouts(user_layout_dir=USER_LAYOUT_DIR):
    layouts = {}
    for layout_dir in get_layout_directories(user_layout_dir):
        if not os.path.isdir(layout_dir):
            continue

        for filename in sorted(os.listdir(layout_dir)):
            if not filename.endswith(".json"):
                continue

            path = os.path.join(layout_dir, filename)
            try:
                layout = load_keyboard_layout(path)
            except (OSError, ValueError) as exc:
                print(f"Warning: Could not load keyboard layout {path} ({exc}).")
                continue

            layouts[layout["id"]] = layout

    if not layouts:
        searched_dirs = ", ".join(get_layout_directories(user_layout_dir))
        raise RuntimeError(f"No keyboard layouts found. Checked: {searched_dirs}")

    return layouts


def load_keyboard_layout(path):
    with open(path, "r", encoding="utf-8") as layout_file:
        layout = json.load(layout_file)

    validate_keyboard_layout(layout, path)
    return {
        "id": layout["id"],
        "label": layout["label"],
        "order": layout.get("order"),
        "rows": layout["rows"],
        "labels": layout.get("labels", {}),
        "shifted": layout.get("shifted", {}),
        "key_widths": layout.get("key_widths", {}),
        "key_heights": layout.get("key_heights", {}),
        "key_shapes": layout.get("key_shapes", {}),
        "key_map": layout.get("key_map", {})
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

    for field in ("labels", "shifted"):
        if field not in layout:
            continue
        if not isinstance(layout[field], dict):
            raise ValueError(f"{field} must be an object")
        for key, value in layout[field].items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError(f"{field} keys and values must be strings")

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

    if "key_widths" in layout:
        widths = layout["key_widths"]
        if not isinstance(widths, dict):
            raise ValueError("key_widths must be an object")
        for key, value in widths.items():
            if (
                not isinstance(key, str)
                or not isinstance(value, int)
                or isinstance(value, bool)
                or value < 1
            ):
                raise ValueError(
                    "key_widths keys must be strings and values must be positive integers"
                )

    if "key_heights" in layout:
        heights = layout["key_heights"]
        if not isinstance(heights, dict):
            raise ValueError("key_heights must be an object")
        for key, value in heights.items():
            if (
                not isinstance(key, str)
                or not isinstance(value, int)
                or isinstance(value, bool)
                or value < 1
            ):
                raise ValueError(
                    "key_heights keys must be strings and values must be positive integers"
                )

    if "key_shapes" in layout:
        shapes = layout["key_shapes"]
        if not isinstance(shapes, dict):
            raise ValueError("key_shapes must be an object")
        for key, parts in shapes.items():
            if not isinstance(key, str) or not isinstance(parts, list) or not parts:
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
