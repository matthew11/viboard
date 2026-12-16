"""Tests for the KWin window rule written by the installer hooks."""

import configparser

from viboard import desktop, desktop_kde


def read_rules(path):
    config = configparser.ConfigParser(
        interpolation=None, allow_no_value=True, strict=False
    )
    config.optionxform = str
    config.read(path)
    return config


def test_rule_remembers_the_window_position():
    values = desktop_kde.get_kwin_rule_values()

    assert values["positionrule"] == "4"
    assert values["wmclass"] == desktop_kde.APP_ID
    assert values["title"] == desktop_kde.APP_DISPLAY_NAME
    assert values["titlematch"] == "1"
    assert "position" not in values


def test_write_kwin_rule_sets_remember_position(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = desktop_kde.get_kwin_rule_name()

    assert desktop_kde.write_kwin_rule(str(path)) is True

    config = read_rules(path)
    assert config.get(rule_name, "positionrule") == "4"
    assert config.get(rule_name, "wmclass") == desktop_kde.APP_ID
    assert config.get(rule_name, "title") == desktop_kde.APP_DISPLAY_NAME
    assert config.get(rule_name, "titlematch") == "1"
    assert rule_name in [
        item.strip()
        for item in config.get("General", "rules").split(",")
    ]
    assert config.getint("General", "count") == 1
    assert desktop_kde.kwin_rule_installed(str(path)) is True


def test_write_kwin_rule_replaces_legacy_geometry(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = desktop_kde.get_kwin_rule_name()
    path.write_text(
        "[General]\n"
        "count = 1\n"
        f"rules = {rule_name}\n"
        "\n"
        f"[{rule_name}]\n"
        f"wmclass = {desktop_kde.APP_ID}\n"
        "position = 20,30\n"
        "positionrule = 2\n"
        "size = 600,300\n"
        "sizerule = 2\n"
        "title = old title\n"
        "titlematch = 3\n",
        encoding="utf-8",
    )

    assert desktop_kde.write_kwin_rule(str(path)) is True

    config = read_rules(path)
    assert config.get(rule_name, "positionrule") == "4"
    assert not config.has_option(rule_name, "position")
    assert not config.has_option(rule_name, "size")
    assert not config.has_option(rule_name, "sizerule")
    assert config.get(rule_name, "title") == desktop_kde.APP_DISPLAY_NAME
    assert config.get(rule_name, "titlematch") == "1"


def test_kwin_rule_installed_requires_our_app_id(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = desktop_kde.get_kwin_rule_name()
    path.write_text(
        "[General]\n"
        "count = 1\n"
        f"rules = {rule_name}\n"
        "\n"
        f"[{rule_name}]\n"
        "wmclass = some.other.application\n"
        "positionrule = 4\n",
        encoding="utf-8",
    )

    assert desktop_kde.kwin_rule_installed(str(path)) is False


def test_write_kwin_rule_preserves_unrelated_rules(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = desktop_kde.get_kwin_rule_name()
    path.write_text(
        "[General]\n"
        "count = 1\n"
        "rules = user-rule\n"
        "\n"
        "[user-rule]\n"
        "Description = Keep my rule\n"
        "wmclass = my.application\n"
        "wmclassmatch = 1\n",
        encoding="utf-8",
    )

    assert desktop_kde.write_kwin_rule(str(path)) is True

    config = read_rules(path)
    assert config.get("user-rule", "Description") == "Keep my rule"
    rules = [item.strip() for item in config.get("General", "rules").split(",")]
    assert rules == ["user-rule", rule_name]
    assert config.getint("General", "count") == 2


def test_kde_backend_reports_focus_and_rule_capabilities(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(desktop, "FLATPAK_INFO_FILE", str(tmp_path / "missing"))
    for name in ("FLATPAK_ID", "SNAP", "SNAP_NAME"):
        monkeypatch.delenv(name, raising=False)
    backend = desktop_kde.KdeDesktopBackend()

    assert backend.capabilities.focus_reporting is True
    assert backend.capabilities.window_rule_install is True
    assert backend.capabilities.window_rule_export is True


def test_sandbox_detection_recognizes_flatpak_and_snap(monkeypatch, tmp_path):
    sandbox_file = tmp_path / ".flatpak-info"
    monkeypatch.setattr(desktop, "FLATPAK_INFO_FILE", str(sandbox_file))
    for name in ("FLATPAK_ID", "SNAP", "SNAP_NAME"):
        monkeypatch.delenv(name, raising=False)

    assert desktop.get_sandbox_kind() == ""
    assert desktop.is_sandboxed() is False

    sandbox_file.write_text("[Application]\nname=io.github.matthew11.viboard\n")
    assert desktop.get_sandbox_kind() == "flatpak"
    assert desktop.is_sandboxed() is True

    sandbox_file.unlink()
    monkeypatch.setenv("FLATPAK_ID", "io.github.matthew11.viboard")
    assert desktop.get_sandbox_kind() == "flatpak"

    monkeypatch.delenv("FLATPAK_ID")
    monkeypatch.setenv("SNAP", "/snap/viboard/1")
    assert desktop.get_sandbox_kind() == "snap"
    assert desktop.is_sandboxed() is True


def test_export_kwin_rule_writes_single_group_for_import(tmp_path):
    path = tmp_path / "viboard.kwinrule"

    assert desktop_kde.export_kwin_rule(str(path)) is True

    config = read_rules(path)
    rule_name = desktop_kde.get_kwin_rule_name()
    assert config.sections() == [rule_name]
    assert (
        config.get(rule_name, "Description")
        == desktop_kde.get_kwin_rule_description()
    )
    assert config.get(rule_name, "wmclass") == desktop_kde.APP_ID
    assert config.get(rule_name, "positionrule") == "4"


def test_sandboxed_kde_backend_skips_direct_install_and_exports(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("FLATPAK_ID", "io.github.matthew11.viboard")

    def unexpected_install(force=False):
        raise AssertionError("direct KWin rule install must be skipped")

    monkeypatch.setattr(desktop_kde, "install_kwin_rule", unexpected_install)
    backend = desktop_kde.KdeDesktopBackend()

    assert backend.capabilities.window_rule_install is False
    assert backend.capabilities.window_rule_export is True
    assert backend.install_window_rule(force=True) is False

    path = tmp_path / "viboard.kwinrule"
    assert backend.export_window_rule(str(path)) is True
    assert path.exists()


def test_factory_selects_backend_from_session(monkeypatch):
    from viboard import desktop
    from viboard.desktop_gnome import GnomeDesktopBackend

    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.delenv("KDE_FULL_SESSION", raising=False)
    monkeypatch.delenv("DESKTOP_SESSION", raising=False)
    assert isinstance(
        desktop.create_desktop_backend(), desktop_kde.KdeDesktopBackend
    )

    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.delenv("GNOME_DESKTOP_SESSION_ID", raising=False)
    assert isinstance(
        desktop.create_desktop_backend(), GnomeDesktopBackend
    )

    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "XFCE")
    assert isinstance(
        desktop.create_desktop_backend(), desktop.GenericDesktopBackend
    )


def test_generic_backend_is_a_safe_fallback():
    from viboard import desktop

    backend = desktop.GenericDesktopBackend()

    assert backend.capabilities.focus_reporting is False
    assert backend.install_window_rule(force=True) is False
    assert backend.detect_layout() is None
    assert backend.read_xkb_config() == ((), "pc105")
    assert backend.theme_css_fixups() == ""
    assert backend.supports_layout_signals() is False
    assert backend.create_panel_backend().available is False


def test_gnome_backend_keeps_partial_support_behind_capabilities():
    from viboard.desktop_gnome import GnomeDesktopBackend

    backend = GnomeDesktopBackend()

    assert backend.capabilities.focus_reporting is False
    assert backend.capabilities.window_rule_install is False
    assert backend.capabilities.lockscreen_overlay is False
    assert backend.capabilities.docked_panel is False
    assert backend.capabilities.keyboard_visibility_sync is False
    assert backend._parse_source(("xkb", "us+intl")) == ("us", "intl")
    assert backend._parse_source(("ibus", "mozc")) is None
    assert backend.theme_css_fixups() == "background-image: none;"


def test_gnome_backend_prepares_xwayland_fallback(monkeypatch):
    import os

    from viboard import desktop

    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.delenv("GNOME_DESKTOP_SESSION_ID", raising=False)
    monkeypatch.delenv("DESKTOP_SESSION", raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.delenv("GDK_BACKEND", raising=False)

    desktop.prepare_process_environment()

    assert os.environ["GDK_BACKEND"] == "x11"
