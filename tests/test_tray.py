"""Tests for the tray menu structure and the dbusmenu replies."""

from types import SimpleNamespace

from viboard import window
from viboard.constants import (
    APP_HOMEPAGE_URL,
    APP_ISSUE_TRACKER_URL,
    MENU_ICON_ABOUT_FALLBACKS,
    MENU_ICON_HIDE_FALLBACKS,
    MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS,
    MENU_ICON_QUIT_FALLBACKS,
    MENU_ICON_SETTINGS_FALLBACKS,
    MENU_ICON_SHOW_FALLBACKS,
)
from viboard.gtk import GLib, Gtk

from helpers import pump


def gtk_menu_labels(menu):
    labels = []
    for child in menu.get_children():
        if isinstance(child, Gtk.MenuItem):
            labels.append(child.get_label())
        else:
            labels.append(type(child).__name__)
    return labels


def menu_item_icon_name(item):
    image = item.get_image()
    if image is None:
        return None
    icon_name = image.get_icon_name()
    return icon_name.icon_name if icon_name is not None else None


def make_notifier(keyboard):
    notifier = window.StatusNotifierTrayIcon.__new__(window.StatusNotifierTrayIcon)
    notifier.window = keyboard
    notifier.menu_revision = 1
    return notifier


def test_gtk_menu_structure(keyboard):
    menu = keyboard.tray.build_tray_menu()
    labels = gtk_menu_labels(menu)

    assert "Settings" in labels
    assert "Start Minimized" in labels
    assert "Keyboard Layout" in labels
    assert "About" in labels
    assert "Quit" in labels

    items = {
        child.get_label(): child
        for child in menu.get_children()
        if isinstance(child, Gtk.MenuItem)
    }
    for label, icon_names in (
        ("Settings", MENU_ICON_SETTINGS_FALLBACKS),
        ("Keyboard Layout", MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS),
        ("About", MENU_ICON_ABOUT_FALLBACKS),
        ("Quit", MENU_ICON_QUIT_FALLBACKS),
    ):
        assert isinstance(items[label], Gtk.ImageMenuItem)
        assert menu_item_icon_name(items[label]) in icon_names
    assert menu_item_icon_name(items["Hide"]) in MENU_ICON_HIDE_FALLBACKS


def test_gtk_menu_layout_submenu_is_language_filtered(keyboard):
    keyboard.layouts.apply_language("en")
    menu = keyboard.tray.build_tray_menu()
    layout_item = next(
        child
        for child in menu.get_children()
        if isinstance(child, Gtk.MenuItem) and child.get_label() == "Keyboard Layout"
    )
    submenu_labels = gtk_menu_labels(layout_item.get_submenu())
    assert "English (US)" in submenu_labels
    assert "Example Compact" not in submenu_labels

    keyboard.layouts.apply_language("qq")
    keyboard.layouts.refresh_header_layout_selector()
    labels = gtk_menu_labels(layout_item.get_submenu())
    assert "Example Compact" in labels
    assert "Example Full" in labels


def test_native_menu_rows(keyboard):
    notifier = make_notifier(keyboard)
    rows = {item_id: props for item_id, props in notifier.menu_rows()}

    assert rows[13]["label"] == "Settings"
    assert rows[8]["label"] == "About"
    assert rows[9]["label"] == "Quit"
    assert rows[13]["icon-name"] in MENU_ICON_SETTINGS_FALLBACKS
    assert rows[8]["icon-name"] in MENU_ICON_ABOUT_FALLBACKS
    assert rows[9]["icon-name"] in MENU_ICON_QUIT_FALLBACKS
    assert rows[notifier.MENU_LAYOUT_ID]["icon-name"] in (
        MENU_ICON_KEYBOARD_LAYOUT_FALLBACKS
    )
    assert rows[1]["icon-name"] in (
        MENU_ICON_SHOW_FALLBACKS + MENU_ICON_HIDE_FALLBACKS
    )


