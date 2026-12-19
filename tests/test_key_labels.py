"""Tests for the primary, shifted and AltGr key labels."""

from viboard.gtk import Gtk
from viboard import window as window_module

from helpers import pump


def test_altgr_hint_is_hidden_while_a_character_modifier_is_held(keyboard):
    keyboard.layouts.altgr_map = {"Q": "\\"}
    keyboard.layouts.altgr_shift_map = {"Q": "|"}
    keyboard.show_altgr_values = True
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_OFF

    assert keyboard.grid_ui.get_key_label_spec("Q") == ("q", None, "\\")

    keyboard.input.modifiers["Shift_L"] = True
    assert keyboard.grid_ui.get_key_label_spec("Q") == ("Q", None, None)

    keyboard.input.modifiers["Alt_R"] = True
    assert keyboard.grid_ui.get_key_label_spec("Q") == ("|", None, None)


def test_shifted_hint_modes(keyboard):
    keyboard.layouts.discovered_shifted_map = {"1": "!", "A": "A"}
    keyboard.show_altgr_values = False
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_ALL

    assert keyboard.grid_ui.get_key_label_spec("1") == ("1", "!", None)
    assert keyboard.grid_ui.get_key_label_spec("A") == ("a", "A", None)

    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_NON_LETTERS
    assert keyboard.grid_ui.get_key_label_spec("1") == ("1", "!", None)
    assert keyboard.grid_ui.get_key_label_spec("A") == ("a", None, None)

    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_OFF
    assert keyboard.grid_ui.get_key_label_spec("1") == ("1", None, None)


def test_shifted_hint_is_hidden_when_it_matches_the_primary(keyboard):
    keyboard.layouts.discovered_shifted_map = {"1": "!"}
    keyboard.show_altgr_values = False
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_ALL

    keyboard.input.modifiers["Shift_L"] = True
    assert keyboard.grid_ui.get_button_label("1") == "!"
    assert keyboard.grid_ui.get_key_label_spec("1") == ("!", None, None)


