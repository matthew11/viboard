"""Tests for the KWin window rule written by the installer hooks."""

import configparser

import pytest

from viboard.platform import desktop, desktop_kde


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
    monkeypatch, desktop_env, tmp_path
):
    environment = desktop_env
    environment.clear()
    monkeypatch.setattr(desktop, "FLATPAK_INFO_FILE", str(tmp_path / "missing"))
    backend = desktop_kde.KdeDesktopBackend()

    assert backend.capabilities.focus_reporting is True
    assert backend.capabilities.support_install is True
    assert backend.capabilities.support_export is True


def test_sandbox_detection_recognizes_flatpak_and_snap(
    monkeypatch, desktop_env, tmp_path
):
    environment = desktop_env
    sandbox_file = tmp_path / ".flatpak-info"
    monkeypatch.setattr(desktop, "FLATPAK_INFO_FILE", str(sandbox_file))
    environment.clear()

    assert desktop.get_sandbox_kind() == ""
    assert desktop.is_sandboxed() is False

    sandbox_file.write_text("[Application]\nname=io.github.matthew11.viboard\n")
    assert desktop.get_sandbox_kind() == "flatpak"
    assert desktop.is_sandboxed() is True

    sandbox_file.unlink()
    environment["FLATPAK_ID"] = "io.github.matthew11.viboard"
    assert desktop.get_sandbox_kind() == "flatpak"

    environment.pop("FLATPAK_ID")
    environment["SNAP"] = "/snap/viboard/1"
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
    monkeypatch, desktop_env, tmp_path
):
    environment = desktop_env
    environment.clear()
    environment["FLATPAK_ID"] = "io.github.matthew11.viboard"

    def unexpected_install(force=False):
        raise AssertionError("direct KWin rule install must be skipped")

    monkeypatch.setattr(desktop_kde, "install_kwin_rule", unexpected_install)
    backend = desktop_kde.KdeDesktopBackend()

    assert backend.capabilities.support_install is False
    assert backend.capabilities.support_export is True
    assert backend.install_support_script(force=True) is False

    path = tmp_path / "viboard.kwinrule"
    assert backend.export_support_script(str(path)) is True
    assert path.exists()


def test_factory_selects_backend_from_session(desktop_env):
    from viboard.platform import desktop
    from viboard.platform.desktop_gnome import GnomeDesktopBackend

    environment = desktop_env
    environment.clear()
    environment["XDG_CURRENT_DESKTOP"] = "KDE"
    assert isinstance(
        desktop.create_desktop_backend(), desktop_kde.KdeDesktopBackend
    )

    environment["XDG_CURRENT_DESKTOP"] = "GNOME"
    assert isinstance(
        desktop.create_desktop_backend(), GnomeDesktopBackend
    )

    environment["XDG_CURRENT_DESKTOP"] = "XFCE"
    assert isinstance(
        desktop.create_desktop_backend(), desktop.GenericDesktopBackend
    )


def test_generic_backend_is_a_safe_fallback(desktop_env):
    from viboard.platform import desktop

    desktop_env.clear()
    backend = desktop.GenericDesktopBackend()

    assert backend.capabilities.focus_reporting is False
    assert backend.install_support_script(force=True) is False
    assert backend.detect_layout() is None
    assert backend.read_xkb_config() == ((), "pc105")
    assert backend.theme_css_fixups() == ""
    assert backend.supports_layout_signals() is False
    assert backend.create_panel_backend().available is False


def test_gnome_backend_keeps_partial_support_behind_capabilities():
    from viboard.platform.desktop_gnome import GnomeDesktopBackend
    from viboard.platform.display_server import DisplayServerBackend

    backend = GnomeDesktopBackend(display_server=DisplayServerBackend())

    assert backend.capabilities.focus_reporting is False
    assert backend.capabilities.support_install is True
    assert backend.capabilities.support_export is True
    assert backend.capabilities.lockscreen_overlay is False
    assert backend.capabilities.docked_panel is False
    assert backend.capabilities.keyboard_visibility_sync is False
    assert backend.capabilities.shell_indicator is False
    assert backend._parse_source(("xkb", "us+intl")) == ("us", "intl")
    assert backend._parse_source(("ibus", "mozc")) is None
    assert backend.theme_css_fixups() == "background-image: none;"


