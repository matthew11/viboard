"""Tests for querying the active XKB layout and the display-server split."""

import ctypes
from types import SimpleNamespace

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
    x11_layout.clear_layout_description_cache()
    try:
        assert x11_layout.layout_from_description("Hungarian") == ("hu", "")
        assert x11_layout.layout_from_description(" english (us) ") == ("us", "")
        assert x11_layout.layout_from_description(
            "English (US, intl., with dead keys)"
        ) == ("us", "intl")
        assert x11_layout.layout_from_description("unknown layout") is None
        assert x11_layout.layout_from_description("") is None
    finally:
        x11_layout.clear_layout_description_cache()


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


def test_x11_display_server_uses_layout_detector(desktop_env):
    desktop_env["DISPLAY"] = ":0"
    fake_detector = FakeDetector()
    server = display_server.X11DisplayServerBackend(
        layout_detector_factory=lambda: fake_detector
    )

    assert server.detect_layout() == ("hu", "")
    detected = []
    server.detect_layout_async(detected.append)
    assert detected == [("hu", "")]
    assert fake_detector.calls == 2

    server.shutdown()

    assert fake_detector.closed is True


def test_x11_display_server_skips_detector_without_display(desktop_env):
    desktop_env.clear()
    server = display_server.X11DisplayServerBackend(
        layout_detector_factory=lambda: (_ for _ in ()).throw(
            AssertionError("detector should not be created")
        )
    )

    assert server.detect_layout() is None
    detected = []
    server.detect_layout_async(detected.append)
    assert detected == [None]
    server.shutdown()


def test_x11_display_server_treats_detector_errors_as_unavailable(
    desktop_env,
):
    desktop_env["DISPLAY"] = ":0"
    fake_detector = FakeDetector(error=RuntimeError("no XKB"))
    server = display_server.X11DisplayServerBackend(
        layout_detector_factory=lambda: fake_detector
    )

    assert server.detect_layout() is None
    detected = []
    server.detect_layout_async(detected.append)
    assert detected == [None]
    server.shutdown()
    assert fake_detector.closed is True


def test_display_server_factory_selects_session_type(desktop_env):
    environment = desktop_env
    environment.clear()
    environment["DISPLAY"] = ":0"
    environment["XDG_SESSION_TYPE"] = "wayland"
    environment["WAYLAND_DISPLAY"] = "wayland-0"
    assert isinstance(
        display_server.create_display_server_backend(),
        display_server.WaylandDisplayServerBackend,
    )

    environment.pop("WAYLAND_DISPLAY")
    environment["XDG_SESSION_TYPE"] = "x11"
    assert isinstance(
        display_server.create_display_server_backend(),
        display_server.X11DisplayServerBackend,
    )

    environment.pop("DISPLAY")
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


def test_x11_detector_returns_none_without_x11_libraries():
    detector = x11_layout.X11LayoutDetector(
        find_library=lambda name: None
    )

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
    x11_layout.clear_layout_description_cache()
    try:
        fake_xkb_x11 = FakeX11Library()
        fake_xkb = FakeXkbCommon()
        detector = x11_layout.X11LayoutDetector(
            xcb=object(),
            xkb_x11=fake_xkb_x11,
            xkb=fake_xkb,
            connection=object(),
            context=object(),
            device_id=3,
        )

        assert detector.detect() == ("hu", "")
        assert fake_xkb_x11.keymap_calls == 1

        fake_xkb.layout_name = b"English (US)"
        assert detector.detect() == ("us", "")
        assert fake_xkb_x11.keymap_calls == 2
    finally:
        x11_layout.clear_layout_description_cache()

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


def test_x11_display_server_reads_xkb_config():
    server = display_server.X11DisplayServerBackend(
        xkb_config_reader=lambda: (
            ("ctrl:nocaps", "compose:ralt"),
            "pc104",
        )
    )

    assert server.read_xkb_config() == (
        ("ctrl:nocaps", "compose:ralt"),
        "pc104",
    )


