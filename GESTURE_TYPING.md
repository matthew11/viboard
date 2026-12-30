# Gesture Typing In Viboard

This document describes the gesture typing architecture, the contract between
the keyboard controller and swipe algorithms, and the two built-in algorithms,
**Shape Match** and **Contour Match**.

The implementation lives in:

- [viboard/gesture.py](./viboard/gesture.py) — input capture, visual feedback,
  commit, auto-spacing and active algorithm lifecycle
- [viboard/gesture_model.py](./viboard/gesture_model.py) — immutable request,
  trace, layout and lexicon data
- [viboard/gesture_algorithms/__init__.py](./viboard/gesture_algorithms/__init__.py)
  — metadata-only algorithm registry
- [viboard/gesture_algorithms/loader.py](./viboard/gesture_algorithms/loader.py)
  — lazy import, instantiation and module eviction
- [viboard/gesture_algorithms/shape_match.py](./viboard/gesture_algorithms/shape_match.py)
  — the original template-matching algorithm, kept unchanged as the default
- [viboard/gesture_algorithms/contour_match.py](./viboard/gesture_algorithms/contour_match.py)
  — the newer corner-weighted, subsequence-aware contour matcher
- [viboard/keyboard_input.py](./viboard/keyboard_input.py) — press/motion/release
  handling, gesture start threshold and pending trace capture
- [viboard/ui/suggestion_bar.py](./viboard/ui/suggestion_bar.py) — suggestion strip,
  dictionary ownership and alternative selection
- [viboard/dictionary/dictionaries.py](./viboard/dictionary/dictionaries.py) — Hunspell dictionary
  loading and word lists
- [viboard/ui/window.py](./viboard/ui/window.py) — gesture start distance constants

## High-Level Idea

Gesture typing, sometimes called swipe typing or glide typing, lets the user
drag a finger across the keyboard instead of tapping each letter individually.
The keyboard then infers the intended word from the traced path and the
keyboard geometry.

The architecture separates three concerns:

1. **The controller observes.** It records raw pointer samples with optional
   timestamps, builds a snapshot of the complete keyboard geometry, and shows
   the visual trail.
2. **The active algorithm interprets.** Given one immutable request, it
   decides which keys the swipe crossed, normalises the path, filters
   dictionary candidates and ranks words.
3. **The suggestion UI owns the dictionary.** The controller only passes a
   ready, read-only lexicon view to the algorithm. It never calls
   `ensure_loaded()` or blocks the GTK main thread waiting for a dictionary.

This makes the controller independent of any particular scoring approach and
allows algorithms to be added, selected and unloaded without changing input
handling.

## Enabling And Lifecycle

Gesture typing is controlled by **Settings → Prediction → Touch Typing**.
Text Prediction is the master switch: when it is disabled, Touch Typing is
disabled and insensitive as well, and the dictionary is not loaded for
gesture decoding. Enabling Touch Typing requires Text Prediction to be on and
lazily imports the gesture controller module and then loads the configured
algorithm module. Lock-screen windows force both features off, so no algorithm
module is imported there.

The active algorithm is stored via `gesture_algorithm` in `settings.json`
(default `shape-match`). Unknown or malformed values are normalised back to
the default. Selecting another algorithm from **Settings → Prediction →
Gesture Algorithm** loads the new implementation first, swaps it in, closes
the old one and evicts the old module. If loading fails, the old algorithm
remains active.

Each algorithm module defines one algorithm class. Disabling gesture typing
destroys the controller, calls `close()` on the active algorithm and removes
its module from `sys.modules` and from the package attributes. Python cannot
force native extensions to unload; `close()` is therefore the deterministic
place to release large caches or models. Module eviction is best-effort
cleanup that also removes module-level state so a later load starts fresh.

## Controller And Algorithm Contract

The controller calls the abstract base class defined in
`viboard/gesture_algorithms/base.py`; registered algorithm classes inherit from
it, and the loader rejects classes that do not implement the contract:

```python
class GestureAlgorithm(ABC):
    def decode(self, request: GestureRequest) -> list[str]: ...
    def reset(self) -> None: ...
    def close(self) -> None: ...
```

