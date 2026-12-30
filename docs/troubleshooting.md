# Troubleshooting

This page collects non-`uinput` troubleshooting pointers. For input backend,
kernel module and `/dev/uinput` permission problems, see the dedicated
[uinput troubleshooting guide](../uinput.md).

## Input does not work

If Viboard opens but pressing keys does not type anything, the `uinput`
backend could not open `/dev/uinput`. Viboard shows a non-dismissible warning
bar above the keys with the reason and the fix; the same reason is logged to
the terminal as `WARNING: Cannot open /dev/uinput (...)`. Run
`VIBOARD_LOG_LEVEL=DEBUG viboard` for detailed desktop-integration logs.

Follow the [uinput troubleshooting guide](../uinput.md) for:

- installing or reinstalling the `python3-uinput` module,
- loading the `uinput` kernel module (and enabling it at boot),
- checking `/dev/uinput` permissions and udev rules,
- adding your user to the `input` group,
- running `scripts/setup-uinput.sh`.

## Layout problems

If the layout is listed but the keyboard area shows a load error, the JSON is
invalid or failed validation; the error and file path are shown in the
keyboard area. See [layouts.md](layouts.md#13-validation-rules-and-troubleshooting)
for the schema rules and common layout problems.

## Desktop integration

For KDE Plasma integration (KWin window rules, lock-screen overlay, automatic
show/hide) and GNOME integration (bundled Shell extension, focus reporting,
docked panel, Overview/app-grid input, Quick Settings indicator and built-in
OSK sync), see the relevant sections in the [README](../README.md),
[configuration.md](configuration.md), the
[extension README](../gnome-extension/viboard@matthew11.github.io/README.md)
and [layouts.md](layouts.md).

### GNOME Shell integration

- **Extension not active / changed version:** install or update it with
  **Settings → System → Desktop support**, then log out and back in once on
  GNOME Wayland so GNOME Shell loads the new files. **Desktop support** shows
  the active, update-required or restart-required status.
- **Keyboard does not show on text focus:** focus reporting depends on GNOME
  Shell stage text focus, `IBusManager` focus-in/out or `Main.inputMethod`
  activity. Some applications do not emit any of those signals; show Viboard
  manually from the GNOME Quick Settings indicator, tray or `--toggle`.
- **Keyboard hides while using GNOME's built-in screen keyboard:** this is
  intentional visibility sync that avoids showing two keyboards. Explicitly
  replacing GNOME's built-in keyboard is deferred until lock-screen safety is
  solved. Viboard's own floating-window moves/resizes are ignored during focus
  handling.
- **Docked Viboard shrinks or shifts other Shell panels:** docked mode reserves
  space with a Shell workarea strut; extensions that size from the workarea
  (for example Ubuntu Dock / Dash to Dock with `extend-height`) may react.
  This is standard GNOME workarea behavior; switch to floating mode or hide
  Viboard to release the strut.
- **GNOME lock screen:** Viboard has no GNOME lock-screen overlay and stays out
  of `unlock-dialog` session mode; use GNOME's built-in lock-screen keyboard.
- **GNOME Wayland display:** Viboard starts through XWayland (`GDK_BACKEND=x11`, unless already set) for reliable floating placement, saved-position restore and extension window hints. Key injection uses `uinput` independently; native Wayland window placement/window-management integration is not implemented or tested, forcing `GDK_BACKEND=wayland` is unsupported, and the current default requires XWayland.
- **GNOME X11:** uses the EWMH docked-panel fallback when the extension is not
  active and has no lock-screen overlay; when enabled, the extension can also
  provide focus/window-list cleanup and Shell-side docking.

On X11, translucent windows require a running compositing manager such as
`picom` or `xcompmgr`. Docked-panel workspace reservation uses EWMH struts and
is window-manager dependent; some window managers do not honor partial struts
on secondary monitors or on every screen edge.
