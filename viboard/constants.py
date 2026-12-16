import os


APP_DISPLAY_NAME = "Viboard"
BASE_APP_ID = "io.github.matthew11.viboard"
# Development launchers override this to use a separate Wayland/DBus identity.
APP_ID = os.environ.get("VIBOARD_APP_ID", BASE_APP_ID)
APP_ICON_NAME = BASE_APP_ID
APP_ICON_FILE = f"{BASE_APP_ID}.svg"
APP_TRAY_ICON_NAME = f"{BASE_APP_ID}-symbolic"
APP_TRAY_ICON_FILE = f"{APP_TRAY_ICON_NAME}.svg"
APP_HOMEPAGE_URL = "https://github.com/matthew11/viboard"
APP_ISSUE_TRACKER_URL = "https://github.com/matthew11/viboard/issues"
VERSION = "0.1.0"

MENU_ICON_SHOW = "window-restore-symbolic"
MENU_ICON_HIDE = "window-minimize-symbolic"
MENU_ICON_SETTINGS = "preferences-system-symbolic"
MENU_ICON_KEYBOARD_LAYOUT = "input-keyboard-symbolic"
MENU_ICON_ABOUT = "help-about-symbolic"
MENU_ICON_QUIT = "application-exit-symbolic"
MENU_ICON_HOMEPAGE = "applications-internet-symbolic"
MENU_ICON_REPORT_BUGS = "emblem-important-symbolic"
MENU_ICON_START_MINIMIZED = "window-minimize-symbolic"

MENU_ICON_SHOW_FALLBACKS = (
    MENU_ICON_SHOW,
    "view-visible-symbolic",
    "view-reveal-symbolic",
)
MENU_ICON_HIDE_FALLBACKS = (
    MENU_ICON_HIDE,
    "view-conceal-symbolic",
    "view-hidden-symbolic",
)
MENU_ICON_SETTINGS_FALLBACKS = (
    MENU_ICON_SETTINGS,
    "emblem-system-symbolic",
)
MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS = (
    MENU_ICON_KEYBOARD_LAYOUT,
    "preferences-desktop-keyboard-symbolic",
)
MENU_ICON_ABOUT_FALLBACKS = (
    MENU_ICON_ABOUT,
    "help-browser-symbolic",
)
MENU_ICON_QUIT_FALLBACKS = (
    MENU_ICON_QUIT,
    "system-shutdown-symbolic",
    "window-close-symbolic",
)
MENU_ICON_HOMEPAGE_FALLBACKS = (
    MENU_ICON_HOMEPAGE,
    "web-browser-symbolic",
    "network-workgroup-symbolic",
)
MENU_ICON_REPORT_BUGS_FALLBACKS = (
    MENU_ICON_REPORT_BUGS,
    "dialog-warning-symbolic",
    "messagebox_warning-symbolic",
    "dialog-warning",
)

MODIFIER_KEYS = (
    "Shift_L",
    "Shift_R",
    "Ctrl_L",
    "Ctrl_R",
    "Alt_L",
    "Alt_R",
    "Super_L",
    "Super_R",
)

DEFAULT_KEYBOARD_LAYOUT = "en"

COMMAND_MODIFIER_KEYS = (
    "Ctrl_L",
    "Ctrl_R",
    "Alt_L",
    "Alt_R",
    "Super_L",
    "Super_R",
)

ONBOARD_BACKGROUND_PRESET = "__onboard__"
ENHANCED_BACKGROUND_PRESET = "__enhanced__"

COLOR_PRESETS = [
    ("Black", "0,0,0"),
    ("Red", "255,0,0"),
    ("Pink", "255,105,183"),
    ("White", "255,255,255"),
    ("Green", "0,255,0"),
    ("Blue", "0,0,110"),
    ("Gray", "128,128,128"),
    ("Dark Gray", "64,64,64"),
    ("Slate", "51,65,85"),
    ("Orange", "255,165,0"),
    ("Yellow", "255,255,0"),
    ("Purple", "128,0,128"),
    ("Cyan", "0,255,255"),
    ("Teal", "0,128,128"),
    ("Brown", "139,69,19"),
    ("Gold", "255,215,0"),
    ("Silver", "192,192,192"),
    ("Turquoise", "64,224,208"),
    ("Magenta", "255,0,255"),
    ("Olive", "128,128,0"),
    ("Maroon", "128,0,0"),
    ("Indigo", "75,0,130"),
    ("Beige", "245,245,220"),
    ("Lavender", "230,230,250"),
]

