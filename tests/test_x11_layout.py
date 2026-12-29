"""Tests for querying the active XKB layout and the display-server split."""

from viboard.platform import desktop, display_server, x11_layout
from viboard.platform.desktop import DesktopCallbacks
from viboard.platform.xkb_layouts import LayoutInfo, LayoutVariantInfo


def test_layout_description_maps_base_and_variant_names(monkeypatch):
    fake_layouts = {
        "us": LayoutInfo(
            name="us",
            description="English (US)",
            short_description="en",
            variants=(
                LayoutVariantInfo(
                    name="intl",
                    description="English (US, intl., with dead keys)",
                ),
            ),
        ),
        "hu": LayoutInfo(
            name="hu",
            description="Hungarian",
            short_description="hu",
        ),
    }
    monkeypatch.setattr(x11_layout, "available_layouts", lambda: fake_layouts)
    x11_layout._layout_description_map.cache_clear()
    try:
        assert x11_layout.layout_from_description("Hungarian") == ("hu", "")
        assert x11_layout.layout_from_description(" english (us) ") == ("us", "")
        assert x11_layout.layout_from_description(
            "English (US, intl., with dead keys)"
        ) == ("us", "intl")
        assert x11_layout.layout_from_description("unknown layout") is None
        assert x11_layout.layout_from_description("") is None
    finally:
        x11_layout._layout_description_map.cache_clear()


class FakeDetector:
    def __init__(self, result=("hu", ""), error=None):
        self.result = result
        self.error = error
        self.calls = 0
        self.closed = False

    def detect(self):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.result

    def close(self):
        self.closed = True


