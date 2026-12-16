# Flatpak packaging

This directory is groundwork for distributing Viboard as a Flatpak. The
manifest lives at the repository root:

```text
io.github.matthew11.viboard.yml
```

## Included AppStream metadata

The repository contains `io.github.matthew11.viboard.metainfo.xml` and
installs it to `/usr/share/metainfo` together with the PNG icons under
`/usr/share/icons/hicolor/<size>x<size>/apps/`. The installed sizes are
16, 24, 32, 48, 64, 128, 256 and 512 pixels; the scalable SVG and the
symbolic tray icon are installed as well.

## Building locally

A Flatpak build requires `flatpak-builder` and the GNOME SDK/runtime:

```bash
flatpak install flathub org.gnome.Sdk//50 org.gnome.Platform//50
flatpak-builder --repo=flatpak-repo --force-clean flatpak-build \
  io.github.matthew11.viboard.yml
flatpak build-bundle flatpak-repo viboard.flatpak io.github.matthew11.viboard
flatpak install --user viboard.flatpak
```

The manifest currently uses the source checkout directly (`type: dir`,
`path: .`), which is convenient for local testing. Before submitting to
Flathub, replace it with a pinned Git or archive source.

## Packaging notes and open items

- **Runtime:** `org.gnome.Platform//50` is used because it already provides
  Python 3, PyGObject, GTK 3, XKB data and the Hunspell dictionaries. The two
  missing dependencies, `python-uinput` and `gtk-layer-shell`, are bundled as
  modules.
- **uinput:** Viboard creates a virtual keyboard device through `/dev/uinput`.
  Flatpak has no narrower permission for this than `--device=all`, which will
  need an explanation during Flathub review.
- **KDE integration:** the manifest allows D-Bus access to KWin, the keyboard
  layout service, the screen saver and the StatusNotifier watcher.
- **StatusNotifierItem:** the tray item asks the session bus for
  `org.freedesktop.StatusNotifierItem-<pid>-1`. Inside Flatpak the application
  PID is normally 2, hence `--own-name=org.freedesktop.StatusNotifierItem-2-1`.
  This should be verified in a real sandbox build; a more robust solution
  would be to register through the unique connection name or libappindicator.
- **KWin window rule:** Viboard detects Flatpak/Snap sandboxes and does not
  write the sandbox-private `kwinrulesrc`. On the first launch it shows a
  dismissible warning strip, and **Settings → System → Window Rules** offers
  **Export Window Rule…** to save a `.kwinrule` file for import in Plasma's
  Window Rules settings.
- **Scope:** the Flatpak build targets KDE Plasma Wayland, matching Viboard's
  current supported scope.

The manifest and metadata have not yet been built in a Flatpak sandbox; test
them on a Plasma system before publishing.
