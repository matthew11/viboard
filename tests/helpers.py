"""Shared helpers for the GUI test suite."""

import json
import time
from pathlib import Path


TEST_LANGUAGE = "qq"
TEST_COMPACT_LAYOUT = "qq-compact"
TEST_FULL_LAYOUT = "qq-full"


def write_test_language_package(config_dir):
    """Write a self-contained test language package under ``config_dir``."""
    root = Path(config_dir) / "languages" / TEST_LANGUAGE
    layouts_dir = root / "layouts"
    layouts_dir.mkdir(parents=True, exist_ok=True)

    metadata = {
        "id": TEST_LANGUAGE,
        "label": "Example",
        "system_codes": ["qq", "qq_QQ", "Example"],
        "default_portrait": "compact",
        "default_landscape": "compact",
    }
    (root / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    compact = {
        "id": TEST_COMPACT_LAYOUT,
        "label": "Example Compact",
        "language": TEST_LANGUAGE,
        "variant": "compact",
        "order": 1,
        "generated": {"source": "test"},
        "alternative_include": [
            "all_accents",
            "digit_shift",
            "altgr",
            "altgr_shift",
            "rare_letters",
            "hidden",
        ],
        "row_settings": {
            "0": {
                "id": "number_row",
                "label": "Number row",
                "hideable": True,
            }
        },
        "rows": [
            ["`", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-", "=", "Backspace"],
            ["Tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "\\"],
            ["CapsLock", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "Enter"],
            ["Shift_L", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "PageUp", "↑", "PageDown"],
            ["Ctrl_L", "Super_L", "Alt_L", "Space", "Alt_R", "Super_R", "Ctrl_R", "←", "↓", "→"],
        ],
        "keys": {
            "Tab": {"label": "⇤\n⇥"},
            "Backspace": {"label": "⭠"},
        },
        "key_map": {
            "Á": "KEY_A",
            "É": "KEY_E",
            "Ó": "KEY_O",
            "Ö": "KEY_O",
            "Ő": "KEY_O",
            "Ú": "KEY_U",
            "Ü": "KEY_U",
            "Ű": "KEY_U",
        },
    }
    (layouts_dir / f"{TEST_COMPACT_LAYOUT}.json").write_text(
        json.dumps(compact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    full = {
        "id": TEST_FULL_LAYOUT,
        "label": "Example Full",
        "language": TEST_LANGUAGE,
        "variant": "full",
        "order": 2,
        "generated": {"source": "test"},
        "row_settings": {
            "1": {
                "id": "func",
                "label": "Function row",
                "hideable": True,
            }
        },
        "rows": [
            ["A", "B", "Tab"],
            ["C", "D", "Enter"],
        ],
        "keys": {
            "Tab": {"label": "⇤\n⇥"},
        },
    }
    (layouts_dir / f"{TEST_FULL_LAYOUT}.json").write_text(
        json.dumps(full, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_broken_test_layout(config_dir):
    """Write a broken layout into the test language package."""
    layouts_dir = Path(config_dir) / "languages" / TEST_LANGUAGE / "layouts"
    layouts_dir.mkdir(parents=True, exist_ok=True)
    path = layouts_dir / "erroneous.json"
    path.write_text("{ broken", encoding="utf-8")
    return path


def pump():
    """Run pending GTK main-loop iterations so idle callbacks and allocation run."""
    from gi.repository import Gtk

    while Gtk.events_pending():
        Gtk.main_iteration()


def pump_until(predicate, timeout_ms=1000):
    """Pump GTK until ``predicate()`` is true or the timeout expires."""
    from gi.repository import Gtk

    deadline = time.monotonic() + timeout_ms / 1000.0
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration()
        if predicate():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.001)


def visible_border_box(widget, reference):
    """Return a widget's CSS border box in ``reference`` coordinates."""
    allocation = widget.get_allocation()
    x, y = widget.translate_coordinates(reference, 0, 0)
    style = widget.get_style_context()
    margin = style.get_margin(style.get_state())
    return (
        x + margin.left,
        y + margin.top,
        x + allocation.width - margin.right,
        y + allocation.height - margin.bottom,
    )