def test_secondary_labels_are_rendered_below_and_above_the_primary(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    keyboard.layouts.altgr_map = {"Q": "\\", "W": "|"}
    keyboard.layouts.discovered_shifted_map = {"Q": "Q"}
    keyboard.show_altgr_values = True
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_ALL

    keyboard.grid_ui.update_key_labels()
    pump()

    child = keyboard.grid_ui.key_buttons["Q"].get_child()
    assert isinstance(child, Gtk.Overlay)

    labels = {
        label.get_text(): label
        for label in child.get_children()
        if isinstance(label, Gtk.Label)
    }
    assert set(labels) == {"q", "Q", "\\"}
    assert labels["q"].get_xalign() == 0.0
    assert labels["q"].get_yalign() == 0.5
    assert labels["Q"].get_xalign() == 1.0
    assert labels["\\"].get_xalign() == 1.0
    assert labels["Q"].get_yalign() == 0.0
    assert labels["\\"].get_yalign() == 1.0
    # Secondary labels must not swallow pointer events from the key below.
    assert child.get_overlay_pass_through(labels["Q"])
    assert child.get_overlay_pass_through(labels["\\"])

    altgr_only_child = keyboard.grid_ui.key_buttons["W"].get_child()
    assert isinstance(altgr_only_child, Gtk.Overlay)
    altgr_only_labels = {
        label.get_text(): label
        for label in altgr_only_child.get_children()
        if isinstance(label, Gtk.Label)
    }
    assert set(altgr_only_labels) == {"w", "|"}
    assert altgr_only_labels["w"].get_xalign() == 0.0
    assert altgr_only_labels["w"].get_yalign() == 0.0
    assert altgr_only_labels["w"]._min_fit_scale == (
        window_module.ShrinkableLabel.MIN_FIT_SCALE
    )
    assert altgr_only_labels["|"]._min_fit_scale == 0.0


def test_secondary_font_stays_proportional_to_the_primary(keyboard):
    keyboard.layouts.altgr_map = {"Q": "\\"}
    keyboard.show_altgr_values = True
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_OFF

    keyboard.grid_ui.update_key_labels()
    keyboard.show_all()
    pump()
    keyboard.grid_ui.fit_label_sizes()
    pump()

    labels = {
        label.get_text(): label
        for label in keyboard.grid_ui.key_buttons["Q"].get_child().get_children()
    }
    primary = labels["q"]
    secondary = labels["\\"]
    assert primary._fit_font is not None
    assert secondary._fit_font is not None

    primary_size = primary._fit_font.get_size()
    secondary_size = secondary._fit_font.get_size()
    assert secondary_size <= primary_size * 0.75

    keyboard.grid_ui.key_font_size = max(1, keyboard.grid_ui.key_font_size // 2)
    keyboard.grid_ui.fit_label_sizes()

    assert primary._fit_font.get_size() < primary_size
    assert secondary._fit_font.get_size() <= primary._fit_font.get_size() * 0.75


def test_key_labels_follow_configured_font_family(keyboard):
    keyboard.layouts.altgr_map = {"Q": "\\"}
    keyboard.layouts.discovered_shifted_map = {"Q": "Q"}
    keyboard.show_altgr_values = True
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_ALL
    keyboard.show_all()
    pump()
    keyboard.grid_ui.update_key_labels()
    pump()
    keyboard.grid_ui.fit_label_sizes()
    pump()

    def q_labels():
        child = keyboard.grid_ui.key_buttons["Q"].get_child()
        return [
            label
            for label in child.get_children()
            if isinstance(label, window_module.ShrinkableLabel)
        ]

    labels = q_labels()
    assert len(labels) == 3
    initial_family = labels[0]._fit_font.get_family()
    custom_family = (
        "DejaVu Sans Mono"
        if initial_family != "DejaVu Sans Mono"
        else "DejaVu Serif"
    )
    mode = keyboard.appearance_ui.active_mode()

    assert keyboard.appearance_ui.set_key_font_family(mode, custom_family)
    pump()
    keyboard.grid_ui.fit_label_sizes()
    pump()
    assert {
        label._fit_font.get_family() for label in q_labels()
    } == {custom_family}

    assert keyboard.appearance_ui.set_key_font_family(mode, "")
    pump()
    keyboard.grid_ui.fit_label_sizes()
    pump()
    assert {
        label._fit_font.get_family() for label in q_labels()
    } == {initial_family}


def test_modifier_release_fits_labels_before_the_next_draw(keyboard):
    keyboard.layouts.altgr_map = {"Q": "\\"}
    keyboard.layouts.discovered_shifted_map = {"Q": "Q"}
    keyboard.show_altgr_values = True
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_ALL

    keyboard.grid_ui.update_key_labels()
    keyboard.show_all()
    for _ in range(200):
        Gtk.main_iteration_do(False)

    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_ONESHOT)
    for _ in range(50):
        Gtk.main_iteration_do(False)

    draw_states = []

    def on_draw(_widget, _cr):
        child = keyboard.grid_ui.key_buttons["Q"].get_child()
        if not isinstance(child, Gtk.Overlay):
            return False
        labels = [
            label
            for label in child.get_children()
            if isinstance(label, window_module.ShrinkableLabel)
        ]
        draw_states.append(
            bool(labels)
            and all(label._fit_font is not None for label in labels)
        )
        return False

    keyboard.connect("draw", on_draw)
    keyboard.input.set_modifier_state("Shift_L", window_module.MODIFIER_OFF)

    for _ in range(200):
        Gtk.main_iteration_do(False)
        if draw_states and not Gtk.events_pending():
            break

    assert draw_states
    # The first frame after the update must already use the fitted fonts; no
    # intermediate draw with _fit_font unset is allowed.
    assert all(draw_states)


def test_overlapping_key_labels_are_shrunk(keyboard):
    overlay = Gtk.Overlay()
    overlay.set_size_request(40, 20)

    primary = window_module.ShrinkableLabel()
    primary.set_label_text("MMMM")
    primary.set_xalign(0.0)
    primary.set_margin_start(4)
    primary._key_label_role = "primary"

    secondary = window_module.ShrinkableLabel(
        font_scale=0.7, min_fit_scale=0.0
    )
    secondary.set_label_text("MMMM")
    secondary.set_xalign(1.0)
    secondary.set_yalign(0.0)
    secondary.set_margin_end(4)
    secondary.set_margin_top(1)
    secondary._key_label_role = "shifted"

    overlay.add(primary)
    overlay.add_overlay(secondary)

    window = Gtk.OffscreenWindow()
    window.set_default_size(40, 20)
    window.add(overlay)
    window.show_all()
    pump()

    primary.fit_text(30)
    secondary.fit_text(30 * primary._fit_scale)
    primary_size = primary._fit_font.get_size()
    secondary_size = secondary._fit_font.get_size()

    keyboard.grid_ui.shrink_key_labels_to_fit(overlay, [primary, secondary])

    assert primary._fit_font.get_size() < primary_size
    assert secondary._fit_font.get_size() < secondary_size
    assert secondary._fit_font.get_size() <= primary._fit_font.get_size() * 0.75

    window.destroy()
    pump()


def test_caps_lock_updates_key_labels_in_place(keyboard):
    keyboard.layouts.set_keyboard_layout("qq-compact")
    keyboard.layouts.altgr_map = {"Q": "\\"}
    keyboard.layouts.discovered_shifted_map = {"Q": "Q"}
    keyboard.show_altgr_values = True
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_ALL
    keyboard.grid_ui.update_key_labels()

    q_child = keyboard.grid_ui.key_buttons["Q"].get_child()
    assert isinstance(q_child, Gtk.Overlay)
    q_labels = {
        label.get_text(): label
        for label in q_child.get_children()
        if isinstance(label, window_module.ShrinkableLabel)
    }
    w_child = keyboard.grid_ui.key_buttons["W"].get_child()
    assert isinstance(w_child, window_module.ShrinkableLabel)

    keyboard.input.set_caps_lock_active(True, update_system=False)

    assert keyboard.grid_ui.key_buttons["Q"].get_child() is q_child
    assert q_labels["q"].get_text() == "Q"
    assert not q_labels["Q"].get_visible()
    assert q_labels["\\"].get_visible()
    assert keyboard.grid_ui.key_buttons["W"].get_child() is w_child
    assert w_child.get_text() == "W"

    keyboard.input.set_caps_lock_active(False, update_system=False)

    assert keyboard.grid_ui.key_buttons["Q"].get_child() is q_child
    assert q_labels["q"].get_text() == "q"
    assert q_labels["Q"].get_visible()
    assert w_child.get_text() == "w"


def test_modifier_toggle_reuses_cached_key_labels(keyboard):
    keyboard.layouts.altgr_map = {"Q": "\\"}
    keyboard.show_altgr_values = True
    keyboard.show_shifted_values = window_module.SHIFTED_VALUES_OFF
    keyboard.grid_ui.update_key_labels()

    overlay = keyboard.grid_ui.key_buttons["Q"].get_child()
    assert isinstance(overlay, Gtk.Overlay)

    keyboard.input.set_modifier_state(
        "Shift_L", window_module.MODIFIER_ONESHOT
    )
    simple = keyboard.grid_ui.key_buttons["Q"].get_child()
    assert isinstance(simple, window_module.ShrinkableLabel)
    assert simple.get_text() == "Q"

    keyboard.input.set_modifier_state(
        "Shift_L", window_module.MODIFIER_OFF
    )
    assert keyboard.grid_ui.key_buttons["Q"].get_child() is overlay
    labels = {
        label.get_text(): label
        for label in overlay.get_children()
        if isinstance(label, window_module.ShrinkableLabel)
    }
    assert labels["q"].get_text() == "q"
    assert labels["\\"].get_visible()


def test_sync_label_fit_cancels_a_pending_regular_fit(keyboard):
    grid = keyboard.grid_ui
    grid.schedule_fit_labels()
    assert grid._fit_update_pending is True

    grid.schedule_sync_label_fit()

    assert grid._fit_update_pending is False
    assert grid._fit_idle_source_id is None
    assert grid._sync_label_fit_pending is True
    grid._cancel_fit_sources()
