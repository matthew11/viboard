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
    is_wayland_session,
)


class GnomeDesktopBackend(DesktopBackend):
    """GNOME implementation containing the currently supported subset."""

    name = "gnome"
    capabilities = DesktopCapabilities()

    def __init__(self):
        self.callbacks = None
        self._settings = None
        self._settings_signal_id = None

    def prepare_process_environment(self):
        if os.environ.get("GDK_BACKEND"):
            return
        if is_wayland_session():
            os.environ["GDK_BACKEND"] = "x11"

    def start(self, callbacks: DesktopCallbacks):
        from .gtk import Gio

        self.callbacks = callbacks
        try:
            self._settings = Gio.Settings.new(
                "org.gnome.desktop.input-sources"
            )
            self._settings_signal_id = self._settings.connect(
                "changed::mru-sources", self._on_input_sources_changed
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
        self.callbacks = None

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
            settings = Gio.Settings.new("org.gnome.desktop.input-sources")
            sources = settings.get_value("mru-sources").unpack()
            if sources:
                return self._parse_source(sources[0])
        except Exception:
            pass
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
