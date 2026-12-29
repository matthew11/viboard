"""Additional branch coverage for the application lifecycle coordinator."""

from types import SimpleNamespace

from viboard.app_lifecycle import ApplicationLifecycle
from viboard.platform.desktop import DesktopCapabilities


class FakeAutoShow:
    def __init__(self):
        self.applying = False
        self.calls = []

    def cancel(self):
        self.calls.append("cancel")

    def cancel_hide(self):
        self.calls.append("cancel_hide")

    def cancel_show(self):
        self.calls.append("cancel_show")

    def set_window_visible(self, visible):
        self.calls.append(("visible", visible))

    def handle_active(self, active):
        self.calls.append(("active", active))

    def notify_own_activity(self):
        self.calls.append("own_activity")


def make_lifecycle(desktop=None, auto_show=None, **kwargs):
    events = []
    if desktop is None:
        desktop = SimpleNamespace(
            capabilities=DesktopCapabilities(focus_reporting=True),
            shutdown=lambda: events.append("desktop_shutdown"),
            set_keyboard_visible=lambda visible: events.append(
                ("keyboard_visible", visible)
            ),
            deactivate_keyboard=lambda: events.append("deactivate"),
            clear_keyboard_state_sync=lambda: events.append("clear_state"),
            set_shell_indicator_visible=lambda visible: events.append(
                ("indicator", visible)
            ),
            refresh_focus_state=lambda callback: events.append(
                ("refresh_focus", callback)
            ),
            attach_lockscreen_window=lambda window: events.append(
                ("attach_overlay", window)
            ),
            force_activate_keyboard=lambda: events.append("force_activate"),
            create_panel_backend=lambda: SimpleNamespace(name="panel"),
        )
    if auto_show is None:
        auto_show = FakeAutoShow()
    lifecycle = ApplicationLifecycle(
        desktop=desktop,
        window_factory=kwargs.pop("window_factory", lambda **kwargs: None),
        auto_show=auto_show,
        **kwargs,
    )
    return lifecycle, events


class FakeWidget:
    def __init__(self, name="window", visible=False):
        self.name = name
        self.visible = visible
        self.events = []
        self.connections = []
        self.settings_io = SimpleNamespace(
            save_settings=lambda: self.events.append("save")
        )
        self.settings_ui = DEFAULT_SETTINGS

    def connect(self, signal, callback):
        self.connections.append((signal, callback))
        return len(self.connections)

    def get_visible(self):
        return self.visible

    def show_all(self):
        self.visible = True
        self.events.append("show_all")

    def hide(self):
        self.visible = False
        self.events.append("hide")

    def destroy(self):
        self.events.append("destroy")

    def present(self):
        self.events.append("present")

    def on_resize(self, *args):
        pass


def test_startup_guard_and_focus_routing():
    lifecycle, _events = make_lifecycle()
    lifecycle.arm_startup_active_guard()

    lifecycle.apply_focus_active(False)
    lifecycle.apply_focus_active(True)

    assert lifecycle.auto_show.calls == [("active", True)]

    lifecycle.set_screen_locked(False)
    lifecycle.apply_focus_active(True)
    assert lifecycle.auto_show.calls[-1] == ("active", True)


def test_language_poll_lifecycle_and_callbacks():
    detected = []
    window = SimpleNamespace(
        auto_layout=True,
        language_detector=SimpleNamespace(
            _detect_and_apply_language=lambda: detected.append(True)
        ),
    )
    lifecycle, _events = make_lifecycle()
    assert lifecycle.poll_language() is True

    lifecycle.window = window
    assert lifecycle.poll_language() is True
    window.auto_layout = False
    assert lifecycle.poll_language() is True
    assert detected == [True]

    lifecycle.start_language_poll()
    poll_id = lifecycle._language_poll_id
    lifecycle.start_language_poll()
    assert lifecycle._language_poll_id == poll_id
    lifecycle.on_layout_changed()
    window.auto_layout = True
    lifecycle.on_layout_changed()
    assert len(detected) == 2

    lifecycle.shutdown()
    assert lifecycle._language_poll_id is None