- `decode(request)` runs synchronously on the main thread when a gesture ends.
  It must not load dictionaries, wait on background work or perform I/O.
- `reset()` drops derived caches (for example after a dictionary switch) while
  keeping the instance usable.
- `close()` releases every cache and resource. It must be idempotent.
- Returning `[]` means “no word recognised”; the controller falls back to
  emitting the initial key.

The controller catches exceptions from these methods, logs a warning and
treats decoding as unsuccessful. A broken algorithm cannot stall input.

### Request Data

`GestureRequest` contains only raw observations and shared dependencies:

```text
GestureRequest
├─ trace: tuple[TraceSample, ...]
├─ layout: GestureLayout
├─ lexicon: GestureLexicon
├─ start_char: str | None
└─ limit: int
```

**TraceSample** is `(x, y, t)` in overlay coordinates. `t` is milliseconds
since the initial press or `None` when unavailable. The current Shape Match
algorithm ignores timestamps, but they are captured so future algorithms can
derive speed, pauses or turning cues without changing the controller.

**GestureLayout** is an immutable snapshot of every allocated key, not just
letter keys. Each `LayoutKey` has its `key_event`, optional `gesture_char` and
rectangle. The snapshot also has a revision, width and height. Algorithms
derive key centres, adjacency, crossings and their own scale from this
geometry; the controller does not impose a QWERTY layout or a single
`key_pitch`. Layout geometry changes only invalidate the snapshot; the next
gesture rebuilds it once.

`gesture_char` is resolved from the active layout's primary key label, not
from the raw key event. This is essential for layouts such as Hungarian where
accented letters live on keys whose physical event names are digits or
punctuation (for example `0` outputs `ö` and `;` outputs `é`). Both gesture
eligibility and dictionary matching therefore use the same accented character
that the key actually types.

**GestureLexicon** is a read-only view of a loaded word list. The word sequence
is shared by reference, not copied per gesture. The controller checks that the
dictionary is loaded and non-empty before calling `decode()`. If the user
swipes while the dictionary is still loading, decoding is skipped rather than
blocking the UI.

Each language has dictionary settings under **Settings → Prediction**:
automatic system Hunspell discovery or a custom `.dic` file (a matching sibling
`.aff` file is used automatically when present), and an
inflected-form generation mode: **Never** (base words only), **On demand**
(default) or **Pre-generate** (expand in the background with a configurable
pre-generation limit, default 500 000 words, entered in thousands in the UI
and without an upper cap, and fall back to on demand if the dictionary is too
large). Pre-generation is never started automatically: the user must press the
always-visible **Generate** button in the Prediction tab. While a worker is
running that button becomes **Cancel** and stops the worker; generation that is
not started or is cancelled/failed keeps using on-demand inflected forms.
Pre-generation runs in a separate GUI-free Python subprocess so CPU work cannot
hold the GTK main thread's GIL; the worker streams generated forms to a
temporary file instead of keeping the whole word list in memory and emits
throttled JSON progress updates. The Prediction tab shows a progress bar with
processed/total stems, generated word count and a weighted ETA estimate while
the worker runs. The **Advanced limits…** button next to the pre-generation
limit opens a per-language dialog with three sections (**Affix expansion**,
**Touch typing / swipe morphology** and **Suggestion morphology**). Each
constant shows its default, valid range, description and implications; the
generation limits invalidate the pre-generated cache when changed, while the
swipe and suggestion budgets only tune runtime search. If **Pre-generate** is
selected but no valid cache exists for
the current dictionary, a warning strip appears on the keyboard pointing the
user to **Settings → Prediction → Generate**; after a failed, cancelled or
limit-stopped generation it keeps using on-demand forms and shows the reason in
both the warning strip and the Prediction status text. Successful pre-generated
word lists are cached under `~/.cache/viboard/pre_generated/<language>.words`
together with a metadata file keyed to the dictionary/affix files and the
selected form-generation options; changing any of these invalidates the cache,
so the user starts generation again, and the cache files may be safely deleted.
For each language the
user can also choose which structural affix categories are generated:
prefixes, suffixes, continuation-based suffix chains and prefix+suffix
combinations. Compound-word generation is not enabled yet. When a Hunspell `.aff`
file is present in on-demand mode, the background dictionary loader parses its
language-independent PFX/SFX rules, flag aliases and continuation classes.
Instead of materialising every inflected form in memory, gesture decoding asks
the dictionary for derived forms whose character route is a subsequence of the
traced swipe and whose endpoints fit the gesture's start and end keys. This
keeps memory bounded for richly inflected languages while still allowing
conjugated words to be recognised. If an `.aff` file is missing or uses an
unsupported feature, loading falls back to the base `.dic` parser. The
derivation belongs to the shared dictionary layer, so both gesture algorithms
can use it without algorithm-specific morphology code.

