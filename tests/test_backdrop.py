"""Tests for compositor backdrop blur integration."""

from types import SimpleNamespace

import pytest
from helpers import pump

from viboard.platform.backdrop import BackdropBackend, rounded_region_rects
from viboard.platform.backdrop_kde import (
    BLUR_REGION_PROPERTY,
    WaylandBackdropBlur,
    X11BackdropBlur,
    _WaylandABI,
    create_kde_backdrop_blur,
)
from viboard.platform.desktop import DesktopCapabilities, GenericDesktopBackend
from viboard.platform.panel import PanelBackend
from viboard.platform.panel_x11 import X11DisplayConnection
from viboard.styles import get_style
from viboard.ui.theme_library import DEFAULT_THEME_ID


class FakeBlurBackend(BackdropBackend):
    def __init__(self):
        self.regions = []
        self.clear_count = 0
        self.suspend_count = 0
        self.close_count = 0

    def set_region(self, rects):
        self.regions.append(list(rects))
        return True

    def clear(self):
        self.clear_count += 1
        return True

    def suspend(self):
        self.suspend_count += 1

    def close(self):
        self.close_count += 1


class BlurDesktopBackend(GenericDesktopBackend):
    capabilities = DesktopCapabilities(backdrop_blur=True)

    def __init__(self):
        super().__init__()
        self.blur_backends = []

    def create_backdrop_blur(self, window):
        backend = FakeBlurBackend()
        self.blur_backends.append(backend)
        return backend


def _show(keyboard):
    keyboard.show_all()
    pump()


def _blur_theme(keyboard):
    return keyboard.theme_library.create_theme(
        "Glass Test",
        "enhanced",
        {"bg_color": "51,65,85", "backdrop_blur": True},
    )


def test_backdrop_backends_follow_the_abstract_contract():
    assert issubclass(X11BackdropBlur, BackdropBackend)
    assert issubclass(WaylandBackdropBlur, BackdropBackend)
    assert issubclass(FakeBlurBackend, BackdropBackend)

    class IncompleteBackdropBackend(BackdropBackend):
        def set_region(self, rects):
            return True

    with pytest.raises(TypeError):
        IncompleteBackdropBackend()


def test_enhanced_style_exposes_backdrop_blur_param_and_default():
    style = get_style("enhanced")
    assert style.default_params["backdrop_blur"] is False
    assert style.normalize_params({})["backdrop_blur"] is False
    assert style.normalize_params({"backdrop_blur": "true"})[
        "backdrop_blur"
    ] is True
    assert style.resolve_effects({}) == {"backdrop_blur": False}
    assert style.resolve_effects({"backdrop_blur": True}) == {
        "backdrop_blur": True
    }
    spec = {spec.key: spec for spec in style.params_schema}["backdrop_blur"]
    assert spec.kind == "bool"
    assert spec.default is False


def _alpha_of(token):
    assert token.startswith("rgba(")
    return round(float(token.rsplit(",", 1)[1].rstrip(")")), 3)


def test_component_opacity_controls_scale_their_css_token_groups():
    style = get_style("enhanced")
    params = {
        "bg_color": "51,65,85",
        "background_opacity": 0.6,
        "key_opacity": 0.5,
        "header_opacity": 0.4,
    }
    tokens = style.resolve_tokens(params, 1.0)
    assert _alpha_of(tokens["window_rgb_css"]) == 0.6
    assert _alpha_of(tokens["header_rgb_css"]) == 0.4
    assert _alpha_of(tokens["header_pressed_rgb_css"]) == 0.4
    assert _alpha_of(tokens["lock_key_background"]) == 0.4
    assert _alpha_of(tokens["key_rgb_a85"]) == 0.34
    assert _alpha_of(tokens["key_rgb_a55"]) == 0.22
    assert _alpha_of(tokens["key_rgb_css"]) == 0.5
    assert _alpha_of(tokens["hover_rgb_css"]) == 0.5
    assert _alpha_of(tokens["pressed_rgb_css"]) == 0.5
    assert _alpha_of(tokens["suggestion_rgb_css"]) == 0.5
    # Menus/popups are not part of the three opacity groups.
    assert _alpha_of(tokens["menu_background"]) == 1.0
    # Modifier key surfaces follow key opacity; their text stays opaque.
    assert _alpha_of(tokens["modifier_oneshot_bg_rgb"]) == 0.5
    assert _alpha_of(tokens["modifier_locked_bg_rgb"]) == 0.5
    assert tokens["modifier_oneshot_text_rgb"].startswith("rgb(")
    assert tokens["text_rgb_css"].count(",") == 2
    assert tokens["header_text"].startswith("rgb(")

    # Global opacity remains the master multiplier for every group.
    faded = style.resolve_tokens(params, 0.5)
    assert _alpha_of(faded["window_rgb_css"]) == 0.3
    assert _alpha_of(faded["header_rgb_css"]) == 0.2
    assert _alpha_of(faded["key_rgb_css"]) == 0.25
    assert _alpha_of(faded["menu_background"]) == 0.5


