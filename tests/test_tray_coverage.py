"""Coverage-focused behavior tests for the tray controller."""

from types import SimpleNamespace

from viboard.constants import APP_ICON_NAME
from viboard.ui import tray as tray_module
from viboard.ui.tray import TrayController


class FakeIndicator:
    def __init__(self, app_id, icon_name, category):
        self.app_id = app_id
        self.icon_name = icon_name
        self.category = category
        self.status = None
        self.menu = None
        self.visible = True

    @classmethod
    def new(cls, app_id, icon_name, category):
        return cls(app_id, icon_name, category)

    def set_status(self, status):
        self.status = status

    def set_menu(self, menu):
        self.menu = menu

    def set_visible(self, visible):
        self.visible = visible


def test_tray_icon_names_and_pixbufs(keyboard):
    tray = keyboard.tray

    assert tray.get_app_icon_name() in (
        APP_ICON_NAME,
        "preferences-desktop-keyboard",
    )
    icon_name = tray.get_tray_icon_name()
    assert isinstance(icon_name, str) and icon_name
    pixbuf = tray.get_tray_icon_pixbuf(16)
    assert pixbuf is not None
    assert pixbuf.get_width() == 16
    assert tray.get_app_icon_pixbuf(16) is not None


def test_create_tray_icon_paths(make_keyboard, monkeypatch):
    keyboard = make_keyboard()
    tray = keyboard.tray
    del tray.create_tray_icon

    keyboard.tray_icon_enabled = False
    tray.create_tray_icon()
    assert tray.tray_icon is None

    keyboard.tray_icon_enabled = True
    requested = []
    tray.create_status_notifier_tray_icon = (
        lambda name: requested.append(name) or True
    )
    tray.create_tray_icon()
    assert requested == [tray.get_tray_icon_name()]

    tray.create_status_notifier_tray_icon = lambda name: False
    monkeypatch.setattr(tray_module, "APPINDICATOR_AVAILABLE", True)
    monkeypatch.setattr(tray_module, "APPINDICATOR_BACKEND", "ayatana")
    monkeypatch.setattr(
        tray_module,
        "AppIndicator3",
        SimpleNamespace(
            Indicator=FakeIndicator,
            IndicatorCategory=SimpleNamespace(
                APPLICATION_STATUS="application"
            ),
            IndicatorStatus=SimpleNamespace(ACTIVE="active", PASSIVE="passive"),
        ),
    )

    tray.create_tray_icon()
    assert isinstance(tray.tray_icon, FakeIndicator)
    assert tray.tray_icon.status == "active"
    assert tray.tray_menu is not None

    tray.clear_tray_icon("cleanup warning")
    assert tray.tray_icon is None
    assert tray.tray_menu is None


def test_status_tray_icon_fallback_and_notifier_failure(
    make_keyboard, monkeypatch
):
    keyboard = make_keyboard()
    tray = keyboard.tray
    keyboard.tray_icon_enabled = True

    created = []

    class FakeStatusIcon:
        def set_from_icon_name(self, name):
            created.append(("icon", name))

        def set_tooltip_text(self, text):
            created.append(("tooltip", text))

        def connect(self, signal, callback):
            created.append(("signal", signal))

        def set_visible(self, visible):
            created.append(("visible", visible))

        def unregister(self):
            created.append(("unregister",))

    monkeypatch.setattr(tray_module.Gtk, "StatusIcon", FakeStatusIcon)
    monkeypatch.setattr(tray_module, "APPINDICATOR_AVAILABLE", False)
    assert tray.create_status_tray_icon("test-icon") is True
    assert created[0] == ("icon", "test-icon")
    tray.clear_tray_icon()
    assert ("unregister",) in created

    class FailingNotifier:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("no dbus")

    warnings = []
    original_clear = tray.clear_tray_icon

    def record_clear(warning=None):
        warnings.append(warning)
        original_clear(warning)

    tray.clear_tray_icon = record_clear
    monkeypatch.setattr(tray_module, "StatusNotifierTrayIcon", FailingNotifier)
    assert tray.create_status_notifier_tray_icon("icon") is False
    assert any("Could not create native" in (warning or "") for warning in warnings)


def test_tray_popup_and_hint_dialog_paths(keyboard, monkeypatch):
    tray = keyboard.tray
    tray.tray_menu = None
    assert tray.popup_tray_menu_at_coordinates(1, 2) is False

    calls = []

    class FakeMenu:
        def popup_at_rect(self, *args):
            calls.append(("rect", args))

        def popup_at_pointer(self, *args):
            calls.append(("pointer", args))

        def popup(self, *args):
            calls.append(("popup", args))

    tray.tray_menu = FakeMenu()
    tray.popup_tray_menu_at_coordinates(3, 4)
    tray.popup_tray_menu(SimpleNamespace(position_menu=lambda *args: None), 1, 10)
    assert any(kind in ("rect", "pointer") for kind, _args in calls)
    assert any(kind == "popup" for kind, _args in calls)

    dialog_calls = []

    class FakeDialog:
        def __init__(self, **kwargs):
            dialog_calls.append(("init", kwargs))

        def format_secondary_text(self, text):
            dialog_calls.append(("secondary", text))

        def run(self):
            dialog_calls.append(("run",))
            return 0

        def destroy(self):
            dialog_calls.append(("destroy",))

    monkeypatch.setattr(tray_module.Gtk, "MessageDialog", FakeDialog)
    tray.show_tray_disabled_hint()
    assert ("run",) in dialog_calls
    assert ("destroy",) in dialog_calls


def test_tray_quit_and_url_error_paths():
    events = []

    class FakeHost:
        exiting = False
        settings_io = SimpleNamespace(
            save_settings=lambda: events.append("save")
        )

        def destroy(self):
            events.append("destroy")

    host = FakeHost()
    tray = TrayController(host)
    tray.tray_icon = SimpleNamespace(
        unregister=lambda: events.append("unregister"),
        set_visible=lambda value: events.append(("visible", value)),
    )
    tray.on_tray_quit(None)

    assert host.exiting is True
    assert events == ["save", "unregister", ("visible", False), "destroy"]

    tray.url_opener = lambda url: (_ for _ in ()).throw(RuntimeError("no app"))
    assert tray.open_url("https://example.invalid") is False


def test_tray_disabled_hint_handler_and_noop_paths(keyboard):
    tray = keyboard.tray
    hints = []
    tray.disabled_hint_handler = lambda: hints.append(True)
    tray.show_tray_disabled_hint()
    assert hints == [True]

    keyboard.tray_icon_enabled = True
    tray.set_tray_icon_enabled(True)
    keyboard.lockscreen_mode = True
    tray.set_tray_icon_enabled(False)
    keyboard.lockscreen_mode = False

    tray.sync_tray_icon_controls()
