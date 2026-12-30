# Configuration and settings

This page is part of the Viboard documentation. See the [README](../README.md) for overview, installation and usage.

## Settings

The Settings dialog is organized into seven tabs:

- **General** – tray icon, start minimized and automatic visibility
- **Typing** – key repeat, hold priority, repeat interval, character alternatives, modifier gestures and their long-press delay
- **Prediction** – text prediction, touch typing, visual feedback, gesture algorithm and per-language dictionary settings (source, custom `.dic` file with automatic sibling `.aff` detection, inflected-form generation mode with an always-visible manual Generate/Cancel control, live subprocess progress/ETA, configurable pre-generation limit, an **Advanced limits…** dialog for per-language affix-expansion, swipe-morphology and suggestion-morphology budgets with descriptions and implications, and selectable prefix/suffix/chain/cross-product categories). **Text Prediction** is the master switch: disabling it also disables **Touch Typing** and stops dictionary loading for the keyboard.
- **Layout** – language, detected language, orientation layouts, Lock Layout and row visibility
- **Appearance** – per-profile theme, opacity, Alt Gr values, shifted values and keyboard font, with six window-mode/orientation pages; custom themes and the theme selector list are managed from **Manage themes…**
- **Header** – per-profile minimum height and the header item editor for each window-mode/orientation combination
- **System** – desktop support installation and status, GNOME Quick Settings indicator, window placement/docking and lock-screen height (controls are disabled with a tooltip when unavailable on the session)

The header opacity slider and theme selector edit the active profile's appearance; the corresponding controls on the **Appearance** tab stay in sync. **Lock Layout** is also available in **Settings → Layout**.

The **Hide rows** section on the Layout tab lists the rows that the active layout marks as hideable. Each row has a checkbox: checking it hides the row from the keyboard, unchecking it shows the row again. The section stays visible even when the layout has no hideable rows, but it shows a disabled hint explaining that the active layout cannot hide any rows. Row visibility is stored per layout in `settings.json`, under the language's `layout_states` entry.

The **Generated layouts** section on the Layout tab contains the **Arrangement** selector (**ANSI 104** / **ISO 105**, default **ISO 105**), the Full / Full + Numpad / Compact / Mini checkboxes and the regeneration button. Changing Arrangement saves `settings.xkb_arrangement` immediately and affects the next automatic or manual generation. ISO 105 includes the extra `LSGT` key and an L-shaped Enter; ANSI 104 omits `LSGT` and uses a wider Shift and single-row Enter. Widths use the existing half-key-unit grid, so both formats are close approximations rather than exact quarter-key geometry.

The **Show Tray Icon** option in **Settings → General** controls whether viboard creates a tray icon. It is enabled by default. Disabling it only removes the icon: closing the window still hides viboard and the application keeps running. Without a tray icon, launch Viboard again or run `viboard --toggle` to show the hidden window. If **Show automatically when a text field is focused** is off or focus reporting is unavailable on the session, a short reminder dialog explains this when the tray icon is turned off while the window is hidden. The setting is stored as `tray_icon_enabled` in `settings.json`.

**Start Minimized** is independent of the tray icon. A minimized start hides the window; without a tray icon, relaunching Viboard or `viboard --toggle` shows it again.

### Application lifecycle

- Closing the normal window only hides it; viboard keeps running in the background.
- The process exits only through an explicit **Quit** action (header menu, tray menu, or the GNOME Quick Settings indicator) or a termination signal (`SIGINT`, `SIGTERM`, `SIGHUP`).
- Closing the keyboard from the lock-screen header (built-in close button or **Close** widget) is an explicit exception: it closes viboard completely so KWin can launch it again from the lock screen.
- Closing the window and toggling the tray icon are independent: hiding the tray icon does not make window close quit the application.
- If the keyboard window receives keyboard focus for any reason, a non-dismissible warning strip explains that an on-screen keyboard must not take focus from the text field, and that the only expected cause is missing or not-yet-working desktop support (KDE window rule or GNOME Shell extension). The only recommended fix is repairing it in **Settings → System → Desktop support** and restarting Viboard if needed. The strip hides again when the keyboard loses focus.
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
    "xkb_arrangement": "iso105",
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

