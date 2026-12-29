#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_ROOT="$(dirname "$SCRIPT_DIR")"
BASE_APP_ID="io.github.matthew11.viboard"
BASE_DESKTOP_ID="$BASE_APP_ID.desktop"
DEV_APP_ID="$BASE_APP_ID.dev"
DESKTOP_ID="$DEV_APP_ID.desktop"
ICON_ID="$BASE_APP_ID.svg"
SYMBOLIC_ICON_ID="$BASE_APP_ID-symbolic.svg"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
APPLICATIONS_DIR="$DATA_HOME/applications"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
ICON_DIR="$DATA_HOME/icons/hicolor/scalable/apps"
TARGET="$APPLICATIONS_DIR/$DESKTOP_ID"
TEMPLATE="$SOURCE_ROOT/dev/$DESKTOP_ID.in"
ICON_SOURCE="$SOURCE_ROOT/$ICON_ID"
ICON_TARGET="$ICON_DIR/$ICON_ID"
SYMBOLIC_ICON_SOURCE="$SOURCE_ROOT/$SYMBOLIC_ICON_ID"
SYMBOLIC_ICON_TARGET="$ICON_DIR/$SYMBOLIC_ICON_ID"
LAUNCHER="$BIN_DIR/viboard-dev-launcher"
CC="${VIBOARD_DEV_CC:-cc}"
PYTHON_CONFIG="${VIBOARD_DEV_PYTHON_CONFIG:-python3-config}"
SET_DEFAULT=1
UNINSTALL=0

usage() {
    echo "Usage: $0 [--no-set-default | --uninstall]" >&2
}

for arg in "$@"; do
    case "$arg" in
        --no-set-default)
            SET_DEFAULT=0
            ;;
        --uninstall)
            UNINSTALL=1
            ;;
        *)
            echo "Unknown argument: $arg" >&2
            usage
            exit 1
            ;;
    esac
done

reload_kwin() {
    for candidate in qdbus6 qdbus; do
        if command -v "$candidate" >/dev/null 2>&1; then
            "$candidate" org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
            return 0
        fi
    done
    return 0
}

refresh_caches() {
    update-desktop-database "$APPLICATIONS_DIR" >/dev/null 2>&1 || true
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -f "$DATA_HOME/icons/hicolor" >/dev/null 2>&1 || true
    fi
}

remove_kwin_rule() {
    VIBOARD_RULE_NAME="viboard-dev" \
        VIBOARD_INSTALL_SCOPE=user \
        bash "$SOURCE_ROOT/scripts/uninstall-kwin-rule.sh" --scope=user >/dev/null 2>&1 || true
}

if [[ "$UNINSTALL" -eq 1 ]]; then
    rm -f "$TARGET" "$LAUNCHER"

    has_base_entry=0
    for applications_dir in "$APPLICATIONS_DIR" "/usr/share/applications"; do
        if [[ -e "$applications_dir/$BASE_DESKTOP_ID" ]]; then
            has_base_entry=1
        fi
    done
    if [[ "$has_base_entry" -eq 0 ]]; then
        rm -f "$ICON_TARGET" "$SYMBOLIC_ICON_TARGET"
    fi

    remove_kwin_rule

    if command -v kreadconfig6 >/dev/null 2>&1 \
        && command -v kwriteconfig6 >/dev/null 2>&1; then
        current="$(kreadconfig6 --file kwinrc --group Wayland --key InputMethod 2>/dev/null || true)"
        if [[ "$current" == "$TARGET" ]]; then
            kwriteconfig6 --file kwinrc --group Wayland --key InputMethod --delete
            reload_kwin
        fi
    fi

    refresh_caches
    echo "Removed development desktop entry: $TARGET"
    echo "Removed development launcher: $LAUNCHER"
    echo "Removed development KWin rule: viboard-dev"
    exit 0
fi

if [[ ! -f "$SOURCE_ROOT/viboard.py" ]]; then
    echo "error: $SOURCE_ROOT/viboard.py not found" >&2
    exit 1
fi

if [[ ! -f "$TEMPLATE" ]]; then
    echo "error: desktop entry template not found: $TEMPLATE" >&2
    exit 1
fi

if ! command -v "$CC" >/dev/null 2>&1; then
    echo "error: C compiler not found: $CC" >&2
    exit 1
fi

if ! command -v "$PYTHON_CONFIG" >/dev/null 2>&1; then
    echo "error: $PYTHON_CONFIG not found; install the Python development headers" >&2
    echo "hint: Debian/Ubuntu: sudo apt install python3-dev" >&2
    exit 1
fi

mkdir -p "$APPLICATIONS_DIR" "$BIN_DIR" "$ICON_DIR"

PY_CFLAGS=()
PY_LDFLAGS=()
read -r -a PY_CFLAGS <<<"$("$PYTHON_CONFIG" --includes --embed)"
read -r -a PY_LDFLAGS <<<"$("$PYTHON_CONFIG" --ldflags --embed)"

"$CC" -o "$LAUNCHER" "$SOURCE_ROOT/dev/viboard-dev-launcher.c" \
    "${PY_CFLAGS[@]}" \
    -DVIBOARD_SOURCE="\"$SOURCE_ROOT/viboard.py\"" \
    -DVIBOARD_DEV_APP_ID="\"$DEV_APP_ID\"" \
    "${PY_LDFLAGS[@]}"

python3 - "$TEMPLATE" "$TARGET" "$LAUNCHER" <<'PY'
import sys

template_path, target_path, launcher_path = sys.argv[1:4]
with open(template_path, encoding="utf-8") as handle:
    content = handle.read()
content = content.replace("@VIBOARD_LAUNCHER@", launcher_path)
with open(target_path, "w", encoding="utf-8") as handle:
    handle.write(content)
PY

if [[ -f "$ICON_SOURCE" ]]; then
    install -m644 "$ICON_SOURCE" "$ICON_TARGET"
fi

if [[ -f "$SYMBOLIC_ICON_SOURCE" ]]; then
    install -m644 "$SYMBOLIC_ICON_SOURCE" "$SYMBOLIC_ICON_TARGET"
fi

VIBOARD_RULE_NAME="viboard-dev" \
    VIBOARD_APP_ID="$DEV_APP_ID" \
    VIBOARD_RULE_DESCRIPTION="Viboard development build, always on top, no focus" \
    PYTHONPATH="$SOURCE_ROOT${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -c "from viboard.platform.desktop_kde import KdeDesktopBackend; KdeDesktopBackend().install_support_script(force=True)"

if [[ "$SET_DEFAULT" -eq 1 ]] && command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kwinrc --group Wayland --key InputMethod "$TARGET"
    reload_kwin
fi

refresh_caches

echo "Compiled development launcher: $LAUNCHER"
echo "Installed development desktop entry: $TARGET"
echo "Installed development icon: $ICON_TARGET"
echo "Installed development symbolic icon: $SYMBOLIC_ICON_TARGET"
echo "Development app identity: $DEV_APP_ID"
if [[ "$SET_DEFAULT" -eq 1 ]]; then
    echo "Set Plasma Wayland InputMethod to: $TARGET"
    echo "Select \"Viboard (Development)\" in System Settings > Virtual Keyboard."
fi
