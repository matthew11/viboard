"""System preset and user theme storage.

System themes are shipped as package data.  User themes live in
``~/.config/viboard/themes.json`` and may contain user-created themes as well
as overrides for system preset ids.  Profiles reference theme ids only.
"""
import copy
import json
import os
import uuid
from dataclasses import dataclass
from typing import Any

from ..styles import DEFAULT_STYLE_ID, get_style

DEFAULT_THEME_ID = "onboard"
SYSTEM_THEMES_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "system-themes.json",
)
THEME_SCHEMA_VERSION = 1


class ThemeLibraryError(ValueError):
    """Raised for invalid theme library mutations."""


@dataclass
class Theme:
    id: str
    name: str
    style: str
    params: dict
    source: str = "system"

    def to_dict(self) -> Any:
        return {
            "name": self.name,
            "style": self.style,
            "params": copy.deepcopy(self.params),
        }

    def to_system_dict(self) -> Any:
        return self.to_dict()


def _normalize_theme(theme_id: Any, raw: Any, source: Any, warnings: Any) -> Any:
    if not isinstance(raw, dict):
        warnings.append(f'Theme "{theme_id}" is not an object; ignored.')
        return None
    style_id = raw.get("style", "")
    style = get_style(style_id) if isinstance(style_id, str) else None
    if style is None:
        warnings.append(
            f'Theme "{theme_id}" uses unknown style "{style_id}"; ignored.'
        )
        return None
    name = raw.get("name", "")
    if not isinstance(name, str) or not name.strip():
        name = str(theme_id)
    else:
        name = name.strip()
    raw_params = raw.get("params", {})
    if not isinstance(raw_params, dict):
        warnings.append(
            f'Theme "{theme_id}" has invalid params; defaults are used.'
        )
        raw_params = {}
    params = style.normalize_params(raw_params)
    return Theme(
        id=str(theme_id),
        name=name,
        style=style.id,
        params=params,
        source=source,
    )