def test_shutdown_continues_when_cleanup_components_fail():
    order = []

    class FailingWindow:
        settings_io = SimpleNamespace(
            save_settings=lambda: (_ for _ in ()).throw(OSError("disk"))
        )

    class FailingDictionaries:
        def dispose(self):
            order.append("dictionaries")

    class FailingPanel:
        def stop_active_tracking(self):
            order.append("stop_tracking")
            raise RuntimeError("stop")

        def close(self):
            order.append("close_panel")
            raise RuntimeError("close")

    settings_ui = SimpleNamespace(dispose=lambda: order.append("settings_ui"))
    desktop = SimpleNamespace(
        shutdown=lambda: order.append("desktop"),
    )
    lifecycle, _events = make_lifecycle(desktop=desktop)
    lifecycle.window = FailingWindow()
    lifecycle.settings_ui = settings_ui
    lifecycle.dictionaries = FailingDictionaries()
    lifecycle.panel_backend = FailingPanel()

    lifecycle.shutdown(extra_cleanup=lambda: order.append("extra"))

    assert order == [
        "settings_ui",
        "dictionaries",
        "extra",
        "stop_tracking",
        "close_panel",
        "desktop",
    ]


def test_refresh_panel_backend_reuses_same_backend_type():
    from viboard.platform.panel import PanelBackend

    class Backend(PanelBackend):
        def resolve_monitor(self, policy, last_output=None):
            return None, None

    existing = Backend()
    events = []
    window = SimpleNamespace(
        panel_mode=SimpleNamespace(
            panel_backend=existing,
            is_docked=True,
            release_dock=lambda: events.append("release"),
            setup_panel_mode=lambda: events.append("setup"),
        )
    )
    desktop = SimpleNamespace(create_panel_backend=Backend)
    lifecycle, _events = make_lifecycle(desktop=desktop)

    lifecycle.refresh_panel_backend(window)

    assert lifecycle.panel_backend is existing
    assert window.panel_mode.panel_backend is existing
    assert events == []


def test_capabilities_without_window_and_shell_indicator_guards():
    lifecycle, _events = make_lifecycle()
    lifecycle.on_capabilities_changed()
    assert lifecycle.auto_show.calls == ["cancel"]

    calls = []
    window = SimpleNamespace(
        gnome_indicator_enabled=True,
        get_visible=lambda: True,
    )

    def fail_indicator(visible):
        calls.append(visible)
        raise RuntimeError("indicator failed")

    lifecycle.desktop = SimpleNamespace(
        capabilities=DesktopCapabilities(
            shell_indicator=True, focus_reporting=False
        ),
        set_shell_indicator_visible=fail_indicator,
        set_keyboard_visible=lambda visible: calls.append(visible),
    )
    lifecycle.sync_shell_indicator(window)
    assert calls == [True]

    lifecycle.desktop.capabilities = DesktopCapabilities()
    lifecycle.sync_shell_indicator(window)
    assert calls == [True]

    lifecycle.sync_shell_indicator(None)
    assert calls == [True]


def test_refresh_auto_show_and_refreshed_focus_guards():
    lifecycle, _events = make_lifecycle()
    lifecycle.refresh_auto_show()
    callback = lifecycle.desktop.capabilities
    assert callback.focus_reporting is True

    lifecycle.set_screen_locked(True)
    lifecycle.on_refreshed_focus(True)
    lifecycle.on_refreshed_focus(False)
    assert ("active", True) not in lifecycle.auto_show.calls

    lifecycle.set_screen_locked(False)
    lifecycle.window = SimpleNamespace(auto_visibility_enabled=False)
    lifecycle.refresh_auto_show()
    lifecycle.on_refreshed_focus(True)
    assert ("active", True) not in lifecycle.auto_show.calls

    lifecycle.window = SimpleNamespace(auto_visibility_enabled=True)
    lifecycle.on_refreshed_focus(False)
    lifecycle.on_refreshed_focus(True)
    assert ("active", True) in lifecycle.auto_show.calls


