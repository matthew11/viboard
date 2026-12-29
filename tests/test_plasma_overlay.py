"""Tests for the KDE lock-screen overlay helper."""

from viboard.platform import plasma_overlay


class FakeFunction:
    def __init__(self, name, calls):
        self.name = name
        self.calls = calls
        self.argtypes = None

    def __call__(self, *args):
        self.calls.append((self.name, *args))


class FakeLayerShell:
    def __init__(self):
        self.calls = []
        for name in (
            "gtk_layer_init_for_window",
            "gtk_layer_set_namespace",
            "gtk_layer_set_layer",
            "gtk_layer_set_exclusive_zone",
            "gtk_layer_set_anchor",
            "gtk_layer_set_keyboard_interactivity",
        ):
            setattr(self, name, FakeFunction(name, self.calls))


class FakeWindow:
    def __init__(self):
        self.signals = []

    def connect(self, signal, callback):
        self.signals.append(signal)


def test_attach_ignores_workarea_struts(monkeypatch):
    overlay = plasma_overlay.PlasmaLockscreenOverlay()
    shell = FakeLayerShell()
    overlay._layer_shell = shell
    monkeypatch.setattr(plasma_overlay, "_gpointer", lambda window: 123)
    monkeypatch.setattr(overlay, "_bind_overlay", lambda: object())
    window = FakeWindow()

    overlay.attach(window)

    assert ("gtk_layer_set_exclusive_zone", 123, -1) in shell.calls
    assert [
        call for call in shell.calls if call[0] == "gtk_layer_set_anchor"
    ] == [
        ("gtk_layer_set_anchor", 123, 0, 1),
        ("gtk_layer_set_anchor", 123, 1, 1),
        ("gtk_layer_set_anchor", 123, 3, 1),
    ]
    assert "map-event" in window.signals
