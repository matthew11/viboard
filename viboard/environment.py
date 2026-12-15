import configparser
import os

from .constants import APP_DISPLAY_NAME, APP_ID, BASE_APP_ID


KWIN_RULES_SYSTEM_FILE = "/etc/xdg/kwinrulesrc"
KWIN_RULE_GEOMETRY_OPTIONS = ("position", "positionrule", "size", "sizerule")


def get_desktop_environment():
    desktop_env = os.environ.get("XDG_CURRENT_DESKTOP", "")
    if desktop_env:
        return desktop_env.upper()
    return ""


DESKTOP_ENV = get_desktop_environment()


def _desktop_tokens():
    return {token for token in DESKTOP_ENV.split(":") if token}


def is_gnome_environment():
    desktop_tokens = _desktop_tokens()
    session_hint = " ".join(
        filter(
            None,
            [
                DESKTOP_ENV,
                os.environ.get("DESKTOP_SESSION", ""),
                os.environ.get("GNOME_DESKTOP_SESSION_ID", ""),
            ],
        )
    ).upper()
    return "GNOME" in desktop_tokens or "GNOME" in session_hint


def is_kde_environment():
    session_hint = " ".join(
        filter(
            None,
            [
                DESKTOP_ENV,
                os.environ.get("DESKTOP_SESSION", ""),
                os.environ.get("KDE_FULL_SESSION", ""),
            ],
        )
    ).upper()
    return "KDE" in session_hint or "PLASMA" in session_hint


def is_wayland_session():
    session_type = os.environ.get("XDG_SESSION_TYPE", "").upper()
    if session_type == "WAYLAND":
        return True
    return bool(os.environ.get("WAYLAND_DISPLAY"))


def supports_focus_reporting():
    """Whether the desktop currently reports text input focus changes.

    Only KDE Plasma is wired up today; keeping the check here lets other
    backends be added without changing the settings UI or the controllers.
    """
    return is_kde_environment()


def configure_gdk_backend():
    if os.environ.get("GDK_BACKEND"):
        return
    if is_gnome_environment() and is_wayland_session():
        os.environ["GDK_BACKEND"] = "x11"


def get_data_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_kwin_rule_name():
    """Rule section name, overridable for development builds."""
    rule_name = os.environ.get("VIBOARD_RULE_NAME")
    if rule_name:
        return rule_name
    return "viboard-dev" if APP_ID != BASE_APP_ID else "viboard"


def get_kwin_rule_description():
    description = os.environ.get("VIBOARD_RULE_DESCRIPTION")
    if description:
        return description
    if APP_ID != BASE_APP_ID:
        return f"{APP_DISPLAY_NAME} development build, always on top, no focus"
    return "viboard always on top, no focus"


def get_kwin_rule_values():
    return {
        "Description": get_kwin_rule_description(),
        "Enabled": "true",
        "wmclass": APP_ID,
        "wmclassmatch": "1",
        "wmclasscomplete": "false",
        # Restrict the rule to the keyboard toplevel. Dialogs such as the
        # settings or About window have their own titles, so they keep normal
        # focus and stacking behaviour.
        "title": APP_DISPLAY_NAME,
        "titlematch": "1",
        "above": "true",
        "aboverule": "2",
        "acceptfocus": "false",
        "acceptfocusrule": "2",
        "skiptaskbar": "true",
        "skiptaskbarrule": "2",
        "skippager": "true",
        "skippagerrule": "2",
        # Remember the floating window position so hiding and showing the
        # keyboard does not move it to the centre again (Wayland clients
        # cannot position their own toplevels).
        "positionrule": "4",
    }