def test_tray_toggle_icon_follows_visibility(keyboard, monkeypatch):
    keyboard.tray.build_tray_menu()
    item = keyboard.tray.tray_toggle_item

    monkeypatch.setattr(keyboard, "get_visible", lambda: True)
    keyboard.tray.update_tray_menu()
    assert item.get_label() == "Hide"
    assert menu_item_icon_name(item) in MENU_ICON_HIDE_FALLBACKS

    monkeypatch.setattr(keyboard, "get_visible", lambda: False)
    keyboard.tray.update_tray_menu()
    assert item.get_label() == "Show"
    assert menu_item_icon_name(item) in MENU_ICON_SHOW_FALLBACKS


def test_get_layout_honours_parent_id(keyboard):
    notifier = make_notifier(keyboard)
    keyboard.layouts.apply_language("qq")

    root = notifier.get_menu_layout(0)
    assert root[0] == 0
    root_ids = [child.unpack()[0] for child in root[2]]
    assert 6 in root_ids
    assert 13 in root_ids

    submenu = notifier.get_menu_layout(6)
    assert submenu[0] == 6
    child_ids = [child.unpack()[0] for child in submenu[2]]
    assert child_ids
    assert all(item_id >= 1000 for item_id in child_ids)
    # The submenu item in the root must advertise itself as a submenu.
    submenu_props = notifier.get_menu_properties(6)
    assert submenu_props["children-display"].unpack() == "submenu"


def test_toggle_state_updates_include_layout_items(keyboard):
    notifier = make_notifier(keyboard)
    updates = {item_id: state for item_id, state in notifier.get_toggle_state_updates()}
    layout_ids = [
        notifier.layout_item_id(index)
        for index in range(len(keyboard.tray.get_tray_layout_choices()))
    ]
    assert set(layout_ids) <= set(updates)


def test_about_dialog_exposes_homepage_and_report_bugs(keyboard):
    dialog = keyboard.tray.create_about_dialog()

    homepage = dialog.get_widget_for_response(
        keyboard.tray.ABOUT_HOMEPAGE_RESPONSE
    )
    report_bugs = dialog.get_widget_for_response(
        keyboard.tray.ABOUT_REPORT_BUGS_RESPONSE
    )

    assert isinstance(homepage, Gtk.Button)
    assert homepage.get_label() == "Homepage"
    assert isinstance(report_bugs, Gtk.Button)
    assert report_bugs.get_label() == "Report bugs"

    dialog.destroy()


def test_about_links_open_project_urls(keyboard, monkeypatch):
    opened = []
    monkeypatch.setattr(
        keyboard.tray,
        "open_url",
        lambda url: opened.append(url) or True,
    )

    keyboard.tray.on_tray_homepage()
    keyboard.tray.on_report_bugs()

    assert opened == [APP_HOMEPAGE_URL, APP_ISSUE_TRACKER_URL]


def test_settings_event_opens_dialog(keyboard, monkeypatch):
    notifier = make_notifier(keyboard)
    opened = []
    monkeypatch.setattr(
        keyboard.settings_ui, "open_settings_dialog", lambda widget=None: opened.append(True)
    )

    notifier.handle_menu_event(13, "clicked")
    pump()

    assert opened == [True]


def test_close_hides_without_tray_icon(keyboard, monkeypatch):
    keyboard.tray.tray_icon = None
    calls = []
    monkeypatch.setattr(
        keyboard.settings_io, "save_settings", lambda: calls.append("save")
    )
    monkeypatch.setattr(keyboard, "hide", lambda: calls.append("hide"))
    monkeypatch.setattr(
        keyboard.tray, "update_tray_menu", lambda: calls.append("update")
    )

    assert keyboard.on_delete_event(keyboard, None) is True
    assert calls == ["save", "hide", "update"]


def test_start_minimized_is_available_without_tray_icon(keyboard):
    keyboard.tray_icon_enabled = False

    keyboard.settings_ui.open_settings_dialog()

    assert keyboard.settings_ui.settings_start_minimized_check.get_sensitive()
    keyboard.settings_ui.settings_dialog.destroy()


