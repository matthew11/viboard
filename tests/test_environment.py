"""Tests for the KWin window rule written by the installer hooks."""

import configparser

from viboard import environment


def read_rules(path):
    config = configparser.ConfigParser(
        interpolation=None, allow_no_value=True, strict=False
    )
    config.optionxform = str
    config.read(path)
    return config


def test_rule_remembers_the_window_position():
    values = environment.get_kwin_rule_values()

    assert values["positionrule"] == "4"
    assert values["wmclass"] == environment.APP_ID
    assert values["title"] == environment.APP_DISPLAY_NAME
    assert values["titlematch"] == "1"
    assert "position" not in values


def test_write_kwin_rule_sets_remember_position(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = environment.get_kwin_rule_name()

    assert environment.write_kwin_rule(str(path)) is True

    config = read_rules(path)
    assert config.get(rule_name, "positionrule") == "4"
    assert config.get(rule_name, "wmclass") == environment.APP_ID
    assert config.get(rule_name, "title") == environment.APP_DISPLAY_NAME
    assert config.get(rule_name, "titlematch") == "1"
    assert rule_name in [
        item.strip()
        for item in config.get("General", "rules").split(",")
    ]
    assert config.getint("General", "count") == 1
    assert environment.kwin_rule_installed(str(path)) is True


def test_write_kwin_rule_replaces_legacy_geometry(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = environment.get_kwin_rule_name()
    path.write_text(
        "[General]\n"
        "count = 1\n"
        f"rules = {rule_name}\n"
        "\n"
        f"[{rule_name}]\n"
        f"wmclass = {environment.APP_ID}\n"
        "position = 20,30\n"
        "positionrule = 2\n"
        "size = 600,300\n"
        "sizerule = 2\n"
        "title = old title\n"
        "titlematch = 3\n",
        encoding="utf-8",
    )

    assert environment.write_kwin_rule(str(path)) is True

    config = read_rules(path)
    assert config.get(rule_name, "positionrule") == "4"
    assert not config.has_option(rule_name, "position")
    assert not config.has_option(rule_name, "size")
    assert not config.has_option(rule_name, "sizerule")
    assert config.get(rule_name, "title") == environment.APP_DISPLAY_NAME
    assert config.get(rule_name, "titlematch") == "1"


def test_kwin_rule_installed_requires_our_app_id(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = environment.get_kwin_rule_name()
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

    assert environment.kwin_rule_installed(str(path)) is False


def test_write_kwin_rule_preserves_unrelated_rules(tmp_path):
    path = tmp_path / "kwinrulesrc"
    rule_name = environment.get_kwin_rule_name()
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

    assert environment.write_kwin_rule(str(path)) is True

    config = read_rules(path)
    assert config.get("user-rule", "Description") == "Keep my rule"
    rules = [item.strip() for item in config.get("General", "rules").split(",")]
    assert rules == ["user-rule", rule_name]
    assert config.getint("General", "count") == 2


def test_focus_reporting_support_follows_the_desktop(monkeypatch):
    monkeypatch.setattr(environment, "is_kde_environment", lambda: True)
    assert environment.supports_focus_reporting() is True

    monkeypatch.setattr(environment, "is_kde_environment", lambda: False)
    assert environment.supports_focus_reporting() is False
