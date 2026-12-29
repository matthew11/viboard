"""GNOME desktop integration.

The GNOME backend provides layout detection and XKB configuration through
GSettings, the GDK/XWayland fallback on GNOME Wayland, a theme CSS quirk, and
the D-Bus bridge to the optional Viboard GNOME Shell extension. When the
extension is active it can provide additional capabilities (focus reporting,
window management and later docking/visibility integration) and the desktop
support installer can copy/enable the bundled extension per user.
"""

from __future__ import annotations

import logging
import os
from dataclasses import replace
from typing import Any

from .desktop import (
    DesktopBackend,
    DesktopCallbacks,
    DesktopCapabilities,
    DesktopSupportStatus,
    SupportExportInfo,
    is_sandboxed,
)
from .gnome_extension import (
    EXTENSION_UUID,
    extension_files_match,
    get_extension_source_dir,
    get_extension_version,
    get_installed_extension_dir,
    install_extension,
    read_extension_metadata,
    write_extension_archive,
)
from .session import is_wayland_session

logger = logging.getLogger(__name__)


class GnomeDesktopBackend(DesktopBackend):
    """GNOME implementation with optional GNOME Shell extension support."""

    name = "gnome"
    capabilities = DesktopCapabilities(
        support_install=True,
        support_export=True,
    )

    def __init__(self, display_server: Any = None) -> None:
        super().__init__(display_server=display_server)
        if is_sandboxed():
            self.capabilities = replace(
                self.capabilities,
                support_install=False,
            )
        self._base_capabilities = self.capabilities
        self._settings: Any  =  None
        self._settings_signal_id: Any  =  None
        self._bridge: Any  =  None

    def prepare_process_environment(self) -> None:
        if os.environ.get("GDK_BACKEND"):
            return
        if is_wayland_session():
            os.environ["GDK_BACKEND"] = "x11"

    def start(self, callbacks: DesktopCallbacks) -> None:
        from ..gtk import Gio

        super().start(callbacks)
        try:
            self._settings = Gio.Settings.new(
                "org.gnome.desktop.input-sources"
            )
            # The active layout can change through mru-sources, current or
            # sources depending on the GNOME version and configuration, so
            # listen to all keys instead of only the MRU list.
            self._settings_signal_id = self._settings.connect(
                "changed", self._on_input_sources_changed
            )
        except Exception:
            logger.debug("Recovered from error in GnomeDesktopBackend.start", exc_info=True)
            self._settings = None
            self._settings_signal_id = None

        try:
            from .gnome_bridge import GnomeBridge

            self._bridge = GnomeBridge(
                on_changed=self._on_bridge_changed,
                on_focus_changed=self._on_bridge_focus_changed,
                on_screen_keyboard_changed=(
                    self._on_bridge_screen_keyboard_changed
                ),
            )
            self._bridge.start()
        except Exception:
            logger.debug("Recovered from error in GnomeDesktopBackend.start", exc_info=True)
            self._bridge = None
        self.capabilities = self._compose_bridge_capabilities()

    def shutdown(self) -> None:
        bridge = self._bridge
        self._bridge = None
        if bridge is not None:
            try:
                bridge.shutdown()
            except Exception:
                logger.debug(
                    "Could not shut down GNOME bridge", exc_info=True
                )
        if (
            self._settings is not None
            and self._settings_signal_id is not None
        ):
            try:
                self._settings.disconnect(self._settings_signal_id)
            except (TypeError, ValueError):
                pass
        self._settings = None
        self._settings_signal_id = None
        super().shutdown()

    def _compose_bridge_capabilities(self) -> Any:
        capabilities = self._base_capabilities
        bridge = self._bridge
        if bridge is not None and bridge.available:
            supported = set(bridge.capabilities)
            capabilities = replace(
                capabilities,
                focus_reporting="focus_reporting" in supported,
                keyboard_visibility_sync=(
                    "keyboard_visibility_sync" in supported
                ),
                shell_indicator="shell_indicator" in supported,
                docked_panel=(
                    capabilities.docked_panel
                    or "panel_docking" in supported
                ),
            )
        else:
            capabilities = replace(
                capabilities,
                focus_reporting=False,
                keyboard_visibility_sync=False,
                shell_indicator=False,
                docked_panel=self._base_capabilities.docked_panel,
            )
        return capabilities

    def create_panel_backend(self) -> Any:
        bridge = self._bridge
        if (
            bridge is not None
            and bridge.available
            and "panel_docking" in bridge.capabilities
        ):
            from .panel_gnome import GnomeShellPanelBackend

            return GnomeShellPanelBackend(bridge)
        return super().create_panel_backend()

    def set_keyboard_visible(self, visible: Any) -> None:
        bridge = self._bridge
        if bridge is None or not bridge.available:
            return
        try:
            bridge.set_keyboard_visible(bool(visible))
        except Exception:
            logger.debug(
                "Could not sync GNOME keyboard visibility", exc_info=True
            )

    def set_shell_indicator_visible(self, visible: Any) -> None:
        bridge = self._bridge
        if (
            bridge is None
            or not bridge.available
            or not self.capabilities.shell_indicator
        ):
            return
        try:
            bridge.set_indicator_visible(bool(visible))
        except Exception:
            logger.debug(
                "Could not sync GNOME indicator visibility", exc_info=True
            )

    def _dispatch_callback(self, name: Any, *args: Any) -> None:
        callbacks = self.callbacks
        if callbacks is None:
            return
        # Test doubles and older embedders may supply only a subset of the
        # optional callback fields, so look the callback up dynamically.
        callback = getattr(callbacks, name, None)
        if callback is not None:
            callback(*args)

    def _on_bridge_changed(self, _bridge: Any) -> None:
        self.capabilities = self._compose_bridge_capabilities()
        self._notify_bridge_screen_keyboard_state(_bridge)
        self._dispatch_callback("on_capabilities_changed")

    def _on_bridge_focus_changed(self, active: Any) -> None:
        self._dispatch_callback("on_focus_changed", bool(active))

    def _on_bridge_screen_keyboard_changed(self, visible: Any) -> None:
        self._dispatch_callback(
            "on_screen_keyboard_changed", bool(visible)
        )

    def _notify_bridge_screen_keyboard_state(self, bridge: Any) -> None:
        if bridge is None or not bridge.available:
            self._on_bridge_screen_keyboard_changed(False)
            return
        visible = bridge.screen_keyboard_visible
        self._on_bridge_screen_keyboard_changed(
            visible if isinstance(visible, bool) else False
        )

    def refresh_focus_state(self, callback: Any) -> None:
        bridge = self._bridge
        if bridge is None or not bridge.available:
            return
        active = bridge.focus_active
        if isinstance(active, bool):
            callback(active)

    def supports_layout_signals(self) -> Any:
        return self._settings_signal_id is not None

    def _on_input_sources_changed(self, _settings: Any, _key: Any) -> None:
        self._dispatch_callback("on_layout_changed")

    @staticmethod
    def _parse_source(source: Any) -> Any:
        if not isinstance(source, tuple) or len(source) < 2:
            return None
        source_type, source_id = source[0], source[1]
        if source_type != "xkb" or not isinstance(source_id, str):
            return None
        layout, _, variant = source_id.partition("+")
        return layout, variant

    def _settings_value(self, settings: Any, key: str, default: Any) -> Any:
        try:
            return settings.get_value(key).unpack()
        except Exception:
            logger.debug(
                "Recovered from error reading GNOME setting %s",
                key,
                exc_info=True,
            )
            return default

    def _detect_from_settings(self) -> Any:
        from ..gtk import Gio

        try:
            settings = self._settings or Gio.Settings.new(
                "org.gnome.desktop.input-sources"
            )
        except Exception:
            logger.debug(
                "Recovered from error in GnomeDesktopBackend._detect_from_settings",
                exc_info=True,
            )
            return None

        mru_sources = self._settings_value(settings, "mru-sources", [])
        if mru_sources:
            source = self._parse_source(mru_sources[0])
            if source is not None:
                return source

        sources = self._settings_value(settings, "sources", [])
        if not sources:
            return None
        current_value = self._settings_value(settings, "current", 0)
        try:
            current = int(current_value)
        except Exception:
            logger.debug(
                "Recovered from error in GnomeDesktopBackend._detect_from_settings",
                exc_info=True,
            )
            current = 0
        if 0 <= current < len(sources):
            source = self._parse_source(sources[current])
            if source is not None:
                return source
        for source in sources:
            parsed = self._parse_source(source)
            if parsed is not None:
                return parsed
        return None



    def detect_layout(self) -> Any:
        return self._detect_from_settings()

    def detect_layout_async(self, callback: Any) -> None:
        callback(self._detect_from_settings())

    def read_xkb_config(self) -> Any:
        from ..gtk import Gio

        options: tuple[str, ...] = ()
        model = ""
        try:
            settings = Gio.Settings.new("org.gnome.desktop.input-sources")
            options = tuple(
                str(option)
                for option in settings.get_value("xkb-options").unpack()
            )
            model = settings.get_value("xkb-model").unpack() or ""
        except Exception:
            logger.debug("Could not read GNOME XKB settings", exc_info=True)
        if options or model:
            return options, model or "pc105"
        return (), "pc105"

    def theme_css_fixups(self) -> Any:
        return "background-image: none;"

    # -- Desktop support (GNOME Shell extension) -------------------------

    def _shell_extension_settings(self) -> Any:
        from ..gtk import Gio

        return Gio.Settings.new("org.gnome.shell")

    def _extension_enabled_state(self) -> Any:
        try:
            settings = self._shell_extension_settings()
            if settings.get_boolean("disable-user-extensions"):
                return "user-extensions-disabled"
            enabled = list(settings.get_strv("enabled-extensions"))
            disabled = list(settings.get_strv("disabled-extensions"))
        except Exception:
            logger.debug("Recovered from error in GnomeDesktopBackend._extension_enabled_state", exc_info=True)
            return "unknown"
        if EXTENSION_UUID in disabled:
            return "disabled"
        if EXTENSION_UUID in enabled:
            return "enabled"
        return "disabled"

    def _ensure_extension_enabled(self) -> Any:
        try:
            settings = self._shell_extension_settings()
            enabled = list(settings.get_strv("enabled-extensions"))
            disabled = list(settings.get_strv("disabled-extensions"))
        except Exception:
            logger.debug("Recovered from error in GnomeDesktopBackend._ensure_extension_enabled", exc_info=True)
            return False
        changed = False
        if EXTENSION_UUID not in enabled:
            enabled.append(EXTENSION_UUID)
            settings.set_strv("enabled-extensions", enabled)
            changed = True
        if EXTENSION_UUID in disabled:
            disabled = [
                item for item in disabled if item != EXTENSION_UUID
            ]
            settings.set_strv("disabled-extensions", disabled)
            changed = True
        return changed

    def install_support_script(self, force: Any = False) -> Any:
        if not self.capabilities.support_install:
            return False
        source = get_extension_source_dir()
        destination = get_installed_extension_dir()
        if (
            read_extension_metadata(source) is None
            or not (source / "extension.js").is_file()
        ):
            return False
        changed_files = install_extension(
            source, destination, force=force
        )
        if not extension_files_match(source, destination):
            return False
        changed_enabled = self._ensure_extension_enabled()
        return bool(changed_files or changed_enabled)

    def export_support_script(self, path: Any) -> Any:
        if not self.capabilities.support_export:
            return False
        return write_extension_archive(
            get_extension_source_dir(), path
        )

    def get_support_export_info(self) -> Any:
        return SupportExportInfo(
            dialog_title="Export GNOME Shell Extension",
            default_filename=(
                f"{EXTENSION_UUID}.shell-extension.zip"
            ),
            filter_name="GNOME Shell extension (*.zip)",
            pattern="*.zip",
            help_title="GNOME Shell extension exported",
            help_text=(
                "Saved {filename}.\n\n"
                "Install it from a terminal with:\n\n"
                "    gnome-extensions install --force {filename}\n\n"
                "Then enable the Viboard extension in the Extensions app "
                "and log out and back in to activate it."
            ),
            suffix=".zip",
        )

    def get_sandbox_support_warning(self) -> Any:
        return (
            "GNOME Shell extension is not active",
            "Viboard is running in a sandbox and cannot install its GNOME "
            "Shell extension automatically. Export it in Settings → System → "
            "Desktop support and install it with gnome-extensions install.",
        )

    def _bridge_support_status(
        self, bridge: Any, bundled_version: str
    ) -> DesktopSupportStatus:
        state = bridge.state or {}
        loaded_version = str(state.get("extensionVersion", "?"))
        if not bridge.available:
            return DesktopSupportStatus(
                "incompatible",
                f"GNOME Shell extension v{loaded_version} uses an "
                "unsupported API",
                bridge.last_error
                or "Update the extension and log out and back in.",
            )
        if loaded_version != bundled_version:
            return DesktopSupportStatus(
                "update-required",
                f"GNOME Shell extension v{bundled_version} is installed; "
                f"v{loaded_version} is running",
                "Log out and back in to load the updated extension.",
            )
        return DesktopSupportStatus(
            "active",
            f"GNOME Shell extension v{bundled_version} is active",
            "GNOME Shell integration is connected.",
        )

    def _installed_support_status(
        self,
        bundled_version: str,
        installed_metadata: Any,
        installed_matches: bool,
    ) -> DesktopSupportStatus:
        if not self.capabilities.support_install:
            if installed_matches:
                return DesktopSupportStatus(
                    "export-only",
                    "GNOME Shell extension is installed but not active",
                    "Enable Viboard in the Extensions app and log out and "
                    "back in, or export a fresh bundle in Settings → System "
                    "→ Desktop support.",
                )
            return DesktopSupportStatus(
                "export-only",
                "GNOME Shell extension is not active",
                "This sandboxed session cannot install host extensions. "
                "Export it in Settings → System → Desktop support and "
                "install it on the host with gnome-extensions install.",
            )
        if installed_metadata is None:
            return DesktopSupportStatus(
                "not-installed",
                "GNOME Shell extension is not installed",
                "Use Install / Repair Desktop Support to install it.",
            )
        if not installed_matches:
            return DesktopSupportStatus(
                "update-pending",
                f"GNOME Shell extension v{bundled_version} is ready to "
                "install",
                "Use Install / Repair Desktop Support to update the "
                "installed files.",
            )
        enabled_state = self._extension_enabled_state()
        if enabled_state == "user-extensions-disabled":
            return DesktopSupportStatus(
                "disabled",
                "User extensions are disabled in GNOME",
                "Enable user extensions in the Extensions app, then log "
                "out and back in.",
            )
        if enabled_state == "disabled":
            return DesktopSupportStatus(
                "disabled",
                "GNOME Shell extension is disabled",
                "Use Install / Repair Desktop Support or enable Viboard in "
                "the Extensions app.",
            )
        return DesktopSupportStatus(
            "restart-required",
            f"GNOME Shell extension v{bundled_version} is installed",
            "Log out and back in to activate it.",
        )

    def get_support_status(self) -> Any:
        source = get_extension_source_dir()
        destination = get_installed_extension_dir()
        bundled_metadata = read_extension_metadata(source)
        if bundled_metadata is None or not (
            source / "extension.js"
        ).is_file():
            return DesktopSupportStatus(
                "unavailable",
                "GNOME Shell extension support files are missing",
                f"Expected the bundled extension in {source}.",
            )
        bundled_version = get_extension_version(source) or "?"
        bridge = self._bridge
        if bridge is not None and bridge.connected:
            return self._bridge_support_status(bridge, bundled_version)
        installed_metadata = read_extension_metadata(destination)
        installed_matches = (
            installed_metadata is not None
            and extension_files_match(source, destination)
        )
        return self._installed_support_status(
            bundled_version, installed_metadata, installed_matches
        )
