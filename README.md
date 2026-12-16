# <img src="io.github.matthew11.viboard.svg" align="left" width="100" height="100">  <br> viboard
*A vibe-coded fork of vboard: a virtual keyboard for GNU/Linux with Wayland support on KDE Plasma, and Ctrl, Alt, Tab and Super (Meta/Win) keys.*

*Current scope: KDE Plasma with full desktop integration. GNOME support is planned for a later release.*

Viboard keeps the spirit of the original vboard project while following its own design decisions. It is an independent project and is not affiliated with or maintained by the original vboard maintainers.

It supports many themes, as you can see below:

<img src="screenshots/viboard-main-onboard.png" width="760">

<img src="screenshots/viboard-themes.gif" width="760">

## Overview
Viboard is a lightweight, customizable virtual keyboard designed for Linux desktop systems. It currently targets KDE Plasma with full Wayland integration; GNOME support is planned for a later release. It provides a full on-screen keyboard with modifier keys such as Ctrl, Alt, and Super (Meta/Win), which makes it especially useful for:

- Touchscreen devices without physical keyboards
- Systems with malfunctioning physical keyboards
- Accessibility needs
- Kiosk applications

The keyboard supports customizable colors, opacity settings, and can be easily modified to support different layouts.

## Features
- **Customizable appearance**: Change background color and opacity
- **Persistent settings**: Configuration is saved between sessions
- **Modifier key support**: Provide Ctrl, Alt, Tab and Super (Meta/Win) keys
- **Configurable modifier gestures**: Single click, double click and long press can each apply one key, lock, turn off, or open the modifier state picker
- **Desktop compatibility**: Full native integration on KDE Plasma Wayland; GNOME support is planned for a later release
- **Docked panel mode**: On KDE Plasma Wayland, dock the keyboard to the top or bottom edge so it reserves workspace like a system panel
- **Hold for repetitive key presses**: Keep holding a key to repeat it; repeat can be disabled and its interval tuned in Settings
- **Word suggestions**: Offers completions from an installed Hunspell dictionary while you type with viboard
- **Gesture typing**: Swipe across letter keys and viboard will decode the path into a word
- **Automatic XKB layout import**: Generates a compact layout from the system keyboard layout when no packaged language package exists; full, full + numpad and mini variants can be generated from Settings
- **Compact interface**: Headerbar with minimal controls to save screen space
- **Optional tray icon**: Adds quick show/hide access while viboard keeps running in the background; the icon can be hidden in Settings without changing the window-close behavior
- **uinput input backend**: Injects keys through Linux `uinput`; any key supported by `uinput` can be placed on the keyboard through a layout file
- **KDE Plasma lock-screen support**: On Plasma Wayland, viboard can appear above the lock screen (active session only, not SDDM)

Implementation notes for gesture typing are documented in [GESTURE_TYPING.md](./GESTURE_TYPING.md).

## What's new since the vboard fork

Viboard started as a fork of vboard and has since grown its own feature set and architecture. The larger additions include:

- **New identity:** Viboard uses its own application ID (`io.github.matthew11.viboard`), separate configuration directory (`~/.config/viboard`), JSON-based settings format, new application icon and a monochrome symbolic tray icon.
- **Language packages and layouts:** layouts are organized into per-language packages with portrait and landscape defaults, symbolic `key_map` definitions, configurable row metadata with hideable rows and key takeover, and a layout lock that ignores screen rotation. Hungarian compact and full layouts are included.
- **Arbitrary uinput keys:** any key supported by the Linux `uinput` backend can be placed on the keyboard through a layout file using symbolic evdev names in `key_map` (for example `KEY_F13`, media keys or `BTN_*` buttons). The original vboard only supported a fixed, hardcoded set of keys.
- **Automatic XKB layouts:** languages without a packaged layout can be imported from the system XKB configuration, with Compact, Full, Full + Numpad and Mini variants generated from Settings.
- **Typing and modifiers:** configurable key-repeat interval and hold priority, a long-press character alternatives popup, configurable single-click/double-click/long-press modifier gestures with a pinned options panel, and Alt Gr/shifted secondary key hints.
- **KDE Plasma integration:** dockable panel mode with top/bottom placement, workspace reservation, drag resizing and monitor policies; lock-screen overlay above the Plasma lock screen; automatic show/hide driven by KWin text-input focus; `zwp_input_panel_v1` support for Plasma's On-Screen Keyboard applet; KWin window-rule management and a development launcher.
- **Configurable header and appearance:** separate floating and docked appearance settings; an editable header bar with reorderable widgets on both sides, custom key buttons with alternatives, separators, spacers, opacity-slider options, a theme selector and a configurable title with Pango markup; controls to hide the header, title or close button.
- **Per-language suggestions:** Hunspell dictionaries are loaded per language, keeping the previous language's word list in memory for instant switching.
- **Internal cleanup:** the monolithic window code was split into focused controllers, startup was optimized, settings were unified, and a pytest suite with GUI tests and Meson integration was added.

## Screenshots

The screenshots are rendered off-screen by
[`scripts/capture-screenshots.py`](./scripts/capture-screenshots.py), so they
show only Viboard and never capture the rest of the desktop.

| Floating keyboard | Themed floating keyboard |
|:---:|:---:|
| <img src="screenshots/viboard-main-onboard.png" width="420"> | <img src="screenshots/viboard-main-lavender.png" width="420"> |
| Default Onboard theme with header controls and Hunspell suggestions | Lavender theme, compact Hungarian layout and the theme selector |