class ThemeLibrary:
    """Load, merge, validate and persist themes from two JSON documents."""

    def __init__(self, user_path: Any = None, system_path: Any = None) -> None:
        self.user_path = user_path
        self.system_path = system_path or SYSTEM_THEMES_FILE
        self.system_themes: dict[str, Theme] = {}
        self.user_themes: dict[str, Theme] = {}
        self.effective: dict[str, Theme] = {}
        self.selector: list[str] = []
        self.default_selector: list[str] = []
        self.warnings: list[str] = []
        self.user_status = "missing"
        self._user_document: dict[str, Any] | None = None
        self._preserved_entries: dict[str, Any] = {}
        self._has_user_selector = False
        self._raw_user_selector: list[str] = []
        self.load()

    # -- Loading ---------------------------------------------------------

    def _read_json(self, path: Any, label: Any) -> Any:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError(f"{label} root must be an object")
        return data

    def load(self) -> None:
        self.warnings = []
        self.system_themes = {}
        self.user_themes = {}
        self.effective = {}
        self.selector = []
        self.default_selector = []
        self.user_status = "missing"
        self._user_document = None
        self._preserved_entries = {}
        self._has_user_selector = False
        self._raw_user_selector = []
        self._load_system()
        self._load_user()
        self._merge()
        self._resolve_selector()

    def _read_system_document(self) -> Any:
        data = None
        try:
            data = self._read_json(self.system_path, "system themes file")
        except (OSError, ValueError, TypeError) as exc:
            self.warnings.append(
                f"Could not read system themes ({exc}); using fallback theme."
            )
        if data is not None:
            if data.get("schema", THEME_SCHEMA_VERSION) != THEME_SCHEMA_VERSION:
                self.warnings.append(
                    "Unsupported system themes schema; using fallback theme."
                )
                data = None
        return data

    def _load_system_themes(self, data: Any) -> None:
        raw_themes = data.get("themes", {})
        if isinstance(raw_themes, dict):
            for theme_id, raw in raw_themes.items():
                theme = _normalize_theme(
                    theme_id, raw, "system", self.warnings
                )
                if theme is not None:
                    self.system_themes[theme_id] = theme
        default_selector = data.get("default_selector", [])
        if isinstance(default_selector, list):
            self.default_selector = [
                str(item)
                for item in default_selector
                if isinstance(item, str) and item in self.system_themes
            ]
        if not self.default_selector:
            self.default_selector = list(self.system_themes)

    def _ensure_default_system_theme(self) -> None:
        if DEFAULT_THEME_ID in self.system_themes:
            return
        self.system_themes.setdefault(
            DEFAULT_THEME_ID,
            Theme(
                id=DEFAULT_THEME_ID,
                name="Onboard Droid Theme",
                style=DEFAULT_STYLE_ID,
                params={},
                source="system",
            ),
        )
        if DEFAULT_THEME_ID not in self.default_selector:
            self.default_selector.insert(0, DEFAULT_THEME_ID)

    def _load_system(self) -> None:
        data = self._read_system_document()
        if data is not None:
            self._load_system_themes(data)
        self._ensure_default_system_theme()


    def _load_user(self) -> None:
        if not self.user_path:
            return
        if not os.path.exists(self.user_path):
            return
        try:
            data = self._read_json(self.user_path, "user themes file")
        except (OSError, ValueError, TypeError) as exc:
            self.user_status = "invalid"
            self.warnings.append(
                f"Could not read user themes ({exc}); system presets are used."
            )
            return
        schema = data.get("schema", THEME_SCHEMA_VERSION)
        if not isinstance(schema, int) or schema > THEME_SCHEMA_VERSION:
            self.user_status = "future"
            self.warnings.append(
                "User themes file uses a newer schema; it was left untouched."
            )
            return
        self._user_document = data
        raw_themes = data.get("themes", {})
        if raw_themes is None:
            raw_themes = {}
        if not isinstance(raw_themes, dict):
            self.user_status = "invalid"
            self.warnings.append(
                "User themes file has invalid themes; system presets are used."
            )
            return
        for theme_id, raw in raw_themes.items():
            theme = _normalize_theme(
                str(theme_id), raw, "user", self.warnings
            )
            if theme is None:
                self._preserved_entries[str(theme_id)] = copy.deepcopy(raw)
                continue
            self.user_themes[str(theme_id)] = theme
        self.user_status = "ok"
        if "selector" in data:
            raw_selector = data.get("selector")
            self._has_user_selector = True
            if not isinstance(raw_selector, list):
                self.warnings.append(
                    "User theme selector is invalid; ignored."
                )
                self._has_user_selector = False
            else:
                self._raw_user_selector = raw_selector
        else:
            self._has_user_selector = False

    def _merge(self) -> None:
        self.effective = {}
        for theme_id, theme in self.system_themes.items():
            self.effective[theme_id] = Theme(
                id=theme.id,
                name=theme.name,
                style=theme.style,
                params=copy.deepcopy(theme.params),
                source="system",
            )
        for theme_id, theme in self.user_themes.items():
            if theme_id in self.system_themes:
                merged = Theme(
                    id=theme.id,
                    name=theme.name,
                    style=theme.style,
                    params=copy.deepcopy(theme.params),
                    source="override",
                )
            else:
                merged = Theme(
                    id=theme.id,
                    name=theme.name,
                    style=theme.style,
                    params=copy.deepcopy(theme.params),
                    source="user",
                )
            self.effective[theme_id] = merged

    def _resolve_selector(self) -> None:
        if getattr(self, "_has_user_selector", False):
            raw = getattr(self, "_raw_user_selector", [])
            self.selector = []
            seen = set()
            for item in raw:
                if not isinstance(item, str):
                    continue
                if item not in self.effective:
                    self.warnings.append(
                        f'Selector references unknown theme "{item}"; ignored.'
                    )
                    continue
                if item in seen:
                    continue
                seen.add(item)
                self.selector.append(item)
        else:
            self.selector = list(self.default_selector)
            for theme_id in self.user_themes:
                if theme_id not in self.selector:
                    self.selector.append(theme_id)

    # -- Queries ---------------------------------------------------------

    def get(self, theme_id: Any) -> Any:
        return self.effective.get(theme_id)

    def all_themes(self) -> Any:
        return list(self.effective.values())

    def selector_ids(self) -> Any:
        return list(self.selector)

    def is_system(self, theme_id: Any) -> Any:
        return theme_id in self.system_themes

    def is_override(self, theme_id: Any) -> Any:
        return (
            theme_id in self.system_themes
            and theme_id in self.user_themes
        )

    def is_user_owned(self, theme_id: Any) -> Any:
        return theme_id in self.user_themes

    def can_edit(self, theme_id: Any) -> Any:
        return theme_id in self.user_themes

    def can_delete(self, theme_id: Any) -> Any:
        return theme_id in self.user_themes

    def can_reset(self, theme_id: Any) -> Any:
        return self.is_override(theme_id)

    def find_matching(self, style_id: Any, params: Any) -> Any:
        style = get_style(style_id)
        if style is None:
            return None
        target = style.normalize_params(params)
        for theme in self.effective.values():
            if theme.style != style_id:
                continue
            if theme.params == target:
                return theme
        return None

    # -- Validation / persistence ---------------------------------------

    def _require_writable(self) -> None:
        if self.user_status in ("invalid", "future"):
            raise ThemeLibraryError(
                "The user themes file cannot be modified because it is invalid."
            )

    def _validate_name(self, name: Any, exclude_id: Any = None) -> Any:
        if not isinstance(name, str) or not name.strip():
            raise ThemeLibraryError("Theme name must not be empty.")
        clean = name.strip()
        folded = clean.casefold()
        for theme_id, theme in self.effective.items():
            if theme_id == exclude_id:
                continue
            if theme.name.casefold() == folded:
                raise ThemeLibraryError(
                    f'A theme named "{clean}" already exists.'
                )
        return clean

    def _validate_style_params(self, style_id: Any, params: Any) -> Any:
        style = get_style(style_id)
        if style is None:
            raise ThemeLibraryError(f'Unknown theme style "{style_id}".')
        if params is None:
            params = {}
        if not isinstance(params, dict):
            raise ThemeLibraryError("Theme params must be an object.")
        return style.normalize_params(params)

    def _new_id(self) -> Any:
        while True:
            candidate = "user-" + uuid.uuid4().hex[:8]
            if candidate not in self.effective and candidate not in self.user_themes:
                return candidate

    def _unique_copy_name(self, base: Any) -> Any:
        base = str(base).strip() or "Theme"
        candidate = f"{base} copy"
        if not self._name_exists(candidate):
            return candidate
        index = 2
        while True:
            candidate = f"{base} copy {index}"
            if not self._name_exists(candidate):
                return candidate
            index += 1

    def _name_exists(self, name: Any) -> Any:
        folded = name.casefold()
        return any(
            theme.name.casefold() == folded
            for theme in self.effective.values()
        )

    def suggest_name(self, base: Any) -> Any:
        """Return *base* or a suffix if the name is already used."""
        base = str(base).strip() or "Theme"
        if not self._name_exists(base):
            return base
        return self._unique_copy_name(base)

    def _rebuild_after_mutation(self) -> None:
        self._merge()
        if self.user_status == "missing":
            self.user_status = "ok"
        # Remove deleted ids from the selector while keeping unknown raw
        # system entries out; selector order is preserved.
        self.selector = [
            item for item in self.selector if item in self.effective
        ]

    def save(self) -> None:
        self._require_writable()
        if not self.user_path:
            self.user_status = "ok"
            return
        directory = os.path.dirname(self.user_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        document: dict[str, Any] = {}
        if isinstance(self._user_document, dict):
            for key, value in self._user_document.items():
                if key not in ("schema", "themes", "selector"):
                    document[key] = copy.deepcopy(value)
        document["schema"] = THEME_SCHEMA_VERSION
        themes: dict[str, Any] = {
            key: copy.deepcopy(value)
            for key, value in self._preserved_entries.items()
        }
        for theme in self.user_themes.values():
            themes[theme.id] = theme.to_dict()
        document["themes"] = themes
        document["selector"] = list(self.selector)
        temp_path = f"{self.user_path}.tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(document, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            os.replace(temp_path, self.user_path)
        except (OSError, TypeError, ValueError) as exc:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise ThemeLibraryError(
                f"Could not write user themes file: {exc}"
            ) from exc
        self._user_document = copy.deepcopy(document)
        self._preserved_entries = {
            key: value
            for key, value in document["themes"].items()
            if key not in self.user_themes
        }
        self.user_status = "ok"

    # -- Mutations -------------------------------------------------------

    def create_theme(self, name: Any, style_id: Any, params: Any = None) -> Any:
        self._require_writable()
        clean_name = self._validate_name(name)
        clean_params = self._validate_style_params(style_id, params)
        theme_id = self._new_id()
        theme = Theme(
            id=theme_id,
            name=clean_name,
            style=style_id,
            params=clean_params,
            source="user",
        )
        self.user_themes[theme_id] = theme
        self._rebuild_after_mutation()
        self.selector.append(theme_id)
        self.save()
        return self.effective[theme_id]

    def copy_theme(self, source_id: Any, name: Any = None) -> Any:
        self._require_writable()
        source = self.get(source_id)
        if source is None:
            raise ThemeLibraryError(f'Unknown theme "{source_id}".')
        if name is None:
            name = self._unique_copy_name(source.name)
        clean_name = self._validate_name(name)
        clean_params = self._validate_style_params(
            source.style, copy.deepcopy(source.params)
        )
        theme_id = self._new_id()
        theme = Theme(
            id=theme_id,
            name=clean_name,
            style=source.style,
            params=clean_params,
            source="user",
        )
        self.user_themes[theme_id] = theme
        self._rebuild_after_mutation()
        self.selector.append(theme_id)
        self.save()
        return self.effective[theme_id]

    def update_theme(self, theme_id: Any, name: Any = None, style: Any = None, params: Any = None) -> Any:
        self._require_writable()
        current = self.user_themes.get(theme_id)
        if current is None:
            raise ThemeLibraryError(
                "Built-in presets cannot be edited; copy the theme instead."
            )
        new_name = current.name if name is None else self._validate_name(
            name, exclude_id=theme_id
        )
        new_style = current.style if style is None else style
        if params is None:
            new_params = copy.deepcopy(current.params)
            if new_style != current.style:
                new_params = get_style(new_style).default_params
        else:
            new_params = copy.deepcopy(params)
        new_params = self._validate_style_params(new_style, new_params)
        updated = Theme(
            id=theme_id,
            name=new_name,
            style=new_style,
            params=new_params,
            source="user",
        )
        self.user_themes[theme_id] = updated
        self._rebuild_after_mutation()
        self.save()
        return self.effective[theme_id]

    def save_override(self, theme_id: Any, name: Any = None, style: Any = None, params: Any = None) -> Any:
        """Write a user entry overriding a system theme id."""
        self._require_writable()
        base = self.system_themes.get(theme_id)
        if base is None:
            raise ThemeLibraryError(f'Unknown system theme "{theme_id}".')
        current = self.user_themes.get(theme_id, base)
        new_name = current.name if name is None else self._validate_name(
            name, exclude_id=theme_id
        )
        new_style = current.style if style is None else style
        new_params = copy.deepcopy(
            current.params if params is None else params
        )
        new_params = self._validate_style_params(new_style, new_params)
        self.user_themes[theme_id] = Theme(
            id=theme_id,
            name=new_name,
            style=new_style,
            params=new_params,
            source="user",
        )
        self._rebuild_after_mutation()
        self.save()
        return self.effective[theme_id]

    def delete_theme(self, theme_id: Any) -> Any:
        self._require_writable()
        if theme_id not in self.user_themes:
            raise ThemeLibraryError(
                "Only user themes can be deleted."
            )
        self.user_themes.pop(theme_id, None)
        if theme_id not in self.system_themes:
            self.selector = [
                item for item in self.selector if item != theme_id
            ]
        self._rebuild_after_mutation()
        self.save()
        return theme_id in self.effective

    def reset_override(self, theme_id: Any) -> Any:
        self._require_writable()
        if theme_id not in self.system_themes:
            raise ThemeLibraryError("Only preset overrides can be reset.")
        if theme_id not in self.user_themes:
            return self.effective[theme_id]
        self.user_themes.pop(theme_id, None)
        self._rebuild_after_mutation()
        self.save()
        return self.effective[theme_id]

    def set_selector(self, ids: Any) -> Any:
        self._require_writable()
        new_selector = []
        seen = set()
        for item in ids:
            if not isinstance(item, str) or item not in self.effective:
                continue
            if item in seen:
                continue
            seen.add(item)
            new_selector.append(item)
        self.selector = new_selector
        self.save()
        return list(self.selector)
