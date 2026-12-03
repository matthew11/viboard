#!/usr/bin/env bash
set -euo pipefail

RULE_NAME="${VIBOARD_RULE_NAME:-viboard}"
APP_ID="${VIBOARD_APP_ID:-io.github.matthew11.viboard}"
RULE_DESCRIPTION="${VIBOARD_RULE_DESCRIPTION:-viboard always on top, no focus}"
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

python3 - "$CONFIG_FILE" "$RULE_NAME" "$APP_ID" "$RULE_DESCRIPTION" <<'PY'
import configparser
import os
import sys

config_file = sys.argv[1]
rule_name = sys.argv[2]
app_id = sys.argv[3]
rule_description = sys.argv[4]

config = configparser.ConfigParser(interpolation=None, allow_no_value=True)
config.optionxform = str
if os.path.exists(config_file):
    config.read(config_file)

if not config.has_section("General"):
    config.add_section("General")

if not config.has_section(rule_name):
    config.add_section(rule_name)

for option in list(config.options(rule_name)):
    if option.endswith("[$d]"):
        config.remove_option(rule_name, option)

for legacy_key in ("title", "titlematch"):
    config.remove_option(rule_name, legacy_key)

geometry_keys = ("position", "positionrule", "size", "sizerule")
for key in geometry_keys:
    config.remove_option(rule_name, key)

# KWin stores the application-identity matcher under the historical wmclass keys.
values = {
    "Description": rule_description,
    "Enabled": "true",
    "wmclass": app_id,
    "wmclassmatch": "1",
    "wmclasscomplete": "false",
    "above": "true",
    "aboverule": "2",
    "acceptfocus": "false",
    "acceptfocusrule": "2",
    "skiptaskbar": "true",
    "skiptaskbarrule": "2",
    "skippager": "true",
    "skippagerrule": "2",
}

for key, value in values.items():
    config.set(rule_name, key, value)

rules = [item.strip() for item in config.get("General", "rules", fallback="").split(",") if item.strip()]
if rule_name not in rules:
    rules.append(rule_name)
config.set("General", "rules", ",".join(rules))
config.set("General", "count", str(len(rules)))

config_dir = os.path.dirname(config_file)
if config_dir:
    os.makedirs(config_dir, exist_ok=True)

with open(config_file, "w", encoding="utf-8") as handle:
    config.write(handle)
PY

python3 - "$USER_CONFIG_FILE" "$SYSTEM_CONFIG_FILE" "$RULE_NAME" <<'PY'
import configparser
import os
import sys

rule_name = sys.argv[3]
geometry_keys = ("position", "positionrule", "size", "sizerule")

for config_file in dict.fromkeys(sys.argv[1:3]):
    if not os.path.exists(config_file) or not os.access(config_file, os.W_OK):
        continue
    config = configparser.ConfigParser(interpolation=None, allow_no_value=True)
    config.optionxform = str
    config.read(config_file)
    if not config.has_section(rule_name):
        continue
    changed = False
    for key in geometry_keys:
        if config.remove_option(rule_name, key):
            changed = True
    if changed:
        with open(config_file, "w", encoding="utf-8") as handle:
            config.write(handle)
PY

reload_kwin_rules

echo "Installed KWin rule in: $CONFIG_FILE [$RULE_NAME]"