def test_normal_window_events_ignore_other_windows_and_reset_state():
    lifecycle, events = make_lifecycle()
    window = FakeWidget()
    other = FakeWidget("other")
    lifecycle.window = window
    lifecycle._last_configure_signature = (1, 2, 3, 4)
    lifecycle.auto_show.applying = True

    lifecycle.on_normal_window_shown(window)
    lifecycle.on_normal_window_hidden(window)
    lifecycle.on_normal_window_mapped(other, None)
    lifecycle.on_normal_window_unmapped(other, None)
    lifecycle.on_normal_window_configure(other, None)
    assert lifecycle._last_configure_signature is None
    assert lifecycle.auto_show.calls == []

    lifecycle.auto_show.applying = False
    assert lifecycle.on_normal_window_mapped(window, None) is False
    assert lifecycle.on_normal_window_unmapped(window, None) is False
    assert ("visible", True) in lifecycle.auto_show.calls
    assert ("keyboard_visible", True) in events
    assert ("keyboard_visible", False) in events

    never = SimpleNamespace(get_visible=lambda: False, get_mapped=lambda: True)
    assert lifecycle.on_normal_window_configure(never, None) is False


def test_screen_lock_and_unlock_transitions():
    lifecycle, events = make_lifecycle()
    normal = FakeWidget(visible=True)
    normal.auto_visibility_enabled = True
    normal.appearance_ui = SimpleNamespace(
        clear_profile_override=lambda: events.append("clear_override")
    )
    normal.lockscreen_height = 420
    normal.input = SimpleNamespace(backend="input")
    normal.keyboard_settings = "settings"
    normal.exiting = False
    normal.tray = SimpleNamespace(clear_tray_icon=lambda: events.append("clear_tray"))
    lockscreen = SimpleNamespace(
        visible=False,
        exiting=False,
        settings_ui=DEFAULT_SETTINGS,
        input=SimpleNamespace(backend="lock-input"),
        keyboard_settings="lock-settings",
        connect=lambda signal, callback: events.append(("lock_connect", signal)),
        refresh_settings_ui=lambda: events.append("refresh_lockscreen"),
        panel_mode=SimpleNamespace(
            place_at_bottom_full_width=lambda height: events.append(
                ("place", height)
            )
        ),
        show_all=lambda: events.append("show_lockscreen"),
        hide=lambda: events.append("hide_lockscreen"),
        theme=SimpleNamespace(
            remove_css_provider=lambda: events.append("remove_css")
        ),
        destroy=lambda: events.append("destroy_lockscreen"),
    )

    def window_factory(**kwargs):
        if kwargs["role"] == "lockscreen":
            return lockscreen
        return normal

    lifecycle.window_factory = window_factory
    lifecycle.window = normal
    lifecycle.desktop.capabilities = DesktopCapabilities(
        focus_reporting=True, lockscreen_overlay=True
    )

    lifecycle.set_screen_locked(True)
    assert lockscreen.visible is False  # show_all is faked separately
    assert ("overlay", True) not in events
    assert ("place", 420) in events
    lifecycle.set_screen_locked(True)

    lifecycle.set_screen_locked(False)
    assert ("hide_lockscreen") in events
    assert "deactivate" in events
    assert normal.get_visible() is True

    lifecycle.on_lockscreen_close()
    assert ("clear_tray") in events
    assert "hide_lockscreen" in events
    lifecycle.finish_lockscreen_close(None)
    lifecycle.on_lockscreen_window_destroy(lockscreen)
    assert lifecycle.lockscreen_window is None


DEFAULT_SETTINGS = SimpleNamespace(
    open_settings_dialog=lambda: None,
    dispose=lambda: None,
)


def test_lockscreen_disabled_and_missing_window_branches():
    lifecycle, events = make_lifecycle()
    lifecycle.set_screen_locked(True)
    assert "force_activate" not in events

    lifecycle.desktop.capabilities = DesktopCapabilities(
        lockscreen_overlay=True
    )
    assert "force_activate" not in events

    lifecycle.set_screen_locked(False)
    lifecycle.hide_lockscreen_overlay()
    lifecycle.on_lockscreen_close()
    lifecycle.finish_lockscreen_close(None)
    assert "clear_state" in events


