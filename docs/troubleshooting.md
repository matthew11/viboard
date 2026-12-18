# Troubleshooting

This page collects non-`uinput` troubleshooting pointers. For input backend,
kernel module and `/dev/uinput` permission problems, see the dedicated
[uinput troubleshooting guide](../uinput.md).

## Input does not work

If Viboard opens but pressing keys does not type anything, the `uinput`
backend could not open `/dev/uinput`. Viboard shows a non-dismissible warning
bar above the keys with the reason and the fix; the same reason is printed to
the terminal as `Warning: Cannot open /dev/uinput (...)`.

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

## KDE Plasma integration

For KWin window rules, lock-screen overlay, automatic show/hide and docked
panel behavior, see the relevant sections in the
[README](../README.md) and [configuration.md](configuration.md).
