"""Tests for the bundled GNOME Shell extension helpers."""

import json
import zipfile

from viboard.platform import gnome_extension


def make_extension_source(tmp_path, version=1):
    source = tmp_path / "source"
    source.mkdir()
    (source / "metadata.json").write_text(
        json.dumps(
            {
                "uuid": gnome_extension.EXTENSION_UUID,
                "name": "Viboard",
                "version": version,
            }
        ),
        encoding="utf-8",
    )
    (source / "extension.js").write_text(
        "export default class Viboard {}\n", encoding="utf-8"
    )
    (source / "README.md").write_text("not part of the payload\n", encoding="utf-8")
    return source


def test_extension_metadata_and_version(tmp_path):
    source = make_extension_source(tmp_path, version=3)

    metadata = gnome_extension.read_extension_metadata(source)
    assert metadata["uuid"] == gnome_extension.EXTENSION_UUID
    assert gnome_extension.get_extension_version(source) == "3"
    assert gnome_extension.read_extension_metadata(tmp_path / "missing") is None


def test_install_extension_copies_payload_and_skips_identical(tmp_path):
    source = make_extension_source(tmp_path)
    destination = tmp_path / "installed" / gnome_extension.EXTENSION_UUID

    assert gnome_extension.install_extension(source, destination) is True
    assert (destination / "metadata.json").is_file()
    assert (destination / "extension.js").is_file()
    assert not (destination / "README.md").exists()
    assert gnome_extension.extension_files_match(source, destination) is True

    assert gnome_extension.install_extension(source, destination) is False
    assert gnome_extension.install_extension(
        source, destination, force=True
    ) is True


def test_install_extension_updates_changed_files(tmp_path):
    source = make_extension_source(tmp_path, version=1)
    destination = tmp_path / "installed" / gnome_extension.EXTENSION_UUID
    assert gnome_extension.install_extension(source, destination) is True

    (source / "extension.js").write_text("// updated\n", encoding="utf-8")
    assert gnome_extension.extension_files_match(source, destination) is False
    assert gnome_extension.install_extension(source, destination) is True
    assert (destination / "extension.js").read_text(
        encoding="utf-8"
    ) == "// updated\n"


def test_install_extension_rejects_invalid_source(tmp_path):
    invalid = tmp_path / "invalid"
    invalid.mkdir()
    assert gnome_extension.install_extension(
        invalid, tmp_path / "dest"
    ) is False


def test_write_extension_archive_contains_payload_at_root(tmp_path):
    source = make_extension_source(tmp_path)
    archive_path = tmp_path / "viboard.zip"

    assert gnome_extension.write_extension_archive(
        source, archive_path
    ) is True
    with zipfile.ZipFile(archive_path) as archive:
        names = set(archive.namelist())
    assert names == {"metadata.json", "extension.js"}


def test_extension_paths_honor_environment_overrides(tmp_path, monkeypatch):
    source = tmp_path / "src"
    extensions = tmp_path / "extensions"
    monkeypatch.setenv("VIBOARD_GNOME_EXTENSION_DIR", str(source))
    monkeypatch.setenv("VIBOARD_GNOME_EXTENSIONS_DIR", str(extensions))

    assert gnome_extension.get_extension_source_dir() == source
    assert gnome_extension.get_installed_extension_dir() == (
        extensions / gnome_extension.EXTENSION_UUID
    )