def test_build_and_restore_window_helpers():
    events = []
    created = []

    class Window(FakeWidget):
        def __init__(self):
            super().__init__()
            self.panel_mode = SimpleNamespace(is_docked=False)
            self.width = 520
            self.height = 360
            self.position_saved = False
            self.config_pos_x = 0
            self.config_pos_y = 0
            self.settings_ui = SimpleNamespace(open_settings_dialog=lambda: None)
            self.start_minimized = False
            self.tray = SimpleNamespace(update_tray_menu=lambda: None)
            self.tray_icon_enabled = False
            self.resize = lambda width, height: events.append(
                ("resize", width, height)
            )
            self.move = lambda x, y: events.append(("move", x, y))
            self.present = lambda: events.append("present")

        def connect(self, signal, callback):
            super().connect(signal, callback)
            return len(self.connections)

    desktop = SimpleNamespace(
        capabilities=DesktopCapabilities(),
        create_panel_backend=lambda: SimpleNamespace(name="panel"),
        shutdown=lambda: None,
    )
    lifecycle, _events = make_lifecycle(desktop=desktop)

    def factory(**kwargs):
        window = Window()
        created.append(window)
        return window

    lifecycle.window_factory = factory
    window = lifecycle.build_normal_window()
    assert lifecycle.settings_ui is window.settings_ui
    lifecycle.window = None
    assert lifecycle.get_or_create_normal_window() is not window
    assert [signal for signal, _callback in window.connections] == [
        "destroy",
        "destroy",
        "configure-event",
        "configure-event",
        "show",
        "hide",
        "map-event",
        "unmap-event",
    ]
    lifecycle.window = window

    assert lifecycle.restore_floating_window_geometry(window) is True
    assert ("resize", 520, 360) in events
    window.config_pos_x = 0
    window.config_pos_y = 0
    window.position_saved = True
    assert lifecycle.restore_floating_window_geometry(window) is True
    assert ("move", 0, 0) in events
    window.panel_mode.is_docked = True
    assert lifecycle.restore_floating_window_geometry(window) is False
    assert lifecycle.restore_floating_window_geometry(None) is False


def test_show_hide_control_and_tray_branches():
    events = []
    window = FakeWidget(visible=False)
    window.start_minimized = False
    window.panel_mode = SimpleNamespace(
        is_docked=True,
        apply_dock_monitor_policy=lambda: events.append("apply_policy"),
        request_keep_above=lambda: events.append("keep_above"),
        update_active_tracking=lambda active=True: events.append(
            ("tracking", active)
        ),
    )
    window.tray = SimpleNamespace(update_tray_menu=lambda: events.append("menu"))
    window.tray_icon_enabled = True
    window.tray.tray_icon = None
    window.tray.create_tray_icon = lambda: events.append("create")
    window.tray.set_tray_icon_enabled = lambda enabled: events.append(
        ("enable", enabled)
    )
    window.settings_ui = DEFAULT_SETTINGS
    window.width = 0
    window.height = 0
    window.position_saved = False
    window.config_pos_x = 0
    window.config_pos_y = 0
    window.show_all = lambda: setattr(window, "visible", True)
    window.present = lambda: events.append("present")
    window.hide = lambda: setattr(window, "visible", False)
    window.get_visible = lambda: window.visible

    lifecycle, _events = make_lifecycle(
        desktop=SimpleNamespace(
            capabilities=DesktopCapabilities(),
            shutdown=lambda: None,
            create_panel_backend=lambda: SimpleNamespace(name="panel"),
        )
    )
    lifecycle.window_factory = lambda **kwargs: window
    lifecycle.window = window
    lifecycle.show_normal_window(force=True)
    assert window.visible is True
    assert "apply_policy" in events
    assert "menu" in events

    window.panel_mode.is_docked = False
    lifecycle.show_normal_window(force=True)
    assert "present" in events

    assert lifecycle.control_hide() is True
    assert lifecycle.control_hide() is True
    lifecycle.window = None
    assert lifecycle.control_hide() is True
    assert lifecycle.control_show() is True
    assert lifecycle.control_toggle() is True
    lifecycle.window = window
    window.visible = True
    assert lifecycle.control_toggle() is True
    assert lifecycle.control_open_settings() is True
    window.visible = True
    assert lifecycle.control_visible() is True

    window.visible = False
    lifecycle.enable_tray()
    assert "create" in events
    window.tray_icon_enabled = False
    lifecycle.enable_tray()
    assert ("enable", True) in events

    lifecycle.hide_normal_window_for_focus()
    lifecycle.window = None
    lifecycle.hide_normal_window_for_focus()


