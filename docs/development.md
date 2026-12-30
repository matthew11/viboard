# Development

This page collects development-related notes. See also [GESTURE_TYPING.md](../GESTURE_TYPING.md) and the [script documentation](../scripts/README.md).

## Development process

Development is primarily carried out by large language models (LLMs). Testing is done jointly by the LLM and human contributors: automated tests are written and run with LLM assistance, while human contributors provide review and real-world verification. Human review and testing remain essential parts of the workflow.

## Development tooling

Lint, type checking and coverage tooling lives in a local virtualenv that can reuse the system GTK/PyGObject packages:

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

Run the checks from the source checkout:

```bash
.venv/bin/ruff check viboard tests
.venv/bin/mypy
```

Ruff configuration and the current mypy scope live in `pyproject.toml`. The mypy gate starts with the typed core modules and is expanded module by module; add newly typed modules to the `files` list when they are clean. CI runs the same two checks plus a duplicate-code gate in a separate `quality` job and enforces the coverage threshold from the pytest job (currently `fail_under = 84.0`).

The duplicate-code gate uses pylint's `R0801` checker at 10 similar lines; the two descoped gesture algorithms (`shape_match.py` and `contour_match.py`) are the only exclusions:

```bash
.venv/bin/pylint --disable=all --enable=duplicate-code \
  --ignore=shape_match.py,contour_match.py --min-similarity-lines=10 viboard
```

Install the git hooks once per checkout to run the same ruff and mypy checks before every commit:

```bash
.venv/bin/pre-commit install
```

The configured hooks run `ruff check --fix` on changed Python files and `mypy` on the project scope.

A packaging test verifies that version numbers stay in sync across `viboard/constants.py`, `meson.build`, `debian/changelog`, `AUR/PKGBUILD` and the AppStream metainfo file.

