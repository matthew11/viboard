#!/usr/bin/env bash
set -euo pipefail

RULE_NAME="${VIBOARD_RULE_NAME:-viboard}"
DEFAULT_SCOPE="${VIBOARD_INSTALL_SCOPE:-auto}"
SCOPE="$DEFAULT_SCOPE"
SYSTEM_PREFIX="${VIBOARD_PREFIX:-/usr/local}"
SYSTEM_CONFIG_FILE="/etc/xdg/kwinrulesrc"
USER_CONFIG_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/kwinrulesrc"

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

if [[ "$SCOPE" == "auto" ]]; then
    if [[ "$SYSTEM_PREFIX" == "$HOME"* ]]; then
        SCOPE="user"
    elif [[ "$EUID" -eq 0 ]]; then
        SCOPE="system"
    elif [[ -e "$SYSTEM_CONFIG_FILE" && -w "$SYSTEM_CONFIG_FILE" ]]; then
        SCOPE="system"
    elif [[ -w "$(dirname "$SYSTEM_CONFIG_FILE")" ]]; then
        SCOPE="system"
    else
        SCOPE="user"
    fi
fi

if [[ "$SCOPE" == "system" ]]; then
    CONFIG_FILE="$SYSTEM_CONFIG_FILE"
else
    CONFIG_FILE="$USER_CONFIG_FILE"
fi

reload_kwin_rules() {
    local dbus_cmd=""

    for candidate in qdbus6 qdbus; do
        if command -v "$candidate" >/dev/null 2>&1; then
            dbus_cmd="$candidate"
            break
        fi
    done

    if [[ -z "$dbus_cmd" ]]; then
        echo "viboard: qdbus not found; KWin will reload rules later"
        return 0
    fi

    "$dbus_cmd" org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true
}

python3 - "$USER_CONFIG_FILE" "$SYSTEM_CONFIG_FILE" "$RULE_NAME" <<'PY'
import configparser
import os
import sys

rule_name = sys.argv[-1]

for config_file in dict.fromkeys(sys.argv[1:-1]):
    if not os.path.exists(config_file) or not os.access(config_file, os.W_OK):
        continue
    config = configparser.ConfigParser(interpolation=None)
    config.optionxform = str
    config.read(config_file)
    section_exists = config.has_section(rule_name)
    general_exists = config.has_section("General")
    if not section_exists and not general_exists:
        continue

    if general_exists:
        rules = [item.strip() for item in config.get("General", "rules", fallback="").split(",") if item.strip()]
        rules = [item for item in rules if item != rule_name]
        config.set("General", "rules", ",".join(rules))
        config.set("General", "count", str(len(rules)))
    config.remove_section(rule_name)

    remaining_sections = [section for section in config.sections() if section != "General"]
    general_rules = [item.strip() for item in config.get("General", "rules", fallback="").split(",") if item.strip()] if config.has_section("General") else []
    general_count = config.getint("General", "count", fallback=0) if config.has_section("General") else 0
    if not remaining_sections and not general_rules and general_count == 0:
        os.remove(config_file)
        continue
    with open(config_file, "w", encoding="utf-8") as handle:
        config.write(handle)
PY

reload_kwin_rules

echo "Removed KWin rule [$RULE_NAME] from writable user and system configs"