| Character alternatives | Modifier options |
|:---:|:---:|
| <img src="screenshots/viboard-alternatives.png" width="420"> | <img src="screenshots/viboard-modifier-options.png" width="420"> |
| Long-press a key to pick an accented character | Configure what a single click, double click and long press do |

| Compact layout with a hidden row | Docked panel mode |
|:---:|:---:|
| <img src="screenshots/viboard-compact-rows.png" width="420"> | <img src="screenshots/viboard-docked.png" width="420"> |
| The number row is hidden from **Settings → Layout** | The keyboard docked to the bottom edge, reserving workspace like a panel |

| Lock-screen keyboard | Built-in themes |
|:---:|:---:|
| <img src="screenshots/viboard-lockscreen.png" width="420"> | <img src="screenshots/viboard-themes.png" width="420"> |
| The borderless keyboard shown above the Plasma lock screen | Onboard, Black, Slate, Blue, Lavender and White, with more colour presets |

### Settings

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

## Installation

Build and install Viboard from source:

### 1. Install dependencies

**For Debian/Ubuntu-based distributions:**
```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 python3-uinput gir1.2-ayatanaappindicator3-0.1 libgtk-layer-shell0 xkb-data meson ninja-build --no-install-recommends
```
Optional for word suggestions:
```bash
sudo apt install hunspell-en-us   # or the dictionary of your language, e.g. hunspell-hu
```

