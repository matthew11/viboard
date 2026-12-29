"""Canonical mapping of friendly key names to symbolic event names.

Values are backend-agnostic symbolic event names (the Linux evdev naming
convention is used as the default vocabulary).  Each backend resolves these
symbols to its own concrete event codes, so layouts do not depend on uinput.
"""
from typing import Any

DEFAULT_KEY_MAP = {
    "Esc": "KEY_ESC",
    "Backspace": "KEY_BACKSPACE",
    "BackspaceAlt": "KEY_BACKSPACE",
    "Tab": "KEY_TAB",
    "Enter": "KEY_ENTER",
    "Space": "KEY_SPACE",
    "CapsLock": "KEY_CAPSLOCK",
    "Shift_L": "KEY_LEFTSHIFT",
    "Shift_R": "KEY_RIGHTSHIFT",
    "Ctrl_L": "KEY_LEFTCTRL",
    "Ctrl_R": "KEY_RIGHTCTRL",
    "Alt_L": "KEY_LEFTALT",
    "Alt_R": "KEY_RIGHTALT",
    "Super_L": "KEY_LEFTMETA",
    "Super_R": "KEY_RIGHTMETA",
    "-": "KEY_MINUS",
    "=": "KEY_EQUAL",
    "[": "KEY_LEFTBRACE",
    "]": "KEY_RIGHTBRACE",
    "\\": "KEY_BACKSLASH",
    ";": "KEY_SEMICOLON",
    "'": "KEY_APOSTROPHE",
    "`": "KEY_GRAVE",
    ",": "KEY_COMMA",
    ".": "KEY_DOT",
    "/": "KEY_SLASH",
    "←": "KEY_LEFT",
    "→": "KEY_RIGHT",
    "↓": "KEY_DOWN",
    "↑": "KEY_UP",
    "Del": "KEY_DELETE",
    "Delete": "KEY_DELETE",
    "Home": "KEY_HOME",
    "End": "KEY_END",
    "Insert": "KEY_INSERT",
    "PageUp": "KEY_PAGEUP",
    "Pageup": "KEY_PAGEUP",
    "PageDown": "KEY_PAGEDOWN",
    "Pagedown": "KEY_PAGEDOWN",
    "NumLock": "KEY_NUMLOCK",
    "PrintScreen": "KEY_SYSRQ",
    "ScrollLock": "KEY_SCROLLLOCK",
    "Pause": "KEY_PAUSE",
    "LSGT": "KEY_102ND",
    "*": "KEY_KPASTERISK",
    "+": "KEY_KPPLUS",
    "KP_Divide": "KEY_KPSLASH",
    "KP_Multiply": "KEY_KPASTERISK",
    "KP_Minus": "KEY_KPMINUS",
    "KP_Plus": "KEY_KPPLUS",
    "KP_0": "KEY_KP0",
    "KP_1": "KEY_KP1",
    "KP_2": "KEY_KP2",
    "KP_3": "KEY_KP3",
    "KP_4": "KEY_KP4",
    "KP_5": "KEY_KP5",
    "KP_6": "KEY_KP6",
    "KP_7": "KEY_KP7",
    "KP_8": "KEY_KP8",
    "KP_9": "KEY_KP9",
    "KP_Dot": "KEY_KPDOT",
    "KP_Enter": "KEY_KPENTER",
    "<": ["KEY_LESS", "KEY_102ND"],
}


def merge_key_map(layout: dict[str, Any]) -> dict[str, Any]:
    """Return the friendly-name → symbolic-event map for a layout.

    Layout-supplied entries override the default ones.
    """
    merged = dict(DEFAULT_KEY_MAP)
    merged.update(layout.get("key_map", {}))
    return merged


F_KEYS = {f"F{i}": f"KEY_F{i}" for i in range(1, 13)}


for name in "0123456789":
    DEFAULT_KEY_MAP[name] = f"KEY_{name}"


for name in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    DEFAULT_KEY_MAP[name] = f"KEY_{name}"


DEFAULT_KEY_MAP.update(F_KEYS)