def make_tray_toggle(keyboard, monkeypatch, *, visible, auto_show, kde=True):
    from viboard.desktop import DesktopCapabilities

    keyboard.tray_icon_enabled = True
    keyboard.auto_show_on_focus = auto_show
    keyboard.desktop = type(
        "FakeDesktop",
        (),
        {
            "capabilities": DesktopCapabilities(
                focus_reporting=kde
            )
        },
    )()
    monkeypatch.setattr(keyboard, "get_visible", lambda: visible)
    monkeypatch.setattr(
        keyboard.tray, "clear_tray_icon", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(keyboard.settings_io, "save_settings", lambda: None)
    hints = []
    monkeypatch.setattr(
        keyboard.tray, "show_tray_disabled_hint", lambda: hints.append(True)
    )
    return hints


def test_disabling_tray_icon_warns_only_when_it_would_strand_the_user(
    keyboard, monkeypatch
):
    scenarios = [
        ({"visible": False, "auto_show": False}, [True]),
        ({"visible": True, "auto_show": False}, []),
        ({"visible": False, "auto_show": True}, []),
        ({"visible": False, "auto_show": True, "kde": False}, [True]),
    ]

    for options, expected in scenarios:
        hints = make_tray_toggle(keyboard, monkeypatch, **options)
        keyboard.tray.set_tray_icon_enabled(False)
        assert hints == expected


def test_tray_toggle_uses_application_show_normal_window_for_floating(
    keyboard, monkeypatch
):
    calls = []
    application = SimpleNamespace(
        show_normal_window=lambda force=False: calls.append(("show", force))
    )
    monkeypatch.setattr(keyboard, "get_visible", lambda: False)
    monkeypatch.setattr(keyboard, "get_application", lambda: application)
    monkeypatch.setattr(
        keyboard.tray, "update_tray_menu", lambda: calls.append("menu")
    )
    keyboard.panel_mode.is_docked = False

    keyboard.tray.toggle_visibility()

    assert calls == [("show", True), "menu"]


def test_tray_toggle_uses_application_show_normal_window_for_docked(
    keyboard, monkeypatch
):
    calls = []
    application = SimpleNamespace(
        show_normal_window=lambda force=False: calls.append(("show", force))
    )
    monkeypatch.setattr(keyboard, "get_visible", lambda: False)
    monkeypatch.setattr(keyboard, "get_application", lambda: application)
    monkeypatch.setattr(
        keyboard.tray, "update_tray_menu", lambda: calls.append("menu")
    )
    keyboard.panel_mode.is_docked = True

    keyboard.tray.toggle_visibility()

    assert calls == [("show", True), "menu"]


def test_tray_toggle_falls_back_when_no_application(keyboard, monkeypatch):
    calls = []
    monkeypatch.setattr(keyboard, "get_visible", lambda: False)
    monkeypatch.setattr(keyboard, "get_application", lambda: None)
    monkeypatch.setattr(
        keyboard.panel_mode, "is_docked", False, raising=False
    )
    monkeypatch.setattr(
        keyboard, "show_all", lambda: calls.append("show_all")
    )
    monkeypatch.setattr(keyboard, "present", lambda: calls.append("present"))
    monkeypatch.setattr(
        keyboard.panel_mode,
        "request_keep_above",
        lambda: calls.append("keep_above"),
    )
    monkeypatch.setattr(
        keyboard.tray, "update_tray_menu", lambda: calls.append("menu")
    )

    keyboard.tray.toggle_visibility()

    assert calls == ["show_all", "present", "keep_above", "menu"]


def test_close_hides_to_tray_when_tray_icon_is_enabled(keyboard, monkeypatch):
    keyboard.tray.tray_icon = object()
    calls = []
    monkeypatch.setattr(keyboard.settings_io, "save_settings", lambda: calls.append("save"))
    monkeypatch.setattr(keyboard, "hide", lambda: calls.append("hide"))
    monkeypatch.setattr(
        keyboard.tray, "update_tray_menu", lambda: calls.append("update")
    )

    assert keyboard.on_delete_event(keyboard, None) is True
    assert calls == ["save", "hide", "update"]


def test_layout_event_switches_layout(keyboard):
    notifier = make_notifier(keyboard)
    keyboard.layouts.apply_language("qq")
    keyboard.layouts.current_orientation = keyboard.layouts.get_screen_orientation()
    choices = keyboard.tray.get_tray_layout_choices()
    target_index = next(
        index for index, (key, _label) in enumerate(choices) if key != keyboard.layouts.keyboard_layout
    )
    target_key = choices[target_index][0]

    notifier.handle_menu_event(notifier.layout_item_id(target_index), "clicked")
    pump()

    assert keyboard.layouts.keyboard_layout == target_key


class FakeMenuInvocation:
    def __init__(self):
        self.value = None

    def return_value(self, value):
        self.value = value


def call_menu_method(notifier, method_name, parameters):
    invocation = FakeMenuInvocation()
    notifier.on_menu_method_call(
        None,
        None,
        None,
        None,
        method_name,
        parameters,
        invocation,
    )
    return invocation.value


def test_get_group_properties_returns_id_property_pairs(keyboard):
    notifier = make_notifier(keyboard)

    value = call_menu_method(
        notifier,
        "GetGroupProperties",
        GLib.Variant("(aias)", ([1, 9], [])),
    )

    assert value.get_type_string() == "(a(ia{sv}))"
    (pairs,) = value.unpack()
    assert [item_id for item_id, _properties in pairs] == [1, 9]
    by_id = dict(pairs)
    assert by_id[1]["label"] in ("Hide", "Show")
    assert by_id[9]["label"] == "Quit"


def test_get_group_properties_filters_requested_property_names(keyboard):
    notifier = make_notifier(keyboard)

    value = call_menu_method(
        notifier,
        "GetGroupProperties",
        GLib.Variant("(aias)", ([9], ["label"])),
    )

    (pairs,) = value.unpack()
    assert len(pairs) == 1
    item_id, properties = pairs[0]
    assert item_id == 9
    assert properties == {"label": "Quit"}


def test_get_layout_returns_a_valid_layout_variant(keyboard):
    notifier = make_notifier(keyboard)

    value = call_menu_method(
        notifier,
        "GetLayout",
        GLib.Variant("(iias)", (0, -1, [])),
    )

    assert value.get_type_string() == "(u(ia{sv}av))"
    revision, layout = value.unpack()
    assert revision == 1
    assert layout[0] == 0
    assert layout[2]

def test_tray_disabled_hint_only_suggests_supported_auto_show(keyboard):
    from viboard.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=False
    )
    detail = keyboard.tray.get_tray_disabled_hint_detail()
    assert "viboard --toggle" in detail
    assert "Show automatically" not in detail

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=True
    )
    detail = keyboard.tray.get_tray_disabled_hint_detail()
    assert "Show automatically when a text field is focused" in detail


