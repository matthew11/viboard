"""Window identity tests for GNOME integration."""


def test_keyboard_window_has_stable_role(keyboard):
    assert keyboard.get_role() == "viboard-keyboard"


def test_lockscreen_window_has_stable_role(make_keyboard):
    keyboard = make_keyboard(role="lockscreen")
    assert keyboard.get_role() == "viboard-lockscreen"
