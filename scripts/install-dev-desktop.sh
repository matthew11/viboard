#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_ROOT="$(dirname "$SCRIPT_DIR")"
DESKTOP_ID="io.github.archisman-panigrahi.vboard.desktop"
ICON_ID="io.github.archisman-panigrahi.vboard.svg"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
APPLICATIONS_DIR="$DATA_HOME/applications"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
TARGET="$APPLICATIONS_DIR/$DESKTOP_ID"
TEMPLATE="$SOURCE_ROOT/dev/$DESKTOP_ID.in"
ICON_SOURCE="$SOURCE_ROOT/$ICON_ID"
ICON_TARGET="$ICON_DIR/$ICON_ID"
LAUNCHER="$BIN_DIR/vboard-dev-launcher"
CC="${VBOARD_DEV_CC:-cc}"
PYTHON_CONFIG="${VBOARD_DEV_PYTHON_CONFIG:-python3-config}"
SET_DEFAULT=1

if [[ -e /usr/bin/vboard || -e "/usr/share/applications/$DESKTOP_ID" ]]; then
    echo "Warning: a system vboard installation is still present; remove it with: sudo apt purge vboard" >&2
fi

for arg in "$@"; do
    case "$arg" in
        --no-set-default)
            SET_DEFAULT=0
            ;;
        *)
            echo "Unknown argument: $arg" >&2
            echo "Usage: $0 [--no-set-default]" >&2
            exit 1
            ;;
    esac
done

mkdir -p "$APPLICATIONS_DIR" "$BIN_DIR" "$ICON_DIR"

"$CC" -o "$LAUNCHER" "$SOURCE_ROOT/dev/vboard-dev-launcher.c" \
    $($PYTHON_CONFIG --includes --embed) \
    -DVBOARD_SOURCE="\"$SOURCE_ROOT/vboard.py\"" \
    $($PYTHON_CONFIG --ldflags --embed)

python3 - "$TEMPLATE" "$TARGET" "$LAUNCHER" <<'PY'
import sys

template_path, target_path, launcher_path = sys.argv[1:4]
with open(template_path, encoding="utf-8") as handle:
    content = handle.read()
content = content.replace("@VBOARD_LAUNCHER@", launcher_path)
with open(target_path, "w", encoding="utf-8") as handle:
    handle.write(content)
PY

if [[ -f "$ICON_SOURCE" ]]; then
    install -m644 "$ICON_SOURCE" "$ICON_TARGET"
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -f "$DATA_HOME/icons/hicolor" >/dev/null 2>&1 || true
    fi
fi

update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true
kbuildsycoca6 --noincremental >/dev/null 2>&1 || true

if [[ "$SET_DEFAULT" -eq 1 ]] && command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kwinrc --group Wayland --key InputMethod "$TARGET"
    if command -v qdbus6 >/dev/null 2>&1; then
        qdbus6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
    fi
fi

echo "Compiled development launcher: $LAUNCHER"
echo "Installed development desktop entry: $TARGET"
echo "Installed development icon: $ICON_TARGET"
if [[ "$SET_DEFAULT" -eq 1 ]]; then
    echo "Set Plasma Wayland InputMethod to: $TARGET"
fi