def test_gnome_backend_prepares_xwayland_fallback(desktop_env):
    from viboard.platform import desktop

    environment = desktop_env
    environment.clear()
    environment["XDG_CURRENT_DESKTOP"] = "GNOME"
    environment["WAYLAND_DISPLAY"] = "wayland-0"

    desktop.prepare_process_environment()

    assert environment["GDK_BACKEND"] == "x11"


class FakeVariant:
    def __init__(self, value):
        self.value = value

    def unpack(self):
        return self.value


class FakeInputSourcesSettings:
    def __init__(self, values):
        self.values = values
        self.signals = []

    def get_value(self, key):
        if key not in self.values:
            raise KeyError(key)
        return FakeVariant(self.values[key])

    def connect(self, signal, callback):
        self.signals.append(signal)
        return 1

    def disconnect(self, handler):
        pass


def make_gnome_detector(**values):
    from viboard.platform.desktop_gnome import GnomeDesktopBackend

    backend = GnomeDesktopBackend()
    backend._settings = FakeInputSourcesSettings(values)
    return backend


@pytest.mark.parametrize(
    "settings,expected",
    [
        pytest.param(
            {
                "mru-sources": [],
                "sources": [("xkb", "hu")],
                "current": 0,
            },
            ("hu", ""),
            id="falls-back-to-sources-when-mru-empty",
        ),
        pytest.param(
            {
                "mru-sources": [("xkb", "us")],
                "sources": [("xkb", "hu"), ("xkb", "us")],
                "current": 1,
            },
            ("us", ""),
            id="prefers-mru-source",
        ),
        pytest.param(
            {
                "mru-sources": [("ibus", "mozc")],
                "sources": [("xkb", "hu"), ("xkb", "us+intl")],
                "current": 1,
            },
            ("us", "intl"),
            id="uses-current-index-when-mru-unusable",
        ),
        pytest.param(
            {"mru-sources": [], "sources": [], "current": 0},
            None,
            id="returns-none-without-xkb-sources",
        ),
    ],
)
def test_gnome_layout_detection(settings, expected):
    backend = make_gnome_detector(**settings)

    assert backend.detect_layout() == expected


def test_gnome_backend_listens_to_all_input_source_changes(monkeypatch):
    from viboard import gtk
    from viboard.platform.desktop import DesktopCallbacks
    from viboard.platform.desktop_gnome import GnomeDesktopBackend

    fake_settings = FakeInputSourcesSettings(
        {"mru-sources": [], "sources": [("xkb", "hu")], "current": 0}
    )
    monkeypatch.setattr(
        gtk.Gio.Settings,
        "new",
        staticmethod(lambda schema: fake_settings),
    )
    backend = GnomeDesktopBackend()

    backend.start(DesktopCallbacks())

    assert fake_settings.signals == ["changed"]
    assert backend.supports_layout_signals() is True
    assert backend.detect_layout() == ("hu", "")

def test_application_main_prepares_environment_before_app_start(monkeypatch):
    import viboard
    from viboard import app as app_module
    from viboard.platform import desktop as desktop_module

    calls = []

    monkeypatch.setattr(
        desktop_module,
        "prepare_process_environment",
        lambda: calls.append("prepare"),
    )
    monkeypatch.setattr(
        app_module,
        "main",
        lambda argv=None: calls.append(("main", argv)) or 7,
    )

    assert viboard.main(["viboard"]) == 7
    assert calls == ["prepare", ("main", ["viboard"])]


def test_dynamic_import_targets_resolve():
    import importlib.util

    for module_name in (
        "viboard.gesture",
        "viboard.ui.alternatives",
        "viboard.dictionary.pre_generation",
    ):
        assert importlib.util.find_spec(module_name) is not None


def test_desktop_import_does_not_import_gtk_before_process_setup():
    import subprocess
    import sys
    from pathlib import Path

    repo_root = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; import viboard.platform.desktop; "
                "print('viboard.gtk' in sys.modules)"
            ),
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "False"
