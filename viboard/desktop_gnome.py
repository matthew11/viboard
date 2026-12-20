"""Partial GNOME desktop integration.

GNOME support is intentionally limited for now to the pieces previously
provided by the application: layout detection and XKB configuration through
GSettings, the GDK/Xwayland fallback on GNOME Wayland and a theme CSS quirk.
Focus reporting, window rules, lock-screen overlay, docked panel and keyboard
visibility sync are not implemented yet.
"""

from __future__ import annotations

import os

from .desktop import (
    DesktopBackend,
    DesktopCallbacks,
    DesktopCapabilities,
)
from .session import is_wayland_session


class GnomeDesktopBackend(DesktopBackend):
    """GNOME implementation containing the currently supported subset."""

    name = "gnome"
    capabilities = DesktopCapabilities()

    def __init__(self, display_server=None):
        super().__init__(display_server=display_server)
        self._settings = None
        self._settings_signal_id = None

    def prepare_process_environment(self):
        if os.environ.get("GDK_BACKEND"):
            return
        if is_wayland_session():
            os.environ["GDK_BACKEND"] = "x11"

    def start(self, callbacks: DesktopCallbacks):
        from .gtk import Gio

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
            self._settings = None
            self._settings_signal_id = None

    def shutdown(self):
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

    def supports_layout_signals(self):
        return self._settings_signal_id is not None

    def _on_input_sources_changed(self, _settings, _key):
        callbacks = self.callbacks
        if callbacks is not None and callbacks.on_layout_changed is not None:
            callbacks.on_layout_changed()

    @staticmethod
    def _parse_source(source):
        if not isinstance(source, tuple) or len(source) < 2:
            return None
        source_type, source_id = source[0], source[1]
        if source_type != "xkb" or not isinstance(source_id, str):
            return None
        layout, _, variant = source_id.partition("+")
        return layout, variant

    def _detect_from_settings(self):
        from .gtk import Gio

        try:
            settings = self._settings or Gio.Settings.new(
                "org.gnome.desktop.input-sources"
            )
        except Exception:
            return None

        try:
            mru_sources = settings.get_value("mru-sources").unpack()
        except Exception:
            mru_sources = []
        if mru_sources:
            source = self._parse_source(mru_sources[0])
            if source is not None:
                return source

        try:
            sources = settings.get_value("sources").unpack()
        except Exception:
            sources = []
        if not sources:
            return None

        try:
            current = int(settings.get_value("current").unpack())
        except Exception:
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

    def detect_layout(self):
        return self._detect_from_settings()

    def detect_layout_async(self, callback):
        callback(self._detect_from_settings())

    def read_xkb_config(self):
        from .gtk import Gio

        options = ()
        model = ""
        try:
            settings = Gio.Settings.new("org.gnome.desktop.input-sources")
            options = tuple(
                str(option)
                for option in settings.get_value("xkb-options").unpack()
            )
            model = settings.get_value("xkb-model").unpack() or ""
        except Exception:
            pass
        if options or model:
            return options, model or "pc105"
        return (), "pc105"

    def theme_css_fixups(self):
        return "background-image: none;"