The request contains no precomputed key route, normalised path, velocity
vector or filtered candidate list. Each algorithm derives only what it needs.

## Capturing A Swipe

Gesture capture begins in [viboard/keyboard_input.py](./viboard/keyboard_input.py):

- `on_key_button_press_event()`
- `on_key_button_motion_event()`
- `on_key_button_release_event()`

A gesture-capable key press starts a pending press session. The initial point
and subsequent motion points below the gesture start threshold are stored in
`_press_pending_samples`, so the algorithm receives the full path from the
initial touch rather than only the part after the threshold was crossed.

The drag becomes a swipe once it moves farther than the threshold computed
from `GESTURE_START_MIN_DISTANCE` and `GESTURE_START_DISTANCE_FACTOR` in
[viboard/ui/window.py](./viboard/ui/window.py), using the controller's reference key
size. The pending samples are handed to
`GestureTypingController.begin_gesture_with_samples()`.

While the swipe is active, every pointer event appends one `TraceSample` with
its elapsed time. The controller performs no per-event key hit testing, path
resampling or spatial compression. It only appends samples and updates the
visual feedback.

A normal tap emits its key on release. For a gesture, the controller passes the
captured trace and the layout snapshot from the gesture start to the active
algorithm.

## Algorithm Registry And Loading

The registry in `viboard/gesture_algorithms/__init__.py` contains only
metadata:

```text
id: "shape-match"
module: "viboard.gesture_algorithms.shape_match"
class: "ShapeMatchAlgorithm"
display_name: "Shape Match"
description: "..."
```

Listing or validating algorithms does not import any algorithm module. The
loader imports the selected module, instantiates the class and verifies that
`decode`, `reset` and `close` are callable. Failed imports are removed again
from `sys.modules`.

One algorithm lives in one module so that eviction is unambiguous. New
algorithms should keep caches on the instance, avoid registrations that hold
class references globally, and release all derived data in `reset()` and
`close()`.

## The Built-In Algorithm: Shape Match

Shape Match is the original Viboard decoder, moved behind the algorithm
interface with unchanged scoring behaviour. It is a lightweight, fully local
template matcher using the existing Hunspell dictionary.

### 1. Layout Geometry

`prepare_layout()` derives the gesture-key centres, rectangles and a
normalisation pitch from the layout snapshot. Only keys with a gesture
character participate. The snapshot and derived geometry are cached until a
new snapshot arrives.

### 2. Dictionary Index

`ensure_index()` builds the start/end-character index of dictionary words and
clears the route cache when the word list changes. The index is keyed by the
word sequence's identity, so adjacent gestures reuse it.

### 3. Observed Route

`trace_to_route()` maps the raw trace samples to the keys whose rectangles or
centres they hit, collapsing consecutive repeats. A missing first hit falls
back to `start_char`. Shape Match also checks its own minimum route length and
travel distance here (controlled by `GESTURE_MIN_PATH_KEYS` and
`GESTURE_MIN_PATH_DISTANCE_FACTOR`); the controller does not decide whether a
drag is word-like enough.

### 4. Path Normalisation

The algorithm compacts tiny movements, removes jitter and resamples the trace
to a fixed number of evenly spaced points (`GESTURE_SAMPLE_POINTS`). The
template paths of candidate words are resampled to the same count so geometric
comparison is independent of pointer sampling rate.

### 5. Candidate Filtering

