#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "Usage: $0 <prefix> <bindir> <datadir>" >&2
  exit 2
fi

PREFIX="$1"
BINDIR_OPT="$2"
DATADIR_OPT="$3"

resolve_dir() {
  local prefix="$1"
  local value="$2"
  if [[ "$value" = /* ]]; then
    printf '%s\n' "$value"
  else
    printf '%s\n' "$prefix/$value"
  fi
}

run_script() {
  local script_path="$1"
  shift

  if [[ ! -x "$script_path" ]]; then
    echo "viboard: skipping missing/non-executable script: $script_path"
    return 0
  fi

  if ! bash "$script_path" "$@"; then
    echo "viboard: warning: script failed: $script_path"
  fi
}

BINDIR="$(resolve_dir "$PREFIX" "$BINDIR_OPT")"
DATADIR="$(resolve_dir "$PREFIX" "$DATADIR_OPT")"
VIBOARD_DATA_DIR="$DATADIR/viboard"
VIBOARD_PYTHON_DIR="$VIBOARD_DATA_DIR/viboard"
SCRIPTS_DIR="$VIBOARD_DATA_DIR/scripts"

export VIBOARD_PREFIX="$PREFIX"
export VIBOARD_INSTALL_SCOPE="${VIBOARD_INSTALL_SCOPE:-auto}"

run_script "$SCRIPTS_DIR/uninstall-kwin-rule.sh" "--scope=auto"

remove_udev_rule() {
  local rule_path="/etc/udev/rules.d/70-viboard-uinput.rules"

  if [[ "$EUID" -ne 0 ]]; then
    return 0
  fi

  if [[ -e "$rule_path" ]]; then
    rm -f "$rule_path"
    echo "removed: $rule_path"
  fi

  if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules >/dev/null 2>&1 || true
    if [[ -e /dev/uinput ]]; then
      udevadm trigger --subsystem-match=misc --sysname-match=uinput >/dev/null 2>&1 || true
    fi
  fi
}

remove_udev_rule

remove_file() {
  local path="$1"
  if [[ -e "$path" || -L "$path" ]]; then
    rm -f "$path"
    echo "removed: $path"
  fi
}

remove_file "$BINDIR/viboard"
remove_file "$DATADIR/applications/io.github.matthew11.viboard.desktop"
remove_file "$DATADIR/icons/hicolor/scalable/apps/io.github.matthew11.viboard.svg"
remove_file "$DATADIR/icons/hicolor/scalable/apps/io.github.matthew11.viboard-symbolic.svg"
for size in 16x16 24x24 32x32 48x48 64x64 128x128 256x256 512x512; do
  remove_file "$DATADIR/icons/hicolor/$size/apps/io.github.matthew11.viboard.png"
done
remove_file "$DATADIR/metainfo/io.github.matthew11.viboard.metainfo.xml"
remove_file "$VIBOARD_DATA_DIR/uinput.md"
remove_file "$VIBOARD_DATA_DIR/LICENSE"
remove_file "$VIBOARD_DATA_DIR/udev/70-viboard-uinput.rules"
remove_file "$VIBOARD_PYTHON_DIR/__init__.py"
remove_file "$VIBOARD_PYTHON_DIR/__main__.py"
remove_file "$VIBOARD_PYTHON_DIR/app.py"
remove_file "$VIBOARD_PYTHON_DIR/constants.py"
remove_file "$VIBOARD_PYTHON_DIR/desktop.py"
remove_file "$VIBOARD_PYTHON_DIR/desktop_kde.py"
remove_file "$VIBOARD_PYTHON_DIR/desktop_gnome.py"
remove_file "$VIBOARD_PYTHON_DIR/gesture.py"
remove_file "$VIBOARD_PYTHON_DIR/gtk.py"
remove_file "$VIBOARD_PYTHON_DIR/input_backends.py"
remove_file "$VIBOARD_PYTHON_DIR/keymaps.py"
remove_file "$VIBOARD_PYTHON_DIR/layouts.py"
remove_file "$VIBOARD_PYTHON_DIR/plasma_overlay.py"
remove_file "$VIBOARD_PYTHON_DIR/suggestions.py"
remove_file "$VIBOARD_PYTHON_DIR/window.py"
remove_file "$SCRIPTS_DIR/uninstall-kwin-rule.sh"
remove_file "$SCRIPTS_DIR/meson-post-install.sh"
remove_file "$SCRIPTS_DIR/setup-uinput.sh"

# Remove the packaged language layouts (system data directory only).
if [[ -d "$VIBOARD_PYTHON_DIR/languages" ]]; then
  rm -rf "$VIBOARD_PYTHON_DIR/languages"
  echo "removed: $VIBOARD_PYTHON_DIR/languages"
fi

# Prune empty directories we touched; ignore non-empty dirs.
rmdir "$VIBOARD_PYTHON_DIR/layouts" 2>/dev/null || true
rmdir "$VIBOARD_PYTHON_DIR" 2>/dev/null || true
rmdir "$VIBOARD_DATA_DIR/udev" 2>/dev/null || true
rmdir "$SCRIPTS_DIR" 2>/dev/null || true
rmdir "$VIBOARD_DATA_DIR" 2>/dev/null || true
rmdir "$DATADIR/applications" 2>/dev/null || true
rmdir "$DATADIR/icons/hicolor/scalable/apps" 2>/dev/null || true
rmdir "$DATADIR/icons/hicolor/scalable" 2>/dev/null || true
rmdir "$DATADIR/icons/hicolor" 2>/dev/null || true
rmdir "$DATADIR/icons" 2>/dev/null || true

update-desktop-database "$DATADIR/applications" >/dev/null 2>&1 || true
