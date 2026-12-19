#!/usr/bin/env bash
set -euo pipefail

DEFAULT_SCOPE="${VIBOARD_INSTALL_SCOPE:-auto}"
SCOPE="$DEFAULT_SCOPE"
SYSTEM_PREFIX="${VIBOARD_PREFIX:-/usr/local}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UDEV_RULE_SOURCE="$SCRIPT_DIR/../udev/70-viboard-uinput.rules"
if [[ ! -f "$UDEV_RULE_SOURCE" ]]; then
  installed_rule="$SCRIPT_DIR/../../../lib/udev/rules.d/70-viboard-uinput.rules"
  if [[ -f "$installed_rule" ]]; then
    UDEV_RULE_SOURCE="$installed_rule"
  fi
fi
UDEV_RULE_DEST="/etc/udev/rules.d/70-viboard-uinput.rules"

for arg in "$@"; do
  case "$arg" in
    --scope=user|--scope=system|--scope=auto)
      SCOPE="${arg#--scope=}"
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      echo "Usage: $0 [--scope=user|system|auto]" >&2
      exit 1
      ;;
  esac
done

reload_udev_rules() {
  if ! command -v udevadm >/dev/null 2>&1; then
    echo "viboard: udevadm not found; reload udev rules manually if permissions do not update"
    return 0
  fi

  udevadm control --reload-rules >/dev/null 2>&1 || true

  if [[ -e /dev/uinput ]]; then
    udevadm trigger --subsystem-match=misc --sysname-match=uinput >/dev/null 2>&1 || true
  fi
}

install_udev_rule() {
  if [[ "$SCOPE" != "system" ]]; then
    echo "viboard: user-scope install detected; skipping system udev rule installation"
    return 0
  fi

  if [[ ! -f "$UDEV_RULE_SOURCE" ]]; then
    echo "viboard: missing udev rule source: $UDEV_RULE_SOURCE" >&2
    exit 1
  fi

  case "$UDEV_RULE_SOURCE" in
    /usr/lib/udev/rules.d/*|/lib/udev/rules.d/*)
      echo "viboard: using packaged udev rule at $UDEV_RULE_SOURCE"
      reload_udev_rules
      return 0
      ;;
  esac

  install -Dm644 "$UDEV_RULE_SOURCE" "$UDEV_RULE_DEST"
  echo "viboard: installed udev rule at $UDEV_RULE_DEST"
  reload_udev_rules
}

if [[ "$EUID" -ne 0 ]]; then
  echo "viboard: setup-uinput.sh must be run with sudo/root" >&2
  exit 1
fi

if [[ "$SCOPE" == "auto" ]]; then
  if [[ "$SYSTEM_PREFIX" == "$HOME"* ]]; then
    SCOPE="user"
  elif [[ "$EUID" -eq 0 ]]; then
    SCOPE="system"
  else
    SCOPE="user"
  fi
fi

echo "viboard: checking uinput availability"

if ! lsmod | grep -q '^uinput\b'; then
  modprobe uinput
  echo "viboard: loaded uinput kernel module"
else
  echo "viboard: uinput module already loaded"
fi

if [[ "$SCOPE" == "system" ]]; then
  modules_file="/etc/modules-load.d/uinput.conf"
  if [[ ! -f "$modules_file" ]] || ! grep -qx 'uinput' "$modules_file"; then
    echo 'uinput' > "$modules_file"
    echo "viboard: enabled uinput module at boot via $modules_file"
  fi
fi

install_udev_rule

if [[ -e /dev/uinput ]]; then
  if [[ -r /dev/uinput && -w /dev/uinput ]]; then
    echo "viboard: /dev/uinput is accessible"
  else
    echo "viboard: /dev/uinput exists but is permission-restricted" >&2
    exit 1
  fi
else
  echo "viboard: /dev/uinput not found; ensure kernel supports uinput and module is available" >&2
  exit 1
fi

echo "viboard: if uinput permissions are not effective yet, log out/log in or restart your computer."