Candidate words are narrowed using the nearest keys to the start and end of the
swipe (`GESTURE_NEAREST_KEY_COUNT`). If the strict start/end index finds
nothing, Shape Match relaxes it to match only the start or only the end, and
finally falls back to the whole dictionary.

### 6. Candidate Scoring

Each candidate is converted into a route of distinct consecutive letters and
resampled into an ideal path through key centres. Lower scores are better. The
final score combines:

- average point distance between the user path and the template path,
- Levenshtein-style route edit distance,
- start/end point accuracy,
- a small word-length penalty.

The weights are hand-tuned defaults; scoring is intentionally lightweight and
does not yet use language statistics, frequency or personalisation.

### 7. Commit

`finish_gesture()` takes the top candidate, applies the Shift capitalisation
rule, emits it through the input backend and shows the ranked candidates in the
suggestion bar. Selecting an alternative rewrites the committed word using
backspaces.

If the swipe is released outside the keyboard grid bounds, the gesture is
discarded completely: no decode is attempted, no fallback key is emitted and
the current suggestion list is cleared. This lets the user cancel an accidental
swipe by dragging off the keyboard.

While gesture suggestions are shown, an **Undo swipe** button appears next to
the suggestion list. Clicking it removes the entire committed gesture,
including an automatically inserted leading space, clears the suggestion list
and restores the previous auto-spacing state.

Editing a committed gesture with Backspace does not discard the gesture
context immediately. Backspace shrinks the tracked committed prefix while
keeping the gesture alternatives and undo action available; if a non-empty
prefix remains, the next gesture continues to receive automatic spacing.

If no candidate is produced for a swipe released inside the keyboard, the
controller emits the initial key as a fallback.

## The Built-In Algorithm: Contour Match

Contour Match is an independent copy of the Shape Match pipeline that adds the
improvements from the gesture findings without changing the original algorithm.

- **Intermediate keys are allowed.** A candidate's distinct-letter route is
  compared as a subsequence of the observed crossed-key route using a longest
  common subsequence calculation. Extra keys visited between intended letters
  are not penalised; the score is the ratio of candidate route characters that
  do not appear in order.
- **Corner-weighted position score.** Local turning angles on the resampled
  user path raise sample weights at sharp direction changes. The first and last
  samples always receive the highest weight. The position score is the
  weighted average point distance to the candidate template path.
- **Normalised shape score.** Both the user path and candidate template are
  translated to their centroid and scaled to unit mean radius before their
  average point distance is measured. This tolerates slightly shifted or
  differently sized arcs.
- **Path-length prefilter.** Before scoring a candidate, the ratio between the
  user trace length and the ideal route length through key centres must lie
  between `GESTURE_PATH_LENGTH_MIN_RATIO` and
  `GESTURE_PATH_LENGTH_MAX_RATIO`.
- **Four-channel score.** The final score is the weighted sum of the
  corner-weighted location score, normalised shape score, endpoint score and
  subsequence miss ratio.
- **Shorter gestures.** Contour Match accepts two-key routes and a lower
  minimum travel distance than Shape Match.

Contour Match does not change the controller or the request data model. It
ignores trace timestamps just like Shape Match and keeps its own layout and
lexicon caches, released by `reset()` and `close()`.

## Repeated Letters

Swipe typing does not require the finger to trace each repeated letter
distinctly. Like the previous implementation, Shape Match collapses consecutive
repeated letters when building word routes, so `letter` is compared using the
route `l-e-t-e-r`.

## Gesture Visual Feedback

While a swipe is in progress, `GestureTypingController` draws the traced path
over the keyboard grid in a transparent `Gtk.DrawingArea` overlay. This is
controlled by **Settings → Prediction → Visual Feedback** and stored as
`gesture_visual_feedback_enabled` in `settings.json` (enabled by default and
disabled on the lock-screen overlay).

Display simplification is separate from the trace given to algorithms. The
feedback path is redrawn at most every `GESTURE_FEEDBACK_FRAME_DELAY_MS`,
simplified for display with `GESTURE_FEEDBACK_SAMPLE_DISTANCE_FACTOR`, and
cleared after `GESTURE_FEEDBACK_CLEAR_DELAY_MS`.

