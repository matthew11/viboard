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
remove_file "$SCRIPTS_DIR/uninstall-kwin-rule.sh"
remove_file "$SCRIPTS_DIR/meson-post-install.sh"
remove_file "$SCRIPTS_DIR/setup-uinput.sh"

remove_dir() {
  local path="$1"
  if [[ -d "$path" || -L "$path" ]]; then
    rm -rf "$path"
    echo "removed: $path"
  fi
}

# Remove all installed Python modules from the dedicated package directory,
# including top-level modules and every installed subpackage/data directory.
if [[ -d "$VIBOARD_PYTHON_DIR" ]]; then
  for path in "$VIBOARD_PYTHON_DIR"/*.py; do
    if [[ -e "$path" || -L "$path" ]]; then
      rm -f "$path"
      echo "removed: $path"
    fi
  done
  for subdir in \
    __pycache__ \
    data \
    dictionary \
    gesture_algorithms \
    languages \
    platform \
    renderers \
    styles \
    ui
  do
    remove_dir "$VIBOARD_PYTHON_DIR/$subdir"
  done
fi

# Remove the bundled GNOME Shell extension sources.
remove_dir "$VIBOARD_DATA_DIR/gnome-extension"

# Prune empty directories we touched; ignore non-empty dirs.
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
