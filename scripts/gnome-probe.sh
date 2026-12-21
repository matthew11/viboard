#!/usr/bin/env bash
# Helper for installing/inspecting the Viboard GNOME probe extension (phase 0).

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROBE_DIR="$REPO_ROOT/dev/gnome-probe"
UUID="viboard-probe@matthew11.github.io"
LOG_PATH="${VIBOARD_GNOME_PROBE_LOG:-${XDG_RUNTIME_DIR:-/tmp}/viboard-gnome-probe.log}"

usage() {
    cat <<EOF
Usage: $(basename "$0") COMMAND

Commands:
  install       Package, install and enable the probe extension
  uninstall     Disable and uninstall the probe extension
  enable        Enable the probe extension
  disable       Disable the probe extension
  info          Show GNOME extension info
  state         Print current probe state over D-Bus
  log           Follow the probe log file
  log-path      Print the probe log file path
  strut [edge] [height]   Create a test strut (default: bottom 300)
  unstrut       Remove the test strut
EOF
}

require_gnome_extensions() {
    if ! command -v gnome-extensions >/dev/null 2>&1; then
        echo "gnome-extensions is not available" >&2
        exit 1
    fi
}

cmd_install() {
    require_gnome_extensions
    local tmpdir
    tmpdir="$(mktemp -d)"
    trap 'rm -rf "$tmpdir"' RETURN
    gnome-extensions pack "$PROBE_DIR" --force --out-dir "$tmpdir"
    gnome-extensions install --force \
        "$tmpdir/$UUID.shell-extension.zip"
    if gnome-extensions enable "$UUID"; then
        echo "Enabled $UUID"
    else
        echo "Installed $UUID, but GNOME Shell has not loaded it yet."
        echo "Log out and back in, then run: gnome-extensions enable $UUID"
    fi
}

cmd_state() {
    gdbus call --session \
        --dest io.github.matthew11.ViboardProbe \
        --object-path /io/github/matthew11/ViboardProbe \
        --method io.github.matthew11.ViboardProbe.GetState
}

cmd_strut() {
    local edge="${1:-bottom}"
    local height="${2:-300}"
    gdbus call --session \
        --dest io.github.matthew11.ViboardProbe \
        --object-path /io/github/matthew11/ViboardProbe \
        --method io.github.matthew11.ViboardProbe.TestStrut "$edge" "$height"
}

cmd_unstrut() {
    gdbus call --session \
        --dest io.github.matthew11.ViboardProbe \
        --object-path /io/github/matthew11/ViboardProbe \
        --method io.github.matthew11.ViboardProbe.RemoveTestStrut
}

case "${1:-}" in
    install)
        cmd_install
        ;;
    uninstall)
        require_gnome_extensions
        gnome-extensions disable "$UUID" >/dev/null 2>&1 || true
        gnome-extensions uninstall "$UUID"
        ;;
    enable)
        require_gnome_extensions
        gnome-extensions enable "$UUID"
        ;;
    disable)
        require_gnome_extensions
        gnome-extensions disable "$UUID"
        ;;
    info)
        require_gnome_extensions
        gnome-extensions info "$UUID"
        ;;
    state)
        cmd_state
        ;;
    log)
        tail -n 50 -f "$LOG_PATH"
        ;;
    log-path)
        echo "$LOG_PATH"
        ;;
    strut)
        shift
        cmd_strut "$@"
        ;;
    unstrut)
        cmd_unstrut
        ;;
    ""|-h|--help|help)
        usage
        ;;
    *)
        echo "Unknown command: $1" >&2
        usage >&2
        exit 1
        ;;
esac