## Automatic Spacing And Capitalisation

`GestureTypingController.auto_space_pending` inserts a space before the next
successful gesture after a previous gesture commit. Any normal key emission
clears it via `note_non_gesture_key()`. Replacing a committed alternative does
not change it.

If Shift is active when committing, `apply_word_case()` capitalises the first
letter. Full uppercase gesture entry is not supported.

## Memory And CPU Characteristics

- Pointer motion does `O(1)` work per event: append a sample and schedule visual
  feedback.
- Layout snapshots are built only after geometry invalidation, once per next
  need.
- Decoding runs once per completed swipe with only the active algorithm; no
  feature extraction is performed for unused algorithms.
- Shape Match resamples to a fixed point count, so decoding cost does not grow
  directly with raw motion-event count.
- Reset and close clear indexes, route caches and layout caches. Dictionary
  caching remains owned by the shared dictionary service.

## Tuning Knobs

Controller and overlay constants live at the top of
[viboard/gesture.py](./viboard/gesture.py):

- `GESTURE_FEEDBACK_CLEAR_DELAY_MS`
- `GESTURE_FEEDBACK_FRAME_DELAY_MS`
- `GESTURE_FEEDBACK_SAMPLE_DISTANCE_FACTOR`

Shape Match constants live at the top of
[viboard/gesture_algorithms/shape_match.py](./viboard/gesture_algorithms/shape_match.py):

- `GESTURE_NEAREST_KEY_COUNT`
- `GESTURE_SAMPLE_POINTS`
- `GESTURE_MIN_PATH_KEYS`
- `GESTURE_MIN_PATH_DISTANCE_FACTOR`
- `GESTURE_POINT_SAMPLE_STEP_FACTOR`

Contour Match constants live at the top of
[viboard/gesture_algorithms/contour_match.py](./viboard/gesture_algorithms/contour_match.py):

- `GESTURE_NEAREST_KEY_COUNT`
- `GESTURE_SAMPLE_POINTS`
- `GESTURE_MIN_PATH_KEYS`
- `GESTURE_MIN_PATH_DISTANCE_FACTOR`
- `GESTURE_POINT_SAMPLE_STEP_FACTOR`
- `GESTURE_PATH_LENGTH_MIN_RATIO`
- `GESTURE_PATH_LENGTH_MAX_RATIO`
- `GESTURE_LOCATION_WEIGHT`
- `GESTURE_SHAPE_WEIGHT`
- `GESTURE_ENDPOINT_WEIGHT`
- `GESTURE_SUBSEQUENCE_WEIGHT`
- `GESTURE_ENDPOINT_SAMPLE_WEIGHT`
- `GESTURE_CORNER_SAMPLE_WEIGHT`

The controller-level gesture start threshold comes from
`GESTURE_START_MIN_DISTANCE` and `GESTURE_START_DISTANCE_FACTOR` in
[viboard/ui/window.py](./viboard/ui/window.py).

## Adding A New Algorithm

1. Create one module under `viboard/gesture_algorithms/` containing one class
   implementing `decode`, `reset` and `close`.
2. Add a `GestureAlgorithmSpec` entry to the metadata tuple in
   `viboard/gesture_algorithms/__init__.py`.
3. Derive everything algorithm-specific from `GestureRequest`: raw trace,
   layout geometry and lexicon. Do not call dictionary loading methods.
4. Keep expensive derived data in instance caches keyed by layout/lexicon
   identity, and release it in `reset()`/`close()`.
5. Test with synthetic layouts and word lists in addition to the default
   keyboard.

No controller changes are needed to add the implementation.

## Current Limitations

- Both built-in algorithms still use geometric template matching without word
  frequency, context or personalisation.
- Timestamps are captured but neither Shape Match nor Contour Match uses
  velocity yet.
- Only alphabetic keys (including accented letters from the active layout)
  plus apostrophe and hyphen can start a gesture.
- One gesture produces one word; cross-word swiping is not supported.
- Dictionary coverage depends on installed Hunspell dictionaries.