COLOR_CHOICES = [
    ("Onboard Droid Theme", ONBOARD_BACKGROUND_PRESET),
    *[
        (label, (ENHANCED_BACKGROUND_PRESET, color))
        for label, color in COLOR_PRESETS
    ],
]

KEY_WIDTHS = {
    "Space": 12,
    "CapsLock": 3,
    "Shift_R": 2,
    "Shift_L": 2,
    "Backspace": 5,
    "`": 1,
    "\\": 4,
    "Enter": 5,
    "<": 2,
}

SUPPORTED_WORD_CHARS = set("'-")
SUGGESTION_LIMIT = 5
SUGGESTION_DICTIONARY_CACHE_SIZE = 2

ORIENTATION_PORTRAIT = "portrait"
ORIENTATION_LANDSCAPE = "landscape"

HOLD_PRIORITY_ALTERNATIVES = "alternatives"
HOLD_PRIORITY_REPEAT = "repeat"
HOLD_PRIORITIES = (HOLD_PRIORITY_ALTERNATIVES, HOLD_PRIORITY_REPEAT)
HOLD_ACTION_ALTERNATIVES = "alternatives"
HOLD_ACTION_REPEAT = "repeat"

SHIFTED_VALUES_ALL = "all"
SHIFTED_VALUES_NON_LETTERS = "non_letters"
SHIFTED_VALUES_OFF = "off"
SHIFTED_VALUES_MODES = (
    SHIFTED_VALUES_ALL,
    SHIFTED_VALUES_NON_LETTERS,
    SHIFTED_VALUES_OFF,
)
SHIFTED_VALUES_LABELS = {
    SHIFTED_VALUES_ALL: "All",
    SHIFTED_VALUES_NON_LETTERS: "Only non-letters",
    SHIFTED_VALUES_OFF: "Off",
}

MODIFIER_OFF = "off"
MODIFIER_ONESHOT = "oneshot"
MODIFIER_LOCKED = "locked"
MODIFIER_DIRECT = "direct"
MODIFIER_DIRECT_LOCKED = "direct_locked"
MODIFIER_STATES = (
    MODIFIER_OFF,
    MODIFIER_ONESHOT,
    MODIFIER_LOCKED,
    MODIFIER_DIRECT,
    MODIFIER_DIRECT_LOCKED,
)
MODIFIER_STATE_CLASSES = (
    "modifier-oneshot",
    "modifier-locked",
    "modifier-direct-locked",
)
LEGACY_MODIFIER_CLASSES = (
    "active-modifier",
    "active-command-modifier",
    "locked-modifier",
    "direct-modifier",
)

MODIFIER_ACTION_OFF = "off"
MODIFIER_ACTION_ONESHOT = "oneshot"
MODIFIER_ACTION_LOCKED = "locked"
MODIFIER_ACTION_PANEL = "panel"
MODIFIER_ACTIONS = (
    MODIFIER_ACTION_OFF,
    MODIFIER_ACTION_ONESHOT,
    MODIFIER_ACTION_LOCKED,
    MODIFIER_ACTION_PANEL,
)
MODIFIER_ACTION_LABELS = {
    MODIFIER_ACTION_OFF: "Off",
    MODIFIER_ACTION_ONESHOT: "One key",
    MODIFIER_ACTION_LOCKED: "Locked",
    MODIFIER_ACTION_PANEL: "Options panel",
}

MODIFIER_GESTURE_DEFAULTS = {
    "single": MODIFIER_ACTION_ONESHOT,
    "double": MODIFIER_ACTION_PANEL,
    "long": MODIFIER_ACTION_LOCKED,
}
MODIFIER_DOUBLE_CLICK_FALLBACK_MS = 250
