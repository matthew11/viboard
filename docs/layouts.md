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
   /usr/share/viboard/viboard/languages/
   ```

2. **User layouts**

   ```text
   ~/.config/viboard/languages/
   ```

The recommended directory structure is:

```text
languages/
  hu/
    metadata.json
    layouts/
      default.json
      compact.json
      full.json
  de/
    metadata.json
    layouts/
      default.json
  cs/
    metadata.json
    layouts/
      xkb-cz-full.json
      xkb-cz-full-numpad.json
      xkb-cz-compact.json
      xkb-cz-mini.json
```

### Discovery rules

- Layout files are discovered **recursively**. Every `.json` file below a
  language directory is considered a layout, except files named
  `metadata.json`.
- The directory names are a convention, not part of the format. What matters
  is the `id`, `language` and `variant` fields inside the file.
- User layouts are read after system layouts. A user layout with the same
  `id` as a system layout **overrides** it.
- User `metadata.json` is also read after system metadata. A user metadata
  file with the same language `id` replaces the system metadata for that
  language.
- At startup Viboard reads only lightweight metadata (id, label, order,
  language, variant). The full layout is validated and loaded when it is
  selected.
- A broken JSON file is still listed in the layout selector so the problem
  can be reported; the keyboard area shows the load error instead of keys.
- After adding or editing a file, restart Viboard. The **Regenerate XKB
  layouts** action also rescans the language/layout directory and reloads the
  active layout.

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
| `alternatives` | no | object | Explicit per-key long-press characters. See section 7. |
| `alternative_include` | no | list of strings | Generate alternatives from the layout. See section 7. |
| `auto_alternatives` | no | list of strings | Generate alternatives from the key's own values. See section 7. |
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

`height` is an integer number of rows, default 1. A key with `height > 1`
normally also needs a `shape`; otherwise the grid would place a rectangle of
that height at the key position.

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
| `altgr` | non-empty string | AltGr (level 3) character. |
| `altgr_shift` | non-empty string | Shift+AltGr (level 4) character. |
| `width` | positive integer | Width in half-key units. |
| `height` | positive integer | Height in rows. |
| `shape` | non-empty list | Multi-rectangle geometry, see below. |
| `alternatives` | non-empty list of strings | Explicit long-press characters. |

All attributes are optional. A key that only appears in `keys` and not in
`rows` is a **hidden key**: it draws no button, but its characters can be used
by the alternative groups and by gesture typing.

### Labels and Shift/AltGr display

The label rules are implemented in `keyboard_grid.py` and are designed for
normal keyboard layouts:

- The primary label is `label` if present, otherwise the key ID.
- Single-letter labels are automatically lowercased when neither Shift nor
  CapsLock is active. With Shift or CapsLock they are uppercased; Shift and
  CapsLock together invert the case.
- If a key has a `shifted` value and Shift is held, the shifted value is shown
  as the main label. For ordinary letters whose Shift level is just the
  uppercase letter, the automatic case rule is used instead.
- If a key has an `altgr` value, it is shown in the lower-right corner when
  "Show the Alt Gr character" is enabled.
- Shift+AltGr shows `altgr_shift` as the main label.
- `shifted` is also shown as the upper-right corner hint, depending on the
  "Shifted values" setting.

Practical consequence: write `shifted` when the Shift level is not simply the
uppercase form (digits, punctuation, another script, etc.). For normal Latin
letters, you may omit `shifted` and let the UI derive the uppercase form.

### `shape` (L-shaped and wide keys)

`shape` describes the rectangles occupied by a key, relative to its row and
starting column:

```json
"Enter": {
  "width": 4,
  "height": 2,
  "shape": [
    {"dx": 0, "dy": 0, "width": 1, "height": 1},
    {"dx": 1, "dy": 0, "width": 2, "height": 1},
    {"dx": 1, "dy": 1, "width": 2, "height": 1}
  ]
}
```

- `dx`/`dy` are non-negative integer offsets in key units/rows.
- `width`/`height` are positive integers.
- Parts must not overlap.
- The key appears **once** in its row, at its top-left position.
- The largest part becomes the primary button; the other parts are joined to
  it so the visual key looks continuous.
- For a plain wide key, `width` is enough; `shape` is only needed for
  non-rectangular keys. A rectangle with `height > 1` can also be expressed
  with a single shape part.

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
- The backend resolves symbols; the layout and the core do not import uinput.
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
popup is configured by the "Hold action" / alternatives settings; key repeat
can be chosen instead of alternatives.

There are four sources, and they are merged:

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
   | `accents` | Accented characters from the layout's `key_map` and from hidden keys, attached to the visible base letter via Unicode NFD. Visible labels are skipped. |
   | `digit_shift` | Shift levels of visible digit keys, attached to the digit key. |
   | `altgr` | Non-alphabetic AltGr (level 3) characters of visible keys. |
   | `altgr_shift` | Non-alphabetic Shift+AltGr (level 4) characters of visible keys. |
   | `rare_letters` | Alphabetic AltGr and Shift+AltGr characters of visible keys. |
   | `shift` | All Shift-level values of visible keys. |
   | `hidden` | Characters of hidden keys, attached to the visible host keys declared in `hidden_alternatives`. Multi-character hidden function keys (`F1`–`F12`) are attached as key alternatives instead of characters. |

   `altgr`, `altgr_shift` and `rare_letters` are normally used together:
   the first two cover symbols, `rare_letters` covers letters. For example,
   the generated compact layout uses:

   ```json
   "alternative_include": ["altgr", "altgr_shift", "rare_letters", "hidden"]
   ```

3. **`auto_alternatives`**

   ```json
   "auto_alternatives": ["altgr"]
   ```

   Accepted sources:

   - `altgr`: every key's own `altgr` value becomes an alternative on that
     same key.
   - `shifted`: every key's own `shifted` value becomes an alternative on
     that same key.

   `auto_alternatives` is simpler than the groups for the key's own values,
   but it cannot move a character from another key, and there is no
   `altgr_shift` source.

4. **`hidden_alternatives`**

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
     `key_map` or the built-in key map, and must not appear in `rows`.
   - With `"alternative_include": ["hidden"]`, the characters of the hidden
     keys are attached to the host key. This is how the mini layout hides its
     number row and rare punctuation. Hidden keys with a multi-character
     control label, such as `F1`–`F12`, become key alternatives that emit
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

- Missing rows get a default setting; you only need to list the rows you want
  to customize.
- Row indices must be ASCII decimal strings (`"0"`, `"1"`, …) and must be
  within `rows`.
- Row IDs must be unique.
- A `takeover_rows` source must itself be `hideable`. It must not reference
  its own row.
- A `takeover_rows` reference is either a string (`"row_0"`) or an object
  `{"id": "row_0", "offset": 1}`.
- `gap_top` and `gap_bottom` are percentages of one key height. They are
  ignored at a boundary where a multi-row key joins two rows.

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
  example an `F1`–`F12` alternative), those alternatives are inherited by the
  visible key's popup as well.
- Takeover is transitive but only through hidden rows: if `B` takes over
  hidden `A` and `C` takes over hidden `B`, `C` receives keys from both. A
  visible intermediate row stops the chain. Offsets add along the chain.
  Cycles are guarded against.
- If the hold action is "Repeat" rather than "Alternatives", the taken-over
  keys are not shown; use the alternatives hold action to use them.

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
   - then the other orientation's default,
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
   entries. It powers the alternatives popup, gesture typing and word input.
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
- The label rules in section 5 apply to the primary, Shift and AltGr labels.
- The lower-right AltGr hint is optional ("Show the Alt Gr character" in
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

3. If the file is under `languages/de/` and the system already has a `de`
   `metadata.json`, you do not need a new metadata file. If you want the layout
   to be the default for an orientation, update the metadata defaults (or
   override them in Settings).

4. Restart Viboard or reselect the language. The new layout appears in the
   layout selectors for German and can be chosen as the portrait/landscape
   default.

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

### When generation happens

- The language detector returns `(xkb_layout, xkb_variant)`.
- If a packaged language has exactly the same `xkb_layout` and
  `xkb_variant` (from `metadata.json`), the packaged layout is used.
- Otherwise Viboard generates the **compact** layout for the source by
  default. The Full, Full + Numpad and Mini styles are available on demand
  from Settings:

  | Style | Template | Contents |
  |---|---|---|
  | `full` | `full_template` | 6 rows, function row, main block, navigation cluster; no numpad |
  | `full-numpad` | `full_numpad_template` | The full layout plus the numeric keypad |
  | `compact` | `compact_template` | 5 rows, main block only |
  | `mini` | `mini_template` | 4 rows, hidden number row and rare punctuation/LSGT |

  The full layout is 37 units wide, full + numpad is 46 units wide, and
  compact and mini are 30 units wide.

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

- The generated layout's `label` ends with `, generated)`. The compact layout
  is generated automatically; the others use the same convention when they
  are created from Settings, for example:

  ```text
  Czech (Compact, generated)
  Czech (Full, generated)
  Czech (Full + Numpad, generated)
  Czech (Mini, generated)
  ```

- A dismissible warning banner is shown the first time a generated layout is
  written. No dismissal state is persisted: because the compact file stays
  on disk, later runs do not generate again and therefore do not show the
  banner again.

### Template geometry

The generated layouts use the language-independent templates in
`viboard/key_templates.py`. In the shared main block, the last QWERTY-row key
(the physical `\` position, 3 units wide) reaches the same column as Backspace
and Enter, so the row ends flush at column 30.

- **Full**
  - F-row groups: `Esc`, F1–F4, F5–F8, F9–F12, then Print Screen / Scroll
    Lock / Pause. F1 starts above the `2` key; the Esc–F1 gap is a full key
    and the gaps inside/between the four-key groups are half a key.
  - Print Screen is above Insert, Scroll Lock above Home, Pause above Page Up.
  - Navigation cluster follows the main block with a half-key gap on the
    left and a matching margin on the right. There is no numeric keypad.
  - Arrow keys are under the navigation cluster: Up under End, Left under
    Delete, Down under End, Right under Page Down.
  - Bottom row: Ctrl/Super/Alt/AltGr/Super/Ctrl are 1.5 keys wide; Space is
    6 keys; the right Shift is wide enough to align with Enter.
  - `row_settings` gives the function row `gap_bottom: 50`.
  - No `alternative_include` groups are added to the full style.
  - The template is 37 units wide.
- **Full + Numpad**
  - Identical to Full, plus the numeric keypad. The numpad is separated from
    the navigation cluster by a half-key gap on both sides.
  - The template is 46 units wide.
- **Compact**
  - Five-row main block.
  - Uses `alternative_include: ["altgr", "altgr_shift", "rare_letters", "hidden"]` to expose AltGr characters and hidden key alternatives on long-press.
  - Hidden `F1`–`F12` keys are offered as long-press alternatives on the number row: `1`–`0` carry F1–F10, `-` carries F11 and `=` carries F12.
  - The number row (`number_row`) is hideable; the QWERTY row below declares `takeover_rows` for it, so hiding the number row moves its keys and their F-key alternatives to the QWERTY row's long-press options.
- **Mini**
  - Four rows. The number row, rare punctuation and the ISO extra key are hidden keys.
  - `hidden_alternatives` attaches them to visible keys.
  - `alternative_include: ["accents", "hidden"]` provides accented vowels, the hidden characters and long-press key alternatives.
  - Digits are attached to Q–P by character, not by physical position, so layouts such as Hungarian and AZERTY still put the correct digits there.
  - `F1`–`F12` are offered as long-press alternatives on the top row: Q–P carry F1–F10, Tab carries F11 and Backspace carries F12.

### Generated marker

Generated files contain a marker:

```json
"generated": {
  "source": "xkb",
  "layout": "cz",
  "variant": "",
  "options": [],
  "model": "pc105",
  "style": "full"
}
```

Do not rely on this field in hand-written layouts. The regeneration action
uses it to find files that may be overwritten.

### Regeneration

**Settings → Layout → Generated layouts** shows a checkbox for each style
(Full, Full + Numpad, Compact, Mini) and a **Regenerate selected layouts**
button. Regeneration works on the **currently selected language only** and:

- rebuilds only the checked styles,
- starts with only Compact checked, matching automatic generation,
- asks for confirmation before writing, because existing generated files and
  any manual changes in them are overwritten,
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
  keycaps.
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
- `keys` must be an object; each value must be an object.
- Key `label`, `shifted`, `altgr`, `altgr_shift` must be non-empty strings.
- Key `width`/`height` must be positive integers.
- `shape` must be a non-empty list of non-overlapping parts with non-negative
  integer `dx`/`dy` and positive integer `width`/`height`.
- `alternatives` must be a non-empty list of non-empty strings.
- `alternative_include` values must be from the allowed group list.
- `auto_alternatives` values must be `altgr` or `shifted`.
- `hidden_alternatives` must be an object; hosts must be visible keys; hidden
  IDs must exist in `keys`, `key_map` or the built-in key map and must not be
  visible.
- `row_settings` keys must be valid row indices; row IDs must be unique;
  `hideable` must be boolean; gaps must be non-negative finite numbers;
  takeover sources must exist, be hideable and not be the same row.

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
Viboard regenerates a missing generated layout when the corresponding system
layout is detected. Use the generated files or remove the source from the
system layout configuration; deleting only the file will trigger generation
again.

---

## 14. Code map

Useful files when modifying the layout system:

| File | Responsibility |
|---|---|
| `viboard/layouts.py` | Discovery, schema validation, metadata reading, flattening key attributes. |
| `viboard/layout_controller.py` | Language/layout selection, orientation defaults, AltGr maps, character lookup, alternative groups, row visibility/takeover. |
| `viboard/keyboard_grid.py` | Grid geometry, widths/heights/shapes, labels, Shift/AltGr display, gap spacers, row gaps. |
| `viboard/keymaps.py` | Built-in friendly key ID → symbolic evdev map. |
| `viboard/key_templates.py` | Language-independent full/full-numpad/compact/mini geometry used by generated layouts. |
| `viboard/xkb_layouts.py` | XKB import, layout generation, generated file/metadata writing, template use. |
| `viboard/language_detection.py` | KDE/GNOME system layout detection and XKB language resolution. |
| `viboard/settings_io.py` | Language/layout preferences, hidden row state, settings persistence. |
| `viboard/dictionaries.py` | Hunspell dictionary selection for suggestions and gesture typing. |