**For Fedora-based distributions:**
```bash
sudo dnf install python3-gobject python3-cairo gtk3 python3-uinput python3-setuptools libappindicator-gtk3 gtk-layer-shell xkeyboard-config meson ninja-build
```
Optional for word suggestions:
```bash
sudo dnf install hunspell-en-US   # or the dictionary of your language, e.g. hunspell-hu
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

### 2. Prepare uinput (required)

Run once with sudo before Meson install:

```bash
sudo bash scripts/setup-uinput.sh
```

For system installs, this also installs a `udev` rule so your logged-in desktop user can access `/dev/uinput`. If permissions still do not apply, log out/log in or restart your computer.

### 3. Build and install with Meson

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
On KDE/Plasma, install hooks automatically create the appropriate KWin window rule for viboard using its Wayland application ID and the main window title, so the keyboard's Settings and About dialogs keep normal focus and stacking behaviour.

Inside a Flatpak or Snap sandbox Viboard cannot write the host KWin rules. On the first launch it shows a dismissible warning strip, and **Settings → System → Window Rules** offers **Export Window Rule…** to save a `.kwinrule` file. Import that file in Plasma's **System Settings → Window Management → Window Rules** page.

### 4. Uninstall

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

The master switch is also available as a header button next to the layout lock and repeat buttons. It is stored as `auto_visibility_enabled` in `settings.json`. Turning it off does not change the individual show/hide preferences and does not hide an already visible keyboard; manual show/hide through the tray, header menu or `--toggle` keeps working. The lock-screen overlay remains independent of this switch.

The focus detection uses KWin's `org.kde.kwin.VirtualKeyboard` D-Bus state and works for mouse clicks as well as touch. Applications that do not use the Wayland text-input protocol may not trigger it; use the tray **Show** action in that case. If viboard has been quit, it sets KWin's virtual keyboard back to disabled, so the next launch needs the virtual keyboard enabled again in System Settings.

The popup detection is generic: every `GtkMenu`/combo popup and dialog counts, so new dropdowns need no extra wiring.

Viboard also exposes a minimal transparent `zwp_input_panel_v1` overlay surface on KDE Wayland. This makes Plasma's **On-Screen Keyboard** applet switch to its hide state while the keyboard is visible and lets the applet hide Viboard. Because the applet sends the same `active=false` state as a normal focus loss, its hide button follows the **Hide automatically** checkbox. The development launcher preserves KWin's input-method socket for this; rerun `scripts/install-dev-desktop.sh` after updating an existing development setup. A manually launched build outside KWin cannot use the input-panel role and simply keeps the normal tray behaviour.

### Development desktop entry

To register the source tree as a development build, run:

```bash
bash scripts/install-dev-desktop.sh
```

This compiles a small launcher that ignores KWin's restricted `WAYLAND_SOCKET`, reconnects to the normal display, and runs `viboard.py` directly from the checkout. It installs a separate **Viboard (Development)** desktop entry and a matching `viboard-dev` KWin rule, then optionally selects that entry as the Plasma Wayland input method.

The development entry has its own desktop ID and Wayland application ID, so it can coexist with a normal installation and is not overwritten by `meson install`. Select either **Viboard** or **Viboard (Development)** in **System Settings → Virtual Keyboard**.

Use `--no-set-default` to install the entry without changing the input method, or `--uninstall` to remove the development entry, launcher, icon, and KWin rule.

Requires a C compiler and the Python development headers (`python3-dev` on Debian/Ubuntu). Re-run the script after moving the checkout or upgrading Python. Set `VIBOARD_DEV_CC` or `VIBOARD_DEV_PYTHON_CONFIG` to override the compiler or the `python3-config` executable.

## Usage
When launched, viboard presents a compact keyboard with a minimal interface. The keyboard includes:
- Standard QWERTY layout keys
- Arrow keys
- Modifier keys (Shift, Ctrl, Alt, Super)
- Header-bar suggestions that appear while typing words through viboard when a system Hunspell dictionary is available
- Experimental swipe typing on alphabetic keys: drag across the intended letters and release to insert the best matching dictionary word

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

Optional header widgets can be added or removed in **Settings → Header**: theme selector, dock to top, dock to bottom, close button, custom key buttons (with optional alternatives), separators and spacers. The header itself, its title and the close button can also be hidden.

Keyboard and tray controls:

- **Key tap** – sends the key; long-press opens character alternatives where the layout defines them (depending on repeat and alternatives settings); right-click sends Shift + the key once.
- **Modifier keys** – single-click, double-click and long-press actions are configurable; active modifiers use distinct theme-derived styles: one key shows an outlined tint, locked is filled with an inset ring, and emit locked uses a dashed border with diagonal hatching. Caps Lock uses the locked style.
- **Caps Lock** – toggles Caps Lock.
- **Tray icon click** – hide or show viboard.
- **Tray icon right-click** – opens the tray controls: Hide/Show, Settings, Start Minimized, Keyboard Layout, About and Quit (when the tray backend supports a separate context menu).
- **Tray and header menus** – use symbolic icons when the desktop icon theme provides them.

## Settings

The Settings dialog is organized into six tabs:

- **General** – text prediction, touch typing, visual feedback, tray icon and start minimized
- **Typing** – key repeat, hold priority, repeat interval, character alternatives, modifier gestures and their long-press delay
- **Layout** – language, detected language, orientation layouts, Lock Layout and row visibility
- **Appearance** – per-mode background theme, opacity, Alt Gr values and shifted values, with Floating and Docked pages
- **Header** – per-mode minimum height and the floating/docked header item editor
- **System** – KDE window rules

The header opacity slider and theme selector edit the active mode's appearance; the corresponding controls on the **Appearance** tab stay in sync. **Lock Layout** is also available in **Settings → Layout**.

The **Hide rows** section on the Layout tab lists the rows that the active layout marks as hideable. Each row has a checkbox: checking it hides the row from the keyboard, unchecking it shows the row again. The section stays visible even when the layout has no hideable rows, but it shows a disabled hint explaining that the active layout cannot hide any rows. Row visibility is stored per layout in `settings.json`, under the language's `layout_states` entry.

The **Show Tray Icon** option in **Settings → General** controls whether viboard creates a tray icon. It is enabled by default. Disabling it only removes the icon: closing the window still hides viboard and the application keeps running. Without a tray icon, launch Viboard again or run `viboard --toggle` to show the hidden window. If automatic show-on-text-focus is disabled, a short reminder dialog explains this when the tray icon is turned off while the window is hidden. The setting is stored as `tray_icon_enabled` in `settings.json`.

**Start Minimized** is independent of the tray icon. A minimized start hides the window; without a tray icon, relaunching Viboard or `viboard --toggle` shows it again.

### Application lifecycle

- Closing the normal window only hides it; viboard keeps running in the background.
- The process exits only through an explicit **Quit** action (header menu, tray menu, or Settings → Quit) or a termination signal (`SIGINT`, `SIGTERM`, `SIGHUP`).
- The lock-screen ✕ is an explicit exception: it closes viboard completely so KWin can launch it again from the lock screen.
- Closing the window and toggling the tray icon are independent: hiding the tray icon does not make window close quit the application.
- `viboard --toggle` shows or hides a running instance.
- `viboard --enable-tray` re-enables the tray icon as a failsafe if it was disabled. Run `viboard --help` for the command-line summary.

The **Show Alt Gr values** option displays the plain Alt Gr character in the lower right corner of each key. The **Shifted values** option displays the Shift character in the upper right corner and can be set to **All**, **Only non-letters** or **Off**. Without a character modifier held down the keys show these secondary hints; while Shift or Alt Gr is held, only the character that will actually be emitted is shown.

## Configuration
viboard saves its settings to `~/.config/viboard/settings.json`. The file has three top-level keys:

```json
{
  "version": 1,
  "settings": {
    "language": "hu",
    "auto_layout": true,
    "window_mode": "floating"
  },
  "languages": {
    "hu": {
      "layout_preferences": {
        "portrait": "hu",
        "landscape": "hu-full"
      },
      "layout_states": {
        "hu-full": {
          "rows": {
            "function_keys": {
              "hidden": true
            }
          }
        }
      }
    }
  }
}
```

- **`settings`** stores the global and window settings: text prediction, gesture typing, key repeat, modifier gestures, tray icon, start minimized, language and window placement (`window_mode`, `dock_height`, `dock_monitor`, `dock_last_output`), plus the per-mode appearance object (`appearance`) containing the theme, opacity, Alt Gr/shifted display and the header layout for both floating and docked modes.
- **`languages`** groups everything tied to a language.
  - **`layout_preferences`** stores the portrait and landscape layout choices.
  - **`layout_states`** stores per-layout user state, such as hidden rows. Each layout is keyed by its layout `id`, and each row by its row `id`.

The file is written atomically. You can manually edit it or use the built-in interface controls to customize viboard.

### Docked panel mode

On KDE Plasma Wayland, **Settings → System → Window placement** can dock viboard to the top or bottom edge. Docked mode uses the Wayland layer-shell protocol and an exclusive zone, so maximized windows do not cover the keyboard and the workspace shrinks by the keyboard height, similarly to a Plasma panel. Hiding the window through the tray icon or `viboard --toggle` releases the reserved space again.

In floating mode the installed KWin window rule remembers the window position, so hiding and showing the keyboard does not move it back to the centre. KWin 6.1–6.6 only keeps the remembered value for the running session; Plasma 6.7 persists it across restarts. Existing installations need the **Restore KWin rule** button in Settings once to add the new rule attribute.

- **Docked height** is always editable, including while the window is floating. It sets the panel height in pixels. While docked, the height can also be dragged with the thin handle on the panel's inner edge: a large numeric preview and a full-width horizontal guide line mark the projected panel edge, the new height is applied on release in 10 px steps and saved to the settings, and double-clicking the handle resets it to the default height. **Resize handle height** sets how thick the draggable strip is in pixels, making it easier to grab on touch screens.
- **Docked monitor** supports three policies:
  - **Built-in display** keeps the keyboard on the internal panel (connector names starting with `eDP-`, `LVDS-` or `DSI-`). It falls back to the other policies when no internal panel is available.
  - **Active display** follows the monitor of the focused window. On touch screens, tapping a text field activates that window and moves the keyboard there.
  - **Last used display** restores the monitor where the panel was last placed.

The monitor lookup uses KWin's D-Bus information; it does not run external helper programs such as `kscreen-doctor` or `qdbus`. Docked mode is only available on Wayland sessions whose compositor implements layer-shell. GNOME support is planned for a later release.

### Appearance

Floating and docked modes have separate appearance settings. Each mode stores its theme (`style_variant`, `bg_color`), `opacity`, `show_altgr_values`, `show_shifted_values`, and its header configuration under `settings.appearance.<mode>`:

```json
"appearance": {
  "floating": {
    "style_variant": "onboard",
    "bg_color": "0,0,0",
    "opacity": "0.90",
    "show_altgr_values": false,
    "show_shifted_values": "off",
    "header": {
      "enabled": true,
      "show_close": true,
      "height": 48,
      "left": ["layout_lock", "key_repeat", "auto_visibility", "layout_selector"],
      "center": ["title"],
      "right": ["opacity", "menu"]
    }
  },
  "docked": {
    "style_variant": "enhanced",
    "bg_color": "51,65,85",
    "opacity": "0.95",
    "show_altgr_values": true,
    "show_shifted_values": "non_letters",
    "header": {
      "enabled": true,
      "show_close": true,
      "height": 52,
      "left": ["layout_lock", "layout_selector"],
      "center": ["title"],
      "right": ["opacity", "menu"]
    }
  }
}
```

**Settings → Appearance** has **Floating** and **Docked** pages, and the page matching the active window mode opens first. Each page contains the theme combo, opacity slider, Show Alt Gr values checkbox and Shifted values combo for that mode. Changes to the active mode's page apply immediately to the live keyboard; changes to the other mode are saved and take effect when switching modes. The lock-screen overlay follows the active mode's theme and key-label settings, while its opacity remains forced to `1.00`.

### Header layout

Each mode's header configuration lives under `settings.appearance.<mode>.header`. The example above shows the default header for both modes. `height` is a minimum height in pixels. It accepts values between 16 and 400, defaults to 48, and is stored separately for the two modes. The bar is never shorter than the configured value; GTK grows it further when its controls need more room. Removing header items lowers the natural content height, which lets the configured minimum take effect. The header height setting does not use `0`; set `enabled` to `false` to hide the header for a mode.

The menu button follows the header bar's actual height, so it stays a square, touch-friendly target in both modes even when the content makes the bar taller than the configured minimum.

**Settings → Header** has two pages, **Floating** and **Docked**, each with its own minimum height. The page matching the active window mode opens first. Both values are always editable, including while the other mode is active, and are applied when that mode is shown. Each page also has a **Show header** checkbox that enables or disables the header for that mode; disabling the active mode's header removes it immediately, and re-enabling it restores it without rebuilding the window. Keep in mind that hiding the header also hides its menu, so the tray icon or an already open settings dialog is needed to bring it back.

Each page also has a **Show title** checkbox and a **Title text** field for the title in the centre of the header. The text is stored per mode as the `title` item's `options` under `center` (`{"id": "title", "options": {"text": "..."}}`); leaving it empty uses the application name. The title text accepts Pango markup, for example `<b>bold</b>`, `<i>italic</i>`, `<u>underlined</u>` or `<span foreground="#34c5c7" size="large">coloured</span>`; plain emoji and Unicode characters work as before. If the markup is invalid, the field falls back to showing the text literally instead of failing to render. Hiding the title keeps the custom text stored, so it returns when the title is shown again. The title can also be hidden by removing the `title` item from `center`; toggling **Show title** back on restores it.

The same pages contain side-by-side **Left side** and **Right side** item editors. Both lists are shown in visual left-to-right order. Each row has **↑** / **↓** to move the item within its side, **↔** to move it to the other side, and **✕** to remove it. **Add widget** lists the entries from the header registry: layout lock, key repeat, automatic visibility, dock to bottom, dock to top, layout selector, theme selector, close, opacity slider, menu, **Key**, separator and spacer. Stateful controls can appear only once per mode; **Key**, **Separator** and **Spacer** can be added repeatedly. Changes are applied to the live header and saved immediately. The centre title is fixed for now and is not part of the left/right editor.

**Dock to bottom** and **Dock to top** are optional toggle buttons and are not part of the default header. Adding one and clicking it docks the keyboard to that screen edge; clicking the active toggle again returns to floating mode. Clicking the other toggle moves the panel to the opposite edge. The active dock toggle is shown in the checked header-button style.

The optional **Theme selector** shows the current theme name (for example **Onboard** or **Black**) and opens a radio menu with every available theme preset. It is not part of the default header. Selecting a theme applies it immediately to the active mode, updates the matching Floating or Docked theme combo on the **Settings → Appearance** tab and is stored under `settings.appearance.<mode>`. The opacity slider in the header likewise changes the active mode's opacity only.

The built-in window close button is a `Gtk.HeaderBar` window control: it cannot be moved into the left/right item lists, but it can be hidden per mode with the **Show close button** checkbox above the editors. Hiding it also frees the theme-dependent window-control slot in the header. The registry also provides an optional **Close** widget, which is not part of the default header: it can be placed on either side, reordered like any other item, and calls the same window-close behaviour. Use it together with the checkbox if you want to move the close action into the editable header layout.

Selecting an item in either list opens its configurable values in the **Options** panel below the two lists. Options are stored per item in the `options` object, and only values different from the default are written:

```json
"right": [
  {"id": "opacity", "options": {"width": 160, "show_icon": false}},
  {"id": "menu"}
],
"left": [
  {"id": "spacer", "options": {"width": 40}},
  "layout_lock"
]
```

The **opacity slider** has a `width` option in pixels (0–400, step 10). `0` or a missing value keeps the automatic behaviour and fills the available space; a positive value gives the slider a fixed width. Its `show_icon` option is a boolean (default `true`); set it to `false` to hide the opacity symbol next to the slider. The **spacer** has the same `width` option: `0` expands to fill the available space, a positive value creates an invisible fixed-width spacer. The **separator** is a visible vertical divider and offers a `style` choice (`subtle`, `strong`, `accent`, `dashed`, `dotted`, default `subtle`) and a `thickness` option in pixels (1–8, default 2). Its colours follow the active theme.

The optional **Key** widget is a keyboard key placed in the header. Tapping it sends the configured key through the same input backend and active modifiers as a regular keyboard key. Its options are:

- `key` – the key to send (default `Esc`). It can be a named key from the key map (`Tab`, `Esc`, `Enter`, `Backspace`, `Delete`, `Home`, `End`, `PageUp`, `PageDown`, `F1`–`F12`, arrows, ...) or a single character (`é`, `!`, `a`), which is resolved through the active layout including Shift/AltGr. A configured modifier key behaves like the corresponding keyboard modifier and its header button follows the same visual states as the on-screen modifier key: one key (outlined tint), locked (filled with inset ring) and emit locked (dashed border with diagonal hatching). It returns to the normal state when the modifier is consumed or switched off. In the settings dialog the key fields show a filtered completion list while typing, containing common key names plus the active layout's keys and characters; clicking an entry inserts it.
- `label` – optional text shown on the button. When empty, the active layout's label for the key (or the key name) is shown.
- `width` – same as above: `0` uses the automatic width, a positive value sets a fixed width in pixels.
- `alternatives` – a list of `{"key": ..., "label": ...}` entries. Holding the key shows them in the same in-window alternatives popup used by keyboard keys; releasing without selecting sends the primary key. The global alternatives and key-repeat settings apply as they do for regular keys. The popup is rendered inside the keyboard window (no additional window or popover surface), so the widget is also suitable for the lock-screen overlay.

### Migrating from vboard

Viboard uses a separate configuration directory and the current JSON schema. The old `vboard` INI configuration is not imported; recreate the settings through the settings dialog. Layout packages can still be copied into `~/.config/viboard/languages/`.

## Customizing Keyboard Layout
A complete format reference, including generated layouts, is in
[docs/layouts.md](docs/layouts.md). Keyboard layouts are JSON files. Packaged
layouts are installed to:

```bash
/usr/share/viboard/viboard/languages/
```

User layouts can be added or overridden in:

```bash
~/.config/viboard/languages/
```

Each layout file defines an `id`, display `label`, `rows`, and optionally a `keys` map. A `keys` entry is a per-key object with attributes: `label`, `shifted`, `width`, `height`, `shape`, `altgr`, `alternatives`. Optional top-level `key_map` maps friendly key names (e.g. `"F13"`, `"BTN_SOUTH"`) to symbolic evdev event names (`KEY_F13`, `BTN_SOUTH`); the backend resolves these symbols; the core does not import uinput. This makes any key supported by the Linux `uinput` backend usable on the keyboard, not only the built-in hardcoded key set. Layouts may add or override keys at runtime without touching the device capabilities.

Rows may carry optional metadata in `row_settings`. The keys are row indices as strings, because JSON object keys are always strings:

```json
"row_settings": {
  "0": {
    "id": "function_keys",
    "label": "Function keys",
    "hideable": true
  },
  "1": {
    "label": "Number row"
  }
}
```

- **`id`** – stable internal identifier for the row. Defaults to `row_<index>` (zero-based, e.g. `row_0`). Keep it stable if you plan to store per-row user preferences later.
- **`label`** – name shown in the UI. Defaults to `Row <index + 1>` (one-based).
- **`hideable`** – whether the row may be hidden in Settings. Defaults to `false`.
- **`takeover_rows`** – optional list of rows whose keys this row offers as long-press alternatives while they are hidden. Defaults to an empty list.
- **`gap_top`** / **`gap_bottom`** – optional vertical space above and below the row, as a percentage of the final key height. Defaults to `0`.

Rows without an entry receive the defaults above. `row_settings` itself is optional, and unknown fields are ignored so the schema can be extended later. The metadata does not change the keyboard layout; the actual hidden state will be stored separately in the user configuration, keyed by layout and row `id`.

The packaged `hu` **Compact** layout marks its number row as hideable:

```json
"row_settings": {
  "0": {
    "id": "number_row",
    "label": "Number row",
    "hideable": true
  }
}
```

A row can take over the keys of hidden rows through `takeover_rows`. The entry may be a plain row id, or an object with an `offset`:

```json
"row_settings": {
  "0": {
    "id": "number_row",
    "label": "Number row",
    "hideable": true
  },
  "1": {
    "id": "top_row",
    "label": "Top row",
    "takeover_rows": [
      {"id": "number_row", "offset": 0}
    ]
  }
}
```

While the referenced row is hidden, long-pressing a key in the receiving row also offers the corresponding key from the hidden row. Pairing is index-based: `hidden_index = visible_index + offset`. An offset of `0` maps the first key to the first key; a positive offset shifts the hidden row to later positions. Spacers are ignored when indexing, so they do not consume a takeover position. Out-of-range positions are ignored.

The takeover is transitive, but only through hidden rows. If `B` takes over `A`, `C` takes over `B`, and both `A` and `B` are hidden, then `C` receives keys from both `B` and `A`. If only `B` is hidden, `C` receives `B` keys only. A visible intermediate row stops the chain. Offsets add up along the chain, and cycles are guarded against.

Rows can also request vertical breathing room with `gap_top` and `gap_bottom`:

```json
"row_settings": {
  "0": {
    "id": "number_row",
    "label": "Number row",
    "gap_top": 0,
    "gap_bottom": 50
  },
  "1": {
    "id": "top_row",
    "label": "Top row",
    "gap_top": 25
  }
}
```

The values are percentages of the resulting key height: `50` leaves half a key of space. Because the keyboard keeps its fixed window size, the space is taken from every row's key height, so all visible rows keep the same key height. Adjacent rows add their gaps together (`gap_bottom` of the upper row plus `gap_top` of the lower row). Hidden rows are ignored. If a shaped multi-part key crosses a row boundary, no gap is inserted at that boundary so the key stays continuous.

Long-press alternatives are declared per key:

```json
"keys": {
  "O": {
    "alternatives": ["Ó", "Ö", "Ő"]
  }
}
```

An alternative is only usable when the active layout can actually emit it, either through a visible key, a `shifted`/`altgr` definition, or an entry in `key_map`. Unreachable alternatives are skipped with a warning in the console. Keeping the accented characters in `key_map` while removing their visible keys is what allows the packaged `hu` **Compact** layout to stay small but still reach every accented letter. Alternatives follow Shift and CapsLock, so the popup shows the same letter case that will be emitted.

Layouts can also generate alternatives instead of listing them all:

```json
"alternative_include": [
  "accents",
  "digit_shift",
  "altgr",
  "altgr_shift",
  "rare_letters"
],
"auto_alternatives": ["altgr"]
```

The generated groups are:

- **`accents`** – accented letters from the layout `key_map`, attached to the visible key with the same base letter (via Unicode decomposition).
- **`digit_shift`** – the Shift-level values of the digit keys, taken from the effective shifted map (layout override or the active keymap). This lets the compact layout omit the per-digit `shifted` entries.
- **`altgr`** – printable, non-alphabetic AltGr (level 3) characters for the visible keys, read from the active `Gdk` keymap.
- **`altgr_shift`** – printable, non-alphabetic Shift+AltGr (level 4) characters, also from the active keymap. This is how symbols such as `°`, `ˇ` and `˘` become available.
- **`rare_letters`** – alphabetic AltGr/Shift+AltGr characters (for example `Ä`, `đ`, `ł`, `ß`); optional.
- **`shift`** – all Shift-level characters; opt-in, because they are already reachable with Shift.

`auto_alternatives` can additionally turn the layout's per-key `altgr`/`shifted` values into alternatives. No separate definition file is required: generation uses the layout JSON and the desktop keymap, and silently falls back to the explicitly declared alternatives when the keymap is unavailable.

The packaged `hu` **Compact** layout uses `accents`, `digit_shift`, `altgr`, `altgr_shift` and `rare_letters`, so its alternatives come from the layout and the active Hungarian keymap. Since generated alternatives give many keys a long-press popup, choose **Repeat first** in Settings if you prefer holding keys to repeat instead.

The old separate `labels`, `shifted`, `key_widths`, `key_heights`, `key_shapes` tables have been replaced by flattening them into the `keys` entries. **No legacy support remains**: every packaged layout has been migrated to this schema. The Hungarian package ships both `compact` and `full` variants.

## Language Packages & Auto Detection
Layouts are now organized into **language packages** under a `languages/` directory (system-wide: `/usr/share/viboard/viboard/languages/`, user: `~/.config/viboard/languages/`). Each language has its own folder containing a `layouts/` subdirectory with one or more layout variants:

```
languages/
  hu/
    layouts/
      default.json
      compact.json
  en/
    layouts/
      default.json