Property-based tests use [Hypothesis](https://hypothesis.readthedocs.io/) for the layout/template validators and Hunspell affix expansion. They are pure Python tests, so run `tests/test_property_validation.py` together with the other non-GUI tests when changing those validators.

## Logging

Modules log through `logging.getLogger(__name__)` under the `viboard` logger configured by `viboard/logging_setup.py` at application startup. The default level is `INFO`; set `VIBOARD_LOG_LEVEL=DEBUG` for detailed diagnostics, including recoverable desktop-integration errors. Logs are written to `stderr`, while the `pre_generation` worker keeps its JSON-lines protocol on `stdout`. For optional operations that are allowed to fail without aborting the caller, use `best_effort(...)` from `viboard.logging_setup` instead of a silent `except Exception: pass`.

## What's new since the vboard fork

Viboard started as a fork of vboard and has since grown its own feature set and architecture. The larger additions include:

- **New identity:** Viboard uses its own application ID (`io.github.matthew11.viboard`), separate configuration directory (`~/.config/viboard`), JSON-based settings format, new application icon and a monochrome symbolic tray icon.
- **Language packages and layouts:** layouts are organized into per-language packages with portrait and landscape defaults, symbolic `key_map` definitions, configurable row metadata with hideable rows and key takeover, and a layout lock that ignores screen rotation.
- **Arbitrary uinput keys:** any key supported by the Linux `uinput` backend can be placed on the keyboard through a layout file using symbolic evdev names in `key_map` (for example `KEY_F13`, media keys or `BTN_*` buttons). The original vboard only supported a fixed, hardcoded set of keys.
- **Automatic XKB layouts:** only an English ANSI 104 compact fallback is bundled; other languages are imported from the system XKB configuration, with Compact, Full, Full + Numpad and Mini variants generated from Settings and ANSI 104 / ISO 105 arrangement support.
- **Typing and modifiers:** configurable key-repeat interval and hold priority, a long-press character alternatives popup, configurable single-click/double-click/long-press modifier gestures with a pinned options panel, and Alt Gr/shifted secondary key hints.
- **KDE Plasma integration:** dockable panel mode with top/bottom placement, workspace reservation, drag resizing and monitor policies; lock-screen overlay above the Plasma lock screen; automatic show/hide driven by KWin text-input focus; `zwp_input_panel_v1` support for Plasma's On-Screen Keyboard applet; KWin window-rule management and a development launcher.
- **GNOME Shell integration:** bundled `Viboard GNOME Shell Integration` extension with a D-Bus bridge for focus-driven show/hide, window-list/attention cleanup, saved floating geometry, docked panels with workarea struts and resize guide, keyboard visibility above the Overview/app grid, a Quick Settings indicator, and GNOME built-in OSK visibility sync. GNOME lock-screen support and explicit built-in OSK replacement remain deferred.
- **X11 and generic desktop support:** automatic XKB layout detection and XKB model/options import on X11, EWMH docked panel mode with top/bottom placement and monitor policies, composited window opacity, and a shared display-server abstraction separating X11/Wayland mechanisms from KDE/GNOME/generic desktop integration.
- **Configurable header and appearance:** separate appearance and header settings for floating/docked/lock-screen modes in portrait and landscape orientation, including a theme library with built-in colour presets, user-created themes, a reorderable theme selector and glass themes with component opacities and KDE compositor backdrop blur; independent appearance and header copying, automatic profile-switch preview with a visible banner and restore-on-close/hide behavior, and capability-gated lock-screen header widgets; an editable header bar with reorderable widgets on both sides, custom key buttons with alternatives, separators, spacers, opacity-slider options, a theme selector and a configurable title with Pango markup; controls to hide the header, title or close button.
- **Per-language suggestions and prediction:** Hunspell dictionaries are loaded per language, keeping the previous language's word list in memory for instant switching; per-language dictionary sources, affix morphology, configurable form generation and optional pre-generated caches, selectable gesture algorithms (**Shape Match**, **Contour Match**) and theme-aware swipe feedback are also included.
- **Internal cleanup:** the monolithic window code was split into focused controllers, startup was optimized, settings were unified, and a pytest suite with GUI tests and Meson integration was added.

## Development desktop entry

To register the source tree as a development build, run:

```bash
bash scripts/install-dev-desktop.sh
```

This compiles a small launcher that ignores KWin's restricted `WAYLAND_SOCKET`, reconnects to the normal display, and runs `viboard.py` directly from the checkout. It installs a separate **Viboard (Development)** desktop entry and a matching `viboard-dev` KWin rule, then optionally selects that entry as the Plasma Wayland input method.

The development entry has its own desktop ID and Wayland application ID, so it can coexist with a normal installation and is not overwritten by `meson install`. Select either **Viboard** or **Viboard (Development)** in **System Settings → Virtual Keyboard**.

Use `--no-set-default` to install the entry without changing the input method, or `--uninstall` to remove the development entry, launcher, icon, and KWin rule.

Requires a C compiler and the Python development headers (`python3-dev` on Debian/Ubuntu). Re-run the script after moving the checkout or upgrading Python. Set `VIBOARD_DEV_CC` or `VIBOARD_DEV_PYTHON_CONFIG` to override the compiler or the `python3-config` executable.

## Building the Debian package in a container

To build the `.deb` locally without installing packaging tools or build
dependencies on the host, use the containerized build script:

```bash
bash scripts/build-deb-container.sh
```

It builds a local builder image (`viboard-deb-builder:local`) based on
`debian:trixie-slim`, installs the `Build-Depends` from `debian/control` with
`mk-build-deps`, and runs `dpkg-buildpackage -us -uc -b` inside a disposable
container. The source tree is mounted read-only at `/src` and copied to a
temporary directory inside the container, so no build files are created in the
checkout. Only the resulting `.deb`, `.changes` and `.buildinfo` files are
written to `build-deb/` on the host.

Docker or Podman is required; the script auto-detects either one, or you can
set `CONTAINER_RUNTIME=docker` / `CONTAINER_RUNTIME=podman`. Use `--output DIR`
to change the artifact directory, and `--base-image` or `--image` to override
the base image or builder tag. Use `--help` for the full option list.

The package ships the uinput udev rule in `/usr/lib/udev/rules.d/` and the
module autoload configuration in `/usr/lib/modules-load.d/`. Its `postinst`
loads the `uinput` module, reloads the udev rules and triggers the device so
the rule takes effect immediately; `postrm` reloads udev again when the package
is removed.

## Testing

The test suite lives in `tests/` and uses [pytest](https://pytest.org). Run the relevant test modules for the change you are working on, for example:

```bash
.venv/bin/python -m pytest tests/test_layouts.py
.venv/bin/python -m pytest tests/test_alternatives.py
```

Run the full suite when the change has a broad blast radius (shared infrastructure, test/build configuration, wide refactors) or when preparing a release; it is also what CI runs.

The GUI tests build a real `VirtualKeyboard` in an isolated `$HOME` and stub out hardware integration (uinput, the tray icon, system language detection), so no root privileges are needed. A display is required for those tests; they are skipped automatically when none is available.

Tests that build a real GTK window are marked `gui` automatically. For a fast feedback loop, run only the unit/controller tests:

```bash
.venv/bin/python -m pytest -m "not gui"
```

The full suite can also run in parallel with [pytest-xdist](https://pytest-xdist.readthedocs.io/) (installed by `requirements-dev.txt` or available as `python3-pytest-xdist`) when the tests are independent:

```bash
.venv/bin/python -m pytest -n auto
```

Coverage is collected by `pytest-cov`. Use a targeted run while iterating, and the full suite when measuring the project baseline:

```bash
.venv/bin/python -m pytest --cov=viboard --cov-report=term-missing tests/test_layouts.py
.venv/bin/python -m pytest --cov=viboard --cov-report=term-missing
```

`pyproject.toml` enforces an 84% aggregate coverage threshold (`fail_under = 84.0`). `tests/test_test_quality.py` also keeps the test suite's white-box coupling within explicit AST budgets: at most 300 non-dunder private attribute accesses and 180 `monkeypatch.*` calls across `tests/**/*.py`. New tests should prefer public behavior, state snapshots, or constructor injection over reaching into implementation details.

GUI tests can run headlessly under Xvfb or an isolated `gnome-shell --headless --wayland --virtual-monitor ... --mode=user` session started with `dbus-run-session`; point `DISPLAY`/`XAUTHORITY` at its XWayland display and set `GDK_BACKEND=x11`. The test helpers in `tests/helpers.py` flush pending GTK container resizes and GDK window updates, so allocation and draw assertions do not depend on a live compositor.

CI also runs a startup smoke check that exercises the real CLI entry point under a headless display. Run it locally with:

```bash
dbus-run-session -- xvfb-run -a .venv/bin/python -m viboard --help
```

The command should print the usage text and exit with status 0. It complements the unit-level entry-point tests in `tests/test_environment.py` by catching stale package/dynamic imports and packaging path regressions before the GUI test suite runs.

With Meson you can run the same suite via `meson test`:

```bash
meson setup builddir
meson test -C builddir
```