def test_about_dialog_is_non_modal_and_non_blocking(keyboard):
    dialog = keyboard.tray.create_about_dialog()
    assert dialog.get_modal() is False
    dialog.destroy()

    keyboard.tray.on_tray_about()
    pump()
    opened = keyboard.tray.about_dialog
    assert opened is not None
    assert opened.get_visible() is True
    assert opened.get_modal() is False

    # Opening About again presents the existing non-modal window.
    keyboard.tray.on_tray_about()
    pump()
    assert keyboard.tray.about_dialog is opened

    opened.destroy()
    pump()
    assert keyboard.tray.about_dialog is None


def test_about_dialog_custom_buttons_keep_dialog_open(
    keyboard, monkeypatch
):
    opened = []
    monkeypatch.setattr(
        keyboard.tray,
        "open_url",
        lambda url: opened.append(url) or True,
    )
    keyboard.tray.on_tray_about()
    pump()
    dialog = keyboard.tray.about_dialog
    assert dialog is not None

    dialog.response(keyboard.tray.ABOUT_HOMEPAGE_RESPONSE)
    dialog.response(keyboard.tray.ABOUT_REPORT_BUGS_RESPONSE)
    pump()
    assert opened == [APP_HOMEPAGE_URL, APP_ISSUE_TRACKER_URL]
    assert keyboard.tray.about_dialog is dialog

    dialog.response(Gtk.ResponseType.DELETE_EVENT)
    pump()
    assert keyboard.tray.about_dialog is None
