# <img src="io.github.matthew11.viboard.svg" align="left" width="100" height="100">  <br> viboard
*A vibe-coded fork of vboard: a virtual keyboard for GNU/Linux with full KDE Plasma Wayland integration, partial KDE Plasma X11/GNOME/X11 support, and Ctrl, Alt, Tab and Super (Meta/Win) keys.*

*Current scope: KDE Plasma Wayland has full desktop integration. KDE Plasma X11, GNOME and generic X11 sessions have partial support: automatic XKB layout detection, XKB configuration and EWMH docked panel. Focus reporting, lock-screen overlay and desktop-specific window rules remain KDE Plasma Wayland (or KDE Plasma) features.*

Viboard keeps the spirit of the original vboard project while following its own design decisions. It is an independent project and is not affiliated with or maintained by the original vboard maintainers.

It supports many themes, as you can see below:

<img src="screenshots/viboard-main-onboard.png" width="760">

<img src="screenshots/viboard-themes.gif" width="760">

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Screenshots](#screenshots)
- [Project status](#project-status)
- [Support and maturity](#support-and-maturity)
- [Installation](#installation)
  - [Install from the Debian package (Debian/Ubuntu)](#install-from-the-debian-package-debianubuntu)
  - [Build and install from source](#build-and-install-from-source)
    - [1. Install dependencies](#1-install-dependencies)
    - [2. Prepare uinput (required)](#2-prepare-uinput-required)
    - [3. Build and install with Meson](#3-build-and-install-with-meson)
    - [4. Uninstall](#4-uninstall)
  - [KDE Plasma: enable viboard as the default on-screen keyboard](#kde-plasma-enable-viboard-as-the-default-on-screen-keyboard)
  - [Automatic show and hide on text focus](#automatic-show-and-hide-on-text-focus)
- [Usage](#usage)
  - [Interface Controls](#interface-controls)
- [Settings](#settings)
- [Customizing Keyboard Layout](#customizing-keyboard-layout)
- [Development](#development)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Credits](#credits)
- [License](#license)

## Overview
Viboard is a lightweight, customizable virtual keyboard designed for Linux desktop systems. KDE Plasma Wayland has full desktop integration; KDE Plasma X11, GNOME and generic X11 sessions have partial support (layout detection, XKB configuration and EWMH docking), while desktop-specific extras such as focus-driven visibility and lock-screen overlay are not available there. It provides a full on-screen keyboard with modifier keys such as Ctrl, Alt, and Super (Meta/Win), which makes it especially useful for:

- Touchscreen devices without physical keyboards
- Systems with malfunctioning physical keyboards
- Accessibility needs
- Kiosk applications

The keyboard supports customizable colors, opacity settings, and can be easily modified to support different layouts.

## Features
- **Customizable appearance**: Change background color, opacity and keyboard font
- **Persistent settings**: Configuration is saved between sessions
- **Modifier key support**: Provide Ctrl, Alt, Tab and Super (Meta/Win) keys
- **Configurable modifier gestures**: Single click, double click and long press can each apply one key, lock, turn off, or open the modifier options panel
- **Desktop compatibility**: Full native integration on KDE Plasma Wayland; partial support on KDE Plasma X11, GNOME and generic X11 sessions (automatic layout detection, XKB configuration and EWMH docking)
- **Docked panel mode**: On KDE Plasma Wayland and X11 sessions, dock the keyboard to the top or bottom edge so it reserves workspace like a system panel (layer-shell on Wayland, EWMH struts on X11; X11 workarea support depends on the window manager)
- **Hold for repetitive key presses**: Keep holding a key to repeat it; repeat can be disabled and its interval tuned in Settings
- **Word suggestions**: Offers completions from an installed Hunspell dictionary while you type with viboard
- **Gesture typing**: Swipe across letter keys and viboard will decode the path into a word
- **Automatic XKB layout import**: Only a compact English ANSI 104 fallback is bundled; any other language is generated compact from the system XKB layout, with full, full + numpad and mini variants available from Settings using ANSI 104 or ISO 105 physical arrangement (ISO 105 default)
- **Compact interface**: Headerbar with minimal controls to save screen space
- **Optional tray icon**: Adds quick show/hide access while viboard keeps running in the background; the icon can be hidden in Settings without changing the window-close behavior
- **uinput input backend**: Injects keys through Linux `uinput`; any key supported by `uinput` can be placed on the keyboard through a layout file
- **KDE Plasma lock-screen support**: On Plasma Wayland, viboard can appear above the lock screen (active session only, not SDDM)

Implementation notes for gesture typing are documented in [GESTURE_TYPING.md](./GESTURE_TYPING.md).

## Screenshots

The screenshots are rendered off-screen by
[`scripts/capture-screenshots.py`](./scripts/capture-screenshots.py), so they
show only Viboard and never capture the rest of the desktop.

| Floating keyboard | Themed floating keyboard |
|:---:|:---:|
| <img src="screenshots/viboard-main-onboard.png" width="420"> | <img src="screenshots/viboard-main-lavender.png" width="420"> |
| Default Onboard Droid Theme with header controls and Hunspell suggestions | Lavender theme, compact layout and the theme selector |

| Character alternatives | Modifier options |
|:---:|:---:|
| <img src="screenshots/viboard-alternatives.png" width="420"> | <img src="screenshots/viboard-modifier-options.png" width="420"> |
| Long-press a key to pick an accented character | Configure what a single click, double click and long press do |

| Compact layout with a hidden row | Docked panel mode |
|:---:|:---:|
| <img src="screenshots/viboard-compact-rows.png" width="420"> | <img src="screenshots/viboard-docked.png" width="420"> |
| The generated compact layout with its number row hidden; Backspace takes over the freed number-row key | The keyboard docked to the bottom edge, reserving workspace like a panel |

| Lock-screen keyboard | Built-in themes |
|:---:|:---:|
| <img src="screenshots/viboard-lockscreen.png" width="420"> | <img src="screenshots/viboard-themes.png" width="420"> |
| The borderless keyboard shown above the Plasma lock screen | Onboard Droid Theme, Black, Slate, Blue, Lavender and White, with more colour presets |

Generated XKB layout styles (Hungarian, ISO 105):

| Mini | Compact |
|:---:|:---:|
| <img src="screenshots/viboard-layout-mini.png" width="420"> | <img src="screenshots/viboard-layout-compact.png" width="420"> |
| Generated mini layout with hidden number row and rare punctuation | Generated compact layout with the full number row |

| Full | Full + Numpad |
|:---:|:---:|
| <img src="screenshots/viboard-layout-full.png" width="420"> | <img src="screenshots/viboard-layout-full-numpad.png" width="420"> |
| Generated full layout with function row and navigation cluster | Generated full layout with numeric keypad |

A contact sheet of all four styles is available as [`screenshots/viboard-generated-layouts.png`](screenshots/viboard-generated-layouts.png).


### Settings screenshots

| General | Typing |
|:---:|:---:|
| <img src="screenshots/viboard-settings-general.png" width="420"> | <img src="screenshots/viboard-settings-typing.png" width="420"> |
| Prediction, touch typing, tray icon and automatic visibility | Key repeat, hold priority, alternatives and modifier gestures |

| Layout | Header |
|:---:|:---:|
| <img src="screenshots/viboard-settings-layout.png" width="420"> | <img src="screenshots/viboard-settings-header.png" width="420"> |
| Language, orientation layouts, hidden rows and XKB generation | Per-mode height and the floating/docked header item editor |

## Project status

Viboard is an early independent fork. The project uses its own `0.x` semantic versioning scheme, starting at `0.1.0`.

## Support and maturity

This table summarizes the current support status. Detailed behavior for each area is described in the linked sections and in [docs/configuration.md](docs/configuration.md).

| Area | Status | Notes |
|---|---|---|
| **KDE Plasma Wayland** | **Full support** | Core keyboard, layout detection, docked panel, lock-screen overlay (active session only, not SDDM), focus-driven automatic show/hide, KWin window rules and the `zwp_input_panel_v1` overlay. |
| **KDE Plasma X11** | Partial | Core keyboard, layout detection, KDE window rules and docked panel (EWMH dock window with struts) work; Wayland-only features (lock-screen overlay and input-panel visibility sync) are disabled. |
| **GNOME Wayland / X11** | Partial | Automatic layout detection (`org.gnome.desktop.input-sources`), XKB configuration and docked panel on X11 are implemented; focus reporting, lock-screen overlay, window rules and keyboard visibility sync are not implemented yet. |
| **Other Linux desktops** | Partial | The keyboard, optional tray icon, automatic XKB layout detection and EWMH docked panel work on generic X11 sessions; desktop-specific focus-driven show/hide and window rules are not integrated. |
| **Flatpak / Snap sandbox** | Groundwork | Viboard detects Flatpak/Snap sandboxes and disables automatic KWin rule installation; export the rule from **Settings → System → Window Rules** and import it manually. The Flatpak manifest exists but has not yet been built in a real sandbox; `/dev/uinput` access requires `--device=all`. |
| **Gesture typing** | Experimental | Shape-matching decoder using the Hunspell dictionary; limitations are documented in [GESTURE_TYPING.md](GESTURE_TYPING.md). |
| **Word suggestions** | Optional | Requires an installed Hunspell dictionary for the selected language. |
| **Automatic XKB import** | Optional | Requires system XKB data and `python-uinput`; characters that need an input method are not generated. |

On X11, window opacity requires a running compositing manager (for example `picom` or `xcompmgr`). Without one, X11 cannot blend translucent windows and the keyboard remains opaque even if an opacity value is configured. Docked mode on X11 uses EWMH dock windows and `_NET_WM_STRUT_PARTIAL`; reserving workspace space depends on the window manager honoring those hints.

## Installation

### Install from the Debian package (Debian/Ubuntu)

Prebuilt `.deb` packages are attached to the GitHub releases. Download the `viboard_<version>-1_all.deb` asset matching the release and install it with `apt`:

```bash
sudo apt install ./viboard_0.1.0-1_all.deb
```

The package pulls in the required runtime dependencies, ships the udev rule in `/usr/lib/udev/rules.d/70-viboard-uinput.rules` and the module autoload configuration in `/usr/lib/modules-load.d/viboard-uinput.conf`, and activates them from its post-install script. When using the package, you can skip the source installation steps below, including the manual uinput setup.

Optional word suggestions need a Hunspell dictionary for your language (for example `sudo apt install hunspell-en-us` or `hunspell-hu`).

To build the package locally inside a disposable container instead of installing the build dependencies on the host:

```bash
bash scripts/build-deb-container.sh
sudo apt install ./build-deb/viboard_0.1.0-1_all.deb
```

See [docs/development.md](docs/development.md#building-the-debian-package-in-a-container) for details and options.

### Build and install from source

#### 1. Install dependencies

**For Debian/Ubuntu-based distributions:**
```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-uinput gir1.2-ayatanaappindicator3-0.1 libgtk-layer-shell0 xkb-data meson ninja-build --no-install-recommends
```
Optional for word suggestions:
```bash
sudo apt install hunspell-en-us   # or the dictionary of your language, e.g. hunspell-hu
```
Optional for automatic layout detection on generic X11 sessions:
```bash
sudo apt install libxkbcommon-x11-0
```

**For Fedora-based distributions:**
```bash
sudo dnf install python3-gobject python3-cairo gtk3 python3-uinput python3-setuptools libappindicator-gtk3 gtk-layer-shell xkeyboard-config meson ninja-build
```
Optional for word suggestions:
```bash
sudo dnf install hunspell-en-US   # or the dictionary of your language, e.g. hunspell-hu
```
Optional for automatic layout detection on generic X11 sessions:
```bash
sudo dnf install libxkbcommon-x11
```

In Fedora KDE, you will also have to create a symlink for qdbus
```
sudo ln -sf /usr/bin/qdbus-qt6 /usr/local/bin/qdbus6
```

**For Arch-based distributions:**
```bash
sudo pacman -S python-gobject gtk3 python-uinput python-cairo libayatana-appindicator gtk-layer-shell xkeyboard-config meson ninja
```
Optional for word suggestions:
```bash
sudo pacman -S hunspell-en_us     # or the dictionary of your language, e.g. hunspell-hu
```

Word suggestions use the Hunspell dictionary of the selected keyboard language. The dictionary is chosen from the language metadata codes (for example `hu_HU`), so install the dictionary package for every language you type with. Viboard keeps the current and the previous language's word list in memory, so switching back and forth between two languages is instant. The dictionary is loaded after the keyboard window is on screen, with a spinner in the suggestion strip while it loads.

If a language has no installed dictionary, Viboard hides the suggestion strip and shows a warning banner with an install hint; swipe typing cannot decode words for that language either. The warning can be dismissed for the current run. After installing the package, reselect the language (which retries the load) or restart Viboard.

#### 2. Prepare uinput (required)

Run once with sudo before Meson install:

```bash
sudo bash scripts/setup-uinput.sh
```

For system installs, this also installs a `udev` rule so your logged-in desktop user can access `/dev/uinput`. If permissions still do not apply, log out/log in or restart your computer.

#### 3. Build and install with Meson

**Global install:**

```bash
meson setup builddir --prefix=/usr/local
meson compile -C builddir
sudo meson install -C builddir
```

**User-only install:**

```bash
meson setup builddir-user --prefix=$HOME/.local
meson compile -C builddir-user
meson install -C builddir-user
```

**Restart for changes to take effect.**
On KDE/Plasma, Viboard installs the appropriate KWin window rule on first launch using its Wayland application ID and the main window title, so the keyboard's Settings and About dialogs keep normal focus and stacking behaviour. You can reinstall or repair the rule later with the **Install / Repair Window Rule** button in **Settings → System → Window Rules**.

Inside a Flatpak or Snap sandbox Viboard cannot write the host KWin rules. On the first launch it shows a dismissible warning strip, and **Settings → System → Window Rules** offers **Export Window Rule…** to save a `.kwinrule` file. Import that file in Plasma's **System Settings → Window Management → Window Rules** page.

#### 4. Uninstall

```bash
meson compile -C builddir uninstall-local
```

For system installs:
```bash
sudo meson compile -C builddir uninstall-local
```

### KDE Plasma: enable viboard as the default on-screen keyboard

After installation, open **System Settings**, search for **Virtual Keyboard**, and select **Viboard**.

The installed desktop entry declares `kde_lockscreen_overlay_v1`, which lets viboard draw a separate borderless keyboard above the lock screen of the active Plasma session. The normal desktop window keeps its window decorations and saved position. Text prediction and swipe typing are disabled and the keyboard is fully opaque while the lock screen keyboard is shown; the ✕ button in its top bar closes viboard completely so KWin can launch it again from the lock screen. The lock-screen keyboard height is independent of the normal window size and can be set under **Settings → System → Lock screen height** (370 px by default).
 Closing it also clears KWin's OSK state (`active` and `enabled`) and destroys both viboard windows before the process exits, so no stale overlay or decorated window is left behind while the session is locked. The update is sent and flushed to D-Bus without waiting for KWin's reply on every exit path (tray **Quit**, the header menu **Quit**, `Ctrl+C`/`SIGTERM`, and the lock-screen ✕), so Plasma does not keep the virtual keyboard toggled on after viboard has exited and does not freeze while viboard shuts down.
 Log out and back in after installing/updating the desktop entry. This does not apply to the SDDM login screen.

On Plasma 6.6, viboard also asks KWin to activate the virtual keyboard when the screen locks. If the mouse-driven lock screen keyboard button still does not show the keyboard, set `KWIN_IM_SHOW_ALWAYS=1` in the KWin session environment and restart Plasma. Restart any already running viboard instance after updating, so the lock screen monitor is active.

### Automatic show and hide on text focus

On KDE Plasma, viboard can follow KWin's virtual-keyboard focus signal: it shows the keyboard when a text field gets focus and can hide it again when focus leaves. Both behaviours are configured under **Settings → General** in the **Automatic visibility** group:

- **Follow text input focus** is the master switch for the whole feature. It is on by default. Turning it off ignores focus reports completely (including the D-Bus property queries) until it is enabled again; the two options below are disabled while the master is off.
- **Show automatically when a text field is focused** is on by default. It requires a desktop that reports focus changes (currently KDE Plasma) and the KWin virtual keyboard to be enabled (Viboard selected as the on-screen keyboard), and viboard must already be running in the background.
- **Hide automatically** is a checkbox, enabled by default. It hides the keyboard whenever KWin reports that text input focus was lost: clicking outside a text field, switching to another window, or using the Plasma **On-Screen Keyboard** applet's hide button. Dropdowns, menus and dialogs opened from Viboard itself are ignored, so using the keyboard's own controls does not hide it.

The master switch is also available as a header button next to the layout lock and repeat buttons; it is disabled with an explanatory tooltip when the desktop session does not provide focus reporting. It is stored as `auto_visibility_enabled` in `settings.json`. Turning it off does not change the individual show/hide preferences and does not hide an already visible keyboard; manual show/hide through the tray, header menu or `--toggle` keeps working. The lock-screen overlay remains independent of this switch.

The focus detection uses KWin's `org.kde.kwin.VirtualKeyboard` D-Bus state and works for mouse clicks as well as touch. Applications that do not use the Wayland text-input protocol may not trigger it; use the tray **Show** action in that case. If viboard has been quit, it sets KWin's virtual keyboard back to disabled, so the next launch needs the virtual keyboard enabled again in System Settings.

The popup detection is generic: every `GtkMenu`/combo popup and dialog counts, so new dropdowns need no extra wiring.

Viboard also exposes a minimal transparent `zwp_input_panel_v1` overlay surface on KDE Wayland. This makes Plasma's **On-Screen Keyboard** applet switch to its hide state while the keyboard is visible and lets the applet hide Viboard. Because the applet sends the same `active=false` state as a normal focus loss, its hide button follows the **Hide automatically** checkbox. The development launcher preserves KWin's input-method socket for this; rerun `scripts/install-dev-desktop.sh` after updating an existing development setup. A manually launched build outside KWin cannot use the input-panel role and simply keeps the normal tray behaviour.

## Usage
When launched, viboard presents a compact keyboard with a minimal interface. The keyboard includes:
- Standard QWERTY layout keys
- Arrow keys
- Modifier keys (Shift, Ctrl, Alt, Super)
- Header-bar suggestions that appear while typing words through viboard when a system Hunspell dictionary is available
- Experimental swipe typing on alphabetic keys, apostrophe (`'`) and hyphen (`-`): drag across the intended characters and release to insert the best matching dictionary word

### Interface Controls

The keyboard uses a GTK header bar whose contents can be rearranged in **Settings → Header**. The default header contains:

- **Layout lock** (pin icon) – locks the active layout so screen rotation does not switch it; click again to follow the orientation layout.
- **Key repeat** (↻) – master switch for holding a key to repeat it.
- **Automatic visibility** (◉) – master switch for showing and hiding the keyboard on text input focus.
- **Layout selector** – choose the active layout for the current orientation.
- **Title** – application name (or a custom Pango-markup title) in the centre.
- **Opacity slider** (◐) – adjusts the opacity of the active floating or docked mode.
- **Menu (☰)** – opens Settings, About, Homepage, Report bugs and Quit.
- **Close button (✕)** – hides the keyboard window; viboard keeps running in the background.

Optional header widgets can be added or removed in **Settings → Header**: theme selector, reload layout, dock to top, dock to bottom, close button, custom key buttons (with optional alternatives), separators and spacers. The header itself, its title and the close button can also be hidden.

Keyboard and tray controls:

- **Key tap** – sends the key; long-press opens character alternatives where the layout defines them (depending on repeat and alternatives settings); right-click sends Shift + the key once.
- **Modifier keys** – single-click, double-click and long-press actions are configurable; active modifiers use distinct theme-derived styles: one key shows an outlined tint, locked is filled with an inset ring, and emit locked uses a dashed border with diagonal hatching. Caps Lock uses the locked style.
- **Caps Lock** – toggles Caps Lock.
- **Tray icon click** – hide or show viboard.
- **Tray icon right-click** – opens the tray controls: Hide/Show, Settings, Start Minimized, Keyboard Layout, About and Quit (when the tray backend supports a separate context menu).
- **Tray and header menus** – use symbolic icons when the desktop icon theme provides them.

## Settings

The Settings dialog is organized into six tabs: **General**, **Typing**, **Layout**, **Appearance**, **Header** and **System**. It covers text prediction, touch typing, automatic visibility, key repeat, modifier gestures, language and orientation layouts, per-mode appearance, header editing, window placement and desktop integration (including KDE window rules and lock-screen controls where available).

See [docs/configuration.md](docs/configuration.md) for the complete reference: settings tabs, application lifecycle, `settings.json`, docked panel mode, appearance, header layout, key repeat, modifier keys and automatic layout detection.

## Customizing Keyboard Layout
Viboard layouts are JSON files organized into per-language packages.
Packaged layouts live under `<prefix>/share/viboard/viboard/languages/` (for
example `/usr/local/share/viboard/viboard/languages/` with the global install
above); only the English ANSI 104 compact fallback ships there. Other
languages are generated from the system XKB configuration into
`~/.config/viboard/languages/`, where user layouts can also be added or
overridden.

For the complete layout format reference — including keys, shapes, row
settings, alternatives, language metadata, XKB-generated layouts and
validation rules — see [docs/layouts.md](docs/layouts.md).

In the UI, **Settings → Layout** selects the language and the portrait and
landscape layouts, locks the layout, hides rows marked hideable by the active
layout, and controls the generated XKB variants under **Generated layouts**
(including the ANSI 104 / ISO 105 arrangement selector, ISO 105 by default).
Orientation defaults, generated style details and regeneration behavior are
documented in [docs/layouts.md](docs/layouts.md).

## Development

Testing instructions, the development desktop entry and implementation notes are documented in:

- [docs/development.md](docs/development.md)
- [GESTURE_TYPING.md](GESTURE_TYPING.md)

## Troubleshooting

See [docs/troubleshooting.md](docs/troubleshooting.md) for input, uinput and device troubleshooting.

## Contributing
Contributions are welcome via the [GitHub issue tracker](https://github.com/matthew11/viboard/issues).

## Credits

Viboard is an independent fork of vboard. It keeps the original project's history and credits visible, but it follows its own design decisions and is not affiliated with or maintained by the original vboard maintainers.

vboard was originally created by mdev588. The original project was archived, and it was later maintained by Archisman Panigrahi.

Original vboard project: https://github.com/mdev588/vboard

Special thanks to honjow for the icon and patches.

Thanks to Yavuz Kagan Yadigar for the enhanced theme inspiration.

Thanks to onboard developers for the droid theme inspiration.

Thanks to the Hunspell project for the suggestion engine.

This project is licensed under GPLv3.

## License
Viboard is licensed under the GNU General Public License v3. See `LICENSE` for details.
