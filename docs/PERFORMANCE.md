# Startup performance

This document records the startup-performance work done on Viboard and the
measured results. The goal was to reduce the time between launching the app and
the keyboard becoming visible, and to remove UI stalls during and after startup.

## Results

Measured on a KDE Plasma / Wayland session, from process start until the
compositor maps the window (`map-event`), as the median of several runs:

| Metric | Before | After |
| --- | ---: | ---: |
| Time to keyboard visible | ~1600 ms | **~530 ms** |
| `present()` → compositor map | ~1040 ms | **~78 ms** |
| `install_kwin_rule_if_needed()` | ~76 ms | **~1 ms** |

Overall the keyboard now appears roughly **65% faster** (~1.07 s saved), with no
startup stall and no periodic stall while typing.

### Phase breakdown (representative run)

| Phase | Before | After |
| --- | ---: | ---: |
| `import gi` / Gtk (PyGObject) | 129 ms | 166 ms |
| `import viboard` package | +21 ms | +25 ms |
| KWin rule handling | +76 ms | +1 ms |
| Window construction | +106 ms | +105 ms |
| `present()` returned | +194 ms | +175 ms |
| `present()` → `MAPPED` (hidden stall) | +1038 ms | +78 ms |
| **Total to visible** | **1565 ms** | **551 ms** |

The interpreter and GTK import cost (~150 ms) is largely fixed and out of scope
here; the large win was the hidden stall after `present()`.

## What changed

### 1. Hunspell dictionary loaded on a background thread
`viboard/suggestions.py`, `viboard/window.py`

The spell-check dictionary (`~300 ms` for `hu_HU`, ~89k words) used to be parsed
synchronously on the main thread the first time suggestions were updated, which
happened during startup. Loading now runs on a daemon thread
(`HunspellSuggestionEngine.start_loading()`), and `ensure_loaded()` acts as the
synchronization point: any caller that needs the words right away (for example a
user who types before loading finishes) blocks there instead of racing the loader.

### 2. Cached tray-icon D-Bus properties
`viboard/window.py`

`StatusNotifierTrayIcon.on_get_property` rebuilt the icon `GLib.Variant`
(`a(iiay)`) on **every** property read. Building that variant in the PyGObject
override costs tens of milliseconds per call (32 ms at 32×32, up to 129 ms at
64×64), and the tray host reads several properties during startup. The pixel
data and the full (static) property set are now built once and cached.

### 3. Event-driven language detection with an async fallback
`viboard/app.py`, `viboard/window.py`

Language detection used to run a blocking ~325 ms D-Bus query every 2 seconds.
Now:

- KDE: the `org.kde.keyboard` `layoutChanged` signal is used, but only when the
  service actually owns its bus name (`NameHasOwner`), since `signal_subscribe`
  succeeds even for absent services.
- GNOME: a `Gio.Settings` `changed::mru-sources` listener is used in GNOME
  sessions.
- The periodic poll only starts when no reliable change signal is available, and
  detection itself is fully asynchronous (`DBusConnection.call`), so it never
  blocks the UI.

### 4. Native Python KWin rule handling
`viboard/desktop_kde.py`, `scripts/*`, `meson.build`

The startup path no longer shells out to `bash` + embedded `python3` scripts +
`qdbus`. The rule is read/written with `configparser` directly and KWin is asked
to reload over D-Bus with Gio. The rule is only written when it is missing, so
the user's own edits are never overwritten. A **Settings → "Install / Repair
Window Rule"** button (when supported by the desktop) lets the user reinstall it on demand.

`scripts/install-kwin-rule.sh` was removed; the cleanup script
(`uninstall-kwin-rule.sh`) is kept.

## How these numbers were measured

Measurements were taken with a temporary, source-free instrumented runner that
imported the real `ViboardApplication`, wrapped the relevant methods with
`time.perf_counter()`, connected to the window's `map-event`, and quit as soon
as the window was mapped. The before/after comparison used a `git worktree` of
the base commit so both versions ran in the same session.

## Possible future work

- Import cost: `gi.repository.Gdk` and friends are a fixed ~150 ms; lazy
  imports of rarely used modules could shave a little.
- The KDE rule installer still runs at package-install time
  (`scripts/meson-post-install.sh`); this is not on the hot path.
