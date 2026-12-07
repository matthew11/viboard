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
