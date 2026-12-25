# Viboard GNOME Shell extension

In GNOME's Extensions app this extension is listed as **Viboard GNOME Shell
Integration**, so it is not confused with Viboard itself. It is the GNOME Shell
side of Viboard's desktop integration. It is installed and enabled
automatically by Viboard's **Settings → System → Desktop support** action (or
by the first launch, like the KDE KWin rule), using the per-user extension
directory:

```text
~/.local/share/gnome-shell/extensions/viboard@matthew11.github.io/
```

The first installation or an extension update needs one logout/login on GNOME
Wayland so the Shell loads the new files.

The extension exposes a versioned session-bus service:

- bus name: `io.github.matthew11.Viboard.Shell`
- object path: `/io/github/matthew11/Viboard/Shell`
- interface: `io.github.matthew11.Viboard.Shell1`
- methods:
  - `GetState() -> (state_json)`
  - `GetMonitors() -> (monitors_json)`
  - `GetActiveMonitor() -> (connector)`
  - `SetDocked(edge, height, connector) -> (ok, info)`
  - `ClearDocked() -> (ok, info)`
  - `SetKeyboardVisible(visible) -> (ok, info)`
  - `SetIndicatorVisible(visible) -> (ok, info)`
  - `ShowResizeGuide(edge, target_height, connector) -> (ok, info)`
  - `HideResizeGuide() -> (ok, info)`
- signals: `FocusChanged(active)`, `MonitorsChanged`,
  `ActiveMonitorChanged(connector)`, `ScreenKeyboardChanged(visible)`

The extension advertises the `focus_reporting`, `window_management`,
`panel_docking`, `keyboard_visibility_sync` and `shell_indicator`
capabilities.

Phase 2 focus reporting combines Shell stage text focus, `IBusManager`
focus-in/out and `Main.inputMethod` text-input activity inside the Shell.
Focus-loss transitions are briefly debounced (120 ms) to avoid hiding the
keyboard during transient focus-out/focus-in pairs when a window or field is
focused; transitions that belong to Viboard's own windows, dialogs and
window move/resize grabs (plus a short post-grab settle period) are ignored.

Phase 3 window management tracks Viboard's keyboard windows (identified by the
`viboard-keyboard` / `viboard-lockscreen` window role or the Viboard
application id plus title) and:

- calls `Meta.Window.hide_from_window_list()` so the keyboard stays out of
  task switchers and Ubuntu's dock/taskbar (`skip_taskbar` becomes true),
- clears `Meta.Window`'s `demands-attention` state whenever it is set, so GNOME
  does not show the “Viboard is ready” window-attention notification,
- keeps the keyboard above other windows and on all workspaces.

Phase 4 docked panels are implemented in the extension:

- `SetDocked` positions the keyboard window on the top or bottom edge of the
  requested monitor connector; the window uses the `DOCK` type hint and the
  extension calls `move_resize_frame`, so CSD shadow offsets cannot shift it
  away from the edge. When the app owns a backend that manages geometry, it
  avoids sending a competing client-side height-only resize before
  `SetDocked`, so shrinking stays anchored to the selected edge.
- a `St.Widget` chrome actor added with `affectsStruts: true` reserves the
  panel area from the monitor's work area. The strut is released when
  `SetKeyboardVisible(false)` hides the keyboard and restored on the next
  visible map.