def test_rounded_region_rects_cover_window_with_rounded_corners():
    assert rounded_region_rects(100, 60, 0) == [(0, 0, 100, 60)]
    rects = rounded_region_rects(100, 60, 10)
    assert rects
    # Corner rows are inset and the middle row spans the whole width.
    top = [rect for rect in rects if rect[1] == 0][0]
    assert top[0] > 0 and top[2] < 100
    assert (0, 10, 100, 40) in rects
    # Every rectangle is within the window bounds.
    for x, y, width, height in rects:
        assert 0 <= x and 0 <= y
        assert x + width <= 100 and y + height <= 60


def test_backdrop_controller_obeys_global_opacity_and_restores(
    make_keyboard,
):
    desktop = BlurDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    theme = _blur_theme(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    width = keyboard.get_allocated_width()
    height = keyboard.get_allocated_height()

    assert appearance_ui.set_theme(active, theme.id) is True
    pump()

    # Global opacity default is 0.90: blur must be suspended.
    assert desktop.blur_backends == []
    assert keyboard.backdrop_ui._last_region is None

    appearance_ui.set_opacity(active, 1.0)
    pump()
    assert len(desktop.blur_backends) == 1
    backend = desktop.blur_backends[0]
    assert backend.regions[-1] == [(0, 0, width, height)]
    assert keyboard.backdrop_ui._backend is backend

    # Lowering global opacity temporarily clears the blur but keeps the
    # backend; returning to 1.0 restores the same backend's region.
    appearance_ui.set_opacity(active, 0.60)
    pump()
    assert keyboard.backdrop_ui._last_region is None
    clears_before = backend.clear_count
    assert clears_before >= 1
    assert len(desktop.blur_backends) == 1

    appearance_ui.set_opacity(active, 1.0)
    pump()
    assert len(desktop.blur_backends) == 1
    assert keyboard.backdrop_ui._last_region == [
        (0, 0, width, height)
    ]

    # Switching to a theme without blur clears the request.
    assert appearance_ui.set_theme(active, DEFAULT_THEME_ID) is True
    pump()
    assert backend.clear_count >= clears_before + 1
    assert keyboard.backdrop_ui._last_region is None


def test_backdrop_controller_reapplies_on_size_change(
    make_keyboard, monkeypatch
):
    desktop = BlurDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    theme = _blur_theme(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_opacity(active, 1.0)
    pump()
    appearance_ui.set_theme(active, theme.id)
    pump()
    backend = desktop.blur_backends[0]
    previous_region = backend.regions[-1]

    monkeypatch.setattr(keyboard, "get_allocated_width", lambda: 600)
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 420)
    keyboard.backdrop_ui._on_size_allocate(keyboard, None)
    pump()
    assert backend.regions[-1] != previous_region
    assert backend.regions[-1] == [(0, 0, 600, 420)]


def test_backdrop_controller_unsupported_backend_shows_warning_once(keyboard):
    _show(keyboard)
    theme = _blur_theme(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_theme(active, theme.id)
    pump()

    banner = keyboard.theme_warning_banner
    # At global opacity < 1 blur is intentionally suspended: no warning yet.
    assert banner.is_showing() is False

    appearance_ui.set_opacity(active, 1.0)
    pump()
    assert banner.is_showing() is True
    assert "Backdrop blur" in banner.message_label.get_text()
    assert keyboard.backdrop_ui._backend is None

    # Re-applying the same unsupported state does not duplicate warnings or
    # crash.
    keyboard.theme.apply_css()
    pump()
    assert banner.is_showing() is True


class FlakyBlurBackend(FakeBlurBackend):
    def __init__(self):
        super().__init__()
        self.failures = 1

    def set_region(self, rects):
        if self.failures > 0:
            self.failures -= 1
            return False
        return super().set_region(rects)


class FlakyDesktopBackend(BlurDesktopBackend):
    def create_backdrop_blur(self, window):
        backend = FlakyBlurBackend()
        self.blur_backends.append(backend)
        return backend


def test_transient_blur_failure_retries_without_warning(make_keyboard):
    desktop = FlakyDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_opacity(active, 1.0)
    pump()
    theme = _blur_theme(keyboard)
    appearance_ui.set_theme(active, theme.id)
    pump()
    pump()

    backend = desktop.blur_backends[0]
    assert backend.failures == 0
    assert backend.regions
    assert keyboard.theme_warning_banner.is_showing() is False


def test_backdrop_hide_and_show_uses_suspend_and_reapplies(make_keyboard):
    desktop = BlurDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    theme = _blur_theme(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_opacity(active, 1.0)
    pump()
    appearance_ui.set_theme(active, theme.id)
    pump()
    backend = desktop.blur_backends[0]
    width = keyboard.get_allocated_width()
    height = keyboard.get_allocated_height()
    assert backend.regions[-1] == [(0, 0, width, height)]

    keyboard.hide()
    pump()
    assert keyboard.backdrop_ui._last_region is None
    assert backend.suspend_count >= 1

    keyboard.show_all()
    pump()
    assert keyboard.backdrop_ui._last_region == [
        (0, 0, width, height)
    ]


def test_lockscreen_does_not_request_backdrop_blur(make_keyboard):
    desktop = BlurDesktopBackend()
    lockscreen = make_keyboard(
        role="lockscreen", desktop_backend=desktop
    )
    theme = _blur_theme(lockscreen)
    appearance_ui = lockscreen.appearance_ui
    appearance_ui.set_theme(appearance_ui.active_mode(), theme.id)
    pump()
    assert desktop.blur_backends == []
    assert lockscreen.backdrop_ui._backend is None


def test_x11_blur_region_property_roundtrip(make_keyboard):
    keyboard = make_keyboard()
    _show(keyboard)
    if keyboard.get_display().__class__.__name__ != "X11Display":
        pytest.skip("requires an X11 display")
    backend = X11BackdropBlur(keyboard)
    assert backend.set_region([(0, 0, 40, 30)]) is True

    import gi

    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11

    xid = int(GdkX11.X11Window.get_xid(keyboard.get_window()))
    connection = X11DisplayConnection()
    assert connection.open() is True
    values = connection._get_property_values(
        xid, BLUR_REGION_PROPERTY, 6
    )
    assert values == [0, 0, 40, 30]
    assert backend.clear() is True
    assert (
        connection._get_property_values(xid, BLUR_REGION_PROPERTY, 6)
        is None
    )
    connection.close()
    backend.close()


def test_create_kde_backdrop_blur_selects_display_backend():
    class WaylandDisplay:
        pass

    class X11Display:
        pass

    wayland_window = SimpleNamespace(
        get_display=lambda: WaylandDisplay()
    )
    x11_window = SimpleNamespace(get_display=lambda: X11Display())
    assert isinstance(
        create_kde_backdrop_blur(wayland_window), WaylandBackdropBlur
    )
    assert isinstance(
        create_kde_backdrop_blur(x11_window), X11BackdropBlur
    )


def test_wayland_protocol_interfaces_have_expected_requests():
    abi = _WaylandABI()
    assert abi.manager_interface.name == b"org_kde_kwin_blur_manager"
    assert abi.blur_interface.name == b"org_kde_kwin_blur"
    manager_methods = [
        abi.manager_interface.methods[i].signature
        for i in range(abi.manager_interface.method_count)
    ]
    blur_methods = [
        abi.blur_interface.methods[i].signature
        for i in range(abi.blur_interface.method_count)
    ]
    assert manager_methods == [b"no", b"o"]
    assert blur_methods == [b"", b"?o", b""]


def test_wayland_backend_sends_blur_protocol_sequence(monkeypatch):
    from viboard.platform import backdrop_kde as module

    calls = []

    class FakeLib:
        def wl_proxy_get_version(self, proxy):
            return 1

    class FakeAbi:
        lib = FakeLib()
        wl_region_interface = 111
        blur_interface = module._WlInterface()
        def flush(self, display):
            calls.append(("flush", display))

        def marshal(self, proxy, opcode, interface, version, flags=0, args=()):
            calls.append((proxy, opcode, interface, version, flags, args))
            if proxy == "display" and opcode == 1:
                return 500  # registry
            if proxy == "manager" and opcode == 0:
                return 600  # blur
            if proxy == "compositor" and opcode == 1:
                return 700  # region
            return 999

    fake_abi = FakeAbi()
    monkeypatch.setattr(module, "_wayland_abi", lambda: fake_abi)
    monkeypatch.setattr(module, "_gdk_library", lambda: object())
    monkeypatch.setattr(
        module, "_gobject_pointer", lambda obj: 1234
    )

    class FakeDisplay:
        pass

    redraw_calls = []
    window = SimpleNamespace(
        get_display=lambda: FakeDisplay(),
        get_window=lambda: FakeDisplay(),
        get_visible=lambda: True,
        queue_draw=lambda: redraw_calls.append(True),
    )
    backend = WaylandBackdropBlur(window)
    backend._init = lambda: True
    backend._abi = fake_abi
    backend._display = "display"
    backend._manager = "manager"
    backend._compositor = "compositor"
    backend._surface = 200
    backend._compositor_version = 4
    backend._get_pointers = lambda: ("display", 200)

    assert backend.set_region([(1, 2, 3, 4)]) is True
    # create region, add rect, set region on blur, destroy region,
    # commit blur, commit surface, flush.
    opcodes = [
        (call[0], call[1], call[4])
        for call in calls
        if isinstance(call, tuple) and len(call) == 6
    ]
    assert ("manager", 0, 0) in opcodes  # create blur
    assert ("compositor", 1, 0) in opcodes  # create region
    region_add = [call for call in calls if call[0] == 700 and call[1] == 1]
    assert region_add
    assert region_add[0][5] == [
        ("i", 1), ("i", 2), ("i", 3), ("i", 4)
    ]
    blur_set = [call for call in calls if call[0] == 600 and call[1] == 1]
    assert blur_set and blur_set[0][5] == [700]
    assert any(call[0] == 700 and call[1] == 0 and call[4] == 1 for call in calls)
    assert any(call[0] == 600 and call[1] == 0 for call in calls)
    assert any(call[0] == 200 and call[1] == 6 for call in calls)
    assert redraw_calls
    assert calls[-1] == ("flush", "display")

    # A changed region must recreate the blur association so KWin emits
    # blurChanged and refreshes its cached blur region.
    calls.clear()
    redraw_calls.clear()
    assert backend.set_region([(2, 3, 5, 6)]) is True
    assert any(
        call[0] == "manager" and call[1] == 1 for call in calls
    )
    assert any(
        call[0] == "manager" and call[1] == 0 for call in calls
    )
    assert any(call[0] == 200 and call[1] == 6 for call in calls)
    assert redraw_calls

    # The same region is a no-op while the blur object is alive.
    calls.clear()
    assert backend.set_region([(2, 3, 5, 6)]) is True
    assert calls == []

    redraw_calls.clear()
    assert backend.clear() is True
    # manager.unset, blur release destructor, surface commit and redraw.
    assert any(call[0] == "manager" and call[1] == 1 for call in calls)
    assert any(call[0] == 600 and call[1] == 2 and call[4] == 1 for call in calls)
    assert any(call[0] == 200 and call[1] == 6 for call in calls)
    assert redraw_calls
    assert backend._blur is None
    assert backend._surface is None

    # Recreate blur and suspend it during an unmap without touching the
    # surface (only the blur release request may be sent).
    assert backend.set_region([(1, 2, 3, 4)]) is True
    calls.clear()
    backend.suspend()
    assert backend._blur is None
    assert backend._surface is None
    assert not any(call[0] == 200 and call[1] == 6 for call in calls)
    assert not any(call[0] == "manager" and call[1] == 1 for call in calls)
    assert any(call[0] == 600 and call[1] == 2 and call[4] == 1 for call in calls)


def test_kde_backend_advertises_backdrop_blur_and_others_do_not():
    from viboard.platform.desktop import DesktopBackend
    from viboard.platform.desktop_kde import KdeDesktopBackend

    assert KdeDesktopBackend.capabilities.backdrop_blur is True
    assert DesktopCapabilities().backdrop_blur is False
    keyboard_placeholder = object()
    assert DesktopBackend().create_backdrop_blur(keyboard_placeholder) is None


def test_system_presets_include_glass_themes():
    from viboard.ui.theme_library import ThemeLibrary

    library = ThemeLibrary(user_path=None)
    glass_ids = [
        "glass-dark",
        "glass-slate",
        "glass-lavender",
    ]
    assert library.get("glass-blue") is None
    for theme_id in glass_ids:
        theme = library.get(theme_id)
        assert theme is not None
        assert theme.style == "enhanced"
        assert theme.name.startswith("Glass ")
        params = theme.params
        assert params["backdrop_blur"] is True
        assert 0.0 < params["background_opacity"] < 1.0
        assert 0.0 < params["key_opacity"] < 1.0
        assert 0.0 < params["header_opacity"] < 1.0
        assert theme_id in library.selector_ids()


def test_theme_preview_updates_backdrop_and_restores(make_keyboard):
    desktop = BlurDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_opacity(active, 1.0)
    pump()

    assert keyboard.theme.preview_theme(
        "enhanced",
        {
            "bg_color": "51,65,85",
            "backdrop_blur": True,
            "background_opacity": 0.55,
        },
    ) is True
    pump()
    assert len(desktop.blur_backends) == 1
    backend = desktop.blur_backends[0]
    assert backend.regions

    assert keyboard.theme.clear_preview() is True
    pump()
    assert backend.clear_count >= 1
    assert keyboard.backdrop_ui._last_region is None


def test_backdrop_size_allocate_uses_callback_allocation(
    make_keyboard, monkeypatch
):
    desktop = BlurDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_opacity(active, 1.0)
    pump()
    theme = _blur_theme(keyboard)
    appearance_ui.set_theme(active, theme.id)
    pump()
    backend = desktop.blur_backends[0]

    # Simulate the widget allocation being stale inside the signal callback;
    # the callback's own allocation argument must be used for the region.
    monkeypatch.setattr(keyboard, "get_allocated_width", lambda: 532)
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 471)
    keyboard.backdrop_ui._on_size_allocate(
        keyboard, SimpleNamespace(width=820, height=520)
    )
    assert backend.regions[-1] == [(0, 0, 820, 520)]


def test_dock_height_change_refreshes_backdrop_region(
    make_keyboard, monkeypatch
):
    class DummyPanelBackend(PanelBackend):
        manages_window_geometry = False

        def resolve_monitor(self, policy, last_output=None):
            return None, None

        def set_height(self, host, height):
            return True

    desktop = BlurDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_opacity(active, 1.0)
    pump()
    theme = _blur_theme(keyboard)
    appearance_ui.set_theme(active, theme.id)
    pump()
    backend = desktop.blur_backends[0]

    panel_mode = keyboard.panel_mode
    panel_mode.is_docked = True
    panel_mode.dock_edge = "bottom"
    panel_mode.panel_backend = DummyPanelBackend()
    monkeypatch.setattr(keyboard, "get_allocated_width", lambda: 900)
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 480)
    refresh_calls = []
    original_refresh = keyboard.backdrop_ui.refresh

    def record_refresh():
        original_refresh()
        refresh_calls.append(backend.regions[-1])

    monkeypatch.setattr(keyboard.backdrop_ui, "refresh", record_refresh)
    assert panel_mode.apply_dock_height(480, persist=False) is True
    pump()

    assert refresh_calls
    assert [(0, 0, 900, 480)] in refresh_calls


def test_resize_schedules_delayed_region_reapply(make_keyboard, monkeypatch):
    from viboard.platform import backdrop as backdrop_module

    desktop = BlurDesktopBackend()
    keyboard = make_keyboard(desktop_backend=desktop)
    _show(keyboard)
    appearance_ui = keyboard.appearance_ui
    active = appearance_ui.active_mode()
    appearance_ui.set_opacity(active, 1.0)
    pump()
    theme = _blur_theme(keyboard)
    appearance_ui.set_theme(active, theme.id)
    pump()
    backend = desktop.blur_backends[0]

    monkeypatch.setattr(keyboard, "get_allocated_width", lambda: 700)
    monkeypatch.setattr(keyboard, "get_allocated_height", lambda: 500)
    scheduled = []
    monkeypatch.setattr(
        backdrop_module.GLib,
        "timeout_add",
        lambda ms, callback, *args: (
            scheduled.append((ms, callback, args)),
            len(scheduled),
        )[1],
    )
    monkeypatch.setattr(
        backdrop_module.GLib, "source_remove", lambda source: True
    )

    keyboard.backdrop_ui._on_size_allocate(
        keyboard, SimpleNamespace(width=700, height=500)
    )
    assert backend.regions[-1] == [(0, 0, 700, 500)]
    assert len(scheduled) == 1
    assert scheduled[0][0] == 80
    calls_before = len(backend.regions)
    scheduled[0][1]()
    assert len(backend.regions) == calls_before + 1
    assert backend.regions[-1] == [(0, 0, 700, 500)]