- **`settings`** stores the global and window settings: text prediction, gesture typing, key repeat, modifier gestures, tray icon, GNOME Quick Settings indicator (`gnome_indicator_enabled`), start minimized, language, generated-layout arrangement (`xkb_arrangement`, `iso105` by default or `ansi104`) and window placement (`window_mode`, `dock_height`, `dock_monitor`, `dock_last_output`), plus the per-profile appearance object (`appearance`) containing the theme id, opacity, Alt Gr/shifted display, keyboard font family and the header layout for each of the six profiles (floating/docked/lock screen × portrait/landscape).
- **`languages`** groups everything tied to a language.
  - **`layout_preferences`** stores the portrait and landscape layout choices.
  - **`layout_states`** stores per-layout user state, such as hidden rows. Each layout is keyed by its layout `id`, and each row by its row `id`.
  - **`dictionary`** stores per-language Hunspell settings: source, dictionary and affix paths, generation mode and pre-generation limit, enabled form categories, and the generation/swipe/suggestion limit groups.

The file is written atomically. You can manually edit it or use the built-in interface controls to customize viboard.

### Docked panel mode

**Settings → System → Window placement** can dock viboard to the top or bottom edge. On Wayland sessions with layer-shell support (for example KDE Plasma Wayland) docked mode uses the layer-shell protocol and an exclusive zone, so maximized windows do not cover the keyboard and the workspace shrinks by the keyboard height, similarly to a Plasma panel. On GNOME Wayland with the Viboard GNOME Shell extension active, docked mode uses an extension-owned workspace strut and the extension positions the keyboard window on the selected monitor edge. On X11 sessions (KDE, GNOME, XFCE, IceWM and other generic X11 desktops) viboard uses an EWMH dock window (`_NET_WM_WINDOW_TYPE_DOCK`) and `_NET_WM_STRUT_PARTIAL` / `_NET_WM_STRUT` properties to request the same edge reservation; whether and how other windows avoid the panel depends on the window manager honoring those hints. On GNOME X11 with the extension active, the extension can provide the same Shell-side docking instead. Hiding the window through the tray icon or `viboard --toggle` releases the reserved space again.