def test_x11_display_server_uses_layout_detector(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    fake_detector = FakeDetector()
    monkeypatch.setattr(
        x11_layout, "X11LayoutDetector", lambda: fake_detector
    )
    server = display_server.X11DisplayServerBackend()

    assert server.detect_layout() == ("hu", "")
    detected = []
    server.detect_layout_async(detected.append)
    assert detected == [("hu", "")]
    assert fake_detector.calls == 2

    server.shutdown()

    assert fake_detector.closed is True


def test_x11_display_server_skips_detector_without_display(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr(
        x11_layout,
        "X11LayoutDetector",
        lambda: (_ for _ in ()).throw(
            AssertionError("detector should not be created")
        ),
    )
    server = display_server.X11DisplayServerBackend()

    assert server.detect_layout() is None
    detected = []
    server.detect_layout_async(detected.append)
    assert detected == [None]
    server.shutdown()


def test_x11_display_server_treats_detector_errors_as_unavailable(
    monkeypatch,
):
    monkeypatch.setenv("DISPLAY", ":0")
    fake_detector = FakeDetector(error=RuntimeError("no XKB"))
    monkeypatch.setattr(
        x11_layout, "X11LayoutDetector", lambda: fake_detector
    )
    server = display_server.X11DisplayServerBackend()

    assert server.detect_layout() is None
    detected = []
    server.detect_layout_async(detected.append)
    assert detected == [None]
    server.shutdown()
    assert fake_detector.closed is True


def test_display_server_factory_selects_session_type(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert isinstance(
        display_server.create_display_server_backend(),
        display_server.WaylandDisplayServerBackend,
    )

    monkeypatch.delenv("WAYLAND_DISPLAY")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    assert isinstance(
        display_server.create_display_server_backend(),
        display_server.X11DisplayServerBackend,
    )

    monkeypatch.delenv("DISPLAY")
    assert type(display_server.create_display_server_backend()) is (
        display_server.DisplayServerBackend
    )


def test_generic_backend_delegates_to_display_server():
    class FakeDisplayServer:
        name = "fake"
        capabilities = display_server.DisplayServerCapabilities(
            docked_panel=True
        )

        def __init__(self):
            self.started = False
            self.shutdown_called = False
            self.panel = object()
            self.calls = 0

        def start(self):
            self.started = True

        def shutdown(self):
            self.shutdown_called = True

        def detect_layout(self):
            self.calls += 1
            return ("hu", "")

        def detect_layout_async(self, callback):
            callback(self.detect_layout())

        def create_panel_backend(self):
            return self.panel

        def read_xkb_config(self):
            return (("ctrl:nocaps",), "pc104")

    fake_server = FakeDisplayServer()
    backend = desktop.GenericDesktopBackend(display_server=fake_server)

    backend.start(DesktopCallbacks())
    assert fake_server.started is True
    assert backend.capabilities.docked_panel is True
    assert backend.detect_layout() == ("hu", "")
    detected = []
    backend.detect_layout_async(detected.append)
    assert detected == [("hu", "")]
    assert backend.create_panel_backend() is fake_server.panel
    assert backend.read_xkb_config() == (("ctrl:nocaps",), "pc104")

    backend.shutdown()
    assert fake_server.shutdown_called is True
    assert backend.callbacks is None


def test_x11_detector_returns_none_without_x11_libraries(monkeypatch):
    monkeypatch.setattr(
        x11_layout.X11LayoutDetector,
        "_find_library",
        staticmethod(lambda name: None),
    )
    detector = x11_layout.X11LayoutDetector()

    assert detector.detect() is None
    detector.close()


class FakeX11Library:
    def __init__(self):
        self.keymap_calls = 0

    def xkb_x11_keymap_new_from_device(
        self, context, connection, device_id, flags
    ):
        self.keymap_calls += 1
        return 100 + self.keymap_calls

    def xkb_x11_state_new_from_device(self, keymap, connection, device_id):
        return 200 + keymap


class FakeXkbCommon:
    def __init__(self):
        self.layout_name = b"Hungarian"

    def xkb_keymap_num_layouts(self, keymap):
        return 1

    def xkb_keymap_layout_get_name(self, keymap, index):
        return self.layout_name

    def xkb_state_serialize_layout(self, state, component):
        return 0

    def xkb_state_unref(self, state):
        pass

    def xkb_keymap_unref(self, keymap):
        pass


def test_x11_detector_refreshes_the_keymap_after_setxkbmap(monkeypatch):
    fake_layouts = {
        "hu": LayoutInfo(
            name="hu", description="Hungarian", short_description="hu"
        ),
        "us": LayoutInfo(
            name="us", description="English (US)", short_description="en"
        ),
    }
    monkeypatch.setattr(x11_layout, "available_layouts", lambda: fake_layouts)
    x11_layout._layout_description_map.cache_clear()
    try:
        detector = x11_layout.X11LayoutDetector()
        detector._connection = object()
        detector._context = object()
        detector._device_id = 3
        detector._xcb = object()
        detector._xkb_x11 = FakeX11Library()
        detector._xkb = FakeXkbCommon()

        assert detector.detect() == ("hu", "")
        assert detector._xkb_x11.keymap_calls == 1

        detector._xkb.layout_name = b"English (US)"
        assert detector.detect() == ("us", "")
        assert detector._xkb_x11.keymap_calls == 2
    finally:
        x11_layout._layout_description_map.cache_clear()

def test_parse_xkb_rules_names_extracts_model_and_options():
    assert x11_layout.parse_xkb_rules_names(
        b"evdev\0pc105\0hu\0\0\0"
    ) == ((), "pc105")
    assert x11_layout.parse_xkb_rules_names(
        b"evdev\0pc104\0hu\0\0ctrl:nocaps, compose:ralt,ctrl:nocaps\0"
    ) == (("ctrl:nocaps", "compose:ralt"), "pc104")
    assert x11_layout.parse_xkb_rules_names(
        b"evdev\0\0hu\0\0\0"
    ) == ((), "pc105")
    assert x11_layout.parse_xkb_rules_names(b"evdev") == ((), "pc105")
    assert x11_layout.parse_xkb_rules_names(None) == ((), "pc105")


def test_x11_display_server_reads_xkb_config(monkeypatch):
    monkeypatch.setattr(
        x11_layout,
        "read_xkb_rules_names_raw",
        lambda: b"evdev\0pc104\0hu\0\0ctrl:nocaps,compose:ralt\0",
    )
    server = display_server.X11DisplayServerBackend()

    assert server.read_xkb_config() == (
        ("ctrl:nocaps", "compose:ralt"),
        "pc104",
    )


def test_x11_display_server_falls_back_for_bad_xkb_config(monkeypatch):
    def fail():
        raise RuntimeError("no X server")

    monkeypatch.setattr(x11_layout, "read_xkb_rules_names_raw", fail)
    server = display_server.X11DisplayServerBackend()

    assert server.read_xkb_config() == ((), "pc105")
    assert display_server.DisplayServerBackend().read_xkb_config() == (
        (),
        "pc105",
    )
    assert display_server.WaylandDisplayServerBackend().read_xkb_config() == (
        (),
        "pc105",
    )
