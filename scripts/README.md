# scripts

This directory contains helper scripts used by viboard installation and integration.

- uninstall-kwin-rule.sh
  - Removes the `viboard` KWin rule from `kwinrulesrc`.
  - `VIBOARD_RULE_NAME` overrides the rule name for development builds.
  - Cleans up empty config state where possible.
  - Triggers `qdbus6 ... reconfigure` or falls back to `qdbus ... reconfigure` when available.
  - Note: installing/repairing the rule is done natively by the application
    (see `viboard/platform/desktop_kde.py`), so there is no install-kwin-rule.sh.

- setup-uinput.sh
  - Prepares the uinput environment.
  - Must run as root.
  - Loads `uinput` module if needed.
  - For system scope, writes `/etc/modules-load.d/uinput.conf` for boot persistence.
  - For source/local system installs, installs `/etc/udev/rules.d/70-viboard-uinput.rules` so desktop users can access `/dev/uinput`.
  - The Debian package instead ships the rule in `/usr/lib/udev/rules.d/` and a modules-load configuration in `/usr/lib/modules-load.d/`, activated by its `postinst`.
  - Verifies `/dev/uinput` accessibility.

- gnome-probe.sh
  - Installs, enables, inspects and removes the phase 0 diagnostic GNOME
    extension from `dev/gnome-probe/`.
  - Supports `install`, `uninstall`, `enable`, `disable`, `info`, `state`,
    `log`, `log-path`, `strut [edge] [height]` and `unstrut`.
  - The extension logs JSON lines to `$XDG_RUNTIME_DIR/viboard-gnome-probe.log`
    and exposes `io.github.matthew11.ViboardProbe` on the session bus.
  - A logout/login is usually required on GNOME Wayland before a newly
    installed extension becomes available.

- meson-post-install.sh
  - Meson post-install hook entrypoint.
  - Refreshes the desktop database for the Meson install destination.
  - Runs `setup-uinput.sh` (root installs), then refreshes the KDE Plasma cache when in a KDE/Plasma session.
  - Skips mutating behavior when `DESTDIR` is set.

- meson-uninstall.sh
  - Meson uninstall helper used by `uninstall-local` target.
  - Runs uninstall integration scripts, removes installed viboard modules, subpackages and data, refreshes the desktop database, and prunes empty directories.

- meson-install.sh
  - Convenience helper for local development installs.
  - Handles `meson setup`, `meson compile`, and `meson install` with options for build dir, prefix, and sudo.

- capture-screenshots.py
  - Renders the images in `screenshots/` with real GTK widgets inside
    `Gtk.OffscreenWindow`s, so it never captures the user's desktop.
  - Requires GTK 3, PyGObject, Pillow (`python3-pil`) and a display where GTK
    can initialise; the windows themselves are never mapped. The Hungarian
    sample layouts are generated from the system XKB data, so `xkb-data` /
    `xkeyboard-config` and `python3-uinput` are needed as well.
  - `--list` shows the scenarios; repeat `--only NAME` to render a subset.
  - `--output-dir DIR` renders into another directory for review without
    overwriting `screenshots/`.
  - Hardware integration (uinput, tray, focus detection) is stubbed like in the
    GUI test suite.

- build-deb-container.sh
  - Builds the `.deb` package locally inside a disposable Docker or Podman
    container, without installing build dependencies on the host.
  - The source checkout is mounted read-only and copied into a temporary
    directory inside the container; only `.deb`, `.changes` and `.buildinfo`
    artifacts are written to `build-deb/` on the host.
  - The builder image installs the `Build-Depends` from `debian/control` via
    `mk-build-deps`, so it stays aligned with the packaging metadata.
  - Requires Docker or Podman (`CONTAINER_RUNTIME` overrides auto-detection);
    `--output`, `--base-image` and `--image` customize the build.

- install-dev-desktop.sh
  - Registers a **Viboard (Development)** desktop entry that runs the source tree directly.
  - Compiles `dev/viboard-dev-launcher.c` and uses a separate desktop/Wayland app ID, so it coexists with a normal installation.
  - Installs a `viboard-dev` KWin rule and optionally selects the entry as the Plasma Wayland input method.
  - `--no-set-default` leaves the input method unchanged; `--uninstall` removes the development entry, launcher, icon, and KWin rule.
