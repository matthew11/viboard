"""Generate viboard layouts from the system XKB configuration.

The functions in this module are deliberately free of GTK imports so they can
be used from tests and from the layout generator.  XKB data is read through
``libxkbcommon`` (via ctypes), which is the same library the compositor uses to
compile its keymap.  The layout language list and descriptions come from the
``evdev.xml`` rules file shipped with xkeyboard-config.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from ..constants import KEY_WIDTHS
from ..key_templates import DEFAULT_ARRANGEMENT, get_template, render_template, validate_arrangement
from ..keymaps import DEFAULT_KEY_MAP
from ..layouts import validate_keyboard_layout

try:
    import uinput
except ImportError:  # pragma: no cover - python-uinput is a runtime dependency
    uinput = None


STYLES = (
    ("full", "Full"),
    ("full-numpad", "Full + Numpad"),
    ("compact", "Compact"),
    ("mini", "Mini"),
)
STYLE_NAMES = tuple(style for style, _label in STYLES)
DEFAULT_STYLE = "compact"

FUNCTION_KEY_NAMES = tuple(f"F{index}" for index in range(1, 13))
FUNCTION_KEY_HOSTS = {
    "compact": tuple(
        zip("1234567890-=", FUNCTION_KEY_NAMES, strict=False)
    ),
    "mini": tuple(
        zip("QWERTYUIOP", FUNCTION_KEY_NAMES[:10], strict=False)
    )
    + (("Tab", "F11"), ("Backspace", "F12")),
}

CONTROL_LABELS = {
    "Escape": "Esc",
    "Esc": "Esc",
    "Backspace": "⭠",
    "Tab": "⇤\n⇥",
    "CapsLock": "Caps\nLock",
    "Shift_L": "⇧",
    "Shift_R": "⇧",
    "Ctrl_L": "Ctrl",
    "Ctrl_R": "Ctrl",
    "Alt_L": "Alt",
    "Alt_R": "Alt Gr",
    "Super_L": "⊞",
    "Super_R": "⊞",
    "PrintScreen": "PrtSc",
    "ScrollLock": "ScrLk",
    "Insert": "Ins",
    "PageUp": "PgUp",
    "Delete": "Del",
    "PageDown": "PgDn",
    "NumLock": "Num",
    "KP_Divide": "/",
    "KP_Multiply": "*",
    "KP_Minus": "-",
    "KP_Plus": "+",
    "KP_7": "7",
    "KP_8": "8",
    "KP_9": "9",
    "KP_4": "4",
    "KP_5": "5",
    "KP_6": "6",
    "KP_1": "1",
    "KP_2": "2",
    "KP_3": "3",
    "KP_0": "0",
    "KP_Dot": ".",
    "KP_Enter": "⏎",
}

CHARACTER_KEYS = set("`1234567890-=QWERTYUIOP[]\\ASDFGHJKL;'ZXCVBNM,./")
CHARACTER_KEYS.add("LSGT")

DEAD_KEYS = {
    "dead_grave": "`",
    "dead_acute": "´",
    "dead_circumflex": "^",
    "dead_tilde": "~",
    "dead_diaeresis": "¨",
    "dead_cedilla": "¸",
    "dead_macron": "¯",
    "dead_breve": "˘",
    "dead_abovering": "˚",
    "dead_doubleacute": "˝",
    "dead_caron": "ˇ",
    "dead_ogonek": "˛",
    "dead_belowdot": "◌̣",
    "dead_abovedot": "◌̇",
    "dead_stroke": "◌/",
    "dead_horn": "◌̛",
    "dead_hook": "◌̉",
    "dead_belowmacron": "◌̱",
    "dead_belowcomma": "◌̦",
    "dead_currency": "¤",
    "dead_greek": "μ",
    "dead_psili": "᾿",
    "dead_dasia": "῾",
    "dead_abovecomma": "᾽",
    "dead_abovereversedcomma": "῾",
}

ISO_FALLBACK = {
    "eng": "en",
    "deu": "de",
    "fra": "fr",
    "hun": "hu",
    "rus": "ru",
    "swe": "sv",
    "ell": "el",
    "ces": "cs",
    "pol": "pl",
    "tur": "tr",
    "ukr": "uk",
    "jpn": "ja",
    "zho": "zh",
    "kor": "ko",
    "ara": "ar",
    "heb": "he",
    "hin": "hi",
    "ben": "bn",
    "tam": "ta",
    "tel": "te",
    "kan": "kn",
    "mal": "ml",
    "tha": "th",
    "vie": "vi",
    "ron": "ro",
    "hrv": "hr",
    "slk": "sk",
    "srp": "sr",
    "bul": "bg",
    "por": "pt",
    "spa": "es",
    "ita": "it",
    "nld": "nl",
    "dan": "da",
    "fin": "fi",
    "nor": "no",
    "est": "et",
    "lav": "lv",
    "lit": "lt",
    "isl": "is",
    "mkd": "mk",
    "sqi": "sq",
    "hye": "hy",
    "kat": "ka",
    "aze": "az",
    "kaz": "kk",
    "uzb": "uz",
    "mon": "mn",
    "nep": "ne",
    "sin": "si",
    "khm": "km",
    "lao": "lo",
    "mya": "my",
    "dzo": "dz",
    "amh": "am",
    "swa": "sw",
    "epo": "eo",
    "fao": "fo",
    "mlt": "mt",
    "gle": "ga",
    "cym": "cy",
    "eus": "eu",
    "cat": "ca",
    "glg": "gl",
    "afr": "af",
    "zul": "zu",
    "yor": "yo",
    "ibo": "ig",
    "hau": "ha",
    "som": "so",
    "tir": "ti",
    "bod": "bo",
    "bre": "br",
    "oci": "oc",
    "ast": "ast",
    "dsb": "dsb",
    "hsb": "hsb",
    "gla": "gd",
}

VARIANT_LANGUAGE_KEYWORDS = {
    # Specific multi-word names come first so they win over their parts.
    "serbo-croatian": "hbs",
    "scottish gaelic": "gd",
    "lower sorbian": "dsb",
    "upper sorbian": "hsb",
    "catalan": "ca",
    "breton": "br",
    "occitan": "oc",
    "asturian": "ast",
    "romanian": "ro",
    "russian": "ru",
    "turkish": "tr",
    "polish": "pl",
    "czech": "cs",
    "slovak": "sk",
    "hungarian": "hu",
    "german": "de",
    "french": "fr",
    "english": "en",
    "spanish": "es",
    "portuguese": "pt",
    "italian": "it",
    "dutch": "nl",
    "danish": "da",
    "swedish": "sv",
    "norwegian": "no",
    "finnish": "fi",
    "saami": "sme",
    "sami": "sme",
    "icelandic": "is",
    "estonian": "et",
    "latvian": "lv",
    "lithuanian": "lt",
    "greek": "el",
    "bulgarian": "bg",
    "croatian": "hr",
    "serbian": "sr",
    "slovenian": "sl",
    "macedonian": "mk",
    "ukrainian": "uk",
    "belarusian": "be",
    "hebrew": "he",
    "arabic": "ar",
    "persian": "fa",
    "urdu": "ur",
    "hindi": "hi",
    "bangla": "bn",
    "bengali": "bn",
    "tamil": "ta",
    "telugu": "te",
    "kannada": "kn",
    "malayalam": "ml",
    "gujarati": "gu",
    "punjabi": "pa",
    "oriya": "or",
    "marathi": "mr",
    "nepali": "ne",
    "sinhala": "si",
    "thai": "th",
    "vietnamese": "vi",
    "japanese": "ja",
    "korean": "ko",
    "chinese": "zh",
    "georgian": "ka",
    "armenian": "hy",
    "azerbaijani": "az",
    "kazakh": "kk",
    "uzbek": "uz",
    "mongolian": "mn",
    "tibetan": "bo",
    "uyghur": "ug",
    "amharic": "am",
    "swahili": "sw",
    "esperanto": "eo",
    "faroese": "fo",
    "maltese": "mt",
    "irish": "ga",
    "welsh": "cy",
    "basque": "eu",
    "galician": "gl",
    "cherokee": "chr",
    "hawaiian": "haw",
    "maori": "mi",
    "inuktitut": "iu",
    "tatar": "tt",
    "bashkir": "ba",
    "chuvash": "cv",
    "sakha": "sah",
    "komi": "kv",
    "udmurt": "udm",
    "mari": "chm",
    "kalmyk": "xal",
    "abkhaz": "ab",
    "ossetian": "os",
    "sanskrit": "sa",
    "manipuri": "mni",
    "assamese": "as",
    "santali": "sat",
}

class XkbUnavailable(RuntimeError):
    """Raised when XKB data or libxkbcommon is not available."""


@dataclass(frozen=True)
class LayoutVariantInfo:
    name: str
    description: str


@dataclass(frozen=True)
class LayoutInfo:
    name: str
    description: str
    short_description: str
    iso_codes: tuple[str, ...] = ()
    country_codes: tuple[str, ...] = ()
    variants: tuple[LayoutVariantInfo, ...] = field(default_factory=tuple)


class _RuleNames(ctypes.Structure):
    _fields_ = [
        ("rules", ctypes.c_char_p),
        ("model", ctypes.c_char_p),
        ("layout", ctypes.c_char_p),
        ("variant", ctypes.c_char_p),
        ("options", ctypes.c_char_p),
    ]


_lib = None
_context = None


def _library():
    global _lib
    if _lib is not None:
        return _lib
    name = ctypes.util.find_library("xkbcommon")
    if not name:
        raise XkbUnavailable("libxkbcommon is not installed")
    lib = ctypes.CDLL(name)
    lib.xkb_context_new.restype = ctypes.c_void_p
    lib.xkb_context_new.argtypes = [ctypes.c_int]
    lib.xkb_context_num_include_paths.restype = ctypes.c_size_t
    lib.xkb_context_num_include_paths.argtypes = [ctypes.c_void_p]
    lib.xkb_context_include_path_get.restype = ctypes.c_char_p
    lib.xkb_context_include_path_get.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    lib.xkb_keymap_new_from_names.restype = ctypes.c_void_p
    lib.xkb_keymap_new_from_names.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    lib.xkb_keymap_num_levels_for_key.restype = ctypes.c_uint
    lib.xkb_keymap_num_levels_for_key.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_uint,
    ]
    lib.xkb_keymap_key_get_syms_by_level.restype = ctypes.c_int
    lib.xkb_keymap_key_get_syms_by_level.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.POINTER(ctypes.POINTER(ctypes.c_uint32)),
    ]
    lib.xkb_keysym_to_utf8.restype = ctypes.c_int
    lib.xkb_keysym_to_utf8.argtypes = [
        ctypes.c_uint32,
        ctypes.c_char_p,
        ctypes.c_size_t,
    ]
    lib.xkb_keysym_get_name.restype = ctypes.c_int
    lib.xkb_keysym_get_name.argtypes = [
        ctypes.c_uint32,
        ctypes.c_char_p,
        ctypes.c_size_t,
    ]
    _lib = lib
    return lib


def _xkb_context():
    global _context
    if _context is None:
        lib = _library()
        _context = lib.xkb_context_new(0)
        if not _context:
            raise XkbUnavailable("could not create an XKB context")
    return _context


def _include_paths():
    lib = _library()
    context = _xkb_context()
    count = lib.xkb_context_num_include_paths(context)
    paths = []
    for index in range(count):
        value = lib.xkb_context_include_path_get(context, index)
        if value:
            paths.append(value.decode("utf-8", "replace"))
    return tuple(paths)


@lru_cache(maxsize=1)
def _rules_path():
    for base in _include_paths():
        for relative in ("rules/evdev.xml", "rules/base.xml"):
            path = os.path.join(base, relative)
            if os.path.isfile(path):
                return path
    return None


@lru_cache(maxsize=1)
def _parse_layout_variants(layout: Any) -> tuple[Any, ...]:
    variants = []
    variant_list = layout.find("variantList")
    if variant_list is None:
        return ()
    for variant in variant_list.iter("variant"):
        variant_config = variant.find("configItem")
        if variant_config is None:
            continue
        variant_name = (variant_config.findtext("name") or "").strip()
        if not variant_name:
            continue
        variants.append(
            LayoutVariantInfo(
                name=variant_name,
                description=(
                    variant_config.findtext("description") or ""
                ).strip(),
            )
        )
    return tuple(variants)


def _parse_layout_info(layout: Any) -> tuple[str, LayoutInfo] | None:
    config = layout.find("configItem")
    if config is None:
        return None
    name = (config.findtext("name") or "").strip()
    if not name:
        return None
    iso_codes = tuple(
        value.strip()
        for value in (element.text for element in config.iter("iso639Id"))
        if value
    )
    country_codes = tuple(
        value.strip()
        for value in (element.text for element in config.iter("iso3166Id"))
        if value
    )
    info = LayoutInfo(
        name=name,
        description=(config.findtext("description") or name).strip(),
        short_description=(
            config.findtext("shortDescription") or ""
        ).strip(),
        iso_codes=iso_codes,
        country_codes=country_codes,
        variants=_parse_layout_variants(layout),
    )
    return name, info


@lru_cache(maxsize=1)
def available_layouts() -> Any:
    """Return layout metadata from the system xkeyboard-config rules."""
    path = _rules_path()
    if path is None:
        return {}
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return {}

    layouts = {}
    for layout in root.iter("layout"):
        parsed = _parse_layout_info(layout)
        if parsed is None:
            continue
        name, info = parsed
        layouts[name] = info
    return layouts




def get_layout_info(name):
    return available_layouts().get(name)


def _variant_language(description):
    """Return the language named by a variant description, if any.

    The language name is normally the first word(s) of the description, while
    other language names may appear later (for example "Tamil (InScript,
    with Arabic numerals)").  Prefer the earliest match, and the longest one
    when several start at the same position.
    """
    lowered = (description or "").lower()
    best = None
    for keyword, code in VARIANT_LANGUAGE_KEYWORDS.items():
        position = lowered.find(keyword)
        if position < 0:
            continue
        score = (position, -len(keyword))
        if best is None or score < best[0]:
            best = (score, code)
    return best[1] if best is not None else None


def description_for(layout, variant=None, language=None):
    """Return the best human-readable description for a layout/variant."""
    info = get_layout_info(layout)
    if info is None:
        return layout
    if variant:
        for item in info.variants:
            if item.name != variant:
                continue
            description = item.description
            if _variant_language(description) == language:
                return description.split("(", 1)[0].strip() or description
            break
    return info.description


@lru_cache(maxsize=1)
def _iso_codes():
    candidates = (
        "/usr/share/iso-codes/json/iso_639-3.json",
        "/usr/share/xml/iso-codes/iso_639-3.json",
    )
    mapping = {}
    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8") as iso_file:
                data = json.load(iso_file)
        except (OSError, ValueError):
            continue
        for entry in data.get("639-3", ()):
            alpha3 = entry.get("alpha_3")
            alpha2 = entry.get("alpha_2")
            if alpha3 and alpha2:
                mapping[alpha3] = alpha2
        break
    mapping.update({key: value for key, value in ISO_FALLBACK.items()})
    return mapping


def _locale_language():
    for variable in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(variable)
        if not value:
            continue
        value = value.split(".", 1)[0].split("@", 1)[0]
        value = value.split("_", 1)[0].split("-", 1)[0]
        value = value.strip().lower()
        if value and value not in ("c", "posix"):
            return value
    return None


def resolve_language(layout, variant=None):
    """Resolve an XKB layout/variant pair to the best language code."""
    info = get_layout_info(layout)
    if info is None:
        return layout

    if variant:
        variant_description = ""
        for item in info.variants:
            if item.name == variant:
                variant_description = item.description
                break
        language = _variant_language(variant_description)
        if language:
            return language

    mapping = _iso_codes()
    languages = []
    for code in info.iso_codes:
        language = mapping.get(code)
        if language and language not in languages:
            languages.append(language)

    if len(languages) == 1:
        return languages[0]
    if languages:
        locale = _locale_language()
        if locale in languages:
            return locale
        return languages[0]

    short = info.short_description
    if re.fullmatch(r"[A-Za-z]{2,3}", short):
        return short.lower()
    return layout


@lru_cache(maxsize=1)
def _evdev_codes():
    if uinput is None:
        raise XkbUnavailable(
            "python-uinput is required to map template keys to evdev codes"
        )
    codes = {}
    for key, symbol in DEFAULT_KEY_MAP.items():
        candidate = symbol[0] if isinstance(symbol, (list, tuple)) else symbol
        value = getattr(uinput, candidate, None)
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            codes[key] = int(value[-1])
    return codes


def _compile_keymap(layout, variant=None, options=(), model="pc105"):
    lib = _library()
    context = _xkb_context()
    options_text = ",".join(
        option for option in (options or ()) if option
    ) or None
    names = _RuleNames(
        b"evdev",
        (model or "pc105").encode("utf-8"),
        layout.encode("utf-8"),
        variant.encode("utf-8") if variant else None,
        options_text.encode("utf-8") if options_text else None,
    )
    keymap = lib.xkb_keymap_new_from_names(
        context, ctypes.byref(names), 0
    )
    if not keymap:
        raise XkbUnavailable(
            f"could not compile XKB layout {layout!r} "
            f"variant {variant!r}"
        )
    return keymap


def _keysym_name(keysym):
    buffer = ctypes.create_string_buffer(128)
    _library().xkb_keysym_get_name(keysym, buffer, 128)
    return buffer.value.decode("utf-8", "replace")


def _keysym_text(keysym):
    buffer = ctypes.create_string_buffer(32)
    if _library().xkb_keysym_to_utf8(keysym, buffer, 32) > 0:
        return buffer.value.decode("utf-8", "replace")
    name = _keysym_name(keysym)
    if name in DEAD_KEYS:
        return DEAD_KEYS[name]
    return None


def _key_levels(keymap, evdev_code):
    lib = _library()
    keycode = evdev_code + 8
    count = lib.xkb_keymap_num_levels_for_key(keymap, keycode, 0)
    levels = []
    for level in range(min(count, 4)):
        symbols = ctypes.POINTER(ctypes.c_uint32)()
        amount = lib.xkb_keymap_key_get_syms_by_level(
            keymap, keycode, 0, level, ctypes.byref(symbols)
        )
        if amount <= 0:
            levels.append(None)
            continue
        levels.append(_keysym_text(symbols[0]))
    while len(levels) < 4:
        levels.append(None)
    return levels


def _display_text(text):
    if text is None or text == "":
        return None
    category = unicodedata.category(text[0])
    if category in ("Cc", "Cf"):
        return None
    if category.startswith("M"):
        return "◌" + text
    return text


def _character_attributes(key, keymap, force_label=False):
    codes = _evdev_codes()
    code = codes.get(key)
    if code is None:
        return {}
    levels = [
        _display_text(text) for text in _key_levels(keymap, code)
    ]
    label, shifted, altgr, altgr_shift = levels

    attributes = {}
    if label and (force_label or label != key):
        attributes["label"] = label
    if not label and not force_label and key:
        attributes["label"] = key
    seen = {label} if label else set()
    for attribute_name, value in (
        ("shifted", shifted),
        ("altgr", altgr),
        ("altgr_shift", altgr_shift),
    ):
        if not value or value in seen:
            continue
        attributes[attribute_name] = value
        seen.add(value)
    return attributes


def _control_attributes(key):
    label = CONTROL_LABELS.get(key)
    return {"label": label} if label else {}


def _find_hidden_key_for_char(keys, hidden_keys, character):
    """Return the hidden key that has ``character`` at one of its levels."""
    for attribute in ("label", "shifted", "altgr", "altgr_shift"):
        for key in hidden_keys:
            attributes = keys.get(key, {})
            value = attributes.get(attribute)
            if attribute == "label" and value is None:
                value = key
            if value == character:
                return key
    return None


def _strip_default_label(key, attributes):
    """Drop a label that repeats the key id; it is the built-in default."""
    if attributes.get("label") == key:
        attributes.pop("label")
    return attributes


def _add_compact_backspace_swap(rows, keys, hidden_alternatives):
    """Show Backspace on the QWERTY row whenever the number row is hidden."""
    for row in rows:
        if "\\" in row and "Backspace" not in row:
            row.insert(row.index("\\") + 1, "BackspaceAlt")
            break
    keys.setdefault("\\", {})["visible_when"] = {
        "row": "number_row",
        "hidden": False,
    }
    keys["BackspaceAlt"] = {
        "label": "⭠",
        "width": 4,
        "visible_when": {"row": "number_row", "hidden": True},
    }
    hidden_alternatives["BackspaceAlt"] = ["\\"]


def _add_function_key_alternatives(hidden_alternatives, style):
    """Expose F1-F12 as long-press key alternatives for compact/mini styles."""
    for host, function_key in FUNCTION_KEY_HOSTS.get(style, ()):
        hidden_alternatives.setdefault(host, []).append(function_key)
    if style in ("compact", "mini"):
        tab_alternatives = hidden_alternatives.setdefault("Tab", [])
        if "Esc" not in tab_alternatives:
            tab_alternatives.insert(0, "Esc")
        for host, navigation_key in (
            ("PageUp", "Home"),
            ("PageDown", "End"),
        ):
            alternatives = hidden_alternatives.setdefault(host, [])
            if navigation_key not in alternatives:
                alternatives.append(navigation_key)
        backspace_alternatives = hidden_alternatives.setdefault("Backspace", [])
        if "Del" not in backspace_alternatives:
            backspace_alternatives.append("Del")
        if style == "compact":
            alt_alternatives = hidden_alternatives.setdefault(
                "BackspaceAlt", []
            )
            if "Del" not in alt_alternatives:
                alt_alternatives.append("Del")


def _generated_id(layout, variant, style):
    def component(value):
        value = re.sub(r"[^A-Za-z0-9_-]+", "-", value or "").strip("-")
        return value or "default"

    parts = ["xkb", component(layout)]
    if variant:
        parts.append(component(variant))
    parts.append(component(style))
    return "-".join(parts)


def generated_layout_ids(layout, variant=None):
    return {
        style: _generated_id(layout, variant, style)
        for style, _label in STYLES
    }


def normalize_styles(styles):
    """Return a validated, duplicate-free tuple of layout style names."""
    if isinstance(styles, str):
        styles = (styles,)
    selected = []
    for style in styles or ():
        if style not in STYLE_NAMES:
            raise ValueError(f"unknown layout style: {style}")
        if style not in selected:
            selected.append(style)
    if not selected:
        raise ValueError("at least one layout style is required")
    return tuple(selected)


def _generated_metadata(layout, variant, options, model, arrangement):
    return {
        "source": "xkb",
        "layout": layout,
        "variant": variant or "",
        "options": list(options),
        "model": model or "pc105",
        "arrangement": arrangement,
    }


def _generated_key_attributes(key, width, height, template, keymap):
    if key in CHARACTER_KEYS:
        attributes = _character_attributes(key, keymap)
        if key == "LSGT" and attributes.get("label") == "LSGT":
            # Generic pc symbols for the ISO extra key when the selected
            # XKB layout defines no printable level there.
            attributes = {
                "label": "<",
                "shifted": ">",
                "altgr": "|",
                "altgr_shift": "¦",
            }
    else:
        attributes = _control_attributes(key)
    default_width = KEY_WIDTHS.get(key, 2)
    if width != default_width:
        attributes["width"] = width
    if height > 1:
        attributes["height"] = height
    shape_parts = template.shapes.get(key)
    if shape_parts:
        shape_attributes = []
        for part in shape_parts:
            dx, dy, part_width, part_height = part[:4]
            part_attributes = {
                "dx": dx,
                "dy": dy,
                "width": part_width,
                "height": part_height,
            }
            if len(part) == 5:
                part_attributes["visible_when"] = part[4]
            shape_attributes.append(part_attributes)
        attributes["shape"] = shape_attributes
    elif height > 1:
        attributes["shape"] = [
            {
                "dx": 0,
                "dy": 0,
                "width": width,
                "height": height,
            }
        ]
    _strip_default_label(key, attributes)
    return attributes


def _generated_keys(template, geometry, keymap):
    keys = {}
    for key, (width, height) in geometry.items():
        attributes = _generated_key_attributes(
            key, width, height, template, keymap
        )
        if attributes:
            keys[key] = attributes
    for key in template.hidden:
        attributes = _character_attributes(key, keymap, force_label=True)
        _strip_default_label(key, attributes)
        if attributes:
            keys[key] = attributes
    return keys


def _generated_style_alternatives(style, rows, keys, template):
    hidden_alternatives = {}
    include_groups = []
    if style == "mini":
        hidden_alternatives = {
            visible: list(hidden_keys)
            for visible, hidden_keys in template.hidden_alternatives.items()
        }
        # Attach the actual digits to Q..P.  The physical number row is
        # not the digit row on every layout (Hungarian puts 0 on the grave
        # key, AZERTY makes digits shifted), so look the character up in
        # the hidden keys instead of relying on physical positions.
        for visible, digit in zip(
            "QWERTYUIOP", "1234567890", strict=False
        ):
            host = _find_hidden_key_for_char(keys, template.hidden, digit)
            if host is not None:
                hidden_alternatives[visible] = [host]
        include_groups = ["all_accents", "hidden"]
    elif style == "compact":
        include_groups = [
            "all_accents",
            "altgr",
            "altgr_shift",
            "rare_letters",
            "hidden",
        ]
        _add_compact_backspace_swap(rows, keys, hidden_alternatives)
    _add_function_key_alternatives(hidden_alternatives, style)
    return hidden_alternatives, include_groups


def _generated_layout_dict(
    language,
    layout,
    variant,
    style,
    style_label,
    description,
    index,
    rows,
    keys,
    hidden_alternatives,
    include_groups,
    template,
    generated,
):
    layout_dict = {
        "language": language,
        "variant": f"xkb-{style}",
        "id": _generated_id(layout, variant, style),
        "label": f"{description} ({style_label}, generated)",
        "order": 1000 + index,
    }
    if hidden_alternatives:
        layout_dict["hidden_alternatives"] = hidden_alternatives
    if include_groups:
        layout_dict["alternative_include"] = include_groups
    if template.row_settings:
        layout_dict["row_settings"] = {
            str(row): dict(settings)
            for row, settings in template.row_settings.items()
        }
    layout_dict["generated"] = {
        **generated,
        "style": style,
    }
    layout_dict["rows"] = rows
    layout_dict["keys"] = keys
    validate_keyboard_layout(layout_dict, "<generated>")
    return layout_dict


def generate_layouts(
    language,
    layout,
    variant=None,
    options=(),
    model="pc105",
    styles=(DEFAULT_STYLE,),
    arrangement=DEFAULT_ARRANGEMENT,
):
    """Generate the requested layout styles for one XKB source.

    The returned mapping is ``style -> layout dict``.  No files are written.
    By default only the compact style is generated; pass an explicit
    ``styles`` tuple to produce the full or mini variants as well.
    ``arrangement`` selects the ANSI 104 or ISO 105 physical key layout.
    """
    styles = normalize_styles(styles)
    arrangement = validate_arrangement(arrangement)
    options = tuple(option for option in (options or ()) if option)
    keymap = _compile_keymap(layout, variant, options, model)
    description = description_for(layout, variant, language)
    generated = _generated_metadata(
        layout, variant, options, model, arrangement
    )

    result = {}
    for index, (style, style_label) in enumerate(STYLES):
        if style not in styles:
            continue
        template = get_template(style, arrangement=arrangement)
        rows, geometry = render_template(template)
        keys = _generated_keys(template, geometry, keymap)
        hidden_alternatives, include_groups = _generated_style_alternatives(
            style, rows, keys, template
        )
        keys[" "] = {"width": 1}
        result[style] = _generated_layout_dict(
            language,
            layout,
            variant,
            style,
            style_label,
            description,
            index,
            rows,
            keys,
            hidden_alternatives,
            include_groups,
            template,
            generated,
        )
    return result


def _format_layout_json(layout):
    """Serialize a layout with compact rows and hidden alternative lists.

    ``json.dump`` puts every list element on its own line, which makes the
    ``rows`` array of a generated layout hundreds of lines long.  Rows stay on
    one line, and each ``hidden_alternatives`` entry also keeps its key list
    inline.
    """
    rows_marker = "__VIBOARD_LAYOUT_ROWS_PLACEHOLDER__"
    hidden_marker = "__VIBOARD_HIDDEN_ALTERNATIVES_PLACEHOLDER__"
    temporary = dict(layout)
    temporary["rows"] = rows_marker
    has_hidden = "hidden_alternatives" in temporary
    if has_hidden:
        temporary["hidden_alternatives"] = hidden_marker
    text = json.dumps(temporary, ensure_ascii=False, indent=2)
    rows_text = "[\n" + ",\n".join(
        "    " + json.dumps(row, ensure_ascii=False)
        for row in layout.get("rows", ())
    ) + "\n  ]"
    text = text.replace(json.dumps(rows_marker), rows_text)

    if has_hidden:
        hidden = layout.get("hidden_alternatives") or {}
        if hidden:
            lines = ["{"]
            items = list(hidden.items())
            for index, (host, hidden_keys) in enumerate(items):
                suffix = "," if index < len(items) - 1 else ""
                lines.append(
                    f"    {json.dumps(host, ensure_ascii=False)}: "
                    f"{json.dumps(hidden_keys, ensure_ascii=False)}{suffix}"
                )
            lines.append("  }")
            hidden_text = "\n".join(lines)
        else:
            hidden_text = "{}"
        text = text.replace(json.dumps(hidden_marker), hidden_text)
    return text + "\n"


def _atomic_layout_write(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    temporary = f"{path}.tmp"
    with open(temporary, "w", encoding="utf-8") as output:
        output.write(_format_layout_json(data))
    os.replace(temporary, path)


def _atomic_json_write(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    temporary = f"{path}.tmp"
    with open(temporary, "w", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write("\n")
    os.replace(temporary, path)


def _language_codes(language, xkb_layout, description):
    locale = _locale_language()
    candidates = [language]
    # The base layout code is only a useful system alias when the layout
    # itself represents that language.  A variant such as es/cat must not
    # make "es" resolve to Catalan.
    if resolve_language(xkb_layout) == language:
        candidates.append(xkb_layout)
    candidates.append(description)
    if locale and locale == language:
        candidates.append(os.environ.get("LANG", "").split(".", 1)[0])
    result = []
    for value in candidates:
        if value and value not in result:
            result.append(value)
    return result


def _write_generated_metadata(
    language_dir: str,
    language: Any,
    layout: Any,
    variant: Any,
    description: Any,
    metadata_path: str,
    selected: list[str],
) -> None:
    metadata: Any = {}
    if os.path.isfile(metadata_path):
        try:
            with open(metadata_path, "r", encoding="utf-8") as source:
                metadata = json.load(source)
        except (OSError, ValueError):
            metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    metadata["id"] = language
    metadata.setdefault("label", description)
    metadata.setdefault("xkb_layout", layout)
    metadata.setdefault("xkb_variant", variant or "")
    codes = []
    for code in (
        *_language_codes(language, layout, description),
        *metadata.get("system_codes", ()),
    ):
        if isinstance(code, str) and code and code not in codes:
            codes.append(code)
    metadata["system_codes"] = codes
    default_style = (
        DEFAULT_STYLE if DEFAULT_STYLE in selected else selected[0]
    )
    metadata.setdefault("default_portrait", f"xkb-{default_style}")
    metadata.setdefault("default_landscape", f"xkb-{default_style}")
    _atomic_json_write(metadata_path, metadata)


def write_generated_layouts(
    user_layout_dir: Any,
    language: Any,
    layout: Any,
    variant: Any,
    layouts: Any,
    *,
    description: Any,
    write_metadata: Any,
) -> Any:
    """Write the generated layout files and, for new languages, metadata."""
    selected = [style for style in STYLE_NAMES if style in layouts]
    if not selected:
        raise ValueError("no generated layouts to write")

    language_dir = os.path.join(user_layout_dir, language)
    layouts_dir = os.path.join(language_dir, "layouts")
    written = []
    for style in selected:
        data = layouts[style]
        path = os.path.join(layouts_dir, f"{data['id']}.json")
        _atomic_layout_write(path, data)
        written.append(path)

    if write_metadata:
        _write_generated_metadata(
            language_dir,
            language,
            layout,
            variant,
            description,
            os.path.join(language_dir, "metadata.json"),
            selected,
        )
    return written
