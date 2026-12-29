"""Packaging checks for files that must ship with the installed package."""

import re
from pathlib import Path

from viboard.constants import VERSION

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_every_viboard_module_is_installed():
    meson = (REPO_ROOT / "meson.build").read_text(encoding="utf-8")
    modules = sorted(
        path.name for path in (REPO_ROOT / "viboard").glob("*.py")
    )

    missing = [
        name for name in modules if f"'viboard/{name}'" not in meson
    ]

    assert missing == []


def test_subpackages_are_installed():
    meson = (REPO_ROOT / "meson.build").read_text(encoding="utf-8")
    for subdir in ("platform", "dictionary", "ui", "gesture_algorithms"):
        assert f"install_subdir(\n  'viboard/{subdir}'" in meson
    for subdir in ("platform", "dictionary", "ui"):
        assert any((REPO_ROOT / "viboard" / subdir).glob("*.py"))
    settings_pages = REPO_ROOT / "viboard" / "ui" / "settings_pages"
    assert (settings_pages / "__init__.py").is_file()
    assert any(settings_pages.glob("*.py"))


def test_version_numbers_stay_in_sync():
    meson = (REPO_ROOT / "meson.build").read_text(encoding="utf-8")
    meson_version = re.search(
        r"project\('viboard',\s*version:\s*'([^']+)'\)", meson
    )
    assert meson_version is not None
    assert meson_version.group(1) == VERSION

    changelog = (REPO_ROOT / "debian" / "changelog").read_text(
        encoding="utf-8"
    )
    assert changelog.splitlines()[0].startswith(
        f"viboard ({VERSION}-"
    )

    pkgbuild = (REPO_ROOT / "AUR" / "PKGBUILD").read_text(encoding="utf-8")
    assert f"pkgver={VERSION}" in pkgbuild

    metainfo = (
        REPO_ROOT / "io.github.matthew11.viboard.metainfo.xml"
    ).read_text(encoding="utf-8")
    release_version = re.search(r'<release version="([^"]+)"', metainfo)
    assert release_version is not None
    assert release_version.group(1) == VERSION


def test_theme_resources_are_installed():
    meson = (REPO_ROOT / "meson.build").read_text(encoding="utf-8")
    assert "install_subdir(\n  'viboard/styles'" in meson
    assert "install_subdir(\n  'viboard/renderers'" in meson
    assert "'viboard/data/system-themes.json'" in meson
    assert (REPO_ROOT / "viboard/data/system-themes.json").is_file()
    for name in ("onboard.css", "enhanced.css"):
        assert (REPO_ROOT / "viboard/styles" / name).is_file()
    for name in (
        "common.css",
        "modifier.css",
        "solid-csd.css",
        "header-height.css",
        "collapsible.css",
    ):
        assert (REPO_ROOT / "viboard/renderers/css" / name).is_file()
