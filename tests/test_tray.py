"""Tests for the tray menu structure and the dbusmenu replies."""

from viboard import window
from viboard.gtk import Gtk

from helpers import pump


def gtk_menu_labels(menu):
    labels = []
    for child in menu.get_children():
        if isinstance(child, Gtk.MenuItem):
            labels.append(child.get_label())
        else:
            labels.append(type(child).__name__)
    return labels


def make_notifier(keyboard):
    notifier = window.StatusNotifierTrayIcon.__new__(window.StatusNotifierTrayIcon)
    notifier.window = keyboard
    notifier.menu_revision = 1
    return notifier


def test_gtk_menu_structure(keyboard):
    menu = keyboard.tray.build_tray_menu()
    labels = gtk_menu_labels(menu)

    assert "Settings" in labels
    assert "Lock Layout" in labels
    assert "Key Repeat" in labels
    assert "Keyboard Layout" in labels
    assert not any(label and "Touch Typing" in label for label in labels)
    assert not any(label and "Visual Feedback" in label for label in labels)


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
    assert "Hungarian" not in submenu_labels

    keyboard.layouts.apply_language("hu")
    keyboard.layouts.refresh_header_layout_selector()
    assert "Hungarian" in gtk_menu_labels(layout_item.get_submenu())


def test_native_menu_rows(keyboard):
    notifier = make_notifier(keyboard)
    rows = {item_id: props for item_id, props in notifier.menu_rows()}

    assert rows[13]["label"] == "Settings"
    assert rows[12]["label"] == "Lock Layout"
    assert rows[14]["label"] == "Key Repeat"
    assert 3 not in rows
    assert 4 not in rows


def test_get_layout_honours_parent_id(keyboard):
    notifier = make_notifier(keyboard)
    keyboard.layouts.apply_language("hu")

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


def test_toggle_state_updates_include_layout_and_lock(keyboard):
    notifier = make_notifier(keyboard)
    updates = {item_id: state for item_id, state in notifier.get_toggle_state_updates()}
    assert 12 in updates
    assert 14 in updates
    layout_ids = [
        notifier.layout_item_id(index)
        for index in range(len(keyboard.tray.get_tray_layout_choices()))
    ]
    assert set(layout_ids) <= set(updates)


def test_settings_event_opens_dialog(keyboard, monkeypatch):
    notifier = make_notifier(keyboard)
    opened = []
    monkeypatch.setattr(
        keyboard.settings_ui, "open_settings_dialog", lambda widget=None: opened.append(True)
    )

    notifier.handle_menu_event(13, "clicked")
    pump()

    assert opened == [True]


def test_key_repeat_event_toggles_state(keyboard):
    notifier = make_notifier(keyboard)
    assert keyboard.key_repeat_enabled is True

    notifier.handle_menu_event(14, "clicked")
    pump()

    assert keyboard.key_repeat_enabled is False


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
    from viboard import tray as tray_module

    keyboard.tray_icon_enabled = True
    keyboard.auto_show_on_focus = auto_show
    monkeypatch.setattr(keyboard, "get_visible", lambda: visible)
    monkeypatch.setattr(tray_module, "is_kde_environment", lambda: kde)
    monkeypatch.setattr(
        keyboard.tray, "clear_tray_icon", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(keyboard.settings_io, "save_settings", lambda: None)
    hints = []
    monkeypatch.setattr(
        keyboard.tray, "show_tray_disabled_hint", lambda: hints.append(True)
    )
    return hints


def test_disabling_tray_icon_warns_when_hidden_without_auto_show(
    keyboard, monkeypatch
):
    hints = make_tray_toggle(
        keyboard, monkeypatch, visible=False, auto_show=False
    )

    keyboard.tray.set_tray_icon_enabled(False)

    assert hints == [True]


def test_disabling_tray_icon_does_not_warn_while_window_is_visible(
    keyboard, monkeypatch
):
    hints = make_tray_toggle(
        keyboard, monkeypatch, visible=True, auto_show=False
    )

    keyboard.tray.set_tray_icon_enabled(False)

    assert hints == []


def test_disabling_tray_icon_does_not_warn_with_auto_show_enabled(
    keyboard, monkeypatch
):
    hints = make_tray_toggle(
        keyboard, monkeypatch, visible=False, auto_show=True
    )

    keyboard.tray.set_tray_icon_enabled(False)

    assert hints == []


def test_disabling_tray_icon_warns_when_auto_show_is_unavailable(
    keyboard, monkeypatch
):
    hints = make_tray_toggle(
        keyboard, monkeypatch, visible=False, auto_show=True, kde=False
    )

    keyboard.tray.set_tray_icon_enabled(False)

    assert hints == [True]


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
    keyboard.language = "hu"
    keyboard.layouts.current_orientation = keyboard.layouts.get_screen_orientation()
    choices = keyboard.tray.get_tray_layout_choices()
    target_index = next(
        index for index, (key, _label) in enumerate(choices) if key != keyboard.layouts.keyboard_layout
    )
    target_key = choices[target_index][0]

    notifier.handle_menu_event(notifier.layout_item_id(target_index), "clicked")
    pump()

    assert keyboard.layouts.keyboard_layout == target_key