def test_quit_and_window_destroy_paths():
    quit_calls = []
    lifecycle, _events = make_lifecycle(quit_app=lambda: quit_calls.append(True))
    lifecycle.quit_from_control()
    assert quit_calls == [True]

    class GoodTray:
        def on_tray_quit(self, widget):
            quit_calls.append("tray")

    lifecycle.window = SimpleNamespace(tray=GoodTray())
    assert lifecycle.quit_from_control() is False
    assert quit_calls[-1] == "tray"

    class BadTray:
        def on_tray_quit(self, widget):
            raise RuntimeError("quit failed")

    lifecycle.window = SimpleNamespace(tray=BadTray())
    assert lifecycle.quit_from_control() is False
    assert quit_calls == [True, "tray", True]

    window = object()
    lifecycle.window = window
    lifecycle._recreating_window = True
    lifecycle.on_window_destroy(window)
    assert lifecycle.window is None
    lifecycle._recreating_window = False
    lifecycle.on_window_destroy(window)
    assert lifecycle.auto_show.calls[-1] == ("visible", False)
    assert quit_calls[-1] is True

    lifecycle.window = None
    lifecycle.control_quit()
    opened = []
    lifecycle.ensure_window = lambda: SimpleNamespace(
        settings_ui=SimpleNamespace(
            open_settings_dialog=lambda: opened.append(True)
        )
    )
    assert lifecycle.control_open_settings() is True
    assert opened == [True]


def test_rebuild_handles_exiting_old_window_and_profile_override():
    lifecycle, events = make_lifecycle()
    lifecycle.window = SimpleNamespace(exiting=True)
    lifecycle.rebuild_normal_window()
    assert lifecycle.window.exiting is True

    old = FakeWidget("old", visible=False)
    old.exiting = False
    old.input = SimpleNamespace(backend="backend")
    old.keyboard_settings = "settings"
    old.tray = SimpleNamespace(clear_tray_icon=lambda: events.append("clear_tray"))
    old.panel_mode = SimpleNamespace(
        release_dock=lambda: (_ for _ in ()).throw(RuntimeError("dock"))
    )

    class NewWindow(FakeWidget):
        def __init__(self):
            super().__init__("new", visible=False)
            self.appearance_ui = SimpleNamespace(
                apply_active_profile=lambda **kwargs: events.append(
                    ("profile", kwargs)
                )
            )
            self.panel_mode = SimpleNamespace(
                is_docked=False,
                update_active_tracking=lambda: events.append("track"),
            )
            self.width = 0
            self.height = 0
            self.position_saved = False
            self.config_pos_x = 0
            self.config_pos_y = 0
            self.tray = SimpleNamespace(
                update_tray_menu=lambda: events.append("menu")
            )

        def hide(self):
            events.append("new_hide")

        def destroy(self):
            events.append("new_destroy")

    new_window = NewWindow()
    lifecycle.window = old
    lifecycle.build_normal_window = lambda **kwargs: new_window
    lifecycle.show_normal_window = lambda force=False: events.append(("show", force))
    lifecycle.refresh_auto_show = lambda: events.append("refresh")
    lifecycle.settings_ui = SimpleNamespace(rebind_host=lambda window: events.append("rebind"))

    lifecycle.rebuild_normal_window(
        profile_override="docked_landscape",
        preview_original_mode="floating_portrait",
        force_show=True,
    )

    assert ("profile", {"sync_controls": False}) in events
    assert ("show", True) in events
    assert "rebind" in events
