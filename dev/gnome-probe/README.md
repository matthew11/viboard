# Viboard GNOME probe extension (phase 0)

Diagnostic extension used while investigating the GNOME Shell integration
described in [`dev-private/gnome-integration-plan.md`](../../dev-private/gnome-integration-plan.md).

It logs focus, window, monitor, session-mode and strut observations as JSON
lines to `$XDG_RUNTIME_DIR/viboard-gnome-probe.log` (fallback:
`/tmp/viboard-gnome-probe-<user>.log`), and exposes a small diagnostic D-Bus
interface:

- bus name: `io.github.matthew11.ViboardProbe`
- object path: `/io/github/matthew11/ViboardProbe`
- interface: `io.github.matthew11.ViboardProbe`

The extension is diagnostic only. It declares both `user` and `unlock-dialog`
session modes so it can record whether it stays loaded while the screen is
locked, and its manual test methods refuse to run in `unlock-dialog` mode.

## Install and enable

GNOME Shell normally discovers new extensions at session start, so a logout /
login is usually required after installing it for the first time.

```bash
# Package and install the extension into ~/.local/share/gnome-shell/extensions/
gnome-extensions pack dev/gnome-probe --force --out-dir /tmp
gnome-extensions install --force /tmp/viboard-probe@matthew11.github.io.shell-extension.zip
gnome-extensions enable viboard-probe@matthew11.github.io

# After logout/login verify:
gnome-extensions info viboard-probe@matthew11.github.io
```

There is also a convenience wrapper:

```bash
bash scripts/gnome-probe.sh install
bash scripts/gnome-probe.sh state
bash scripts/gnome-probe.sh log
```

Remove it after the investigation:

```bash
gnome-extensions disable viboard-probe@matthew11.github.io
gnome-extensions uninstall viboard-probe@matthew11.github.io
```

## Log and state inspection

```bash
# Follow the JSON-lines log
tail -f "${XDG_RUNTIME_DIR:-/tmp}/viboard-gnome-probe.log"

# Snapshot current state through D-Bus
gdbus call --session \
  --dest io.github.matthew11.ViboardProbe \
  --object-path /io/github/matthew11/ViboardProbe \
  --method io.github.matthew11.ViboardProbe.GetState
```

## Manual D-Bus tests

Structures of the work area (the result appears in the log after ~250 ms and
in the next `GetState` call):

```bash
gdbus call --session \
  --dest io.github.matthew11.ViboardProbe \
  --object-path /io/github/matthew11/ViboardProbe \
  --method io.github.matthew11.ViboardProbe.TestStrut bottom 300
gdbus call --session \
  --dest io.github.matthew11.ViboardProbe \
  --object-path /io/github/matthew11/ViboardProbe \
  --method io.github.matthew11.ViboardProbe.RemoveTestStrut
```

Window action tests (`MATCH` is a case-insensitive substring of wm_class,
instance, GTK application id or title; use a throwaway window):

```bash
gdbus call --session \
  --dest io.github.matthew11.ViboardProbe \
  --object-path /io/github/matthew11/ViboardProbe \
  --method io.github.matthew11.ViboardProbe.MoveWindow \
  'xterm' 100 100 640 400
gdbus call --session \
  --dest io.github.matthew11.ViboardProbe \
  --object-path /io/github/matthew11/ViboardProbe \
  --method io.github.matthew11.ViboardProbe.SetWindowAbove 'xterm' true
gdbus call --session \
  --dest io.github.matthew11.ViboardProbe \
  --object-path /io/github/matthew11/ViboardProbe \
  --method io.github.matthew11.ViboardProbe.StickWindow 'xterm' true
```

Temporary Shell text-field focus test (an `St.Entry` appears at the top-left for
~1.8 seconds and grabs key focus):

```bash
gdbus call --session \
  --dest io.github.matthew11.ViboardProbe \
  --object-path /io/github/matthew11/ViboardProbe \
  --method io.github.matthew11.ViboardProbe.TestShellEntry
```

Lock-screen probing (run on a live session when it is safe to lock the screen;
the extension stays loaded if `unlock-dialog` session mode works):

```bash
gdbus call --session --dest org.gnome.ScreenSaver \
  --object-path /org/gnome/ScreenSaver \
  --method org.gnome.ScreenSaver.Lock
```

## Investigation matrix

The phase 0 results measured in an isolated headless GNOME Shell 50.1 session
and in the live Ubuntu Wayland session are recorded in
[`dev-private/gnome-integration-plan.md`](../../dev-private/gnome-integration-plan.md).

Verified in the live session:

- [x] focus events for GTK3 Wayland, GTK3 XWayland, GNOME Terminal and
      Electron/OpenCode text fields (`IBusManager` focus-in/out and/or
      `Main.inputMethod` text-input events; debounce still needed)
- [x] non-text window / entry-to-button focus loss (`ibus.focus-out` without a
      following `focus-in`)
- [x] real monitor connector names, geometry and work areas (`DP-1`, `eDP-1`)
- [x] actual Viboard source-run window identity (`wm_class_instance` =
      `io.github.matthew11.viboard`, title `Viboard`, `window_type` DIALOG) and
      `MoveWindow` / `SetWindowAbove` on it
- [x] strut work-area change and restore on the live multi-monitor desktop
- [x] lock/unlock session-mode transition and D-Bus availability while locked
      (noting a rapid enable/disable cycle alongside a `gjsosk` extension error)

Still open:

- [ ] apps that do not use IBus (for example Firefox/Chromium) on Wayland and
      XWayland
- [ ] settings-dialog identity and a stable Viboard window marker
- [ ] fresh extension install/enable without logout
- [ ] lock-screen overlay stacking/input feasibility (currently considered
      high risk; `global.window_group` is hidden while locked)
