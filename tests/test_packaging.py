"""Packaging checks for files that must ship with the installed package."""

from pathlib import Path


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
