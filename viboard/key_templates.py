"""Physical keyboard geometry templates.

The templates describe where keys sit, not what they type.  Coordinates are
measured in half-key units: a standard letter key is 2 units wide.  The
renderer turns a template into the row/keys structure used by layout JSON
files, so generated layouts and the packaged layouts can share the same
geometry.

Multi-row keys (for example the numpad plus and Enter keys) are represented by
a single placement with ``height > 1``.  The layout renderer emits a ``shape``
entry for them, which is the schema feature ``keyboard_grid`` already uses for
the L-shaped Enter key.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAIN_WIDTH = 31
MINI_WIDTH = 26
FULL_WIDTH = 37
FULL_NUMPAD_WIDTH = 46

ARRANGEMENT_ANSI104 = "ansi104"
ARRANGEMENT_ISO105 = "iso105"
ARRANGEMENTS = (
    (ARRANGEMENT_ANSI104, "ANSI 104"),
    (ARRANGEMENT_ISO105, "ISO 105"),
)
DEFAULT_ARRANGEMENT = ARRANGEMENT_ISO105


def canonical_arrangement(value):
    if not isinstance(value, str):
        return None
    token = "".join(
        character for character in value.strip().lower()
        if character.isalnum()
    )
    if token == ARRANGEMENT_ANSI104:
        return ARRANGEMENT_ANSI104
    if token == ARRANGEMENT_ISO105:
        return ARRANGEMENT_ISO105
    return None


def normalize_arrangement(value):
    return canonical_arrangement(value) or DEFAULT_ARRANGEMENT


def validate_arrangement(value):
    arrangement = canonical_arrangement(value)
    if arrangement is None:
        raise ValueError(f"unknown keyboard arrangement: {value!r}")
    return arrangement


@dataclass(frozen=True)
class Placement:
    """One key on the template grid."""

    key: str
    row: int
    col: int
    width: int = 2
    height: int = 1


@dataclass
class Template:
    """A complete keyboard geometry."""

    name: str
    rows: int
    width: int
    placements: tuple[Placement, ...]
    # Keys that are part of the layout but must not be rendered.  They are
    # still emitted in the ``keys`` map so their characters stay reachable
    # through long-press alternatives and gesture typing.
    hidden: tuple[str, ...] = ()
    # visible key -> hidden keys whose characters should be attached as
    # long-press alternatives.
    hidden_alternatives: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Optional per-row presentation settings (for example the gap below the
    # function row).  Row numbers are zero-based, as in the layout schema.
    row_settings: dict[int, dict] = field(default_factory=dict)
    # Optional shape overrides: key id -> ((dx, dy, width, height), ...).
    # Offsets are relative to the placement's top-left cell and may be
    # negative (for example the top part of an L-shaped Enter extending
    # into the row above).
    shapes: dict[str, tuple[tuple[int, int, int, int], ...]] = field(
        default_factory=dict
    )


MAIN_ROW_LABELS = (
    "`",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "0",
    "-",
    "=",
    "Backspace",
)

TAB_LETTERS = "QWERTYUIOP"
HOME_LETTERS = "ASDFGHJKL"
BOTTOM_LETTERS = "ZXCVBNM"


def _add(placements, key, row, col, width=2, height=1):
    placements.append(Placement(key, row, col, width, height))


def _main_placements(
    arrangement=DEFAULT_ARRANGEMENT,
    row_offset=0,
    nav_arrows=False,
    wide_bottom=False,
):
    """Build the five-row main block used by every template."""
    arrangement = validate_arrangement(arrangement)
    iso = arrangement == ARRANGEMENT_ISO105
    iso_full = iso and nav_arrows
    placements = []

    # Number row.  The key ids are physical positions; the labels come from
    # the compiled XKB keymap, so a Hungarian keyboard still shows 0 1 2 ...
    # in the right places.
    _add(placements, "`", row_offset, 0, 2)
    for index, key in enumerate("1234567890"):
        _add(placements, key, row_offset, 2 + index * 2, 2)
    _add(placements, "-", row_offset, 22, 2)
    _add(placements, "=", row_offset, 24, 2)
    _add(
        placements,
        "Backspace",
        row_offset,
        26,
        4 if nav_arrows else 5,
    )

    # Tab row.  ISO 105 moves backslash to the home row and gives Enter a
    # tall L shape spanning the two rows.  The compact five-row template has
    # no room for that split, so it keeps its existing Enter/backslash
    # compromise and only follows the bottom-row arrangement.
    _add(placements, "Tab", row_offset + 1, 0, 3)
    for index, key in enumerate(TAB_LETTERS):
        _add(placements, key, row_offset + 1, 3 + index * 2, 2)
    _add(placements, "[", row_offset + 1, 23, 2)
    _add(placements, "]", row_offset + 1, 25, 2)
    if iso_full:
        _add(placements, "Enter", row_offset + 1, 27, 3)
    else:
        _add(
            placements,
            "\\",
            row_offset + 1,
            27,
            3 if nav_arrows else 2,
        )

    # Home row.
    _add(placements, "CapsLock", row_offset + 2, 0, 4)
    for index, key in enumerate(HOME_LETTERS):
        _add(placements, key, row_offset + 2, 4 + index * 2, 2)
    _add(placements, ";", row_offset + 2, 22, 2)
    _add(placements, "'", row_offset + 2, 24, 2)
    if iso_full:
        _add(placements, "\\", row_offset + 2, 26, 2)
    else:
        _add(
            placements,
            "Enter",
            row_offset + 2,
            26,
            4 if nav_arrows else 5,
        )

    # Bottom letter row.  ISO 105 inserts the extra LSGT key between a
    # shorter left Shift and Z.  Without it, a wider Shift fills the row.
    if iso:
        shift_left_width = 3
        _add(placements, "Shift_L", row_offset + 3, 0, shift_left_width)
        _add(placements, "LSGT", row_offset + 3, shift_left_width, 2)
        letter_start = shift_left_width + 2
    else:
        shift_left_width = 4 if nav_arrows else 5
        _add(placements, "Shift_L", row_offset + 3, 0, shift_left_width)
        letter_start = shift_left_width

    for index, key in enumerate(BOTTOM_LETTERS):
        _add(placements, key, row_offset + 3, letter_start + index * 2, 2)
    punctuation_start = letter_start + len(BOTTOM_LETTERS) * 2
    _add(placements, ",", row_offset + 3, punctuation_start, 2)
    _add(placements, ".", row_offset + 3, punctuation_start + 2, 2)
    _add(placements, "/", row_offset + 3, punctuation_start + 4, 2)
    if nav_arrows:
        if iso:
            shift_r_col = 25
            shift_r_width = 5 if wide_bottom else 3
        else:
            shift_r_col = 24
            shift_r_width = 6 if wide_bottom else 4
        _add(placements, "Shift_R", row_offset + 3, shift_r_col, shift_r_width)
        _add(placements, "↑", row_offset + 3, 33, 2)
    else:
        _add(placements, "PageUp", row_offset + 3, 25, 2)
        _add(placements, "↑", row_offset + 3, 27, 2)
        _add(placements, "PageDown", row_offset + 3, 29, 2)

    # Bottom modifier row.
    if wide_bottom:
        _add(placements, "Ctrl_L", row_offset + 4, 0, 3)
        _add(placements, "Super_L", row_offset + 4, 3, 3)
        _add(placements, "Alt_L", row_offset + 4, 6, 3)
        _add(placements, "Space", row_offset + 4, 9, 12)
        _add(placements, "Alt_R", row_offset + 4, 21, 3)
        _add(placements, "Super_R", row_offset + 4, 24, 3)
        _add(placements, "Ctrl_R", row_offset + 4, 27, 3)
    else:
        _add(placements, "Ctrl_L", row_offset + 4, 0, 2)
        _add(placements, "Super_L", row_offset + 4, 2, 2)
        _add(placements, "Alt_L", row_offset + 4, 4, 2)
        _add(placements, "Space", row_offset + 4, 6, 13)
        _add(placements, "Alt_R", row_offset + 4, 19, 2)
        _add(placements, "Super_R", row_offset + 4, 21, 2)
        _add(placements, "Ctrl_R", row_offset + 4, 23, 2)
    if nav_arrows:
        # Align the cursor keys under the navigation cluster: Left under
        # Delete, Down under End and Right under PageDown.  Up is on the row
        # above Down, directly under End.
        _add(placements, "←", row_offset + 4, 31, 2)
        _add(placements, "↓", row_offset + 4, 33, 2)
        _add(placements, "→", row_offset + 4, 35, 2)
    else:
        _add(placements, "←", row_offset + 4, 25, 2)
        _add(placements, "↓", row_offset + 4, 27, 2)
        _add(placements, "→", row_offset + 4, 29, 2)

    return placements


def compact_template(arrangement=DEFAULT_ARRANGEMENT):
    """The five-row main block without the function/navigation/numpad area.

    The number row can be hidden; the QWERTY row below takes over its keys
    and their alternatives as long-press options.
    """
    arrangement = validate_arrangement(arrangement)
    return Template(
        name="compact",
        rows=5,
        width=MAIN_WIDTH,
        placements=tuple(
            _main_placements(
                arrangement=arrangement,
                nav_arrows=False,
            )
        ),
        shapes={
            "Enter": (
                (
                    3,
                    -1,
                    2,
                    1,
                    {"row": "number_row", "hidden": False},
                ),
                (0, 0, 5, 1),
            ),
        },
        row_settings={
            0: {
                "id": "number_row",
                "label": "Number row",
                "hideable": True,
            },
            1: {
                "takeover_rows": [
                    {"id": "number_row", "offset": 0},
                ],
            },
        },
    )


def full_template(
    arrangement=DEFAULT_ARRANGEMENT, include_numpad=False
):
    """A six-row PC-style keyboard.

    The default full style omits the numpad; ``include_numpad`` adds the
    five-column numeric block and widens the template accordingly.
    """
    arrangement = validate_arrangement(arrangement)
    placements = list(
        _main_placements(
            arrangement=arrangement,
            row_offset=1,
            nav_arrows=True,
            wide_bottom=True,
        )
    )
    shapes = {}
    if arrangement == ARRANGEMENT_ISO105:
        shapes["Enter"] = (
            (0, 0, 3, 1),
            (1, 1, 2, 1),
        )

    # Function row.  The one-unit gaps keep the four-key groups close while
    # the larger gap before Print Screen separates the system keys.  Print
    # Screen starts above Insert, Scroll Lock above Home and Pause above
    # Page Up.
    _add(placements, "Esc", 0, 0, 2)
    for index in range(4):
        _add(placements, f"F{index + 1}", 0, 4 + index * 2, 2)
    for index in range(4):
        _add(placements, f"F{index + 5}", 0, 13 + index * 2, 2)
    for index in range(4):
        _add(placements, f"F{index + 9}", 0, 22 + index * 2, 2)
    _add(placements, "PrintScreen", 0, 31, 2)
    _add(placements, "ScrollLock", 0, 33, 2)
    _add(placements, "Pause", 0, 35, 2)

    # Navigation cluster.
    _add(placements, "Insert", 1, 31, 2)
    _add(placements, "Home", 1, 33, 2)
    _add(placements, "PageUp", 1, 35, 2)
    _add(placements, "Delete", 2, 31, 2)
    _add(placements, "End", 2, 33, 2)
    _add(placements, "PageDown", 2, 35, 2)

    # Numpad.  The full style is available both with and without this block.
    if include_numpad:
        _add(placements, "NumLock", 1, 38, 2)
        _add(placements, "KP_Divide", 1, 40, 2)
        _add(placements, "KP_Multiply", 1, 42, 2)
        _add(placements, "KP_Minus", 1, 44, 2)
        _add(placements, "KP_7", 2, 38, 2)
        _add(placements, "KP_8", 2, 40, 2)
        _add(placements, "KP_9", 2, 42, 2)
        _add(placements, "KP_Plus", 2, 44, 2, height=2)
        _add(placements, "KP_4", 3, 38, 2)
        _add(placements, "KP_5", 3, 40, 2)
        _add(placements, "KP_6", 3, 42, 2)
        _add(placements, "KP_1", 4, 38, 2)
        _add(placements, "KP_2", 4, 40, 2)
        _add(placements, "KP_3", 4, 42, 2)
        _add(placements, "KP_Enter", 4, 44, 2, height=2)
        _add(placements, "KP_0", 5, 38, 4)
        _add(placements, "KP_Dot", 5, 42, 2)

    return Template(
        name="full-numpad" if include_numpad else "full",
        rows=6,
        width=FULL_NUMPAD_WIDTH if include_numpad else FULL_WIDTH,
        placements=tuple(placements),
        shapes=shapes,
        row_settings={
            0: {
                "id": "function_row",
                "label": "Function row",
                "hideable": True,
                "gap_bottom": 50,
            },
        },
    )


def full_numpad_template(arrangement=DEFAULT_ARRANGEMENT):
    """The full style with a numeric keypad."""
    return full_template(arrangement=arrangement, include_numpad=True)


MINI_HIDDEN = (
    "`",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "0",
    "-",
    "=",
    ",",
    "/",
    "[",
    "]",
    ";",
    "\\",
    "'",
    "LSGT",
)

MINI_HIDDEN_ALTERNATIVES = {
    "Q": ("1",),
    "W": ("2",),
    "E": ("3",),
    "R": ("4",),
    "T": ("5",),
    "Y": ("6",),
    "U": ("7",),
    "I": ("8",),
    "O": ("9",),
    "P": ("0",),
    ".": (",", ";", "'", "/", "[", "]", "\\", "LSGT", "-", "=", "`"),
}


def mini_template(arrangement=DEFAULT_ARRANGEMENT):
    """A four-row layout with hidden numbers and rare punctuation.

    The hidden number row and punctuation keys are emitted into the layout's
    ``keys`` map (so their characters stay reachable) but not into ``rows``.
    The visible top-row letters get them as long-press alternatives.  The
    physical arrangement does not change the visible mini rows, so LSGT stays
    available as a hidden key even in ANSI 104 mode.
    """
    validate_arrangement(arrangement)
    placements = []

    # Row 0: Tab + letters + Backspace.
    _add(placements, "Tab", 0, 0, 2)
    for index, key in enumerate(TAB_LETTERS):
        _add(placements, key, 0, 2 + index * 2, 2)
    _add(placements, "Backspace", 0, 22, 4)

    # Row 1: Caps + letters + Enter.  The apostrophe key is hidden: on
    # layouts such as Hungarian it carries an accented letter, and the mini
    # keeps base letters visible with accents on long-press instead.
    _add(placements, "CapsLock", 1, 0, 3)
    for index, key in enumerate(HOME_LETTERS):
        _add(placements, key, 1, 3 + index * 2, 2)
    _add(placements, "Enter", 1, 21, 5)

    # Row 2: Shift + letters + a single punctuation key (primary ".") and the
    # PageUp / Up / PageDown cluster.  Up sits above Down.
    _add(placements, "Shift_L", 2, 0, 4)
    for index, key in enumerate(BOTTOM_LETTERS):
        _add(placements, key, 2, 4 + index * 2, 2)
    _add(placements, ".", 2, 18, 2)
    _add(placements, "PageUp", 2, 20, 2)
    _add(placements, "↑", 2, 22, 2)
    _add(placements, "PageDown", 2, 24, 2)

    # Row 3: modifiers, space and the arrow cluster.
    _add(placements, "Ctrl_L", 3, 0, 2)
    _add(placements, "Super_L", 3, 2, 2)
    _add(placements, "Alt_L", 3, 4, 2)
    _add(placements, "Space", 3, 6, 12)
    _add(placements, "Alt_R", 3, 18, 2)
    _add(placements, "←", 3, 20, 2)
    _add(placements, "↓", 3, 22, 2)
    _add(placements, "→", 3, 24, 2)

    return Template(
        name="mini",
        rows=4,
        width=MINI_WIDTH,
        placements=tuple(placements),
        hidden=MINI_HIDDEN,
        hidden_alternatives=dict(MINI_HIDDEN_ALTERNATIVES),
    )


def get_template(name, arrangement=DEFAULT_ARRANGEMENT):
    arrangement = validate_arrangement(arrangement)
    if name == "full":
        return full_template(arrangement=arrangement)
    if name == "full-numpad":
        return full_numpad_template(arrangement=arrangement)
    if name == "compact":
        return compact_template(arrangement=arrangement)
    if name == "mini":
        return mini_template(arrangement=arrangement)
    raise ValueError(f"Unknown keyboard template: {name}")


def _validate_template_placements(template):
    if template.rows < 1 or template.width < 1:
        raise ValueError("template dimensions must be positive")

    seen = set()
    occupied = set()
    for placement in template.placements:
        if not placement.key or not isinstance(placement.key, str):
            raise ValueError("template key ids must be non-empty strings")
        if placement.key in seen:
            raise ValueError(f"duplicate template key: {placement.key}")
        seen.add(placement.key)
        if placement.width < 1 or placement.height < 1:
            raise ValueError(
                f"invalid size for template key {placement.key}"
            )
        if (
            placement.row < 0
            or placement.col < 0
            or placement.row + placement.height > template.rows
            or placement.col + placement.width > template.width
        ):
            raise ValueError(
                f"template key {placement.key} is outside the grid"
            )
        for row in range(placement.row, placement.row + placement.height):
            for col in range(placement.col, placement.col + placement.width):
                if (row, col) in occupied:
                    raise ValueError(
                        f"overlapping template key at row {row}, col {col}"
                    )
                occupied.add((row, col))
    return seen


def _validate_template_hidden(template, seen):
    hidden = set(template.hidden)
    if hidden & seen:
        raise ValueError("hidden keys must not be rendered")
    return hidden


def _validate_template_shapes(template, by_key):
    for key, parts in template.shapes.items():
        if key not in by_key:
            raise ValueError(f"shape points to unknown key: {key}")
        if not isinstance(parts, (list, tuple)) or not parts:
            raise ValueError(f"shape for {key} must be a non-empty list")
        anchor = by_key[key]
        for part in parts:
            if not isinstance(part, (list, tuple)) or len(part) not in (4, 5):
                raise ValueError(
                    f"shape part for {key} must have dx, dy, width, height"
                )
            dx, dy, part_width, part_height = part[:4]
            if len(part) == 5 and not isinstance(part[4], dict):
                raise ValueError(
                    f"shape part condition for {key} must be an object"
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
                    f"shape part for {key} must use integer offsets and positive sizes"
                )
            for row in range(anchor.row + dy, anchor.row + dy + part_height):
                for col in range(anchor.col + dx, anchor.col + dx + part_width):
                    if not (
                        0 <= row < template.rows
                        and 0 <= col < template.width
                    ):
                        raise ValueError(
                            f"shape part for {key} is outside the grid"
                        )


def _validate_template_hidden_alternatives(template, hidden, seen):
    for visible, keys in template.hidden_alternatives.items():
        if visible not in seen:
            raise ValueError(
                f"hidden alternative points to unknown visible key: {visible}"
            )
        for key in keys:
            if key not in hidden:
                raise ValueError(
                    f"hidden alternative points to non-hidden key: {key}"
                )
    missing = hidden - set(
        key for keys in template.hidden_alternatives.values() for key in keys
    )
    if missing:
        raise ValueError(
            "hidden keys without an alternative host: "
            + ", ".join(sorted(missing))
        )


def _validate_template_row_settings(template):
    for row, settings in template.row_settings.items():
        if not isinstance(row, int) or not 0 <= row < template.rows:
            raise ValueError(f"row_settings row is out of range: {row}")
        if not isinstance(settings, dict):
            raise ValueError("row_settings values must be objects")


def validate_template(template):
    """Raise ``ValueError`` when a template has overlapping or duplicate keys."""
    seen = _validate_template_placements(template)
    by_key = {placement.key: placement for placement in template.placements}
    hidden = _validate_template_hidden(template, seen)
    _validate_template_shapes(template, by_key)
    _validate_template_hidden_alternatives(template, hidden, seen)
    _validate_template_row_settings(template)
    return True


def render_template(template):
    """Return ``(rows, geometry)`` for a template.

    ``rows`` is the list-of-lists structure used by layout JSON files, with
    one-unit space entries for gaps.  ``geometry`` maps each key id to a
    ``(width, height)`` tuple.  Multi-row keys are emitted once, in their top
    row; lower rows only contain gaps or the keys that follow them.
    """
    validate_template(template)
    by_row = {row: [] for row in range(template.rows)}
    for placement in template.placements:
        by_row[placement.row].append(placement)
    shape_cells = set()
    for placement in template.placements:
        for part in template.shapes.get(placement.key, ()):
            dx, dy, part_width, part_height = part[:4]
            for row in range(
                placement.row + dy,
                placement.row + dy + part_height,
            ):
                for col in range(
                    placement.col + dx,
                    placement.col + dx + part_width,
                ):
                    shape_cells.add((row, col))

    rows = []
    for row_index in range(template.rows):
        row = []
        col = 0
        for placement in sorted(by_row[row_index], key=lambda item: item.col):
            if placement.col < col:
                raise ValueError(
                    f"template key {placement.key} overlaps a previous key"
                )
            if placement.col > col:
                row.extend([" "] * (placement.col - col))
                col = placement.col
            row.append(placement.key)
            col += placement.width
        if col < template.width:
            padding = template.width - col
            while (
                padding > 0
                and (row_index, col + padding - 1) in shape_cells
            ):
                padding -= 1
            row.extend([" "] * padding)
        rows.append(row)

    geometry = {
        placement.key: (placement.width, placement.height)
        for placement in template.placements
    }
    return rows, geometry
