# scripts

This directory contains helper scripts used by viboard installation and integration.

- uninstall-kwin-rule.sh
  - Removes the `viboard` KWin rule from `kwinrulesrc`.
  - `VIBOARD_RULE_NAME` overrides the rule name for development builds.
  - Cleans up empty config state where possible.
  - Triggers `qdbus6 ... reconfigure` or falls back to `qdbus ... reconfigure` when available.
  - Note: installing/repairing the rule is done natively by the application
    (see `viboard/environment.py`), so there is no install-kwin-rule.sh.

- setup-uinput.sh
  - Prepares the uinput environment.
  - Must run as root.
  - Loads `uinput` module if needed.
  - For system scope, writes `/etc/modules-load.d/uinput.conf` for boot persistence.
  - For system scope, installs `/etc/udev/rules.d/70-viboard-uinput.rules` so desktop users can access `/dev/uinput`.
  - Verifies `/dev/uinput` accessibility.

- meson-post-install.sh
  - Meson post-install hook entrypoint.
  - Refreshes the desktop database for the Meson install destination.
  - Runs `setup-uinput.sh` (root installs), then KDE/Plasma integration helpers when in KDE/Plasma session.
  - Skips mutating behavior when `DESTDIR` is set.

- meson-uninstall.sh
  - Meson uninstall helper used by `uninstall-local` target.
  - Runs uninstall integration scripts, removes installed viboard files, refreshes the desktop database, and prunes empty directories.

- meson-install.sh
  - Convenience helper for local development installs.
  - Handles `meson setup`, `meson compile`, and `meson install` with options for build dir, prefix, and sudo.

- capture-screenshots.py
  - Renders the images in `screenshots/` with real GTK widgets inside
    `Gtk.OffscreenWindow`s, so it never captures the user's desktop.
  - Requires GTK 3, PyGObject, Pillow (`python3-pil`) and a display where GTK
    can initialise; the windows themselves are never mapped.
  - `--list` shows the scenarios; repeat `--only NAME` to render a subset.
  - Hardware integration (uinput, tray, focus detection) is stubbed like in the
    GUI test suite.

- install-dev-desktop.sh
  - Registers a **Viboard (Development)** desktop entry that runs the source tree directly.
  - Compiles `dev/viboard-dev-launcher.c` and uses a separate desktop/Wayland app ID, so it coexists with a normal installation.
  - Installs a `viboard-dev` KWin rule and optionally selects the entry as the Plasma Wayland input method.
  - `--no-set-default` leaves the input method unchanged; `--uninstall` removes the development entry, launcher, icon, and KWin rule.