def get_kwin_rules_config_file():
    """Return the kwinrulesrc path, mirroring the installer's scope=auto logic."""
    prefix = os.environ.get("VIBOARD_PREFIX", "/usr/local")
    home = os.path.expanduser("~")

    if prefix.startswith(home):
        use_system = False
    elif os.geteuid() == 0:
        use_system = True
    elif os.path.exists(KWIN_RULES_SYSTEM_FILE) and os.access(
        KWIN_RULES_SYSTEM_FILE, os.W_OK
    ):
        use_system = True
    elif os.access(os.path.dirname(KWIN_RULES_SYSTEM_FILE), os.W_OK):
        use_system = True
    else:
        use_system = False

    if use_system:
        return KWIN_RULES_SYSTEM_FILE

    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return os.path.join(config_home, "kwinrulesrc")


def _read_kwin_rules(config_file):
    """Parse kwinrulesrc, or return None when it cannot be read safely.

    Returning None (rather than an empty config) keeps callers from silently
    overwriting a file we failed to parse, which would drop the user's rules.
    """
    config = configparser.ConfigParser(
        interpolation=None, allow_no_value=True, strict=False
    )
    config.optionxform = str
    if os.path.exists(config_file):
        try:
            config.read(config_file)
        except (configparser.Error, OSError):
            return None
    return config


def kwin_rule_installed(config_file=None):
    """Return True when our rule section exists and matches our app id."""
    config_file = config_file or get_kwin_rules_config_file()
    if not os.path.isfile(config_file):
        return False
    config = _read_kwin_rules(config_file)
    if config is None:
        return False
    rule_name = get_kwin_rule_name()
    if not config.has_section(rule_name):
        return False
    return config.get(rule_name, "wmclass", fallback=None) == APP_ID


def write_kwin_rule(config_file=None):
    """Create or refresh the KWin rule.

    Returns True when the file was written, False when it could not be parsed
    safely or written.
    """
    config_file = config_file or get_kwin_rules_config_file()
    config = _read_kwin_rules(config_file)
    if config is None:
        print(
            f"Warning: could not parse {config_file}; leaving KWin rules untouched."
        )
        return False

    rule_name = get_kwin_rule_name()
    if not config.has_section("General"):
        config.add_section("General")
    if not config.has_section(rule_name):
        config.add_section(rule_name)

    # Drop dynamic and stale keys the same way the old installer did.
    for option in list(config.options(rule_name)):
        if option.endswith("[$d]"):
            config.remove_option(rule_name, option)
    for option in KWIN_RULE_GEOMETRY_OPTIONS:
        config.remove_option(rule_name, option)

    for key, value in get_kwin_rule_values().items():
        config.set(rule_name, key, value)

    rules = [
        item.strip()
        for item in config.get("General", "rules", fallback="").split(",")
        if item.strip()
    ]
    if rule_name not in rules:
        rules.append(rule_name)
    config.set("General", "rules", ",".join(rules))
    config.set("General", "count", str(len(rules)))

    config_dir = os.path.dirname(config_file)
    if config_dir:
        os.makedirs(config_dir, exist_ok=True)
    try:
        with open(config_file, "w", encoding="utf-8") as handle:
            config.write(handle)
    except OSError as exc:
        print(f"Warning: could not write {config_file} ({exc}).")
        return False
    return True


def reload_kwin_rules():
    """Ask KWin to reload its rules over D-Bus (no qdbus subprocess)."""
    try:
        from gi.repository import Gio, GLib
    except ImportError:
        return

    try:
        connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        return

    try:
        connection.call(
            "org.kde.KWin",
            "/KWin",
            "org.kde.KWin",
            "reconfigure",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            _kwin_reconfigure_done,
            None,
        )
    except GLib.Error:
        pass


def _kwin_reconfigure_done(connection, result, user_data):
    try:
        connection.call_finish(result)
    except GLib.Error:
        pass


def install_kwin_rule(force=False):
    """Ensure the KWin rule is present.

    With ``force=False`` (startup) this is a cheap no-op when the rule already
    exists, so the user's own edits are never overwritten. With ``force=True``
    (the settings button) the rule is rewritten on purpose.
    """
    if not force and kwin_rule_installed():
        return False
    if not write_kwin_rule():
        return False
    reload_kwin_rules()
    return True


def install_kwin_rule_if_needed():
    if not is_kde_environment():
        return False
    return install_kwin_rule(force=False)