def test_x11_display_server_falls_back_for_bad_xkb_config():
    def fail():
        raise RuntimeError("no X server")

    server = display_server.X11DisplayServerBackend(
        xkb_config_reader=fail
    )

    assert server.read_xkb_config() == ((), "pc105")
    assert display_server.DisplayServerBackend().read_xkb_config() == (
        (),
        "pc105",
    )
    assert display_server.WaylandDisplayServerBackend().read_xkb_config() == (
        (),
        "pc105",
    )


class FakeCFunction:
    def __init__(self, callback):
        self.callback = callback
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        return self.callback(*args)


class FakePropertyLib:
    def __init__(self, **options):
        self.options = {
            "display": 100,
            "root": 11,
            "atom": 22,
            "status": 0,
            "format": 8,
            "nitems": 4,
            "data": b"evdev\0pc105\0hu\0\0\0",
            "open_error": None,
            "freed": 0,
            "closed": 0,
        }
        self.options.update(options)
        self.options["nitems"] = len(self.options["data"])
        self.buffer = ctypes.create_string_buffer(
            self.options["data"], len(self.options["data"]) + 1
        )
        self.XOpenDisplay = FakeCFunction(self.open_display)
        self.XCloseDisplay = FakeCFunction(self.close_display)
        self.XDefaultRootWindow = FakeCFunction(
            lambda display: self.options["root"]
        )
        self.XInternAtom = FakeCFunction(
            lambda display, name, only_if_exists: self.options["atom"]
        )
        self.XGetWindowProperty = FakeCFunction(self.get_property)
        self.XFree = FakeCFunction(self.free)

    def open_display(self, name):
        if self.options["open_error"] is not None:
            raise self.options["open_error"]
        return self.options["display"]

    def close_display(self, display):
        self.options["closed"] += 1
        return 0

    def free(self, prop):
        self.options["freed"] += 1
        return 0

    def get_property(
        self,
        display,
        root,
        atom,
        offset,
        length,
        delete,
        property_type,
        actual_type,
        actual_format,
        nitems,
        bytes_after,
        prop,
    ):
        ctypes.cast(actual_type, ctypes.POINTER(ctypes.c_ulong)).contents.value = 0
        ctypes.cast(actual_format, ctypes.POINTER(ctypes.c_int)).contents.value = (
            self.options["format"]
        )
        ctypes.cast(nitems, ctypes.POINTER(ctypes.c_ulong)).contents.value = (
            self.options["nitems"]
        )
        ctypes.cast(bytes_after, ctypes.POINTER(ctypes.c_ulong)).contents.value = 0
        ctypes.cast(prop, ctypes.POINTER(ctypes.c_void_p)).contents.value = (
            ctypes.addressof(self.buffer)
        )
        return self.options["status"]


def test_build_x11_property_library_and_raw_reader(
    monkeypatch, tmp_path
):
    assert x11_layout.build_x11_property_library(
        lambda name: None, lambda name: None
    ) is None
    built = x11_layout.build_x11_property_library(
        lambda name: name, lambda name: FakePropertyLib()
    )
    assert built.XFree.restype == ctypes.c_int

    current = {"lib": FakePropertyLib()}
    monkeypatch.setattr(
        x11_layout, "_x11_property_library", lambda: current["lib"]
    )

    assert x11_layout.read_xkb_rules_names_raw() == b"evdev\0pc105\0hu\0\0\0"
    assert current["lib"].options["closed"] == 1
    assert current["lib"].options["freed"] == 1

    for options in (
        {"display": 0},
        {"atom": 0},
        {"status": 1},
        {"format": 16},
        {"open_error": RuntimeError("x failed")},
    ):
        current["lib"] = FakePropertyLib(**options)
        assert x11_layout.read_xkb_rules_names_raw() is None

    assert x11_layout.read_xkb_config(
        raw_reader=lambda: b"evdev\0pc105\0hu\0\0ctrl:nocaps\0"
    ) == (("ctrl:nocaps",), "pc105")

    def fail():
        raise RuntimeError("raw failed")

    assert x11_layout.read_xkb_config(raw_reader=fail) == ((), "pc105")


