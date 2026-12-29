"""Shared helpers for the GUI test suite."""

import json
import time
from pathlib import Path


TEST_LANGUAGE = "qq"
TEST_COMPACT_LAYOUT = "qq-compact"
TEST_FULL_LAYOUT = "qq-full"


class FakeEvent:
    """Minimal GDK event stand-in shared by input tests."""

    def __init__(
        self,
        button=1,
        x=5,
        y=5,
        event_type=None,
        x_root=None,
        y_root=None,
    ):
        self.button = button
        self.x = x
        self.y = y
        self.type = event_type
        self.x_root = x if x_root is None else x_root
        self.y_root = y if y_root is None else y_root


from viboard.input_backends import InputBackend


class RecordingBackend(InputBackend):
    """Input backend that records emitted keys."""

    def __init__(self) -> None:
        super().__init__()
        self.events = []

    def set_key_map(self, key_map):
        self.key_map = key_map

    def emit_key(self, key_event, modifiers=None, **kwargs):
        self.events.append((key_event, dict(modifiers or {})))

    def press(self, *args, **kwargs):
        pass

    def release(self, *args, **kwargs):
        pass


def patch_timers(monkeypatch, module):
    """Capture GLib timeout scheduling for ``module.GLib``."""
    scheduled = []

    def fake_timeout_add(ms, callback, *args):
        scheduled.append((ms, callback, args))
        return len(scheduled)

    monkeypatch.setattr(module.GLib, "timeout_add", fake_timeout_add)
    monkeypatch.setattr(module.GLib, "source_remove", lambda source: True)
    return scheduled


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


def _flush_widget_tree(widget, depth=0):
    from gi.repository import Gtk

    if depth > 16 or not isinstance(widget, Gtk.Container):
        return
    try:
        if not widget.get_realized() or not widget.get_visible():
            return
        widget.check_resize()

        def visit(child, _user_data=None):
            _flush_widget_tree(child, depth + 1)

        widget.forall(visit)
    except Exception:
        # Some toplevels/children (menus, transient popups) may disappear
        # while iterating; ignore them and keep pumping the others.
        return


def _flush_gtk_windows():
    """Complete pending GTK layout and X11 drawing work.

    Without a live compositor, queued resize/draw idle work can otherwise stay
    pending even though ``Gtk.events_pending()`` reports no events. Forcing the
    container resize pass and flushing GDK window updates keeps allocation and
    draw assertions deterministic in isolated headless sessions as well.
    """
    from gi.repository import Gtk

    for window in Gtk.Window.list_toplevels():
        if not window.get_realized():
            continue
        try:
            if window.get_visible():
                _flush_widget_tree(window)
            gdk_window = window.get_window()
            if gdk_window is not None and window.get_mapped():
                gdk_window.process_updates(True)
        except Exception:
            # Ignore toplevels that vanish during the flush pass.
            continue


def pump():
    """Run pending GTK main-loop iterations so idle callbacks and allocation run."""
    from gi.repository import Gtk

    for _ in range(3):
        while Gtk.events_pending():
            Gtk.main_iteration()
        _flush_gtk_windows()
    while Gtk.events_pending():
        Gtk.main_iteration()


def pump_until(predicate, timeout_ms=1000):
    """Pump GTK until ``predicate()`` is true or the timeout expires."""
    deadline = time.monotonic() + timeout_ms / 1000.0
    while True:
        pump()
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
