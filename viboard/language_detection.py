"""System language detection for KDE and GNOME sessions."""

from .constants import DEFAULT_KEYBOARD_LAYOUT
from .gtk import Gio, GLib


from .context import ControllerBase


class LanguageDetectionController(ControllerBase):
    """Detect the active system language and map it to a layout language."""


    def normalize_language(self, language):
        available = self.get_available_languages()
        if language in available:
            return language

        resolved = self.resolve_detected_language(language)
        if resolved is not None:
            return resolved

        if "en" in available:
            return "en"
        if available:
            return available[0]
        return DEFAULT_KEYBOARD_LAYOUT

    def get_available_languages(self):
        languages = set(self.host.layouts.language_metadata)
        for layout_key, metadata in self.host.layouts.keyboard_layouts.items():
            languages.add(metadata.get("language", layout_key))
        return sorted(languages)

    def resolve_detected_language(self, detected):
        if not detected:
            return None

        candidate = str(detected).lower()
        available = self.get_available_languages()
        if candidate in available:
            return candidate

        for language in available:
            metadata = self.host.layouts.language_metadata.get(language, {})
            codes = [
                str(code).lower()
                for code in metadata.get("system_codes", [])
                if isinstance(code, str)
            ]
            if candidate in codes:
                return language
            for code in codes:
                if candidate.startswith(f"{code}_") or candidate.startswith(
                    f"{code}-"
                ):
                    return language
        return None

    def detect_system_language(self):
        detected = None
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            layouts_result = connection.call_sync(
                "org.kde.keyboard",
                "/Layouts",
                "org.kde.KeyboardLayouts",
                "getLayoutsList",
                None,
                GLib.VariantType.new("(a(sss))"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            layouts = layouts_result.unpack()[0]
            index_result = connection.call_sync(
                "org.kde.keyboard",
                "/Layouts",
                "org.kde.KeyboardLayouts",
                "getLayout",
                None,
                GLib.VariantType.new("(u)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            )
            index = index_result.unpack()[0]
            if 0 <= index < len(layouts):
                detected = layouts[index][0]
        except Exception:
            pass

        if detected is None:
            try:
                connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                result = connection.call_sync(
                    "org.kde.KeyboardLayouts",
                    "/Layouts",
                    "org.kde.KeyboardLayouts",
                    "getCurrentLayout",
                    None,
                    GLib.VariantType.new("(s)"),
                    Gio.DBusCallFlags.NONE,
                    1000,
                    None,
                )
                detected = result.unpack()[0]
            except Exception:
                pass

        if detected is None:
            try:
                settings = Gio.Settings.new("org.gnome.desktop.input-sources")
                sources = settings.get_value("mru-sources").unpack()
                if sources:
                    source = sources[0]
                    if isinstance(source, tuple) and len(source) >= 2:
                        detected = source[1]
            except Exception:
                pass

        return self._map_detected_language(detected)

    def _detect_and_apply_language(self):
        self.detect_system_language_async(self._apply_detected_language)

    def _apply_detected_language(self, detected):
        self.update_detection_label(detected)
        target = self.resolve_detected_language(detected)
        if target is None:
            target = self.normalize_language(self.host.language)
        if target != self.host.language:
            self.host.layouts.apply_language(target)
        self.host.settings_ui.refresh_settings_comboboxes()

    def detect_system_language_async(self, callback):
        """Detect the current system language without blocking the main loop.

        Every D-Bus query is asynchronous, so the UI keeps running while the
        answer is in flight. ``callback(detected_code_or_None)`` is invoked on
        the main loop once detection finishes.
        """
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            callback(self._detect_language_from_settings())
            return

        connection.call(
            "org.kde.keyboard",
            "/Layouts",
            "org.kde.KeyboardLayouts",
            "getLayoutsList",
            None,
            GLib.VariantType.new("(a(sss))"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, result, _user_data: self._on_kde_layouts_list(
                conn, result, callback
            ),
            None,
        )

    def _on_kde_layouts_list(self, connection, result, callback):
        layouts = None
        try:
            layouts = connection.call_finish(result).unpack()[0]
        except Exception:
            layouts = None
        if layouts is None:
            self._detect_kde_current_layout_async(connection, callback)
            return
        connection.call(
            "org.kde.keyboard",
            "/Layouts",
            "org.kde.KeyboardLayouts",
            "getLayout",
            None,
            GLib.VariantType.new("(u)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, res, _user_data: self._on_kde_layout_index(
                conn, res, layouts, callback
            ),
            None,
        )

    def _on_kde_layout_index(self, connection, result, layouts, callback):
        detected = None
        try:
            index = connection.call_finish(result).unpack()[0]
            if 0 <= index < len(layouts):
                detected = layouts[index][0]
        except Exception:
            detected = None
        if detected is None:
            self._detect_kde_current_layout_async(connection, callback)
            return
        callback(self._map_detected_language(detected))

    def _detect_kde_current_layout_async(self, connection, callback):
        connection.call(
            "org.kde.KeyboardLayouts",
            "/Layouts",
            "org.kde.KeyboardLayouts",
            "getCurrentLayout",
            None,
            GLib.VariantType.new("(s)"),
            Gio.DBusCallFlags.NONE,
            1000,
            None,
            lambda conn, result, _user_data: self._on_kde_current_layout(
                conn, result, callback
            ),
            None,
        )

    def _on_kde_current_layout(self, connection, result, callback):
        detected = None
        try:
            detected = connection.call_finish(result).unpack()[0]
        except Exception:
            detected = None
        if detected is None:
            callback(self._detect_language_from_settings())
            return
        callback(self._map_detected_language(detected))

    def _detect_language_from_settings(self):
        try:
            settings = Gio.Settings.new("org.gnome.desktop.input-sources")
            sources = settings.get_value("mru-sources").unpack()
            if sources:
                source = sources[0]
                if isinstance(source, tuple) and len(source) >= 2:
                    return self._map_detected_language(source[1])
        except Exception:
            pass
        return None

    @staticmethod
    def _map_detected_language(detected):
        if not detected:
            return None
        layout_map = {"us": "en", "gb": "en"}
        return layout_map.get(detected, detected)

    def update_detection_label(self, detected: str | None):
        label = getattr(self.host.settings_ui, "detection_label", None)
        if label is not None:
            if detected:
                label.set_text(f"Detected: {detected}")
            else:
                label.set_text("Detected: unavailable")