- the panel window is placed against the base work area (excluding the
  extension's own strut) to avoid a resize feedback loop, and the base
  shell offsets are recomputed on monitor changes.
- `GetMonitors` reports connector, label, geometry, primary/built-in flags and
  the base work area; monitor changes and active-monitor changes are emitted as
  D-Bus signals for the “built-in / active / last used” policies.
- `ShowResizeGuide` / `HideResizeGuide` drive a thin Shell-owned `St.DrawingArea`
  overlay at the projected panel edge while dragging the resize handle.

Phase 5 (extension `version: 10`; built-in OSK replacement deferred) keeps the
keyboard reachable and clickable above the GNOME Overview / application grid,
adds the optional Quick Settings indicator and syncs with GNOME's built-in
screen keyboard:

- `Main.overview` `showing` / `shown` temporarily reparent the keyboard window
  actor from `global.window_group` to `Main.layoutManager.uiGroup` directly
  above `Main.layoutManager.overviewGroup`, so it stays visible while the app
  grid is open (where `global.window_group` is hidden by GNOME Shell);
- once the Overview is settled, the extension temporarily releases the
  Overview's modal input grab (`Main.popModal`), because GNOME Shell otherwise
  swallows pointer events before they can reach any external window. A tiny
  invisible Shell focus-holder actor keeps Shell keyboard focus routing intact
  while the grab is released, so typing from Viboard still drives the Overview
  search entry;
- if a click on the floating (non-`DOCK`) keyboard window makes Mutter clear
  the Clutter stage key focus via `meta_window_focus()`, the extension detects
  the `notify::key-focus` transition and restores the preserved Shell focus
  (the active search entry or the focus holder), so key presses keep reaching
  the Overview search field;
- `hiding` / `hidden`, `SetKeyboardVisible(false)`, window unmanage and
  extension disable restore the actor to its original position in
  `global.window_group`, and restore the Overview modal grab if the Overview is
  still open.
- the optional GNOME Quick Settings indicator appears while Viboard is running
  and enabled (`gnome_indicator_enabled`, sent through `SetIndicatorVisible`).
  It uses a `SystemIndicator` and `QuickMenuToggle` in Quick Settings: the
  toggle shows/hides Viboard, while its menu offers Settings and Quit. The
  extension calls Viboard's session-bus control interface
  (`io.github.matthew11.Viboard.Control`) and watches its name so the indicator
  disappears when Viboard is not running.
- GNOME built-in screen-keyboard visibility sync: the extension watches
  `Main.keyboard` `visibility-changed` and
  `org.gnome.desktop.a11y.applications screen-keyboard-enabled`, includes
  `screenKeyboard` in `GetState` and emits `ScreenKeyboardChanged(visible)`.
  When the built-in GNOME OSK is visible Viboard hides and suppresses automatic
  show until it closes, avoiding two keyboards at once.
- explicitly replacing GNOME's built-in screen keyboard (changing its GSettings
  and restoring it when disabled) is deferred for now: it should not be
  offered until lock-screen behavior is safely solved, to avoid locking users
  out of their session.

The extension targets GNOME Shell 45–50 and currently declares only the
`user` session mode.

## Known limitations

- **Lock-screen overlay:** not implemented. The extension declares only the
  `user` session mode and intentionally stays out of `unlock-dialog` mode, so
  GNOME's built-in lock-screen keyboard remains the fallback.
- **Built-in screen-keyboard replacement:** explicitly replacing GNOME's
  built-in keyboard (changing its GSettings and restoring it when disabled)
  is deferred until lock-screen behavior is safely solved. Only visibility sync
  is implemented: Viboard hides and pauses automatic show while the built-in
  keyboard is visible.
- **Graphics backend:** Viboard on GNOME Wayland starts through XWayland
  (`GDK_BACKEND=x11`, unless already set) for reliable floating placement and
  the window hints used by the extension. The extension's focus, window
  management, Overview and docking features have been verified with XWayland
  windows; key injection via `uinput` is independent of the GDK backend.
  Native Wayland window placement/window-management integration is not
  implemented or tested yet, and forcing `GDK_BACKEND=wayland` is unsupported.
- **Focus reporting coverage:** the extension combines Shell stage text focus,
  `IBusManager` focus-in/out and `Main.inputMethod` activity. Applications that
  emit none of those signals may still need manual show/hide from the Quick
  Settings indicator, tray or `--toggle`.
- **Window move/resize and focus:** Viboard's own window moves/resizes are
  suppressed via the app's configure guard and this extension's compositor
  grab handling, but transient focus reports from third-party compositor
  features can still depend on the running GNOME version.
- **GNOME version verification:** the extension targets GNOME Shell 45–50 and
  has been verified on GNOME Shell 50.1; older versions should be checked on
  the target system.
- **Workarea-derived docks/panels:** docked Viboard reserves its edge through a
  Shell workarea strut. Other Shell UI that sizes itself from
  `Main.layoutManager.getWorkAreaForMonitor()` reacts to that reduced workarea.
  In particular, Ubuntu Dock / Dash to Dock configured on the left or right
  edge with `extend-height` (extend to screen edges) enabled sets its height to
  the workarea height, so it shrinks or shifts while Viboard is docked. This is
  expected GNOME workarea semantics; the Viboard extension intentionally does
  not patch private geometry of other extensions. Floating Viboard mode (or
  hiding the keyboard) releases the strut and restores the workarea.

## Manual installation

If Viboard is running in a sandbox or you want to install it manually:

```bash
gnome-extensions pack gnome-extension/viboard@matthew11.github.io --force --out-dir /tmp
gnome-extensions install --force /tmp/viboard@matthew11.github.io.shell-extension.zip
gnome-extensions enable viboard@matthew11.github.io
# Log out and back in once on GNOME Wayland so the Shell picks up the new files.
```

The extension targets GNOME Shell 45–50 and currently declares only the
`user` session mode.