On KDE Plasma, the installed KWin window rule remembers the floating window position, so hiding and showing the keyboard does not move it back to the centre. KWin 6.1–6.6 only keeps the remembered value for the running session; Plasma 6.7 persists it across restarts. Existing installations need the **Install / Repair Desktop Support** button in **Settings → System → Desktop support** once to add the new rule attribute. On GNOME, the same button installs and enables the bundled GNOME Shell extension (listed as **Viboard GNOME Shell Integration** in GNOME's Extensions app); the first installation needs one logout/login on GNOME Wayland so the Shell picks up the new extension. In a Flatpak or Snap sandbox the button exports the desktop support bundle instead (a `.kwinrule` on KDE or a GNOME Shell extension zip on GNOME).

- **Docked height** is always editable, including while the window is floating. It sets the panel height in pixels. While docked, the height can also be dragged with the thin handle on the panel's inner edge: a large numeric preview and a full-width horizontal guide line mark the projected panel edge, the new height is applied on release in 10 px steps and saved to the settings, and double-clicking the handle resets it to the default height. **Resize handle height** sets how thick the draggable strip is in pixels, making it easier to grab on touch screens.
- **Docked monitor** supports three policies:
  - **Built-in display** keeps the keyboard on the internal panel (connector names starting with `eDP-`, `LVDS-` or `DSI-`). It falls back to the other policies when no internal panel is available.
  - **Active display** follows the monitor of the focused window. On touch screens, tapping a text field activates that window and moves the keyboard there.
  - **Last used display** restores the monitor where the panel was last placed.

On KDE Plasma Wayland the monitor lookup uses KWin's D-Bus information; on GNOME with the extension active it uses the extension's monitor and active-window information; on X11 without the extension it uses GDK/XRandR output information and the root `_NET_ACTIVE_WINDOW` property. Neither path runs external helper programs such as `kscreen-doctor`, `xrandr` or `qdbus`. Docked mode is available on Wayland sessions whose compositor implements layer-shell or has the Viboard GNOME Shell extension active, and on X11 sessions with an EWMH-capable window manager (or the GNOME Shell extension active on GNOME X11). On multi-monitor X11 setups, some window managers only honor struts on the primary monitor or on certain screen edges; the panel still docks visually, but workspace reservation can be limited by the WM. On GNOME Wayland the extension provides layout detection, XKB configuration, focus-driven automatic show/hide (including during keyboard window moves/resizes), window-list cleanup, docked panels with workspace reservation, monitor policies and the Shell resize guide, keeps the keyboard visible above the GNOME Overview / application grid, and provides the optional GNOME Quick Settings indicator (show/hide, Settings, Quit). Saved floating size and position are restored when the window is shown. While GNOME's built-in screen keyboard is visible, Viboard hides and pauses automatic show to avoid two keyboards. The lock-screen overlay and explicitly replacing GNOME's built-in screen keyboard remain unimplemented (replacement is deferred until lock-screen safety is solved). GNOME Wayland currently starts with the XWayland fallback (`GDK_BACKEND=x11`; see the GNOME limitations below), and GNOME X11 uses the EWMH docked panel when the extension is not active (or the extension's Shell-side docking when it is).

- **GNOME Quick Settings indicator:** **Settings → System → Show GNOME Quick Settings indicator** (stored as `gnome_indicator_enabled`, enabled by default) adds a Viboard toggle to GNOME's Quick Settings menu while Viboard is running. The toggle shows/hides the keyboard; the attached menu has Settings and Quit. It requires the Viboard GNOME Shell Integration extension to be active.
- **GNOME built-in screen keyboard:** when GNOME's own on-screen keyboard becomes visible, the extension reports it to Viboard, which hides the Viboard window and ignores focus-driven auto-show until the built-in keyboard closes. Explicitly replacing GNOME's built-in keyboard through GSettings is deferred until lock-screen safety is solved; Viboard does not disable it.

**GNOME integration limitations and notes:**

- **Lock-screen overlay:** not implemented; the extension stays in `user` session mode and GNOME's built-in lock-screen keyboard is the fallback.
- **Built-in OSK replacement:** only visibility sync is implemented while GNOME's built-in OSK is visible; replacing it is deferred as noted above.
- **Graphics backend:** GNOME Wayland currently starts Viboard as an XWayland client (`GDK_BACKEND=x11`, unless already set). This keeps floating `window.move()`/saved-position restore and the window hints used by the Shell extension reliable; key injection still uses `uinput`. Native Wayland window placement/window-management integration is not implemented or tested yet, so forcing `GDK_BACKEND=wayland` is unsupported and XWayland is required for the current default.
- **Focus reporting:** automatic show/hide combines Shell stage key focus, `IBusManager` focus-in/out and `Main.inputMethod` activity. Applications that emit none of those signals may need manual show from the Quick Settings indicator, tray or `--toggle`.
- **Extension install/update:** the per-user extension needs one logout/login on GNOME Wayland after its first installation or an update. The extension targets GNOME Shell 45–50 and has been verified on GNOME Shell 50.1.
- **GNOME X11:** uses the EWMH docked panel when the extension is not active and has no lock-screen overlay; when enabled, the extension can also provide focus/window-list cleanup and Shell-side docking.
- **Known GNOME Wayland limitation — launcher/dock resizing:** docked Viboard reserves space through a GNOME Shell workarea strut. Shell extensions that derive their own size from the monitor workarea, such as Ubuntu Dock / Dash to Dock on the left or right edge with "extend to screen edges" enabled, will shrink or shift while the Viboard panel is docked (for example, Ubuntu Dock's height follows the reduced workarea height). This is standard GNOME workarea behavior rather than a Viboard strut error; Viboard does not patch the other extension's private geometry because that would be fragile across versions. Switching Viboard to floating mode (or hiding it) releases the strut and lets the workarea and such panels return to their normal size.

### Appearance

There are six appearance profiles, one for each combination of window mode and screen orientation:

- `floating_portrait` – floating window on a portrait monitor
- `floating_landscape` – floating window on a landscape monitor
- `docked_portrait` – docked panel on a portrait monitor
- `docked_landscape` – docked panel on a landscape monitor
- `lockscreen_portrait` – lock-screen overlay on a portrait monitor
- `lockscreen_landscape` – lock-screen overlay on a landscape monitor

The screen orientation is the same monitor geometry used to select the portrait and landscape keyboard layouts. The profile follows screen rotation even when **Lock Layout** keeps the keyboard layout unchanged. Each profile stores a theme id (`theme`), `opacity`, `show_altgr_values`, `show_shifted_values`, keyboard font (`key_font_family`), and its header configuration under `settings.appearance.<profile>`:

```json
"appearance": {
  "floating_portrait": {
    "theme": "onboard",
    "opacity": "0.90",
    "show_altgr_values": false,
    "show_shifted_values": "off",
    "key_font_family": "",
    "header": {
      "enabled": true,
      "show_close": true,
      "height": 48,
      "left": ["layout_lock", "key_repeat", "auto_visibility", "layout_selector"],
      "center": ["title"],
      "right": ["opacity", "menu"]
    }
  },
  "floating_landscape": {
    "theme": "onboard",
    "opacity": "0.90",
    "show_altgr_values": false,
    "show_shifted_values": "off",
    "key_font_family": "",
    "header": {
      "enabled": true,
      "show_close": true,
      "height": 48,
      "left": ["layout_lock", "key_repeat", "auto_visibility", "layout_selector"],
      "center": ["title"],
      "right": ["opacity", "menu"]
    }
  },
  "docked_portrait": {
    "theme": "slate",
    "opacity": "0.95",
    "show_altgr_values": true,
    "show_shifted_values": "non_letters",
    "key_font_family": "Noto Sans",
    "header": {
      "enabled": true,
      "show_close": true,
      "height": 52,
      "left": ["layout_lock", "layout_selector"],
      "center": ["title"],
      "right": ["opacity", "menu"]
    }
  },
  "docked_landscape": {
    "theme": "slate",
    "opacity": "0.95",
    "show_altgr_values": true,
    "show_shifted_values": "non_letters",
    "key_font_family": "Noto Sans",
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

The example shows the four normal-window profiles; the two `lockscreen_*` profiles have the same shape and default to opacity `1.00`.

Older configuration files with only `floating` and `docked` entries are migrated on read: each legacy entry seeds both orientation profiles of that window mode, so the existing look is kept after upgrading. Legacy `style_variant`/`bg_color` pairs are converted to theme ids: built-in colours map to the matching system preset, while other colours become user themes named `Custom r,g,b` in `themes.json`. Missing or unknown theme ids fall back to the default `onboard` theme with a warning banner. Missing lock-screen profiles are seeded from the matching normal profile for the current window mode while keeping the lock screen's historical fully opaque appearance (`opacity: "1.00"`). A newer profile entry takes precedence over the legacy entry for that window mode.

### Themes

Themes are separate from profiles and are stored in two files:

- `viboard/data/system-themes.json` ships with Viboard and defines the read-only presets (the Onboard Droid theme plus the colour presets). Its keys are theme ids and each entry has a `name`, a `style` and style-specific `params`. `default_selector` defines the initial order shown in the theme selector.
- `~/.config/viboard/themes.json` stores the user's themes, optional overrides of system presets (same id as the system entry) and the ordered `selector` list of theme ids shown in the theme chooser and header theme menu. A preset does not have to be copied to be referenced by a profile, but **Manage themes…** can duplicate it into the user collection or add/remove/reorder entries in the selector.

```json
{
  "schema": 1,
  "themes": {
    "user-1f3c2a4b": {
      "name": "My Pink",
      "style": "enhanced",
      "params": { "bg_color": "255,105,183" }
    }
  },
  "selector": ["onboard", "user-1f3c2a4b", "pink"]
}
```

The available styles are `onboard` (fixed palette, no parameters) and `enhanced` (derives its palette from the `bg_color` parameter and supports optional `backdrop_blur`, `background_opacity`, `key_opacity` and `header_opacity` parameters, defaulting to blur off and all component opacities to `1.0`). Changes in the theme editor are previewed live on the keyboard (including blur and component opacities); the theme is only written to `themes.json` when **Save** is pressed, while **Cancel** or closing the dialog restores the current theme. Styles are implemented under `viboard/styles/` with their CSS templates; the CSS renderer under `viboard/renderers/` substitutes the tokens produced by the style. Deleting a user theme that is referenced by a profile reassigns those profiles to the default theme; a corrupt or newer-schema `themes.json` is left untouched and only the system presets are used.

**Backdrop blur** (`backdrop_blur: true`) asks the compositor to blur the desktop behind the translucent keyboard window. On KDE Plasma it is implemented through the KWin X11 blur-behind region property or the native Wayland `org_kde_kwin_blur` protocol, so the compositor keeps the blur dynamic as the background changes. The blur is requested for the whole window region and is active only while the profile's global **Opacity** is `1.00`. Lowering the global opacity below `1.00` temporarily suspends the blur request; returning it to `1.00` restores the blur automatically. Hiding the window or switching to a theme without `backdrop_blur` also clears the request. GNOME and other X11/Wayland compositors that are not KDE Plasma fall back to the normal translucent rendering (no blur) and show a dismissible warning when a blur theme is active at global opacity `1.00`. The lock-screen overlay does not request backdrop blur and renders the theme without blur.

The system presets include three ready-made glass themes: **Glass Dark**, **Glass Slate** and **Glass Lavender**. They enable `backdrop_blur` and use reduced background/key/header opacities; the profile global opacity still has to be `1.00` for the blur to be active.

**Component opacities** are theme parameters of the `enhanced` style. `background_opacity` controls the keyboard window background, `key_opacity` controls key and modifier surfaces, and `header_opacity` controls the header bar background and header button hover/pressed surfaces. Text labels and icons stay opaque in all three cases. The profile's global **Opacity** remains the master multiplier for every group; component opacities default to `1.0`. Use global opacity `1.00` together with a lower `background_opacity` (and optionally lower key/header opacity) for a glass-style blurred keyboard.

Gesture typing visual feedback is also theme-aware: the `onboard` style keeps the default cyan swipe trail, while the `enhanced` style derives its trail colour from the theme accent, adjusts it for contrast against the key surfaces and draws a subtle contrasting halo so it stays visible over light, dark and glass backgrounds. Theme-editor previews update this colour live as well.

**Settings → Appearance** has six pages, including **Lock screen ▯** and **Lock screen ▭** (the compact tab labels use ▯ for portrait and ▭ for landscape; full names appear in tooltips, dropdowns and confirmation dialogs). The page matching the active window/profile opens first. Each page contains the theme combo, a **Manage themes…** button, opacity slider, Show Alt Gr values checkbox, Shifted values combo and Keyboard font control for that profile. The theme combo and header theme menu list the entries in the user's selector order; the active theme remains visible even if it is removed from the selector. Changes to the active profile apply immediately to the live keyboard; changes to another profile are saved and take effect when that window mode/orientation becomes active. The lock-screen overlay has its own configurable appearance, including a configurable opacity. Text prediction and swipe typing remain disabled there.

The **Keyboard font** control applies to key labels (primary, Shift and Alt Gr) and to the long-press alternatives popup. It stores only the font family; key sizes keep using the existing dynamic scaling and fit-to-key behavior. An empty `key_font_family` uses the system/GTK theme default font. Choose a font with the picker or press **Default** to return to the system font. If a selected font does not contain a character used by the active layout, Pango falls back to another installed font for that glyph. The header, suggestions and settings dialog keep the system UI font.

At the bottom of the Appearance tab, in a separate bar below a divider, a **Copy appearance** section has a **Copy from** selector and a **Copy** button. **Copy** copies only the visual appearance settings (theme, opacity, Alt Gr/shifted display and keyboard font) from the selected profile into the currently displayed profile; the target profile's header is left unchanged. A confirmation dialog warns before the appearance settings are replaced. When the target profile is active, the copied appearance is applied immediately; otherwise it is saved for later. The header is copied separately from the Header tab.

**Profile selection is live preview.** Opening the Settings dialog selects the current active profile without changing anything. Switching to another profile in the Appearance or Header tab automatically activates that profile as a one-off preview: the keyboard is shown if hidden, the profile's appearance and header apply immediately, and the other profile tab follows the same selection. For floating and docked profiles the normal window also switches to that window mode: a floating profile switches to floating, a docked profile switches to docked (keeping the current top/bottom edge when already docked, otherwise docking to the bottom), and a lock-screen profile previews in docked-bottom mode on the desktop to match the real bottom-anchored overlay. Selecting the original automatic profile again, closing the Settings dialog, hiding the keyboard, or pressing the preview banner's **Return to current profile** button discards the preview and restores the window mode that was active before the preview started. Orientation changes, explicit docking/floating changes, window rebuilds and screen lock/unlock also clear the preview. The Settings window is application-owned and independent of the keyboard window (no transient parent). It stays open with the same tab/profile selection and the same dialog instance across floating/docked window rebuilds; Window placement changes also apply immediately while it is open. While a preview is active, both Appearance and Header tabs show a clearly styled info banner reading **Previewing: …** (and the dialog title includes **Preview: …**); the banner is hidden when the current automatic profile is shown. When previewing a lock-screen profile on the desktop, the normal window renders the complete allowed header using desktop capabilities; the real lock-screen overlay still filters backend-dependent widgets as described below.

### Header layout

Each profile's header configuration lives under `settings.appearance.<profile>.header`. `height` is a minimum height in pixels. It accepts values between 16 and 400, defaults to 48, and is stored separately for each of the six profiles. The bar is never shorter than the configured value; GTK grows it further when its controls need more room. Removing header items lowers the natural content height, which lets the configured minimum take effect. The header height setting does not use `0`; set `enabled` to `false` to hide the header for a profile.

The menu button follows the header bar's actual height, so it stays a square, touch-friendly target in every profile even when the content makes the bar taller than the configured minimum.

**Settings → Header** has six pages, including **Lock screen ▯** and **Lock screen ▭**, each with its own minimum height. The page matching the active window/profile opens first. All values are always editable, including while another profile is active, and are applied when that profile is shown. The toplevel window title remains `Viboard` even when the header or its visible title is disabled, so desktop window rules (keep above, no focus, skip taskbar) keep matching. Each page also has a **Show header** checkbox that enables or disables the header for that profile; disabling the active profile's header removes it immediately, and re-enabling it restores it without rebuilding the window. In floating mode a hidden minimal CSD titlebar remains registered so the compositor keeps the window's resize borders and corners available while the visible header is off; it takes no visible space above the keys. The floating keyboard window can also be moved by starting a primary-button drag on any non-interactive background area (margins, gaps or labels); starting a drag on a button or other interactive control still belongs to that widget. Docked and lock-screen surfaces are not movable this way. For the lock-screen profiles this checkbox is disabled and the header is always shown. Keep in mind that hiding the header also hides its menu, so the tray icon or an already open settings dialog is needed to bring it back.

Each page also has a **Show title** checkbox and a **Title text** field for the title in the centre of the header. The text is stored per profile as the `title` item's `options` under `center` (`{"id": "title", "options": {"text": "..."}}`); leaving it empty uses the application name. The title text accepts Pango markup, for example `<b>bold</b>`, `<i>italic</i>`, `<u>underlined</u>` or `<span foreground="#34c5c7" size="large">coloured</span>`; plain emoji and Unicode characters work as before. If the markup is invalid, the field falls back to showing the text literally instead of failing to render. Hiding the title keeps the custom text stored, so it returns when the title is shown again. The title can also be hidden by removing the `title` item from `center`; toggling **Show title** back on restores it.

The same pages contain side-by-side **Left side** and **Right side** item editors. Both lists are shown in visual left-to-right order. Each row has **↑** / **↓** to move the item within its side, **↔** to move it to the other side, and **✕** to remove it. **Add widget** lists the entries from the header registry: layout lock, key repeat, automatic visibility, dock to bottom, dock to top, layout selector, theme selector, reload layout, close, opacity slider, menu, **Key**, separator and spacer. Stateful controls can appear only once per profile; **Key**, **Separator** and **Spacer** can be added repeatedly. Changes are applied to the live header and saved immediately. The centre title is fixed for now and is not part of the left/right editor.

**Dock to bottom** and **Dock to top** are optional toggle buttons and are not part of the default header. Adding one and clicking it docks the keyboard to that screen edge; clicking the active toggle again returns to floating mode. Clicking the other toggle moves the panel to the opposite edge. The active dock toggle is shown in the checked header-button style.

The optional **Theme selector** shows the current theme's short name (for example **Onboard** for **Onboard Droid Theme**, or **Black**) and opens a radio menu listing the entries in the user's theme selector order (plus the active theme if it was removed from the selector); the **Settings → Appearance** theme combo shows the full preset name. It is not part of the default header. Selecting a theme applies it immediately to the active profile, updates the matching profile theme combo on the **Settings → Appearance** tab and is stored under `settings.appearance.<profile>`. The opacity slider in the header likewise changes the active profile's opacity only.

The optional **Reload layout** widget is an icon button that reloads the active layout file from disk, rebuilding the keys without restarting Viboard. Its `rediscover_layouts` boolean option (default `false`) additionally rescans the language layout directories, so newly added or removed layout files appear in the layout selector in the same action. Changes are applied and saved immediately. It is not part of the default header.

The lock-screen overlay now uses the same configurable `Gtk.HeaderBar` implementation instead of a separate custom bar. The built-in close button and the optional **Close** widget both close the lock-screen keyboard completely. Header items that open popup menus or external windows are handled by two rules:

- **Static lock-screen policy:** `auto_visibility`, `dock_bottom`, `dock_top` and `menu` can never be stored in a `lockscreen_*` profile header. They are filtered from stored data, disabled in the lock-screen Add widget menu, rejected by the controller and omitted when copying a header into a lock-screen profile.
- **Backend capabilities:** allowed widgets such as `layout_selector` and `theme_selector` require the `popup_surfaces` lock-screen capability. The current Plasma lock-screen overlay advertises no such capabilities, so these widgets stay configured but are not rendered there. A future lock-screen backend that advertises the capability renders them automatically. Desktop preview uses normal desktop capabilities and therefore shows them.

The built-in window close button is a `Gtk.HeaderBar` window control: it cannot be moved into the left/right item lists, but it can be hidden per profile with the **Show close button** checkbox above the editors. On lock-screen profiles the close button cannot be hidden, so this checkbox is disabled and locked on. Hiding it also frees the theme-dependent window-control slot in the header. The registry also provides an optional **Close** widget, which is not part of the default header: it can be placed on either side, reordered like any other item, and calls the same window-close behaviour. Use it together with the checkbox if you want to move the close action into the editable header layout.

At the bottom of the Header tab, in a separate bar below a divider, a **Copy header** section has a **Copy from** selector and a **Copy** button. **Copy** copies only the header configuration (height, visibility, close button, title settings and left/centre/right items with their options) from the selected profile into the currently displayed profile; the target profile's appearance settings are left unchanged. Items forbidden by the static lock-screen policy are omitted when the target is a lock-screen profile. A confirmation dialog warns before the header is replaced. When the target profile is active, the copied header is rebuilt immediately; otherwise it is saved for later. Switching the profile page previews it exactly as described in the Appearance section, and the same preview banner is shown below the profile tabs. Appearance and header are copied separately and independently.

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

- `key` – the key to send (default `Esc`). It can be a named key from the key map (`Tab`, `Esc`, `Enter`, `Backspace`, `Delete`, `Home`, `End`, `PageUp`, `PageDown`, `F1`–`F12`, arrows, ...) or a single character (`é`, `!`, `a`), which is resolved through the active layout including Shift/Alt Gr. A configured modifier key behaves like the corresponding keyboard modifier and its header button follows the same visual states as the on-screen modifier key: one key (outlined tint), locked (filled with inset ring) and emit locked (dashed border with diagonal hatching). It returns to the normal state when the modifier is consumed or switched off. In the settings dialog the key fields show a filtered completion list while typing, containing common key names plus the active layout's keys and characters; clicking an entry inserts it.
- `label` – optional text shown on the button. When empty, the active layout's label for the key (or the key name) is shown.
- `width` – same as above: `0` uses the automatic width, a positive value sets a fixed width in pixels.
- `alternatives` – a list of `{"key": ..., "label": ...}` entries. Holding the key shows them in the same in-window alternatives popup used by keyboard keys; releasing without selecting sends the primary key. The global alternatives and key-repeat settings apply as they do for regular keys. The popup is rendered inside the keyboard window (no additional window or popup surface), so the widget is also suitable for the lock-screen overlay.

### Migrating from vboard

Viboard uses a separate configuration directory and the current JSON schema. The old `vboard` INI configuration is not imported; recreate the settings through the settings dialog. Layout packages can still be copied into `~/.config/viboard/languages/`.

### Locking the Layout

The header has a pin button next to the layout selector. When it is enabled the layout is locked and no longer follows screen orientation changes, so rotating the device keeps the current layout. While the lock is active the button is filled with the same colour as the keyboard keys, so it follows the selected theme; clicking it again unlocks the layout and returns to the layout for the current orientation.

The header also has an **Automatic visibility** button next to the pin and repeat buttons. It is the master switch for following text input focus: when checked, Viboard can show and hide itself automatically; when unchecked, all focus reports are ignored and the two options in **Settings → General → Automatic visibility** are disabled. The setting is stored as `auto_visibility_enabled`. On sessions without focus reporting the setting group and the matching header button are disabled, and their tooltip explains why.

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

When key repeat is switched off the priority is kept but has no effect: keys with alternatives still open the popup if alternatives are enabled, and other keys have no long-press action. Switching repeat back on restores the selected priority. The **Show alternatives on long press** checkbox disables character-alternative handling independently of the repeat state. Modifier gestures are configured separately.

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

Three gestures are configurable in **Settings → Typing → Modifier keys**:

| Gesture | Default | What it does |
|---|---|---|
| Single click | One key | Applies one key, lock, off or the options panel |
| Double click | Options panel | Restores the state before the first click, then applies its action |
| Long press | Locked | Applies one key, lock, off or the options panel |

The **Long-press delay** spin button under **Settings → Typing → Modifier keys** sets how long a modifier key must be held before its long-press action is triggered. The default is 400 ms and the value is stored as `modifier_long_press_delay_ms`. This threshold is independent of the character-alternatives and key-repeat delay used by regular keys.

The options panel is a pinned panel rendered inside the keyboard window. For a long press it opens as soon as the hold threshold is reached, while the key is still held. For a single or double click it opens on release. It stays open until you click an option or click elsewhere. It contains:

- **Off**
- **1 key**
- **Locked**
- **Emit once**
- **Emit locked**

The Off, 1 key and Locked entries use icons; the direct entries use a send icon plus a label. On a theme without those icons, the panel falls back to text. Dismissing the panel without selecting an entry leaves the modifier unchanged.

Applying **Locked** while the modifier is already locked turns it off. Applying **One key** while it is already one-shot also turns it off. A single click on a locked modifier turns it off as well, even when the single-click action is configured to One key (with the options-panel action it still opens the panel). This gives a direct way out without opening the panel; a quick double click still triggers the double-click action and restores the pre-click state first.

Direct states are only available from the panel, so a normal click never emits the modifier key by accident. In the **Emit locked** state a single click keeps sending the modifier key itself. To leave it, set **Double click** or **Long press** to Off, Locked or Options panel, set **Single click** to Off, or choose Off in the options panel.

The double-click options panel works even when **Show alternatives on long press** is disabled: that setting only controls the character alternatives for regular keys. A double click restores the state from before the first click, so it does not leave a stray one-key or locked state behind. The panel opens after the second release.

The character-alternative popup for regular keys still uses hold-and-drag; the modifier options panel is click-based and remains open after release.

Key repeat treats the entire hold as one logical event: one-key modifiers stay active across every repeat and are only consumed when the key is released. Locked and direct-locked modifiers stay active after release.

The direct modifier states provide the direct-modifier behavior for every modifier, so no dedicated helper key is needed.

### Automatic Layout Detection
viboard follows the active system keyboard layout by default. You can also choose **"Automatic (Follow System)"** manually in the **Settings** dialog under **Settings → Layout → Language**. The app will:
- Query KDE (`org.kde.KeyboardLayouts`), GNOME (`org.gnome.desktop.input-sources` via GSettings) or the X11 XKB extension for the active layout.
- Match it to the corresponding language package.
- Switch the on-screen layout accordingly.
- If no package matches the detected language or variant, generate a compact layout from the system XKB configuration and show a warning banner. The XKB model and options are read from KDE's `kxkbrc`, GNOME's GSettings `xkb-model` / `xkb-options`, or the X server's `_XKB_RULES_NAMES` property on generic X11 sessions. The Full, Full + Numpad, Compact and Mini variants can be generated from Settings using the selected ANSI 104 or ISO 105 arrangement (ISO 105 by default). Only the English ANSI 104 compact fallback is bundled; other languages require the system XKB data. If layout detection or XKB generation fails, Viboard falls back to English and shows a dismissible warning banner with the error and suggestions (choose a language/layout in Settings, add a user layout package, or install `libxkbcommon`, xkeyboard-config/`xkb-data` and `python3-uinput` and check `/usr/share/X11/xkb` access). If XKB import is unavailable, fall back to **English**.

To add a new language without modifying source code, follow the instructions
in [layouts.md](layouts.md#a-completely-new-language).
