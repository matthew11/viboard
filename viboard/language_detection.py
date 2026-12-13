"""System language and keyboard layout detection for KDE and GNOME."""

from .constants import DEFAULT_KEYBOARD_LAYOUT
from .gtk import Gio, GLib


from .context import ControllerBase


class LanguageDetectionController(ControllerBase):
    """Detect the active system layout and map it to a layout language."""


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

    def resolve_xkb_language(self, layout, variant=None):
        """Resolve an XKB layout code to a language, including unknown ones."""
        if not layout:
            return None
        try:
            from . import xkb_layouts

            language = xkb_layouts.resolve_language(layout, variant)
        except Exception:
            language = None
        if language:
            return language
        return self._map_detected_language(layout) or layout

    def detect_system_layout(self):
        """Return ``(xkb_layout, xkb_variant)`` for the active system layout."""
        layout = None
        variant = ""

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
                layout = layouts[index][0]
                variant = layouts[index][1] if len(layouts[index]) > 1 else ""
        except Exception:
            pass

        if layout is None:
            try:
                connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                result = connection.call_sync(
                    "org.kde.keyboard",
                    "/Layouts",
                    "org.kde.KeyboardLayouts",
                    "getCurrentLayout",
                    None,
                    GLib.VariantType.new("(s)"),
                    Gio.DBusCallFlags.NONE,
                    1000,
                    None,
                )
                layout = result.unpack()[0]
            except Exception:
                pass

        if layout is None:
            detected = self._detect_layout_from_settings()
            if detected is not None:
                layout, variant = detected

        return layout, variant or ""

    def detect_system_language(self):
        layout, _variant = self.detect_system_layout()
        return self._map_detected_language(layout) if layout else None

    def _detect_and_apply_language(self):
        self.detect_system_layout_async(self._apply_detected_language)

    def _apply_detected_language(self, detected):
        if isinstance(detected, tuple):
            layout, variant = detected
        else:
            layout, variant = detected, ""

        self.update_detection_label(
            (layout, variant) if layout else None
        )
        if not layout:
            target = self.normalize_language(self.host.language)
            if target != self.host.language:
                self.host.layouts.apply_language(target)
            self.host.settings_ui.refresh_settings_comboboxes()
            return

        language = self.resolve_xkb_language(layout, variant)
        generated = False
        target = None
        try:
            packaged = self.host.layouts.find_packaged_layout(
                language, layout, variant
            )
            if packaged is not None:
                target = packaged
            else:
                options, model = self.read_xkb_config()
                ids, generated = self.host.layouts.ensure_generated_layouts(
                    language,
                    layout,
                    variant,
                    options=options,
                    model=model,
                )
                preferred = self.host.layouts.get_preferred_layout(
                    language, self.host.layouts.current_orientation
                )
                target = (
                    preferred
                    or ids.get("compact")
                    or next(iter(ids.values()), None)
                )
        except Exception as exc:
            print(
                "Warning: Could not use the system keyboard layout "
                f"{layout}/{variant} ({exc})."
            )
            target = None

        if target is None:
            target = self.normalize_language(self.host.language)
            if target != self.host.language:
                self.host.layouts.apply_language(target)
            self.host.settings_ui.refresh_settings_comboboxes()
            return

        self.host.language = language
        if target != self.host.layouts.keyboard_layout:
            self.host.layouts._apply_layout(target)
        else:
            self.host.suggestions_ui.set_language(language)
            self.host.settings_ui.refresh_settings_comboboxes()

        if generated:
            self._show_generated_layout_warning(language, layout, variant)
        else:
            target_metadata = self.host.layouts.keyboard_layouts.get(
                target, {}
            )
            if not isinstance(
                target_metadata.get("generated"), dict
            ):
                self._hide_generated_layout_warning()

    def _hide_generated_layout_warning(self):
        if getattr(self.host, "lockscreen_mode", False):
            return
        banner = getattr(self.host, "generated_layout_warning", None)
        if banner is not None and banner.is_showing():
            banner.hide_warning()

    def _show_generated_layout_warning(self, language, layout, variant):
        if getattr(self.host, "lockscreen_mode", False):
            return
        banner = getattr(self.host, "generated_layout_warning", None)
        if banner is None:
            return
        label = self.host.layouts.language_label(language)
        source = layout + (f"/{variant}" if variant else "")
        banner.show_warning(
            f"Generated layout for {label}",
            detail=(
                f"No built-in layout matches the system keyboard layout "
                f"'{source}', so viboard generated a compact layout from "
                "XKB. You can generate the full and mini variants in "
                "Settings → Layout."
            ),
            dismissible=True,
        )

    def read_xkb_config(self):
        """Return the session XKB options and model when available."""
        kde_options = ()
        kde_model = "pc105"
        try:
            from . import xkb_layouts

            kde_options, kde_model = xkb_layouts.read_kde_options()
        except Exception:
            pass
        if kde_options:
            return kde_options, kde_model or "pc105"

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
        return kde_options, kde_model or "pc105"

    def detect_system_layout_async(self, callback):
        """Detect the current system layout without blocking the main loop.

        Every D-Bus query is asynchronous, so the UI keeps running while the
        answer is in flight. ``callback((layout, variant) or (None, ""))`` is
        invoked on the main loop once detection finishes.
        """
        try:
            connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            callback(self._detect_layout_from_settings() or (None, ""))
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
                entry = layouts[index]
                detected = (
                    entry[0],
                    entry[1] if len(entry) > 1 else "",
                )
        except Exception:
            detected = None
        if detected is None:
            self._detect_kde_current_layout_async(connection, callback)
            return
        callback(detected)

    def _detect_kde_current_layout_async(self, connection, callback):
        connection.call(
            "org.kde.keyboard",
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
            callback(self._detect_layout_from_settings() or (None, ""))
            return
        callback((detected, ""))

    @staticmethod
    def _parse_gnome_source(source):
        if not isinstance(source, tuple) or len(source) < 2:
            return None
        source_type, source_id = source[0], source[1]
        if source_type != "xkb" or not isinstance(source_id, str):
            return None
        layout, _, variant = source_id.partition("+")
        return layout, variant

    def _detect_layout_from_settings(self):
        try:
            settings = Gio.Settings.new("org.gnome.desktop.input-sources")
            sources = settings.get_value("mru-sources").unpack()
            if sources:
                return self._parse_gnome_source(sources[0])
        except Exception:
            pass
        return None

    @staticmethod
    def _map_detected_language(detected):
        if not detected:
            return None
        layout_map = {"us": "en", "gb": "en"}
        return layout_map.get(detected, detected)

    def update_detection_label(self, detected):
        label = getattr(self.host.settings_ui, "detection_label", None)
        if label is None:
            return
        if isinstance(detected, tuple):
            layout, variant = detected
            text = layout + (f"/{variant}" if variant else "")
        else:
            text = detected
        if text:
            label.set_text(f"Detected: {text}")
        else:
            label.set_text("Detected: unavailable")