```

Each JSON file contains `language` (ISO 639-1 code) and `variant` (e.g. `"default"`) fields in addition to the standard layout fields (`id`, `label`, `rows`, `keys`, `key_map`).

Each language folder also contains a `metadata.json` file that names the default layout variant for portrait and landscape screens:

```json
{
  "id": "hu",
  "label": "Magyar",
  "system_codes": ["hu", "hu_HU", "Hungarian"],
  "default_portrait": "default",
  "default_landscape": "default"
}
```

Viboard selects the layout that matches the current screen orientation: portrait screens use `default_portrait`, landscape screens use `default_landscape`. The orientation is read from the active monitor and follows monitor changes event-driven, so rotating the screen switches layouts on Wayland as well as X11.

The language defaults can be overridden per language in **Settings** with the **Portrait Layout** and **Landscape Layout** selectors. Overrides are stored per language in `~/.config/viboard/settings.json`, for example:

```json
"languages": {
  "hu": {
    "layout_preferences": {
      "portrait": "hu",
      "landscape": "hu-full"
    }
  }
}
```

### Generated layouts from XKB

When the active system keyboard layout has no matching language package, Viboard imports it from the system XKB configuration. The import creates a **Compact** variant by default; the **Full**, **Full + Numpad** and **Mini** variants can be generated on demand from Settings:

- **Full** – a six-row PC layout with the function row and navigation cluster, without a numeric keypad.
- **Full + Numpad** – the same layout with a numeric keypad.
- **Compact** – the five-row main block: letters, numbers, punctuation, arrows and modifiers. Function keys **F1–F12** are available as long-press alternatives on the number row (`1`–`0`, `-`, `=`). The number row is hideable in **Settings → Layout → Hide rows**; when hidden, the QWERTY row below takes over its keys and function-key alternatives as long-press options.
- **Mini** – a four-row layout; the number row and rare punctuation are available through long-press on the visible keys. Function keys **F1–F12** are long-press alternatives on the top row: Q–P carry F1–F10, Tab carries F11 and Backspace carries F12.

The generated files are stored under `~/.config/viboard/languages/<language>/layouts/` with IDs such as `xkb-cz-full`, `xkb-cz-full-numpad`, `xkb-cz-compact` and `xkb-cz-mini`. They are normal layout files: you can inspect them, select them in the layout pickers, or set one as the orientation default. The first time a layout is generated a dismissible warning banner explains where it came from. Because the file remains on disk, the warning is not shown again for the same layout.

**Settings → Layout → Generated layouts** has a checkbox for each variant. **Regenerate selected layouts** rebuilds only the checked variants for the currently selected language, after a confirmation because existing generated files and any manual changes in them will be overwritten. The default is Compact. It refreshes existing files and creates the generated mirror for a packaged language too, but it never overwrites the packaged layouts or removes unchecked generated files. Generated layouts only mirror what the system keymap can type; characters that require an input method (for example CJK conversion or Vietnamese tone input) are not provided by this import.


### Locking the Layout

The header has a pin button next to the layout selector. When it is enabled the layout is locked and no longer follows screen orientation changes, so rotating the device keeps the current layout. While the lock is active the button is filled with the same colour as the keyboard keys, so it follows the selected theme; clicking it again unlocks the layout and returns to the layout for the current orientation.

The header also has an **Automatic visibility** button next to the pin and repeat buttons. It is the master switch for following text input focus: when checked, Viboard can show and hide itself automatically; when unchecked, all focus reports are ignored and the two options in **Settings → General → Automatic visibility** are disabled. The setting is stored as `auto_visibility_enabled`.

The same toggle is available in **Settings → Layout** as **Lock Layout**. The state is stored in `~/.config/viboard/settings.json`:

```json
"settings": {
  "layout_lock": true
}
```

### Key Repeat

The header repeat button next to the layout lock and the **Enable Key Repeat** checkbox in **Settings** are the master switch for holding a key to repeat it. The repeat interval defaults to 100 ms and can be changed in **Settings** with the **Repeat Interval** field (20–500 ms). The interval field stays editable even when key repeat is switched off.

The **Hold priority** selector in **Settings** controls what a long press does while key repeat is enabled:

- **Alternatives first** – keys with alternatives open the alternatives popup; other keys repeat.
- **Repeat first** – every repeatable key repeats, and alternatives are not shown.

When key repeat is switched off the priority is kept but has no effect: keys with alternatives still open the popup if alternatives are enabled, and other keys have no hold action. Switching repeat back on restores the selected priority. The **Show alternatives on long press** checkbox disables character-alternative handling independently of the repeat state. Modifier gestures are configured separately.

When the alternatives popup opens, keep holding and drag onto a character to select it; releasing emits the selected character. If no character is selected, the key's normal character is emitted. Moving the pointer past the gesture threshold before the hold delay starts gesture typing instead of opening the popup. Once key repeat has started, movement no longer switches to gesture typing, which avoids emitting the same word twice.

The repeat state is configured in **Settings → Typing** as **Enable Key Repeat**, and the values are stored in `~/.config/viboard/settings.json`:

```json
"settings": {
  "key_repeat_enabled": true,
  "key_repeat_interval_ms": 100,
  "hold_priority": "alternatives",
  "alternatives_enabled": true,
  "modifier_single_action": "oneshot",
  "modifier_double_action": "panel",
  "modifier_long_action": "locked",
  "modifier_long_press_delay_ms": 400
}
```

### Modifier Keys

Modifier keys (Shift, Ctrl, Alt and Super, on both sides) use the same state model:

- **One key** – the modifier applies to the next key event.
- **Locked** – the modifier stays active until it is turned off.
- **Direct** – the modifier key itself is emitted. **Emit once** sends it once and returns to off; **Emit locked** sends it on every tap and stays active.

Active modifier states are styled from the current theme with contrast-checked accent colors. **One key** uses an accent outline with a tinted background, **Locked** uses a filled accent background with an inset ring, and **Emit locked** uses a dashed accent border with diagonal hatching and no filled background. This keeps the states distinguishable by shape as well as color on every theme, including red ones. Caps Lock uses the locked style, and header modifier keys use the same three states.

Three gestures are configurable in **Settings → Modifier keys**:

| Gesture | Default | What it does |
|---|---|---|
| Single click | One key | Applies one key, lock, off or the options panel |
| Double click | Options panel | Restores the state before the first click, then applies its action |
| Long press | Locked | Applies one key, lock, off or the options panel |

The **Long-press delay** spin button under **Settings → Typing → Modifier keys** sets how long a modifier key must be held before its long-press action is triggered. The default is 400 ms and the value is stored as `modifier_long_press_delay_ms`. This threshold is independent of the character-alternatives and key-repeat delay used by regular keys.

The options panel is a pinned popover. For a long press it opens as soon as the hold threshold is reached, while the key is still held. For a single or double click it opens on release. It stays open until you click an option or click elsewhere. It contains:

- **Off**
- **1 key**
- **Locked**
- **Emit once**
- **Emit locked**

The Off, 1 key and Locked entries use icons; the direct entries use a send icon plus a label. On a theme without those icons, the panel falls back to text. Dismissing the panel without selecting an entry leaves the modifier unchanged.

Applying **Locked** while the modifier is already locked turns it off. Applying **One key** while it is already one-shot also turns it off. A single click on a locked modifier turns it off as well, even when the single-click action is configured to One key (with the options-panel action it still opens the panel). This gives a direct way out without opening the panel; a quick double click still triggers the double-click action and restores the pre-click state first.

Direct states are only available from the panel, so a normal click never emits the modifier key by accident. In the **Emit locked** state a single click keeps sending the modifier key itself. To leave it, set **Double click** or **Long press** to Off, Locked or Options panel, set **Single click** to Off, or choose Off in the picker.

The double-click picker works even when **Show alternatives on long press** is disabled: that setting only controls the character alternatives for regular keys. A double click restores the state from before the first click, so it does not leave a stray one-key or locked state behind. The panel opens after the second release.

The character-alternative popup for regular keys still uses hold-and-drag; the modifier options popover is click-based and remains open after release.

Key repeat treats the entire hold as one logical event: one-key modifiers stay active across every repeat and are only consumed when the key is released. Locked and direct-locked modifiers stay active after release.

The packaged Hungarian layouts now use a regular `Super_R` modifier instead of the old `Super_R_Press` helper key; the direct states provide the same function for every modifier.

### Automatic Layout Detection
viboard follows the active system keyboard layout by default. You can also choose **"Automatic (Follow System)"** manually in the **Settings** dialog (or tray menu). The app will:
- Query KDE (`org.kde.KeyboardLayouts`) for the active layout.
- Match it to the corresponding language package.
- Switch the on-screen layout accordingly.
- If no package matches the detected language or variant, generate a compact layout from the system XKB configuration and show a one-time warning banner. The full, full + numpad and mini variants can be generated from Settings. If XKB import is unavailable, fall back to **English**.

To add a new language without modifying source code:
1. Create `~/.config/viboard/languages/<lang>/layouts/default.json`.
2. Include the required fields (`id`, `label`, `rows`, etc.) plus `language` and `variant`.
3. Restart viboard or reload layouts.

## Testing

The test suite lives in `tests/` and uses [pytest](https://pytest.org). Run it from the source checkout:

```bash
python3 -m pytest
```

The GUI tests build a real `VirtualKeyboard` in an isolated `$HOME` and stub out hardware integration (uinput, the tray icon, system language detection), so no root privileges are needed. A display is required for those tests; they are skipped automatically when none is available.

Tests that build a real GTK window are marked `gui` automatically. For a fast feedback loop, run only the unit/controller tests:

```bash
python3 -m pytest -m "not gui"
```

The full suite can also run in parallel with [pytest-xdist](https://pytest-xdist.readthedocs.io/) (install it with `sudo apt install python3-pytest-xdist` or in a virtualenv):

```bash
python3 -m pytest -n auto
```

With Meson you can run the same suite via `meson test`:

```bash
meson setup builddir
meson test -C builddir
```

## Troubleshooting

### Input does not work

If viboard opens but pressing keys does not type anything, the `uinput` backend usually could not open `/dev/uinput`. When the backend cannot start, viboard shows a non-dismissible warning bar above the keys with the reason and the fix.

If the warning says `python-uinput is not installed`, the Python module was removed. This can happen when `apt autoremove` treats it as an orphaned dependency (for example after replacing the old `vboard` package). Reinstall it and mark it manual so it is not removed again:

```bash
sudo apt install python3-uinput
sudo apt-mark manual python3-uinput
```

Then restart viboard.

1. Check whether `uinput` exists and inspect its permissions:

```bash
ls -l /dev/uinput
```

2. Run the setup helper again as root:

```bash
sudo bash scripts/setup-uinput.sh
```

3. Reload `udev` rules and retrigger the device:

```bash
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput
```

4. Log out and back in, or reboot, so your desktop session picks up the updated device permissions.

5. If it still does not work, add your user to the `input` group and log out/in again:

```bash
sudo usermod -a -G input $USER
```

You can also start viboard from a terminal and look for errors such as `Could not initialize uinput backend ([Errno 13])`.

### Error: no such device
Make sure `uinput` module is loaded:
```bash
sudo modprobe uinput
```

To auto-load at boot:
```bash
echo 'uinput' | sudo tee /etc/modules-load.d/uinput.conf
```

### Error: Permission denied
Run uinput setup script:
```bash
sudo bash scripts/setup-uinput.sh
```

This installs the packaged `udev` rule at `/etc/udev/rules.d/70-viboard-uinput.rules` for system installs. If needed, reload `udev`, then log out/log in or reboot:

```bash
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput
```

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
