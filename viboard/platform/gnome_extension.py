"""Filesystem helpers for the bundled Viboard GNOME Shell extension."""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

EXTENSION_UUID = "viboard@matthew11.github.io"
EXTENSION_IGNORED_NAMES = {"README.md", "__pycache__", ".DS_Store"}


def get_extension_source_dir() -> Any:
    """Return the bundled extension directory in the checkout or install."""
    override = os.environ.get("VIBOARD_GNOME_EXTENSION_DIR")
    if override:
        return Path(override).expanduser()
    # In both layouts the extension lives next to the Python package:
    #   <checkout>/viboard/... and <checkout>/gnome-extension/<uuid>/
    #   <prefix>/share/viboard/viboard/... and
    #   <prefix>/share/viboard/gnome-extension/<uuid>/
    root = Path(__file__).resolve().parents[2]
    return root / "gnome-extension" / EXTENSION_UUID


def get_user_extensions_dir() -> Any:
    """Return the per-user GNOME Shell extension root directory."""
    override = os.environ.get("VIBOARD_GNOME_EXTENSIONS_DIR")
    if override:
        return Path(override).expanduser()
    data_home = os.environ.get("XDG_DATA_HOME")
    if data_home:
        base = Path(data_home).expanduser()
    else:
        base = Path.home() / ".local" / "share"
    return base / "gnome-shell" / "extensions"


def get_installed_extension_dir() -> Any:
    return get_user_extensions_dir() / EXTENSION_UUID


def extension_payload_paths(directory: Any) -> Any:
    """Return the relative paths that make up an installable extension."""
    root = Path(directory)
    if not root.is_dir():
        return []
    payload = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(
            part in EXTENSION_IGNORED_NAMES or part.startswith(".")
            for part in relative.parts
        ):
            continue
        payload.append(relative)
    return payload


def read_extension_metadata(directory: Any) -> Any:
    """Return extension metadata as a dict, or ``None`` when invalid."""
    metadata_path = Path(directory) / "metadata.json"
    try:
        with metadata_path.open("r", encoding="utf-8") as handle:
            metadata = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(metadata, dict):
        return None
    return metadata


def get_extension_version(directory: Any) -> Any:
    """Return the extension's metadata version as a string, or ``None``."""
    metadata = read_extension_metadata(directory)
    if metadata is None:
        return None
    version = metadata.get("version")
    if version is None:
        return None
    return str(version)


def extension_files_match(source_dir: Any, destination_dir: Any) -> bool:
    """Return True when destination contains exactly the source payload."""
    source = Path(source_dir)
    destination = Path(destination_dir)
    if not source.is_dir() or not destination.is_dir():
        return False
    source_paths = extension_payload_paths(source)
    destination_paths = extension_payload_paths(destination)
    if source_paths != destination_paths:
        return False
    for relative in source_paths:
        try:
            with (source / relative).open("rb") as source_handle:
                source_data = source_handle.read()
            with (destination / relative).open("rb") as dest_handle:
                destination_data = dest_handle.read()
        except OSError:
            return False
        if source_data != destination_data:
            return False
    return True


def install_extension(source_dir: Any = None, destination_dir: Any = None, force: Any = False) -> bool:
    """Install or update the user extension files; return True if changed.

    The destination belongs to Viboard's UUID only, so replacing its contents
    is safe.  Installation is staged in a sibling temporary directory so a
    failed copy does not leave a half-written extension in place.
    """
    source = Path(source_dir or get_extension_source_dir())
    destination = Path(destination_dir or get_installed_extension_dir())
    metadata = read_extension_metadata(source)
    if metadata is None or not (source / "extension.js").is_file():
        return False
    if not force and extension_files_match(source, destination):
        return False

    parent = destination.parent
    temporary = None
    try:
        parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(
            tempfile.mkdtemp(prefix=f".{EXTENSION_UUID}.", dir=str(parent))
        )
        shutil.rmtree(temporary)
        shutil.copytree(
            source,
            temporary,
            ignore=shutil.ignore_patterns(
                *sorted(EXTENSION_IGNORED_NAMES), ".*"
            ),
        )
        if destination.exists() or destination.is_symlink():
            if destination.is_dir() and not destination.is_symlink():
                shutil.rmtree(destination)
            else:
                destination.unlink()
        os.replace(temporary, destination)
        temporary = None
        return True
    except (OSError, shutil.Error) as exc:
        logger.warning(
            "Could not install GNOME Shell extension to %s (%s).",
            destination,
            exc,
        )
        return False
    finally:
        if temporary is not None and temporary.exists():
            shutil.rmtree(temporary, ignore_errors=True)


def write_extension_archive(source_dir: Any = None, path: Any = None) -> bool:
    """Write an installable GNOME extension zip archive."""
    source = Path(source_dir or get_extension_source_dir())
    destination = Path(path)
    if read_extension_metadata(source) is None or not (
        source / "extension.js"
    ).is_file():
        return False
    temporary = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=str(destination.parent),
        )
        os.close(fd)
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED
        ) as archive:
            for relative in extension_payload_paths(source):
                archive.write(source / relative, relative.as_posix())
        os.replace(temporary, destination)
        temporary = None
    except (OSError, zipfile.BadZipFile) as exc:
        logger.warning(
            "Could not write GNOME extension archive %s (%s).",
            destination,
            exc,
        )
        return False
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    return True