def make_detector_libraries(
    *,
    connect=10,
    connection_error=0,
    setup=1,
    device_id=3,
    context=20,
    keymap=30,
    state=40,
    num_layouts=1,
    layout_index=0,
    layout_name=b"English (US)",
    layout_name_error=None,
):
    calls = []

    def xcb_connect(screen, screen_number):
        calls.append("connect")
        return connect

    def xcb_has_error(connection):
        calls.append("has_error")
        return connection_error

    def xcb_disconnect(connection):
        calls.append("disconnect")
        return None

    def setup_extension(*args):
        calls.append("setup")
        return setup

    def core_device(connection):
        calls.append("device")
        return device_id

    def new_keymap(context, connection, device, flags):
        calls.append("keymap")
        return keymap

    def new_state(keymap, connection, device):
        calls.append("state")
        return state

    def context_new(flags):
        calls.append("context")
        return context

    def context_unref(context):
        calls.append("context_unref")

    def keymap_unref(keymap):
        calls.append("keymap_unref")

    def state_unref(state):
        calls.append("state_unref")

    def layout_count(keymap):
        return num_layouts

    def layout_get_name(keymap, index):
        if layout_name_error is not None:
            raise layout_name_error
        return layout_name

    def serialize_layout(state, component):
        return layout_index

    xcb = SimpleNamespace(
        xcb_connect=FakeCFunction(xcb_connect),
        xcb_connection_has_error=FakeCFunction(xcb_has_error),
        xcb_disconnect=FakeCFunction(xcb_disconnect),
    )
    xkb_x11 = SimpleNamespace(
        xkb_x11_setup_xkb_extension=FakeCFunction(setup_extension),
        xkb_x11_get_core_keyboard_device_id=FakeCFunction(core_device),
        xkb_x11_keymap_new_from_device=FakeCFunction(new_keymap),
        xkb_x11_state_new_from_device=FakeCFunction(new_state),
    )
    xkb = SimpleNamespace(
        xkb_context_new=FakeCFunction(context_new),
        xkb_context_unref=FakeCFunction(context_unref),
        xkb_keymap_unref=FakeCFunction(keymap_unref),
        xkb_state_unref=FakeCFunction(state_unref),
        xkb_keymap_num_layouts=FakeCFunction(layout_count),
        xkb_keymap_layout_get_name=FakeCFunction(layout_get_name),
        xkb_state_serialize_layout=FakeCFunction(serialize_layout),
    )
    libraries = {"xcb": xcb, "xkbcommon-x11": xkb_x11, "xkbcommon": xkb}
    return libraries, calls


def test_x11_detector_load_open_detect_and_close_paths():
    libraries, calls = make_detector_libraries()
    detector = x11_layout.X11LayoutDetector(
        find_library=lambda name: name,
        load_library=lambda name: libraries[name],
    )
    x11_layout.clear_layout_description_cache()
    assert detector.detect() == ("us", "")
    detector.close()
    detector.close()
    assert "disconnect" in calls
    assert "context_unref" in calls

    missing = x11_layout.X11LayoutDetector(
        find_library=lambda name: None, load_library=lambda name: None
    )
    assert missing.detect() is None
    assert missing.detect() is None

    for options in (
        {"connect": 0},
        {"connection_error": 1},
        {"setup": 0},
        {"device_id": -1},
        {"context": 0},
    ):
        libraries, _calls = make_detector_libraries(**options)
        failing = x11_layout.X11LayoutDetector(
            find_library=lambda name: name,
            load_library=lambda name, libs=libraries: libs[name],
        )
        assert failing.detect() is None
        failing.close()

    for options in (
        {"keymap": 0},
        {"state": 0},
        {"num_layouts": 0, "layout_index": 1},
        {"layout_name": b""},
        {"layout_name_error": RuntimeError("name failed")},
    ):
        libraries, _calls = make_detector_libraries(**options)
        failing = x11_layout.X11LayoutDetector(
            xcb=libraries["xcb"],
            xkb_x11=libraries["xkbcommon-x11"],
            xkb=libraries["xkbcommon"],
            connection=10,
            context=20,
            device_id=3,
        )
        assert failing.detect() is None
        failing.close()
