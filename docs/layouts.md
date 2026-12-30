# Layout files

This document is the reference for Viboard's JSON keyboard layouts. It
describes the file format, how layouts are discovered and rendered, how to
write or modify a layout, and how the XKB-generated layouts fit into the same
system.

A layout is a normal UTF-8 JSON file. There are no comments and no includes:
everything a keyboard needs is in the file (or is provided by the built-in
defaults described below).

---

## 1. Minimal example

```json
{
  "id": "en-demo",
  "label": "English (Demo)",
  "language": "en",
  "variant": "demo",
  "order": 100,
  "rows": [
    ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"],
    ["A", "S", "D", "F", "G", "H", "J", "K", "L"],
    ["Z", "X", "C", "V", "B", "N", "M"],
    ["Shift_L", "Space", "Backspace", "Enter"]
  ],
  "keys": {
    "Space": {"width": 12},
    "Backspace": {"label": "⭠", "width": 4},
    "Enter": {"width": 4}
  }
}
```

The row entries are key IDs. Unless `keys` overrides them, a key ID is also
its primary label, and the built-in key map resolves the same ID to an input
event. Single-letter labels are displayed in lower case when Shift and
CapsLock are off, so the example above shows `q`, `w`, `e`, ….

---

## 2. Where layouts live

Viboard reads layouts from two directories, in this order:

1. **System layouts**

   In a source checkout:

   ```text
   viboard/languages/
   ```

   In an installed package:

   ```text
   <prefix>/share/viboard/viboard/languages/
   ```

   For example, `/usr/share/viboard/viboard/languages/` with `--prefix=/usr`,
   or `/usr/local/share/viboard/viboard/languages/` with `--prefix=/usr/local`.

2. **User layouts**

   ```text
   ~/.config/viboard/languages/
   ```

The recommended directory structure is:

```text
viboard/languages/            # bundled system data
  en/
    metadata.json
    layouts/
      default.json            # ANSI 104 compact fallback

~/.config/viboard/languages/  # user layouts and XKB-imported languages
  de/
    metadata.json
    layouts/
      xkb-de-compact.json
      xkb-de-full.json
      xkb-de-full-numpad.json
  hu/
    metadata.json
    layouts/
      compact.json
      xkb-hu-mini.json
```

Only the English ANSI 104 compact fallback is bundled. Every other language
appears either because it was generated/imported from the system XKB
configuration into the user directory, or because the user added a layout
package there. The language selector lists only bundled and user/generated
languages; it does not scan the XKB registry for a static language list.

### Discovery rules

- Layout files are discovered only from `languages/<language>/layouts/`:
  every direct `.json` child of a `layouts` directory is considered a layout.
  Subdirectories and other JSON files in the language package (such as
  `metadata.json` or future resource files) are ignored.
- The `layouts` directory name and location are part of the discovery rule.
  The `<language>` directory name is a convention; the language and variant
  of a layout come from its `language` and `variant` fields.
- User layouts are read after system layouts. A user layout with the same
  `id` as a system layout **overrides** it.
- User `metadata.json` is also read after system metadata. A user metadata
  file with the same language `id` replaces the system metadata for that
  language.
- At startup Viboard reads only lightweight metadata (id, label, order,
  language, variant, generated). The full layout is validated and loaded when
  it is selected.
- A broken JSON file is still listed in the layout selector so the problem
  can be reported; the keyboard area shows the load error instead of keys.
- After adding or editing a file, restart Viboard. The optional **Reload
  layout** header widget reloads the active layout file from disk; enable its
  **Rediscover layouts** option to also rescan the layout and language
  directories for new or removed layout files. The **Regenerate selected
  layouts** button in **Settings → Layout → Generated layouts** also rescans
  the layout and language directories and reloads the active layout, but only
  after successfully regenerating the selected XKB layouts for the currently
  selected language. If no XKB source is known for that language, it does not
  rescan.

Installation with Meson copies `viboard/languages/` into the installed data
directory automatically.

---

## 3. Top-level layout fields

| Field | Required | Type | Meaning |
|---|---|---|---|
| `id` | yes | non-empty string | Unique layout key. User layouts override system layouts with the same id. |
| `label` | yes | non-empty string | Name shown in the layout selectors and tray menu. |
| `rows` | yes | non-empty list of rows | Key IDs in visual order, top to bottom. |
| `language` | no | string | Language package this layout belongs to. Defaults to `"en"`. |
| `variant` | no | string | Variant name inside the language. Defaults to `"default"`. |
| `order` | no | integer | Sort position in selectors. Lower values come first. |
| `keys` | no | object | Per-key attributes. See section 5. |
| `key_map` | no | object | Friendly key ID → symbolic input event. See section 6. |
| `alternative_include` | no | list of strings | Generate alternatives from the layout. See section 7. |
| `hidden_alternatives` | no | object | Attach hidden keys to visible keys. See section 7. |
| `row_settings` | no | object | Row visibility, takeover and gap settings. See section 8. |
| `generated` | no | object | Internal marker for generated layouts. Do not hand-edit. |

Unknown top-level fields are ignored by the validator. Unknown per-key fields
inside `keys` are also ignored. This is intentional for forward compatibility,
but it also means a typo in a field name can silently do nothing.

Strings are UTF-8. `language` is normally an ISO 639-1 code (`en`, `hu`,
`cs`); generated layouts may use a three-letter code when the language has no
two-letter code.

---

## 4. `rows`: the visual keyboard

`rows` is a list of rows, each of which is a non-empty list of key IDs:

```json
"rows": [
  ["`", "1", "2", "3", "Backspace"],
  ["Tab", "Q", "W", "E", "Enter"],
  ["CapsLock", "A", "S", "D", "Shift_L"]
]
```

- Rows are drawn top to bottom.
- Keys in a row are placed left to right.
- Rows may have different lengths.
- Key IDs should be unique within a layout. Repeated IDs can produce ambiguous
  button lookup and are not recommended.
- A key ID is a friendly name. By default it is also the label, and the
  built-in key map resolves it to an input event (`KEY_A`, `KEY_ENTER`, …).
  Modifier keys use short built-in labels (for example `Shift`, `Ctrl`, `Alt`,
  `Super`) and `CapsLock` defaults to `Caps` when no explicit label is given.
- Special keys use the same mechanism as ordinary keys. The recognized
  modifier IDs are `Shift_L`, `Shift_R`, `Ctrl_L`, `Ctrl_R`, `Alt_L`, `Alt_R`,
  `Super_L` and `Super_R`. `CapsLock` is handled specially by the UI.
- Navigation and editing keys use the built-in names (`Tab`, `Backspace`,
  `Enter`, `Space`, `Del`/`Delete`, `Home`, `End`, `PageUp`/`Pageup`,
  `PageDown`/`Pagedown`, `Insert`, arrows, `Esc`, `F1`–`F12`, numpad `KP_*`).

### Gaps and horizontal alignment

A row can contain the special gap ID `" "`:

```json
"rows": [
  ["Esc", " ", " ", "F1", "F2", "F3", "F4"],
  ["Tab", "Q", "W", "E", "R"]
],
"keys": {
  " ": {"width": 1}
}
```

- Every key occupies a number of horizontal **units**. One unit is half a
  normal key; a normal key is 2 units.
- A gap entry advances the column counter without drawing a key.
- Set `keys[" "].width` to 1 for half-key gaps. If it is omitted, the UI's
  default gap width is 2 units.
- Viboard adds invisible spacer widgets for the gap entries, so a gap keeps
  its width even when no other row has a key in those columns.
- Key rows are laid out on a homogeneous grid. If you want two groups to line
  up, use the same number of units before them in each row.

### Width units

A normal letter key has width 2. Widths are integers in half-key units:

- `2` = one key (default),
- `1` = half a key,
- `3` = one and a half keys,
- `4` = two keys,
- `12` = six keys (a typical spacebar in this schema).

Only keys whose width differs from the built-in default need a `width`.

### Heights and multi-row keys

`height` is an integer number of rows, default 1. Without a `shape`, a key
with `height > 1` is drawn as one rectangle of that width and height. Use an
explicit `shape` when a multi-row key needs more than one rectangle or an
offset segment.

---

## 5. `keys`: per-key attributes

`keys` maps a key ID to an object:

```json
"keys": {
  "Q": {
    "label": "q",
    "shifted": "Q",
    "altgr": "\\",
    "altgr_shift": "Ω",
    "width": 2,
    "height": 1,
    "alternatives": ["@"]
  }
}
```

| Attribute | Type | Meaning |
|---|---|---|
| `label` | non-empty string | Primary label. Defaults to the key ID. |
| `shifted` | non-empty string | Shift-level character/label. |
| `altgr` | non-empty string | Alt Gr (level 3) character. |
| `altgr_shift` | non-empty string | Shift+Alt Gr (level 4) character. |
| `width` | positive integer | Width in half-key units. |
| `height` | positive integer | Height in rows. |
| `shape` | non-empty list | Multi-rectangle geometry with optional per-part visibility rules, see below. |
| `alternatives` | non-empty list of strings | Explicit long-press characters. |
| `visible_when` | object or list of objects | Show this key only while the referenced row's hidden state matches. |

All attributes are optional. A key that only appears in `keys` and not in
`rows` is a **hidden key**: it draws no button, but its characters can still be
used by the alternative groups (`alternative_include` / `hidden_alternatives`)
and by the character lookup. Hidden keys do not participate in gesture typing,
which is built from the centers of visible key buttons.

### `visible_when` (conditional keys)

A key can be shown or hidden dynamically based on another row's visibility:

```json
"visible_when": {"row": "number_row", "hidden": true}
```

- `row` is a row `id` from the layout's row settings; every row has an
  automatic `row_<index>` id even when it is not listed explicitly in
  `row_settings`.
- `hidden` is `true` to show the key while that row is hidden, or `false` to
  show it while that row is visible.
- A list of conditions is also accepted; all conditions must match.
- A conditionally hidden key is removed from the active row flow completely:
  it does not consume horizontal space. Two keys with opposite rules can
  therefore swap into the same slot.
- Its definition and alternatives remain available in `keys`, so another key
  can reference it through `hidden_alternatives`.

### Labels and Shift/Alt Gr display

The label rules are implemented in `keyboard_grid.py` and are designed for
normal keyboard layouts:

- The primary label is `label` if present, otherwise the key ID (modifier
  keys use a short built-in label such as `Shift` or `Ctrl`, and `CapsLock`
  defaults to `Caps`).
- Single-letter labels are automatically lowercased when neither Shift nor
  CapsLock is active. With Shift or CapsLock they are uppercased; Shift and
  CapsLock together invert the case.
- If a key has a `shifted` value (from the layout or discovered from the
  active GDK keymap) and Shift is held, the shifted value is shown as the main
  label. For ordinary letters whose Shift level is just the uppercase letter,
  the automatic case rule is used instead.
- If the active Alt Gr map has a value for the key (from the layout's `altgr`
  or discovered from the active GDK keymap) and it differs from the primary
  label, it is shown in the lower-right corner when **Show Alt Gr values** is
  enabled.
- Shift+Alt Gr shows `altgr_shift` as the main label when defined; otherwise it
  falls back to the Alt Gr value.
- `shifted` is also shown as the upper-right corner hint, depending on the
  "Shifted values" setting.

Practical consequence: write `shifted` when the Shift level is not simply the
uppercase form (digits, punctuation, another script, etc.). For normal Latin
letters, you may omit `shifted` and let the UI derive the uppercase form.

### `shape` (multi-rectangle keys)

A key normally occupies one rectangle described by `width` and `height`. The
optional `shape` attribute replaces that single rectangle with a list of one
or more rectangles. It is used for non-rectangular keys such as an L-shaped
Enter, keys that extend into the row above, or multi-row keys with more than
one piece.

```json
"Enter": {
  "width": 4,
  "height": 1,
  "shape": [
    {"dx": 0, "dy": 0, "width": 4, "height": 1},
    {"dx": 2, "dy": -1, "width": 2, "height": 1}
  ]
}
```

In this example the `Enter` key is listed once, in the home row. Drawing
starts from that row: its anchor is the top-left cell of the key's slot in
the row where it is referenced, at the row's current horizontal position.
Every `dx`/`dy` coordinate is measured from that anchor cell:

```text
columns:    |  c   | c+1  | c+2  | c+3  |
row above:  |      |      | top  | top  |
home row:   | body | body | body | body |
```

The `body` parts have `dx = 0, dy = 0` and span four columns from `c` to
`c+3`. The `top` parts have `dx = 2, dy = -1` and occupy columns `c+2` and
`c+3` in the row above.

#### Coordinates and row flow

- The key is still listed **once** in its row. Its placement anchor is the
  top-left grid cell where the row's current horizontal position reaches
  that key, in the row that references the key (the home row for `Enter` in
  the example above).
- A part is an object with integer `dx`, `dy`, `width` and `height`.
  `width`/`height` are in half-key units and rows, as elsewhere in the
  layout; both must be positive integers.
- All shape parts are drawn relative to that anchor. `dx`/`dy` are offsets
  from the anchor's top-left cell: positive `dx` goes right and positive `dy`
  goes down. Negative values are allowed: negative `dy` extends into the row
  above the anchor row, and negative `dx` extends to the left of the anchor.
  In the `Enter` example the anchor is in the home row, so `dy = -1` reaches
  into the row above the home row.
- Row indices are taken from the **effective visible rows** at render time
  (after hidden rows and key-level `visible_when` rules are applied). A
  `dy = -1` part therefore refers to the row currently above the key.
- After the key, the row continues `max(dx + width)` units to the right of
  the anchor, where the maximum is taken over all active parts. This is the
  horizontal space the key consumes in the row flow.
- If any shape cell overlaps a key cell that has already been placed (from
  an earlier row or an earlier key in the same row), the whole key is moved
  right one unit at a time until its cells are free. Later keys are then
  placed after it. Shapes should normally be designed so that they do not
  collide with unrelated keys.
- Keep all resulting cells within the visible keyboard grid. Shape parts may
  extend above or left of their anchor, but negative coordinates that leave
  the grid or fall outside the visible rows are not supported. The validator
  does not check grid boundaries, so keeping shapes inside the visible grid
  is strongly recommended layout geometry, not an enforced validation rule.

#### Default rectangle, `width` and `height`

If `shape` is omitted, the key gets one rectangle:

```json
[{"dx": 0, "dy": 0, "width": "<key width>", "height": "<key height>"}]
```

That means a plain wide key only needs `width`, and a plain two-row key can
be described by `height: 2` alone. `shape` is needed when the key should have
multiple rectangles, a non-rectangular outline, or an offset extension.

When `shape` is present, the parts determine the occupied cells and the row
advance. `width` and `height` should still describe the main body of the
key: they are used as the fallback if all shape parts become hidden by
conditions (see below).

#### Primary part, label and clicks

- The part with the largest area (`width * height`) is the **primary part**.
  If two parts have the same area, the later part in the list wins.
- Only the primary part shows the key's label, and it is the button stored
  in the grid's `key_buttons[key_id]` lookup (also used for modifier state
  and tooltip updates). The label is centred inside that part, not inside
  the bounding box of the whole shape.
- Every part receives the same pointer handlers and sends the same key ID.
  Clicking, hovering or dragging on any segment of the shape therefore acts
  as the same key. The shape does not create additional key events or
  additional entries in `keys`.
- Make the intended main body the largest part, and give other parts
  reasonable sizes, if you want the label to sit on the main body.

#### Visual joins

Parts of the **same** key are visually joined; adjacent keys are never joined
to each other.

- On each side of a part, the grid checks whether another cell of the same
  key touches that side anywhere. If so, the side is marked as joined: its
  border is removed and the part's background gradient and shadow are
  flattened so no artificial line appears at the join.
- A vertical join keeps the normal outer margins of both parts, so each part
  lines up with the neighboring keys in its own row. The remaining gap between
  them is filled with a background-and-side-border strip matching the key
  surface, keeping the shape continuous without making either row overhang.
  This works for both orientations of an L-shaped key (and for wider top or
  bottom parts), as only the overlapping columns are bridged.
- Each corner is checked separately. A corner is squared only when another
  part of the same key touches that corner's column or row; outer corners
  keep the normal rounded corner.
- A side is considered joined if **any** cell along it touches another part,
  while corners are handled individually. For the cleanest appearance,
  align parts along complete edges where possible.
- Vertically joined parts also suppress row spacing (`gap_top` /
  `gap_bottom`) at the shared row boundary, so a key spanning two rows stays
  continuous.

#### Conditional shape parts

A shape part may have its own `visible_when` rule, using the same format as
key-level visibility rules (an object, or a list of objects, all of which
must match):

```json
"Enter": {
  "shape": [
    {
      "dx": 3,
      "dy": -1,
      "width": 2,
      "height": 1,
      "visible_when": {"row": "number_row", "hidden": false}
    },
    {"dx": 0, "dy": 0, "width": 5, "height": 1}
  ]
}
```

- Conditions reference a row `id` (declared in `row_settings` or an automatic
  `row_<index>` id) and a boolean `hidden`, exactly like key-level
  `visible_when`. They are evaluated against the current hidden-row state.
- A hidden part is removed from the effective geometry: it does not render,
  does not take part in joins, and does not reserve space.
- Primary-part selection is recalculated using only the parts still active.
- If **all** parts of a key are hidden, the key falls back to its ordinary
  `width × height` rectangle rather than disappearing. To hide the entire
  key, use key-level `visible_when` on its `keys` entry instead.

#### Validation rules for `shape`

- `shape` must be a non-empty list of objects.
- Every part must have integer `dx` and `dy` (negative values allowed) and
  positive integer `width` and `height`.
- Part rectangles must not overlap each other.
- A part's optional `visible_when` must use a known row id (declared in
  `row_settings` or an automatic `row_<index>` id) and a boolean `hidden`,
  just like a key-level rule.
- `width` and `height` on the key itself, if present, remain positive
  integers and serve as the fallback dimensions described above.

### Built-in width defaults

If a key has no `width`, Viboard uses its built-in defaults:

| Key ID | Default width |
|---|---:|
| `Space` | 12 |
| `CapsLock` | 3 |
| `Shift_L`, `Shift_R` | 2 |
| `Backspace` | 5 |
| `Enter` | 5 |
| `` ` `` | 1 |
| `\` | 4 |
| `<` | 2 |
| everything else | 2 |

The `keys` entry overrides these. Missing `height` means 1.

---

## 6. `key_map`: mapping friendly IDs to input events

A layout's key IDs are friendly names. The built-in `keymaps.DEFAULT_KEY_MAP`
maps the common names to symbolic evdev names:

```json
{
  "A": "KEY_A",
  "1": "KEY_1",
  "Enter": "KEY_ENTER",
  "Shift_L": "KEY_LEFTSHIFT",
  "KP_7": "KEY_KP7",
  "F1": "KEY_F1",
  "PrintScreen": "KEY_SYSRQ",
  "LSGT": "KEY_102ND"
}
```

The layout can add or override entries:

```json
"key_map": {
  "Henkan": "KEY_HENKAN",
  "F13": "KEY_F13",
  "<": ["KEY_LESS", "KEY_102ND"]
}
```

- The value is a symbolic event name, or a list of candidates. The input
  backend tries the candidates in order and uses the first one it knows.
- The input backend resolves symbols; layout files and the schema/loader
  (`layouts.py`) do not depend on uinput.
- Unknown symbolic names produce a one-time console warning and are skipped.
- The backend registers all `EV_KEY` capabilities, so a layout can introduce
  new key IDs at runtime without changing the device setup.
- A key ID that is not in `DEFAULT_KEY_MAP` must have an entry here if it
  should emit something. Navigation, editing, F-key and numpad names are
  already covered by the built-in map.

The default map is intentionally generic; for a language-specific layout you
normally only need `key_map` for letters that are not in the Latin default or
for unusual special keys.

---

## 7. Long-press alternatives

Alternatives are the characters/keys offered when a key is held down. The
popup is configured by the **Hold priority** selector and the **Show
alternatives on long press** checkbox in **Settings → Typing**; key repeat can
be chosen instead of alternatives by selecting **Repeat first** while key
repeat is enabled.

There are three sources, and they are merged:

1. **Explicit per-key list**

   ```json
   "O": {
     "label": "o",
     "shifted": "O",
     "alternatives": ["ó", "ö", "ő"]
   }
   ```

2. **`alternative_include` groups**

   ```json
   "alternative_include": [
     "accents",
     "all_accents",
     "digit_shift",
     "altgr",
     "altgr_shift",
     "rare_letters",
     "shift",
     "hidden"
   ]
   ```

   | Group | Source |
   |---|---|
   | `accents` | Accented characters from the layout's `key_map` and from hidden keys, attached to the visible base letter via Unicode NFD. Characters that already have a visible label are skipped. |
   | `all_accents` | All accented characters from the layout's `key_map`, visible key levels and hidden keys, attached to the visible base letter via Unicode NFD. Characters that already have a visible label are also included. |
   | `digit_shift` | Shift levels of visible digit keys, attached to the digit key. |
   | `altgr` | Non-alphabetic Alt Gr (level 3) characters of visible keys. |
   | `altgr_shift` | Non-alphabetic Shift+Alt Gr (level 4) characters of visible keys. |
   | `rare_letters` | Alphabetic Alt Gr and Shift+Alt Gr characters of visible keys. |
   | `shift` | All Shift-level values of visible keys. |
   | `hidden` | Characters of hidden keys, attached to the visible host keys declared in `hidden_alternatives`. Multi-character hidden control keys (`Esc`, `F1`–`F12`) are attached as key alternatives instead of characters. |

   `altgr`, `altgr_shift` and `rare_letters` are normally used together:
   the first two cover symbols, `rare_letters` covers letters. For example,
   the generated compact layout uses:

   ```json
   "alternative_include": ["all_accents", "altgr", "altgr_shift", "rare_letters", "hidden"]
   ```

   To make a visible key's own levels available as alternatives, use the
   corresponding groups: `altgr` and `altgr_shift` cover its Alt Gr symbols,
   `rare_letters` covers its alphabetic Alt Gr and Shift+Alt Gr values, and
   `shift` covers its Shift value.

3. **`hidden_alternatives`**

   ```json
   "hidden_alternatives": {
     "Q": ["1"],
     "W": ["2"],
     ",": [";", "'"],
     "/": ["\\", "LSGT"]
   }
   ```

   - The key on the left is a visible key in `rows`.
   - The values are hidden key IDs. They must exist in `keys`, the layout's
     `key_map` or the built-in key map, and must not be unconditionally
     visible in `rows`. A key that is only conditionally visible through
     `visible_when` is allowed; while it is actually hidden its characters
     are available as alternatives.
   - With `"alternative_include": ["hidden"]`, the characters of the hidden
     keys are attached to the host key. This is how the mini layout hides its
     number row and rare punctuation. Hidden keys with a multi-character
     control label, such as `Esc` or `F1`–`F12`, become key alternatives that emit
     that key event instead.

### Resolution and reachability

- Only characters that the active layout can actually emit are kept. The
  lookup is built from `label`, `shifted`, `altgr`, `altgr_shift`, hidden
  keys, and explicit alphabetic `key_map` entries.
- Unreachable alternatives are skipped with a console warning.
- The popup follows Shift and CapsLock: alphabetic alternatives are shown in
  the matching case.
- The base letter itself is removed from the list.
- Duplicate alternatives are removed case-insensitively.

Examples:

```json
"alternative_include": ["accents", "hidden"],
"hidden_alternatives": {"Q": ["1"], "E": ["3"]}
```

This gives the Q key a long-press `1`, the E key a `3`, and the vowel keys
the accented characters found in the layout.

---

## 8. `row_settings`: visibility, takeover and gaps

`row_settings` is an optional object keyed by row index strings:

```json
"row_settings": {
  "0": {
    "id": "function_row",
    "label": "Function keys",
    "hideable": true,
    "gap_bottom": 50
  },
  "1": {
    "id": "number_row",
    "label": "Number row",
    "hideable": true,
    "takeover_rows": [
      {"id": "function_row", "offset": 0}
    ]
  }
}
```

| Field | Type | Meaning |
|---|---|---|
| `id` | non-empty string | Stable row identifier. Defaults to `row_<index>`. Must be unique. |
| `label` | non-empty string | Human-readable row name for the settings UI. Defaults to `Row N`. |
| `hideable` | boolean | Whether the user may hide this row. Defaults to `false`. |
| `takeover_rows` | non-empty list | Rows whose keys should be offered from this row when the source is hidden. |
| `gap_top` | non-negative number | Extra space above the row, as a percentage of key height. |
| `gap_bottom` | non-negative number | Extra space below the row, as a percentage of key height. |

Rules:

- `row_settings` must be an object; each row entry must be an object. Unknown
  fields inside row entries are ignored.
- Missing rows get a default setting; you only need to list the rows you want
  to customize.
- Row indices must be canonical ASCII decimal strings (`"0"`, `"1"`, …; no
  leading zeros) and must be within `rows`.
- Row IDs must be unique.
- A `takeover_rows` reference is either a string (`"row_0"`) or an object
  `{"id": "row_0", "offset": 1}`; the offset is an integer and defaults to
  `0`. Duplicate source IDs inside one `takeover_rows` list are rejected.
- A `takeover_rows` source must exist, must itself be `hideable`, and must not
  be the same row as the receiver.
- `gap_top` and `gap_bottom` are percentages of one key height. They are
  ignored at a boundary suppressed by vertically joined shape parts (see
  section 5).

### Hidden rows

- Rows with `hideable: true` appear in **Settings → Layout → Hide rows**.
- Hidden row state is stored per language/layout in `settings.json` under the
  layout state, so it survives restarts.
- A hidden row does not draw its keys.
- If a visible row declares `takeover_rows` for a hidden source, long-pressing
  a visible key offers the corresponding hidden key. Pairing is index-based:
  `hidden_index = visible_index + offset`. Gap entries are ignored, so they do
  not consume positions. Out-of-range positions are ignored.
- If a taken-over hidden key itself carries hidden key alternatives (for
  example an `F1`–`F12` alternative) and `alternative_include` includes
  `hidden`, those alternatives are inherited by the visible key's popup as
  well.
- Takeover is transitive but only through hidden rows: if `B` takes over
  hidden `A` and `C` takes over hidden `B`, `C` receives keys from both. A
  visible intermediate row stops the chain. Offsets add along the chain.
  Cycles are guarded against.
- If **Hold priority** is set to **Repeat first** while key repeat is
  enabled, the taken-over keys are not shown; select **Alternatives first**
  (or disable key repeat) to use them.

### Row gaps

`gap_bottom: 50` on the function row adds half a key height of space below it.
This is used by the generated full layout to separate the function row from
the number row. The value is a percentage, not pixels.

---

## 9. `metadata.json`

Each language directory contains `metadata.json`:

```json
{
  "id": "hu",
  "label": "Magyar",
  "system_codes": ["hu", "hu_HU", "Hungarian"],
  "default_portrait": "default",
  "default_landscape": "default",
  "xkb_layout": "hu",
  "xkb_variant": ""
}
```

| Field | Meaning |
|---|---|
| `id` | Language id. Must match the language used by the layouts. |
| `label` | Language name shown in the language selector. |
| `system_codes` | Names/aliases used to match the detected system layout. Matching is case-insensitive; a detected value also matches a code with a `_` or `-` suffix (for example `hu_HU.UTF-8`). |
| `default_portrait` | Layout `variant` to use in portrait orientation. |
| `default_landscape` | Layout `variant` to use in landscape orientation. |
| `xkb_layout` | XKB layout code this package mirrors, when it is a package mirroring a system layout. |
| `xkb_variant` | XKB variant code. Empty string means the default variant. |

Important: `default_portrait` and `default_landscape` refer to the **variant**
field of a layout, not to the layout `id`.

The user can override the defaults per language and orientation in Settings;
those preferences are stored in `settings.json` and take precedence over the
metadata defaults.

`metadata.json` is optional for a language directory. Without it, Viboard
still discovers the layouts, but the language label, detection aliases and
orientation defaults are derived less precisely.

---

## 10. How Viboard uses a layout

1. **Discovery** reads `metadata.json` and lightweight layout metadata.
2. **Selection** groups layouts by their `language` field. For the active
   language it resolves the current orientation:
   - the user's orientation preference,
   - then `default_portrait` / `default_landscape`,
   - then the other orientation's metadata default,
   - then the user's preference for the other orientation,
   - then the first layout of the language,
   - and finally the global default layout.
3. **Loading** validates the full JSON and flattens `keys` into the internal
   maps (`labels`, `shifted`, `altgr`, `altgr_shift`, widths, heights,
   shapes, alternatives, hidden keys, row settings).
4. **Rendering** builds the button grid. Widths are in half-key units; the
   grid is homogeneous; shapes and heights are honored; gap entries reserve
   width.
5. **Character lookup** maps characters back to key events. It is built from
   the visible and hidden key levels and explicit alphabetic `key_map`
   entries. It powers the alternatives popup, character resolution for input
   and suggestions, and configured header keys. Gesture typing uses its own
   key-center geometry built from visible keys and the dictionary words.
6. **Input** sends symbolic key events through the input backend. The backend
   resolves them to evdev codes (normally uinput). The character that finally
   appears depends on the **active system keymap**, not only on the layout
   JSON.

That last point is important: a layout is a representation of a keyboard
keymap, not an independent character generator. To type the characters that
the layout shows, the system's active keyboard layout must be the one the
layout mirrors.

### Modifier and label behavior

- Modifier keys are recognized by their IDs and highlighted by the input
  controller.
- `CapsLock` is a special toggle: its state is synchronized with the system
  and changes the case of single-letter labels.
- The label rules in section 5 apply to the primary, Shift and Alt Gr labels.
- The lower-right Alt Gr hint is optional (**Show Alt Gr values** in
  Settings).
- The upper-right shifted hint is controlled by "Shifted values" (all, only
  non-letters, off).

---

## 11. Adding a new language or layout

### A new user layout for an existing language

1. Create the directory:

   ```bash
   mkdir -p ~/.config/viboard/languages/de/layouts
   ```

2. Copy an existing layout and edit it, or write a new JSON file. Give it a
   unique `id`, a `language`, and a `variant`:

   ```json
   {
     "id": "de-wide",
     "label": "German (Wide)",
     "language": "de",
     "variant": "wide",
     "rows": [ ... ],
     "keys": { ... },
     "key_map": { ... }
   }
   ```

If your own language package already contains the matching `metadata.json`
(for example because XKB import generated it), you do not need to add another
metadata file. If you want the layout to be the default for an orientation,
update the metadata defaults (or override them in Settings).

3. Restart Viboard. The new layout appears in the layout selectors for that
   language and can be chosen as the portrait/landscape default. Reselecting
   the language alone does not rescan the layout directories.

### A completely new language

1. Create `~/.config/viboard/languages/<lang>/metadata.json`:

   ```json
   {
     "id": "xx",
     "label": "Example language",
     "system_codes": ["xx", "xx_XX", "Example"],
     "default_portrait": "default",
     "default_landscape": "default"
   }
   ```

2. Create `~/.config/viboard/languages/<lang>/layouts/default.json` with a
   layout whose `language` is `xx` and `variant` is `default`.

3. Add the letters and symbols your system keymap produces. Use `key_map` for
   any key ID that is not in the built-in map.

4. Restart. The language appears in the language selector and can be detected
   through `system_codes`.

### A layout for a specific system keymap

If the layout mirrors an OS keyboard layout, the safest approach is to use the
`xkb_layout`/`xkb_variant` metadata fields and let the generated-layout
pipeline create the initial files; then edit/copy them as needed. A hand-made
layout that does not match the active system keymap will display characters
that the OS cannot produce from those physical keys.

---

## 12. Generated layouts from XKB

Viboard can import a system XKB layout when no packaged layout matches the
detected language/variant.

### Built-in English fallback and generation

Only the English (US) layout is bundled as a static fallback. It is an
ANSI 104 compact layout generated once from the `us` XKB layout; its
`generated` marker carries `"bundled": true`, so normal regeneration never
overwrites the system file. A detected `us` layout uses this fallback
directly without generating or warning.

Every other language/layout comes from importing the system XKB layout (or
from a user-provided layout package), so non-English layouts need
`libxkbcommon`, xkeyboard-config (`xkb-data`) and `python3-uinput` at
generation time. The session XKB model and options are read from KDE's
`kxkbrc`, GNOME's GSettings `xkb-model` / `xkb-options`, or the X server's
`_XKB_RULES_NAMES` property on generic X11 sessions, and are passed to the
keymap compiler so the generated key labels match the active configuration.
If the desktop cannot detect a layout or XKB generation fails:

- Viboard falls back to the English layout,
- a dismissible warning banner explains the problem and suggests fixes:
  select a language/layout in **Settings → Layout**, add a layout package
  under `~/.config/viboard/languages/<language>/layouts/`, or install/check
  `libxkbcommon`, xkeyboard-config/`xkb-data`, `python3-uinput` and read
  access to `/usr/share/X11/xkb`.

### When generation happens

- The language detector returns `(xkb_layout, xkb_variant)`.
- If a packaged language has exactly the same `xkb_layout` and
  `xkb_variant` (from `metadata.json`), the packaged layout is used (for
  example the bundled English fallback for `us`).
- If `metadata.json` has no `xkb_layout`, a language with layouts is treated
  as a user-provided package: it is used as the default for the base system
  layout when the detected `xkb_variant` is empty; other variants are
  generated normally.
- Otherwise Viboard generates the **compact** layout for the source by
  default. The Full, Full + Numpad, Compact and Mini styles can all be
  generated from Settings. Generated files use the selected **Arrangement**
  setting (`iso105` by default, or `ansi104`; see below).

  | Style | Template | Contents |
  |---|---|---|
  | `full` | `full_template` | 6 rows, function row, main block, navigation cluster; no numpad |
  | `full-numpad` | `full_numpad_template` | The full layout plus the numeric keypad |
  | `compact` | `compact_template` | 5 rows, main block only |
  | `mini` | `mini_template` | 4 rows, hidden number row and rare punctuation/LSGT |

  - The full layout is 37 units wide, full + numpad is 46 units wide, compact
  is 31 units wide and mini is 26 units wide.

- The files are written under:

  ```text
  ~/.config/viboard/languages/<language>/layouts/
  ```

  with IDs:

  ```text
  xkb-<layout>[-<variant>]-full.json
  xkb-<layout>[-<variant>]-full-numpad.json
  xkb-<layout>[-<variant>]-compact.json
  xkb-<layout>[-<variant>]-mini.json
  ```

- For a new language, a `metadata.json` is also written with
  `xkb_layout`, `xkb_variant`, detection codes and `xkb-compact` as the
  initial orientation default. If a different style is generated for a new
  language, that style becomes the default instead.

- IDs and filenames use the computed `xkb-<layout>[-<variant>]-<style>`
  pattern; non-alphanumeric characters in a component are replaced by `-`,
  and an empty component becomes `default`.

- The generated layout's `label` ends with `, generated)`. The compact layout
  is generated automatically; the others use the same convention when they
  are created from Settings, for example:

  ```text
  Czech (Compact, generated)
  Czech (Full, generated)
  Czech (Full + Numpad, generated)
  Czech (Mini, generated)
  ```

- A dismissible warning banner is shown when automatic layout detection has
  to generate one or more layouts. No dismissal state is persisted: because
  the compact file stays on disk, later runs do not generate again and
  therefore do not show the banner again.

### Template geometry

The generated layouts use the language-independent templates in
`viboard/key_templates.py`. The Full and Full + Numpad styles share a 30-unit
main block (columns 0–29) and support two physical arrangements selected by
the `xkb_arrangement` setting:

- `iso105` (default): a shorter left Shift, the extra `LSGT` key between
  Shift and Z, a long right Shift, an L-shaped Enter spanning the Tab and
  Home rows, and `\` on the Home row before Enter.
- `ansi104`: no `LSGT` key, a wider left Shift, a long right Shift, a
  single-row Enter on the Home row, and `\` on the Tab row after `]`.

Layout widths are measured in half-key units. The ANSI 104 and ISO 105
proportions are therefore approximated: for example ANSI uses 2 / 3 unit
Shifts and a 2-unit Enter instead of 2.25 / 2.75 / 2.25 units, while ISO
uses 1.5 / 2.5 unit Shifts and a 1.5-unit-wide L-shaped Enter instead of
1.25 / 2.75 units. Caps Lock is 2 units instead of 1.75. The schema keeps
integer half-key widths; exact quarter-unit proportions are not used.

- **Full**
  - Main block per arrangement as described above. In ANSI 104 the Tab row
    ends with `]`, `\` (1.5 units); the Home row contains `Enter` (2 units).
    In ISO 105 the Tab row ends with `]` and the top part of the L-shaped
    `Enter` (1.5 units); the Home row contains `\` (1 unit) followed by the
    bottom part of `Enter` (1 unit).
  - F-row groups: `Esc`, F1–F4, F5–F8, F9–F12, then Print Screen / Scroll
    Lock / Pause. F1 starts above the `2` key; the Esc–F1 gap is a full key
    and the gaps inside/between the four-key groups are half a key.
  - Print Screen is above Insert, Scroll Lock above Home, Pause above Page Up.
  - Navigation cluster follows the main block after a half-key gap (column
    30). Its keys end flush at the right edge of the 37-unit template. There
    is no numeric keypad.
  - Arrow keys are under the navigation cluster: Up under End, Left under
    Delete, Down under End, Right under Page Down.
  - Bottom row: Ctrl/Super/Alt/Alt Gr/Super/Ctrl are 1.5 keys wide; Space is
    6 keys. In ANSI 104 the left and right Shift keys are 2 and 3 units
    wide; in ISO 105 the left Shift is 1.5 units wide, followed by `LSGT`
    (1 unit), and the right Shift is 2.5 units wide.
  - `row_settings` gives the hideable function row (`function_row`) `gap_bottom: 50`.
  - No `alternative_include` groups are added to the full style.
  - The template is 37 units wide.
- **Full + Numpad**
  - Identical to Full, plus the numeric keypad. The numpad starts after a
    half-key gap to the right of the navigation cluster and ends flush at the
    right edge of the 46-unit template.
  - The template is 46 units wide.
- **Compact**
  - Five-row, 31-unit main block (its geometry differs from the 30-unit Full
    main block). It follows the arrangement for the bottom row: `iso105`
    shows `LSGT` with a 1.5-unit left Shift, while `ansi104` omits `LSGT`
    and widens the left Shift to 2.5 units. The compact Enter/backslash
    compromise is unchanged.
  - Uses `alternative_include: ["all_accents", "altgr", "altgr_shift", "rare_letters", "hidden"]` to expose all accented alternatives, Alt Gr characters and hidden key alternatives on long-press.
  - Hidden `F1`–`F12` keys are offered as long-press alternatives on the number row: `1`–`0` carry F1–F10, `-` carries F11 and `=` carries F12. Tab offers `Esc`.
  - The number row (`number_row`) is hideable; the QWERTY row below declares `takeover_rows` for it, so hiding the number row moves its keys and their F-key alternatives to the QWERTY row's long-press options.
  - The QWERTY row contains both `\` and `BackspaceAlt` with opposite `visible_when` rules for `number_row`: while the number row is visible, `\` is shown; when it is hidden, `BackspaceAlt` takes its slot as the primary Backspace, and `\` remains available through long-press alternatives. In the hidden state, the 4-unit `BackspaceAlt` replaces the last slot and the conditional 2-unit top part of Enter disappears, so the larger Backspace fills that space.
  - `Backspace` is 5 units wide and `\` is 2 units wide; `Enter` is an L-shaped 5-unit key whose 2-unit top part occupies the freed QWERTY-row end while the number row is visible.
  - The right Shift is replaced by `PageUp`, `↑`, `PageDown`; the left Shift is 1.5 units wide (followed by `LSGT`) in ISO 105 or 2.5 units wide in ANSI 104. The left `Ctrl` is one unit narrower, `Space` is 13 units wide, and the arrow keys stay aligned beneath `PageUp` / `↑` / `PageDown`. `PageUp` offers `Home` and `PageDown` offers `End` as long-press alternatives, and `Backspace` offers `Del` (both the number-row Backspace and the conditional QWERTY-row Alt Backspace).
- **Mini**
  - Four rows. The number row, rare punctuation and the ISO extra key are hidden keys (the hidden `LSGT` stays available as an alternative in ANSI 104 mode too).
  - `hidden_alternatives` attaches them to visible keys.
  - `alternative_include: ["all_accents", "hidden"]` provides all accented vowels, the hidden characters and long-press key alternatives.
  - Digits are attached to Q–P by character, not by physical position, so layouts such as Hungarian and AZERTY still put the correct digits there.
  - `F1`–`F12` are offered as long-press alternatives on the top row: Q–P carry F1–F10, Tab carries F11 and Backspace carries F12. Tab also offers `Esc`.
  - `Tab` is 2 units wide, `CapsLock` is 3 units wide, `Backspace` is 4 units wide and `Enter` is 5 units wide; the left Shift is 4 units wide. `Backspace` offers `Del` as a long-press alternative.
  - The bottom letter row ends with a single punctuation key whose primary label is `.`; its hidden alternatives carry all functions of the former `,` and `/` keys (and their hidden punctuation). `PageUp` / `↑` / `PageDown` follow it, with `↑` directly above `↓`.
  - The modifiers row omits the right Super and Ctrl keys and ends with 2-unit `←` / `↓` / `→` arrows; `PageUp` offers `Home` and `PageDown` offers `End` as long-press alternatives.

### Generated marker

Generated files contain a marker:

```json
"generated": {
  "source": "xkb",
  "layout": "cz",
  "variant": "",
  "options": [],
  "model": "pc105",
  "style": "full",
  "arrangement": "iso105"
}
```

The bundled English fallback additionally carries `"bundled": true`. That
flag marks it as a packaged fallback (it hides generation warnings and avoids
overwriting the system file); normal user-generated files omit it.

`arrangement` is `iso105` or `ansi104` and records which physical geometry
was used to generate the file. The layout `id`, `variant` and filename do not
change with the arrangement; regenerating after switching the setting
overwrites the same generated file.

Do not rely on this field in hand-written layouts. The regeneration action
uses this marker, together with the metadata `xkb_layout`/`xkb_variant`, to
find the XKB sources to regenerate.

### Regeneration

**Settings → Layout → Generated layouts** shows an **Arrangement**
dropdown (ANSI 104 / ISO 105, default ISO 105), a checkbox for each style
(Full, Full + Numpad, Compact, Mini) and a **Regenerate selected layouts**
button. The Arrangement value is saved immediately in `settings.json` as
`settings.xkb_arrangement`; automatic generation for missing layouts uses the
same setting. Regeneration works on the **currently selected language only**
and:

- rebuilds only the checked styles,
- starts with only Compact checked, matching automatic generation,
- asks for confirmation before writing, because existing generated files and
  any manual changes in them are overwritten (the confirmation names the
  selected arrangement),
- refreshes existing generated files for the selected styles,
- creates the generated mirror for a packaged language source,
- never overwrites packaged JSON files,
- leaves unchecked generated files on disk instead of deleting them,
- does not change the orientation defaults; the user can select a generated
  variant in the Portrait/Landscape selectors if desired.

After upgrading from a version where `full` still meant the layout with a
numpad, regenerating `full` replaces it with the numpadless version. Select
**Full + Numpad** as well if you want to keep a numpadded generated layout.

Old generated files should be refreshed this way after upgrading if you want
the latest template geometry, labels or alternative groups.

### Limitations

- Generated layouts mirror the **active XKB keymap**. They do not change the
  system keyboard layout.
- Physical keycap variants are not detected. For example, two Hungarian
  keyboards may print `ű` in different places, while the Linux XKB layout uses
  its own logical position. The generated layout follows XKB, not the
  keycaps. The Arrangement choice covers generic ANSI 104 and ISO 105 PC
  geometry only; Japanese JIS, Brazilian ABNT2, vendor-specific Apple/laptop
  layouts and similar physical variants need dedicated templates. In ANSI
  104 mode characters that exist only on the ISO `LSGT` key (for example `í`
  in the Hungarian XKB layout) have no physical key.
- If an ISO 105 template includes `LSGT` but the selected XKB layout has no
  printable symbols on the 102ND key, the generated key falls back to the
  generic `<`, `>`, `|`, `¦` labels.
- Characters that require an input method (CJK conversion, Vietnamese tone
  input, etc.) are not provided by the XKB import; XKB only describes the
  base keymap.
- Generated layouts are self-contained: their `altgr`/`altgr_shift` levels
  come from the compiled XKB keymap, not from the currently active Gdk
  keymap. This avoids mixing languages on Wayland.

---

## 13. Validation rules and troubleshooting

### Required and validated fields

- `id`, `label`, `rows` are required.
- `id` and `label` must be non-empty strings.
- `rows` must be a non-empty list; each row must be a non-empty list of
  non-empty strings.
- `order`, if present, must be an integer.
- `language` and `variant`, if present, must be non-empty strings.
- `keys` must be an object; key names must be non-empty strings and each value
  must be an object.
- `key_map` must be an object; its keys must be non-empty strings and its
  values must be non-empty strings or non-empty lists of non-empty strings.
- Key `label`, `shifted`, `altgr`, `altgr_shift`, if present, must be
  non-empty strings.
- Key `width`/`height`, if present, must be positive integers.
- `shape` must be a non-empty list of non-overlapping part objects with
  integer `dx`/`dy` (negative values allowed), positive integer
  `width`/`height`, and optional `visible_when` conditions.
- `shape` geometry is not checked against the visible grid bounds; keep all
  shape cells inside the visible rows and columns (strongly recommended).
- `alternatives`, if present, must be a non-empty list of non-empty strings.
- `visible_when` must be an object or non-empty list of objects with a
  non-empty `row` naming a known row id (declared in `row_settings` or an
  automatic `row_<index>` id) and a boolean `hidden`.
- `alternative_include`, if present, must be a non-empty list of non-empty
  strings; values must be from the allowed group list.
- `hidden_alternatives` must be an object; hosts must be keys present in
  `rows`; values must be non-empty lists of non-empty hidden key IDs. Hidden
  IDs must exist in `keys`, `key_map` or the built-in key map and must not be
  unconditionally visible (conditionally hidden keys are allowed).
- `row_settings` must be an object; keys must be canonical ASCII decimal row
  indices within `rows`; row IDs must be unique; row entries must be objects;
  `id`/`label` must be non-empty strings; `hideable` must be boolean; gaps
  must be non-negative finite numbers; `takeover_rows` must be a non-empty
  list of strings or objects with a non-empty `id` and integer `offset`, with
  no duplicate source IDs; takeover sources must exist, be hideable and not
  be the same row.
- `generated` is stored as an internal marker and is not validated; unknown
  top-level, per-key and row-setting fields are ignored.

### Common problems

**The layout is listed but the keyboard area shows an error.**
The JSON is invalid or failed validation. Check the console warning and the
error shown in the keyboard area.

**A key does nothing.**
Its key ID has no built-in symbol and no `key_map` entry. Add a mapping such
as `"MyKey": "KEY_F13"` or use an existing default name.

**The character is not in the alternatives popup.**
Alternatives only keep characters that the layout can emit. Check that the
character appears in a visible `label`/`shifted`/`altgr`/`altgr_shift`, a
hidden key, or an alphabetic `key_map` entry.

**The layout is wider/narrower than expected.**
Widths are half-key units. Remember the built-in defaults (Space 12,
CapsLock 3, Backspace 5, Enter 5, etc.) and add explicit `width` values where
they differ.

**Gaps do not line up.**
Use the same number of units before a key in each row. A gap is `" "`, and
`keys[" "].width` controls its width (usually 1). Viboard inserts invisible
spacers for gaps, so gaps are preserved even in otherwise empty columns.

**A row cannot be hidden.**
Set `"hideable": true` in its `row_settings`. If you use `takeover_rows`, the
source row must be hideable.

**The generated file keeps coming back.**
Viboard automatically generates a missing compact layout when the detected
system layout has no matching packaged layout. Once a language package has
metadata and at least one layout, it is treated as packaged: deleting just
one generated file while other layouts for that language remain does not
recreate it. Use **Regenerate selected layouts** to rebuild missing variants,
or remove all generated layout files (and optionally the language metadata)
so automatic generation runs again.

---

## 14. Code map

Useful files when modifying the layout system:

| File | Responsibility |
|---|---|
| `viboard/layouts.py` | Discovery, schema validation, metadata reading, flattening key attributes. |
| `viboard/layout_controller.py` | Language/layout selection, orientation defaults, Alt Gr maps, character lookup, row visibility/takeover. |
| `viboard/key_alternatives.py` | Collection of explicit and generated long-press alternatives for the active layout. |
| `viboard/keyboard_grid.py` | Grid geometry, widths/heights/shapes, labels, Shift/Alt Gr display, gap spacers, row gaps. |
| `viboard/keymaps.py` | Built-in friendly key ID → symbolic evdev map. |
| `viboard/key_templates.py` | Language-independent full/full-numpad/compact/mini geometry used by generated layouts. |
| `viboard/platform/xkb_layouts.py` | XKB import, layout generation, generated file/metadata writing, template use. |
| `viboard/platform/desktop.py` | Composite desktop facade delegating layout/panel/XKB work to display-server backends. |
| `viboard/platform/display_server.py` | X11/Wayland display-server abstraction and X11 XKB fallback. |
| `viboard/platform/x11_layout.py` | X11 XKB layout/config queries via libxkbcommon-x11 and `_XKB_RULES_NAMES`. |
| `viboard/language_detection.py` | KDE/GNOME/X11 system layout detection and XKB language resolution. |
| `viboard/settings_io.py` | Language/layout preferences, hidden row state, settings persistence. |
| `viboard/dictionary/dictionaries.py` | Hunspell dictionary selection for suggestions and gesture typing. |
