# scripts

This directory contains helper scripts used by viboard installation and integration.

- install-kwin-rule.sh
  - Adds/updates a KWin rule named `viboard` in `kwinrulesrc`.
  - Rule matches viboard's application identity in KWin, keeps viboard above other windows, disables focus, and remembers position.
  - `VIBOARD_RULE_NAME`, `VIBOARD_APP_ID`, and `VIBOARD_RULE_DESCRIPTION` override the defaults for development builds.
  - Triggers `qdbus6 ... reconfigure` or falls back to `qdbus ... reconfigure` when available.

- uninstall-kwin-rule.sh
  - Removes the `viboard` KWin rule from `kwinrulesrc`.
  - `VIBOARD_RULE_NAME` overrides the rule name for development builds.
  - Cleans up empty config state where possible.
  - Triggers `qdbus6 ... reconfigure` or falls back to `qdbus ... reconfigure` when available.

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

- install-dev-desktop.sh
  - Registers a **Viboard (Development)** desktop entry that runs the source tree directly.
  - Compiles `dev/viboard-dev-launcher.c` and uses a separate desktop/Wayland app ID, so it coexists with a normal installation.
  - Installs a `viboard-dev` KWin rule and optionally selects the entry as the Plasma Wayland input method.
  - `--no-set-default` leaves the input method unchanged; `--uninstall` removes the development entry, launcher, icon, and KWin rule.
