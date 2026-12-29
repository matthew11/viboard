"""System language and keyboard layout detection."""
import logging
from typing import Any

from .constants import DEFAULT_KEYBOARD_LAYOUT
from .context import ControllerBase, LanguageDetectionHost

logger = logging.getLogger(__name__)


class LanguageDetectionController(ControllerBase[LanguageDetectionHost]):
    """Detect the active system layout and map it to a layout language."""


    def normalize_language(self, language: Any) -> Any:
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

    def get_available_languages(self) -> Any:
        languages = set(self.host.layouts.language_metadata)
        for layout_key, metadata in self.host.layouts.keyboard_layouts.items():
            languages.add(metadata.get("language", layout_key))
        return sorted(languages)

    def resolve_detected_language(self, detected: Any) -> Any:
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

    def resolve_xkb_language(self, layout: Any, variant: Any = None) -> Any:
        """Resolve an XKB layout code to a language, including unknown ones."""
        if not layout:
            return None
        try:
            from .platform import xkb_layouts

            language = xkb_layouts.resolve_language(layout, variant)
        except Exception:
            logger.debug("Recovered from error in LanguageDetectionController.resolve_xkb_language", exc_info=True)
            language = None
        if language:
            return language
        return self._map_detected_language(layout) or layout

    def detect_system_layout(self) -> Any:
        """Return ``(xkb_layout, xkb_variant)`` for the active system layout."""
        detected = self.host.desktop.detect_layout()
        if not detected:
            return None, ""
        if isinstance(detected, tuple):
            layout = detected[0]
            variant = detected[1] if len(detected) > 1 else ""
        else:
            layout = detected
            variant = ""
        return layout, variant or ""

    def detect_system_language(self) -> Any:
        layout, _variant = self.detect_system_layout()
        return self._map_detected_language(layout) if layout else None

    def _detect_and_apply_language(self) -> None:
        self.detect_system_layout_async(self.apply_detected_language)

    @staticmethod
    def _detected_layout_pair(detected: Any) -> tuple[Any, Any]:
        if isinstance(detected, tuple):
            layout, variant = detected
            return layout, variant
        return detected, ""

    def _apply_missing_layout_fallback(self) -> None:
        target = self.normalize_language(self.host.language)
        if target != self.host.language:
            self.host.layouts.apply_language(target)
        self.host.settings_ui.refresh_settings_comboboxes()
        self._show_layout_import_error(
            "Could not detect the system keyboard layout",
            (
                f"Viboard is using the "
                f"{self.host.layouts.language_label(target)} fallback "
                "layout. Select a language and layout in "
                "Settings → Layout, or add a layout package under "
                "~/.config/viboard/languages/<language>/layouts/. "
                "Check that your desktop reports the active keyboard "
                "layout."
            ),
        )

    def _resolve_detected_target(
        self, language: str, layout: Any, variant: Any
    ) -> tuple[Any, bool, Exception | None]:
        generated = False
        target = None
        generation_error: Exception | None = None
        try:
            packaged = self.host.layouts.find_packaged_layout(
                language, layout, variant
            )
            if packaged is not None:
                return packaged, False, None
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
            logger.warning(
                "Could not use the system keyboard layout %s/%s (%s).",
                layout,
                variant,
                exc,
            )
            target = None
            generation_error = exc
        return target, generated, generation_error

    def _report_layout_generation_failure(
        self, layout: Any, variant: Any, generation_error: Exception | None
    ) -> None:
        target = self.normalize_language(self.host.language)
        if target != self.host.language:
            self.host.layouts.apply_language(target)
        self.host.settings_ui.refresh_settings_comboboxes()
        source = layout + (f"/{variant}" if variant else "")
        fallback = self.host.layouts.language_label(target)
        reason = f" ({generation_error})" if generation_error else ""
        self._show_layout_import_error(
            f"Could not generate layout for {source}{reason}",
            (
                f"Viboard is using the {fallback} fallback layout. "
                "Install libxkbcommon, xkeyboard-config (xkb-data) and "
                "python3-uinput, make sure /usr/share/X11/xkb is "
                "readable, or add a manual layout package under "
                "~/.config/viboard/languages/<language>/layouts/. "
                "See docs/layouts.md for the layout format."
            ),
        )

    def _activate_detected_layout(
        self,
        language: str,
        target: Any,
        generated: bool,
        layout: Any,
        variant: Any,
    ) -> None:
        self.host.language = language
        if target != self.host.layouts.keyboard_layout:
            self.host.layouts.apply_layout(target)
        else:
            self.host.suggestions_ui.set_language(language)
            self.host.settings_ui.refresh_settings_comboboxes()
        if generated:
            self._show_generated_layout_warning(language, layout, variant)
        else:
            target_metadata = self.host.layouts.keyboard_layouts.get(
                target, {}
            )
            generated_marker = target_metadata.get("generated")
            if (
                not isinstance(generated_marker, dict)
                or generated_marker.get("bundled")
            ):
                self._hide_generated_layout_warning()

    def apply_detected_language(self, detected: Any) -> None:
        """Apply the detected ``(layout, variant)`` pair to the keyboard."""
        layout, variant = self._detected_layout_pair(detected)
        self.update_detection_label(
            (layout, variant) if layout else None
        )
        if not layout:
            self._apply_missing_layout_fallback()
            return
        language = self.resolve_xkb_language(layout, variant)
        target, generated, generation_error = self._resolve_detected_target(
            language, layout, variant
        )
        if target is None:
            self._report_layout_generation_failure(
                layout, variant, generation_error
            )
            return
        self._activate_detected_layout(
            language, target, generated, layout, variant
        )



    def _show_layout_import_error(self, message: Any, detail: Any) -> None:
        if getattr(self.host, "lockscreen_mode", False):
            return
        banner = getattr(self.host, "generated_layout_warning", None)
        if banner is None:
            return
        banner.show_warning(
            message,
            detail=detail,
            dismissible=True,
        )

    def _hide_generated_layout_warning(self) -> None:
        if getattr(self.host, "lockscreen_mode", False):
            return
        banner = getattr(self.host, "generated_layout_warning", None)
        if banner is not None and banner.is_showing():
            banner.hide_warning()

    def _show_generated_layout_warning(self, language: Any, layout: Any, variant: Any) -> None:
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
                f"No bundled layout matches the system keyboard layout "
                f"'{source}', so viboard generated a compact layout from "
                "XKB. You can generate the full and mini variants in "
                "Settings → Layout."
            ),
            dismissible=True,
        )

    def read_xkb_config(self) -> Any:
        """Return the session XKB options and model when available."""
        options, model = self.host.desktop.read_xkb_config()
        return tuple(options or ()), model or "pc105"

    def detect_system_layout_async(self, callback: Any) -> None:
        """Detect the current system layout without blocking the main loop."""
        def finish(detected: Any) -> None:
            if not detected:
                callback((None, ""))
                return
            if isinstance(detected, tuple):
                layout = detected[0]
                variant = detected[1] if len(detected) > 1 else ""
            else:
                layout = detected
                variant = ""
            callback((layout, variant or ""))

        self.host.desktop.detect_layout_async(finish)

    @staticmethod
    def _map_detected_language(detected: Any) -> Any:
        if not detected:
            return None
        layout_map = {"us": "en", "gb": "en"}
        return layout_map.get(detected, detected)

    def update_detection_label(self, detected: Any) -> None:
        label = getattr(self.host.settings_ui, "detection_label", None)
        if label is None:
            return
        if isinstance(detected, tuple):
            layout, variant = detected
            text = (
                layout + (f"/{variant}" if variant else "")
                if layout
                else ""
            )
        else:
            text = detected
        if text:
            label.set_text(f"Detected: {text}")
        else:
            label.set_text("Detected: unavailable")
