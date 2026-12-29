"""Tests for the tabbed settings dialog and its extra controls."""

from types import SimpleNamespace

import pytest
from helpers import pump

from viboard.gtk import Gtk


def test_settings_dialog_has_the_required_tabs(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    notebook = keyboard.settings_ui.settings_notebook
    assert notebook is not None
    labels = {
        notebook.get_tab_label_text(notebook.get_nth_page(index))
        for index in range(notebook.get_n_pages())
    }
    assert {
        "General",
        "Typing",
        "Prediction",
        "Layout",
        "Appearance",
        "Header",
        "System",
    } <= labels

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_prediction_tab_has_dictionary_controls(keyboard, tmp_path, monkeypatch):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    source = keyboard.settings_ui.settings_dictionary_source_combo
    generation = keyboard.settings_ui.settings_dictionary_generation_combo
    assert source is not None
    assert generation is not None
    assert source.get_active_id() == "auto"
    assert generation.get_active_id() == "on_demand"
    advanced_button = (
        keyboard.settings_ui.settings_dictionary_advanced_limits_button
    )
    assert advanced_button is not None
    assert advanced_button.get_label() == "Advanced limits…"
    assert advanced_button.get_sensitive() is True
    form_checks = keyboard.settings_ui.settings_dictionary_form_checks
    assert set(form_checks) == {
        "prefixes",
        "suffixes",
        "suffix_chains",
        "cross_product",
    }
    assert all(check.get_active() for check in form_checks.values())
    assert form_checks["suffix_chains"].get_sensitive() is True

    form_checks["suffix_chains"].set_active(False)
    pump()
    assert (
        keyboard.dictionary_settings["en"]["forms"]["suffix_chains"]
        is False
    )

    limit_spin = keyboard.settings_ui.settings_dictionary_limit_spin
    assert limit_spin is not None
    assert limit_spin.get_value() == 500
    assert limit_spin.get_sensitive() is False
    generation.set_active_id("pre_generate")
    pump()
    assert limit_spin.get_sensitive() is True
    limit_spin.set_value(260)
    pump()
    assert (
        keyboard.dictionary_settings["en"]["pre_generate_limit"]
        == 260000
    )

    generation.set_active_id("never")
    pump()
    assert keyboard.dictionary_settings["en"]["generation"] == "never"
    assert limit_spin.get_sensitive() is False
    assert advanced_button.get_sensitive() is True
    assert "Only base dictionary words" in (
        keyboard.settings_ui.settings_dictionary_generation_hint.get_text()
    )
    assert form_checks["suffix_chains"].get_sensitive() is False
    assert generation.get_sensitive() is True

    dictionary_path = tmp_path / "custom.dic"
    dictionary_path.write_text("2\nalma\nalmafa\n", encoding="utf-8")
    (tmp_path / "custom.aff").write_text("SET UTF-8\n", encoding="utf-8")
    monkeypatch.setattr(
        keyboard.settings_ui,
        "choose_dictionary_file",
        lambda: str(dictionary_path),
    )
    keyboard.settings_ui.on_settings_dictionary_choose_clicked(
        keyboard.settings_ui.settings_dictionary_choose_button
    )
    pump()

    config = keyboard.dictionary_settings["en"]
    assert config["source"] == "custom"
    assert config["dic_path"] == str(dictionary_path)
    assert config["aff_path"] == str(tmp_path / "custom.aff")
    assert source.get_active_id() == "custom"
    assert config["generation"] == "never"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def _dialog_label_texts(dialog):
    texts = []

    def collect(widget):
        if isinstance(widget, Gtk.Label):
            texts.append(widget.get_text())
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                collect(child)

    collect(dialog.get_content_area())
    return texts


def test_generation_limits_dialog_sections_and_apply(keyboard):
    from viboard.dictionary.dictionaries import default_suggestion_limits, normalize_dictionary_config

    keyboard.settings_ui.open_settings_dialog()
    pump()
    ui = keyboard.settings_ui
    ui.settings_dictionary_advanced_limits_button.emit("clicked")
    pump()

    dialog = ui.generation_limits_dialog
    assert dialog is not None
    assert dialog.get_modal() is False
    assert "Generation limits" in dialog.get_title()
    spins = ui.generation_limits_spins
    assert set(spins) == {
        ("generation_limits", "max_depth"),
        ("generation_limits", "max_forms_per_stem"),
        ("generation_limits", "max_word_length"),
        ("gesture_limits", "max_words"),
        ("gesture_limits", "max_stems"),
        ("gesture_limits", "max_prefix_stems"),
        ("gesture_limits", "max_forms_per_stem"),
        ("suggestion_limits", "max_stems"),
        ("suggestion_limits", "max_prefix_stems"),
        ("suggestion_limits", "max_forms_per_stem"),
        ("suggestion_limits", "max_steps"),
        ("suggestion_limits", "min_prefix_length"),
        ("suggestion_limits", "max_results"),
    }
    labels = "\n".join(_dialog_label_texts(dialog))
    for section in (
        "Affix expansion",
        "Touch typing / swipe morphology",
        "Suggestion morphology",
    ):
        assert section in labels
    assert "Implications:" in labels
    assert "Higher" in labels and "Lower" in labels
    for spin in spins.values():
        assert spin.get_visible() is True
        assert "Implications:" in spin.get_tooltip_text()

    spins[("generation_limits", "max_depth")].set_value(4)
    spins[("generation_limits", "max_word_length")].set_value(80)
    spins[("gesture_limits", "max_words")].set_value(123)
    spins[("suggestion_limits", "max_steps")].set_value(456)
    dialog.emit("response", Gtk.ResponseType.APPLY)
    pump()

    assert ui.generation_limits_dialog is None
    config = normalize_dictionary_config(
        keyboard.dictionary_settings["en"]
    )
    assert config["generation_limits"]["max_depth"] == 4
    assert config["generation_limits"]["max_word_length"] == 80
    assert config["generation_limits"]["max_forms_per_stem"] == 2048
    assert config["gesture_limits"]["max_words"] == 123
    expected_suggestions = default_suggestion_limits()
    expected_suggestions["max_steps"] = 456
    assert config["suggestion_limits"] == expected_suggestions

    ui.settings_dialog.destroy()
    pump()


def test_generation_limits_dialog_reset_cancel_and_running_lock(keyboard):
    from viboard.ui.settings_dialog import GENERATION_LIMITS_RESET_RESPONSE

    keyboard.settings_ui.open_settings_dialog()
    pump()
    ui = keyboard.settings_ui
    original_engine = keyboard.suggestions_ui.suggestion_engine
    keyboard.suggestions_ui.suggestion_engine = SimpleNamespace(
        language="en",
        loaded=True,
        dictionary_config=None,
        pre_generation_running=True,
        pre_generate_status="running",
        pre_generate_progress=None,
    )
    ui.settings_dictionary_advanced_limits_button.emit("clicked")
    pump()
    assert ui.generation_limits_apply_button.get_sensitive() is False
    assert ui.generation_limits_warning_label.get_visible() is True
    assert "Cancel it in the Prediction tab" in (
        ui.generation_limits_warning_label.get_text()
    )
    ui._close_generation_limits_dialog()
    pump()
    keyboard.suggestions_ui.suggestion_engine = original_engine

    ui.settings_dictionary_advanced_limits_button.emit("clicked")
    pump()
    dialog = ui.generation_limits_dialog
    max_depth = ui.generation_limits_spins[
        ("generation_limits", "max_depth")
    ]
    max_depth.set_value(3)
    dialog.emit("response", GENERATION_LIMITS_RESET_RESPONSE)
    pump()
    assert ui.generation_limits_dialog is dialog
    assert max_depth.get_value() == 6

    max_depth.set_value(2)
    dialog.emit("response", Gtk.ResponseType.CANCEL)
    pump()
    assert ui.generation_limits_dialog is None
    assert ui._dictionary_config_for("en")["generation_limits"][
        "max_depth"
    ] == 6

    ui.settings_dialog.destroy()
    pump()


def test_dictionary_generate_button_starts_and_cancels_pre_generation(
    keyboard,
):
    from types import SimpleNamespace

    from viboard.dictionary.dictionaries import default_dictionary_config

    keyboard.settings_ui.open_settings_dialog()
    pump()
    ui = keyboard.settings_ui
    config = default_dictionary_config()
    config["generation"] = "pre_generate"
    keyboard.dictionary_settings["en"] = config
    events = []
    engine = SimpleNamespace(
        language="en",
        loaded=True,
        dictionary_path="/tmp/en.dic",
        words=["alma"],
        pre_generate_status="missing",
        pre_generate_error=None,
        pre_generate_from_cache=False,
        pre_generate_progress=None,
        affix_available=True,
        dictionary_config=config,
        generation_mode="pre_generate",
        load_error=None,
        pre_generation_running=False,
        start_pre_generation=lambda: events.append("start") or True,
        cancel_pre_generation=lambda: events.append("cancel") or True,
    )
    keyboard.suggestions_ui.suggestion_engine = engine

    ui.update_dictionary_controls()
    button = ui.settings_dictionary_generate_button
    assert button is not None
    assert button.get_visible() is True
    assert button.get_label() == "Generate"
    assert button.get_sensitive() is True

    ui.on_settings_dictionary_generate_clicked(button)
    assert events == ["start"]
    assert button.get_label() == "Generate"

    engine.pre_generation_running = True
    engine.pre_generate_status = "running"
    engine.pre_generate_progress = {
        "phase": "generate",
        "processed": 50,
        "total": 100,
        "fraction": 0.5,
        "words": 1200,
        "elapsed": 10.0,
        "eta": 10.0,
    }
    ui.update_dictionary_controls()

    assert ui._refresh_dictionary_progress("en", config) is True
    assert ui.settings_dictionary_progress_box.get_visible() is True
    assert ui.settings_dictionary_progress_bar.get_visible() is True
    assert ui.settings_dictionary_progress_label.get_visible() is True
    assert ui.settings_dictionary_progress_bar.get_fraction() == 0.5
    assert button.get_visible() is True
    assert button.get_label() == "Cancel"
    label = ui.settings_dictionary_progress_label.get_text()
    assert "50 / 100 stems" in label
    assert "1200 words" in label
    assert "10 s remaining" in label

    ui.on_settings_dictionary_generate_clicked(button)
    assert events == ["start", "cancel"]

    engine.pre_generation_running = False
    engine.pre_generate_status = "cancelled"
    ui.update_dictionary_controls()
    assert button.get_label() == "Generate"
    assert ui._refresh_dictionary_progress("en", config) is False

    engine.pre_generate_status = "failed"
    engine.pre_generate_error = "worker cannot start"
    ui.update_dictionary_controls()
    text = ui.settings_dictionary_status_label.get_text()
    assert "pre-generation failed: worker cannot start" in text
    assert "no cache" in text

    ui.settings_dialog.destroy()
    pump()


def test_settings_auto_hide_checkbox_toggles_the_setting(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    check = keyboard.settings_ui.settings_auto_hide_check
    assert check is not None
    assert check.get_active() is True

    check.set_active(False)
    pump()
    assert keyboard.auto_hide_enabled is False
    assert keyboard.config["settings"]["auto_hide_enabled"] is False

    keyboard.auto_hide_enabled = True
    keyboard.settings_ui.sync_display_controls()
    pump()
    assert check.get_active() is True

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_tray_icon_checkbox_controls_the_icon(keyboard, monkeypatch):
    from viboard.platform.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=True
    )
    calls = []
    monkeypatch.setattr(
        keyboard.tray, "create_tray_icon", lambda: calls.append("create")
    )
    monkeypatch.setattr(
        keyboard.tray, "clear_tray_icon", lambda warning=None: calls.append("clear")
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    tray_check = keyboard.settings_ui.settings_tray_icon_check
    start_minimized_check = keyboard.settings_ui.settings_start_minimized_check
    assert tray_check is not None
    assert tray_check.get_active() is True
    assert start_minimized_check is not None
    assert start_minimized_check.get_sensitive() is True

    tray_check.set_active(False)
    pump()
    assert keyboard.tray_icon_enabled is False
    assert calls == ["clear"]
    assert start_minimized_check.get_sensitive() is True

    tray_check.set_active(True)
    pump()
    assert keyboard.tray_icon_enabled is True
    assert calls == ["clear", "create"]
    assert start_minimized_check.get_sensitive() is True

    keyboard.tray.set_tray_icon_enabled(False)
    pump()
    assert tray_check.get_active() is False
    assert calls == ["clear", "create", "clear"]

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_layout_lock_checkbox_syncs_with_tray_state(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    check = keyboard.settings_ui.settings_layout_lock_check
    assert check is not None
    assert check.get_active() is False

    check.set_active(True)
    pump()
    assert keyboard.layout_lock is True

    keyboard.header_ui.set_layout_lock(False)
    pump()
    assert check.get_active() is False

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_opacity_scale_syncs_with_the_header(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    scale = keyboard.settings_ui.settings_opacity_scale
    assert scale is not None

    scale.set_value(0.55)
    pump()

    assert keyboard.header_ui.opacity_scale.get_value() == 0.55
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.appearance["floating_portrait"]["opacity"] == "0.55"

    keyboard.header_ui.opacity_scale.set_value(0.70)
    pump()

    assert scale.get_value() == 0.70
    assert keyboard.appearance["floating_portrait"]["opacity"] == "0.70"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_display_controls_stay_in_sync(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    altgr_check = keyboard.settings_ui.settings_altgr_values_check
    shifted_combo = keyboard.settings_ui.settings_shifted_values_combo
    assert altgr_check.get_active() is False
    assert shifted_combo.get_active_id() == "off"

    altgr_check.set_active(True)
    shifted_combo.set_active_id("non_letters")
    pump()
    assert keyboard.show_altgr_values is True
    assert keyboard.show_shifted_values == "non_letters"

    keyboard.grid_ui.set_show_altgr_values(False)
    keyboard.grid_ui.set_show_shifted_values("all")
    pump()
    assert altgr_check.get_active() is False
    assert shifted_combo.get_active_id() == "all"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_lockscreen_height_control(keyboard):
    from viboard.platform.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        lockscreen_overlay=True
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    spin = keyboard.settings_ui.settings_lockscreen_height
    assert spin is not None
    assert spin.get_value() == 370

    spin.set_value(450)
    pump()
    assert keyboard.lockscreen_height == 450

    keyboard.set_lockscreen_height(400)
    pump()
    assert spin.get_value() == 400

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_header_controls_are_wired(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    spins = settings_ui.settings_header_height_spins
    assert set(spins) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert spins["floating_portrait"].get_value() == 48
    assert spins["docked_portrait"].get_value() == 48

    spins["floating_portrait"].set_value(80)
    pump()
    assert header_ui.get_header_height("floating_portrait") == 80
    assert header_ui.get_header_height("docked_portrait") == 48

    spins["docked_portrait"].set_value(120)
    pump()
    assert header_ui.get_header_height("floating_portrait") == 80
    assert header_ui.get_header_height("docked_portrait") == 120

    header_ui.set_header_height("floating_portrait", 64)
    settings_ui.sync_header_controls()
    pump()
    assert spins["floating_portrait"].get_value() == 64

    checks = settings_ui.settings_header_show_close_checks
    assert set(checks) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert checks["floating_portrait"].get_active() is True
    assert checks["docked_portrait"].get_active() is True

    checks["floating_portrait"].set_active(False)
    pump()
    assert header_ui.get_header_show_close("floating_portrait") is False
    assert header_ui.header.get_show_close_button() is False
    assert header_ui.get_header_show_close("docked_portrait") is True

    header_ui.set_header_show_close("floating_portrait", True)
    settings_ui.sync_header_controls()
    pump()
    assert checks["floating_portrait"].get_active() is True

    right_list = settings_ui.settings_header_item_lists[
        ("floating_portrait", "right")
    ]
    right_list.select_row(right_list.get_children()[0])
    pump()
    width_spin = settings_ui.settings_header_option_controls[
        ("floating_portrait", "width")
    ]
    assert isinstance(width_spin, Gtk.SpinButton)
    width_spin.set_value(160)
    pump()
    assert header_ui.get_header_items("floating_portrait", "right")[0]["options"] == {
        "width": 160
    }
    assert header_ui.opacity_control.get_property("width-request") == 160

    show_icon_check = settings_ui.settings_header_option_controls[
        ("floating_portrait", "show_icon")
    ]
    assert isinstance(show_icon_check, Gtk.CheckButton)
    show_icon_check.set_active(False)
    pump()
    assert header_ui.opacity_icon.get_visible() is False
    assert header_ui.get_header_items("floating_portrait", "right")[0]["options"] == {
        "width": 160,
        "show_icon": False,
    }

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_height_spins == {}
    assert settings_ui.settings_header_show_close_checks == {}
    assert settings_ui.settings_header_enabled_checks == {}
    assert settings_ui.settings_header_mode_stack is None
    assert settings_ui.settings_header_mode_switcher is None


def test_settings_header_enabled_checkbox_per_mode(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    checks = settings_ui.settings_header_enabled_checks
    assert set(checks) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert checks["floating_portrait"].get_active() is True
    assert checks["docked_portrait"].get_active() is True

    checks["floating_portrait"].set_active(False)
    pump()

    assert header_ui.get_header_enabled("floating_portrait") is False
    collapsed = keyboard.get_titlebar()
    assert collapsed is not None
    assert collapsed is not header_ui.header
    assert collapsed.get_name() == "collapsed-titlebar"
    assert header_ui.get_header_enabled("docked_portrait") is True
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "enabled"
        ]
        is False
    )

    header_ui.set_header_enabled("floating_portrait", True)
    settings_ui.sync_header_controls()
    pump()
    assert checks["floating_portrait"].get_active() is True

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_enabled_checks == {}


def test_settings_header_mode_stack_follows_the_active_mode(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    stack = keyboard.settings_ui.settings_header_mode_stack
    switcher = keyboard.settings_ui.settings_header_mode_switcher
    assert stack is not None
    assert switcher is not None
    assert switcher.get_stack() is stack
    assert len(stack.get_children()) == 6
    assert stack.get_visible_child_name() == "floating_portrait"

    stack.set_visible_child_name("docked_portrait")
    pump()
    assert stack.get_visible_child_name() == "docked_portrait"

    keyboard.settings_ui.settings_dialog.destroy()
    pump()

    keyboard.window_mode = "dock_bottom"
    keyboard.settings_ui.open_settings_dialog()
    pump()
    assert (
        keyboard.settings_ui.settings_header_mode_stack.get_visible_child_name()
        == "docked_portrait"
    )

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def _header_add_menu_labels(button):
    labels = []
    for item in button.get_popup().get_children():
        if isinstance(item, Gtk.SeparatorMenuItem):
            continue
        if isinstance(item, Gtk.MenuItem):
            labels.append((item.get_label(), item))
    return labels


def test_settings_header_editor_lists_and_edits_items(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    lists = settings_ui.settings_header_item_lists
    assert set(lists) == {
        (mode, section)
        for mode in (
            "floating_portrait",
            "floating_landscape",
            "docked_portrait",
            "docked_landscape",
            "lockscreen_portrait",
            "lockscreen_landscape",
        )
        for section in ("left", "right")
    }
    assert len(lists[("floating_portrait", "left")].get_children()) == 4
    assert len(lists[("floating_portrait", "right")].get_children()) == 2
    assert len(lists[("docked_portrait", "left")].get_children()) == 4

    add_button = settings_ui.settings_header_add_buttons[
        ("floating_portrait", "right")
    ]
    menu_items = dict(_header_add_menu_labels(add_button))

    assert "Title" not in menu_items
    assert "Separator" in menu_items
    assert "Spacer" in menu_items
    assert menu_items["Layout lock"].get_sensitive() is False
    assert menu_items["Separator"].get_sensitive() is True

    menu_items["Separator"].activate()
    pump()
    right = header_ui.get_header_items("floating_portrait", "right")
    assert [item["id"] for item in right] == ["opacity", "menu", "separator"]
    assert (
        len(
            settings_ui.settings_header_item_lists[
                ("floating_portrait", "right")
            ].get_children()
        )
        == 3
    )

    settings_ui.on_settings_header_item_up(None, "floating_portrait", "right", 2)
    assert [
        item["id"] for item in header_ui.get_header_items(
            "floating_portrait", "right"
        )
    ] == ["opacity", "separator", "menu"]

    settings_ui.on_settings_header_item_move_side(
        None, "floating_portrait", "right", 1
    )
    assert "separator" in [
        item["id"] for item in header_ui.get_header_items(
            "floating_portrait", "left"
        )
    ]
    assert "separator" not in [
        item["id"] for item in header_ui.get_header_items(
            "floating_portrait", "right"
        )
    ]

    left_index = [
        item["id"] for item in header_ui.get_header_items("floating_portrait", "left")
    ].index("separator")
    settings_ui.on_settings_header_item_remove(
        None, "floating_portrait", "left", left_index
    )
    assert "separator" not in [
        item["id"] for item in header_ui.get_header_items(
            "floating_portrait", "left"
        )
    ]

    assert [
        item["id"] for item in header_ui.get_header_items("docked_portrait", "right")
    ] == ["opacity", "menu"]

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_item_lists == {}
    assert settings_ui.settings_header_add_buttons == {}
    assert settings_ui.settings_header_options_boxes == {}
    assert settings_ui.settings_header_option_controls == {}


def test_settings_appearance_tab_has_mode_stack(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    stack = settings_ui.settings_appearance_mode_stack
    switcher = settings_ui.settings_appearance_mode_switcher
    assert stack is not None
    assert switcher is not None
    assert switcher.get_stack() is stack
    assert len(stack.get_children()) == 6
    assert stack.get_visible_child_name() == "floating_portrait"
    switcher_buttons = switcher.get_children()

    def button_texts(button):
        texts = []
        if isinstance(button, Gtk.Label):
            texts.append(button.get_text())
        if isinstance(button, Gtk.Container):
            for child in button.get_children():
                texts.extend(button_texts(child))
        return texts

    assert [
        button_texts(button)[0] for button in switcher_buttons
    ] == [
        "Floating ▯",
        "Floating ▭",
        "Docked ▯",
        "Docked ▭",
        "Lock screen ▯",
        "Lock screen ▭",
    ]
    assert [button.get_tooltip_text() for button in switcher_buttons] == [
        "Floating · Portrait",
        "Floating · Landscape",
        "Docked · Portrait",
        "Docked · Landscape",
        "Lock screen · Portrait",
        "Lock screen · Landscape",
    ]
    assert set(settings_ui.appearance_theme_combos) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert set(settings_ui.appearance_opacity_adjustments) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert set(settings_ui.appearance_opacity_scales) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert set(settings_ui.appearance_altgr_checks) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert set(settings_ui.appearance_shifted_combos) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert set(settings_ui.appearance_font_buttons) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert set(settings_ui.appearance_font_reset_buttons) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.appearance_theme_combos == {}
    assert settings_ui.appearance_opacity_adjustments == {}
    assert settings_ui.appearance_opacity_scales == {}
    assert settings_ui.appearance_altgr_checks == {}
    assert settings_ui.appearance_shifted_combos == {}
    assert settings_ui.appearance_font_buttons == {}
    assert settings_ui.appearance_font_reset_buttons == {}
    assert settings_ui.settings_appearance_mode_stack is None
    assert settings_ui.settings_appearance_mode_switcher is None


def test_settings_appearance_stack_opens_active_mode(keyboard):
    settings_ui = keyboard.settings_ui
    keyboard.layouts.current_orientation = "landscape"
    settings_ui.open_settings_dialog()
    pump()

    assert (
        settings_ui.settings_appearance_mode_stack.get_visible_child_name()
        == "floating_landscape"
    )
    assert (
        settings_ui.settings_header_mode_stack.get_visible_child_name()
        == "floating_landscape"
    )

    settings_ui.settings_dialog.destroy()
    pump()

    keyboard.layouts.current_orientation = "portrait"
    keyboard.window_mode = "dock_bottom"
    settings_ui.open_settings_dialog()
    pump()

    assert (
        settings_ui.settings_appearance_mode_stack.get_visible_child_name()
        == "docked_portrait"
    )
    assert (
        settings_ui.settings_header_mode_stack.get_visible_child_name()
        == "docked_portrait"
    )

    settings_ui.settings_dialog.destroy()
    pump()


def _select_combo_label(combo, label):
    model = combo.get_model()
    for index in range(len(model)):
        if model[index][0] == label:
            combo.set_active(index)
            return
    raise AssertionError(f"Missing combo item {label!r}")


def test_settings_appearance_controls_edit_modes_independently(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    _select_combo_label(
        settings_ui.appearance_theme_combos["docked_portrait"], "Black"
    )
    pump()

    assert keyboard.theme_id == "onboard"
    assert keyboard.appearance["docked_portrait"]["theme"] == "black"
    assert keyboard.appearance["floating_portrait"]["theme"] == "onboard"

    settings_ui.appearance_opacity_adjustments["docked_portrait"].set_value(0.40)
    pump()
    assert keyboard.theme.opacity == "0.90"
    assert keyboard.appearance["docked_portrait"]["opacity"] == "0.40"
    assert settings_ui.appearance_opacity_adjustments[
        "floating_portrait"
    ].get_value() == pytest.approx(0.90)

    settings_ui.appearance_altgr_checks["docked_portrait"].set_active(True)
    pump()
    assert keyboard.show_altgr_values is False
    assert keyboard.appearance["docked_portrait"]["show_altgr_values"] is True

    settings_ui.appearance_shifted_combos["docked_portrait"].set_active_id(
        "non_letters"
    )
    pump()
    assert keyboard.show_shifted_values == "off"
    assert keyboard.appearance["docked_portrait"]["show_shifted_values"] == (
        "non_letters"
    )

    _select_combo_label(
        settings_ui.appearance_theme_combos["floating_portrait"], "Red"
    )
    pump()
    assert keyboard.theme_id == "red"
    assert keyboard.header_ui.theme_selector.get_label() == "Red"

    settings_ui.appearance_opacity_adjustments["floating_portrait"].set_value(0.55)
    pump()
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.header_ui.opacity_adjustment.get_value() == pytest.approx(
        0.55
    )

    settings_ui.appearance_altgr_checks["floating_portrait"].set_active(True)
    pump()
    assert keyboard.show_altgr_values is True

    settings_ui.appearance_shifted_combos["floating_portrait"].set_active_id("all")
    pump()
    assert keyboard.show_shifted_values == "all"

    floating_button = settings_ui.appearance_font_buttons["floating_portrait"]
    docked_button = settings_ui.appearance_font_buttons["docked_portrait"]
    floating_reset = settings_ui.appearance_font_reset_buttons["floating_portrait"]
    default_family = settings_ui._font_family_from_button(floating_button)

    floating_button.set_font("DejaVu Serif")
    floating_button.emit("font-set")
    pump()
    assert keyboard.key_font_family == "DejaVu Serif"
    assert keyboard.appearance["floating_portrait"]["key_font_family"] == "DejaVu Serif"
    assert keyboard.appearance["docked_portrait"]["key_font_family"] == ""
    assert (
        settings_ui._font_family_from_button(floating_button)
        == "DejaVu Serif"
    )

    docked_button.set_font("DejaVu Sans Mono")
    docked_button.emit("font-set")
    pump()
    assert keyboard.key_font_family == "DejaVu Serif"
    assert keyboard.appearance["docked_portrait"]["key_font_family"] == (
        "DejaVu Sans Mono"
    )
    assert keyboard.appearance["floating_portrait"]["key_font_family"] == "DejaVu Serif"

    floating_reset.clicked()
    pump()
    assert keyboard.key_font_family == ""
    assert keyboard.appearance["floating_portrait"]["key_font_family"] == ""
    assert (
        settings_ui._font_family_from_button(floating_button)
        == default_family
    )

    settings_ui.settings_dialog.destroy()
    pump()


def test_settings_gnome_indicator_toggle_requires_extension_support(
    keyboard, monkeypatch
):
    from viboard.platform.desktop import DesktopCapabilities

    calls = []
    monkeypatch.setattr(
        keyboard.desktop,
        "set_shell_indicator_visible",
        lambda visible: calls.append(visible),
        raising=False,
    )
    keyboard.desktop.capabilities = DesktopCapabilities(
        shell_indicator=False
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    check = keyboard.settings_ui.settings_gnome_indicator_check
    assert check is not None
    assert check.get_active() is True
    assert check.get_sensitive() is False

    keyboard.settings_ui.settings_dialog.destroy()
    pump()

    keyboard.desktop.capabilities = DesktopCapabilities(
        shell_indicator=True
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()
    check = keyboard.settings_ui.settings_gnome_indicator_check
    assert check.get_sensitive() is True
    assert "Requires the Viboard GNOME Shell Integration" in (
        check.get_tooltip_text()
    )

    check.set_active(False)
    pump()
    assert keyboard.gnome_indicator_enabled is False
    assert calls == [False]
    assert (
        keyboard.config["settings"]["gnome_indicator_enabled"] is False
    )

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_support_status_shows_backend_state(keyboard):
    from viboard.platform.desktop import DesktopCapabilities, DesktopSupportStatus

    keyboard.desktop.capabilities = DesktopCapabilities(
        support_install=True, support_export=True
    )
    keyboard.desktop.get_support_status = lambda: DesktopSupportStatus(
        "active",
        "GNOME Shell extension v1 is active",
        "GNOME Shell integration is connected.",
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    button = keyboard.settings_ui.support_button
    assert button.get_label() == "Install / Repair Desktop Support"
    assert button.get_sensitive() is True
    status_label = keyboard.settings_ui.support_status_label
    assert "GNOME Shell extension v1 is active" in status_label.get_text()
    assert "connected" in status_label.get_text()

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_sandbox_window_rule_button_exports_rule(
    keyboard, monkeypatch, tmp_path
):
    from viboard.platform import desktop_kde
    from viboard.platform.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        support_export=True
    )
    exported = []
    monkeypatch.setattr(
        keyboard.desktop,
        "export_support_script",
        lambda path: exported.append(path) or desktop_kde.export_kwin_rule(path),
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    button = keyboard.settings_ui.support_button
    assert button.get_label() == "Export Desktop Support…"
    assert button.get_sensitive() is True

    target = tmp_path / "viboard.kwinrule"
    opened_help = []
    monkeypatch.setattr(
        keyboard.settings_ui,
        "choose_support_export_path",
        lambda: str(target),
    )
    monkeypatch.setattr(
        keyboard.settings_ui,
        "show_support_export_help",
        lambda path: opened_help.append(path),
    )

    button.clicked()
    pump()

    assert exported == [str(target)]
    assert opened_help == [str(target)]
    assert target.exists()

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_auto_visibility_master_controls_the_group(
    keyboard, monkeypatch
):
    from viboard.platform.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=True
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    master = keyboard.settings_ui.settings_auto_visibility_check
    show = keyboard.settings_ui.settings_auto_show_check
    hide = keyboard.settings_ui.settings_auto_hide_check
    assert master is not None
    assert master.get_active() is True
    assert show.get_sensitive() is True
    assert hide.get_sensitive() is True

    master.set_active(False)
    pump()

    assert keyboard.auto_visibility_enabled is False
    assert keyboard.config["settings"]["auto_visibility_enabled"] is False
    assert show.get_sensitive() is False
    assert hide.get_sensitive() is False

    keyboard.auto_visibility_enabled = True
    keyboard.settings_ui.sync_display_controls()
    pump()

    assert master.get_active() is True
    assert show.get_sensitive() is True
    assert hide.get_sensitive() is True

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_settings_header_title_controls(keyboard):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    checks = settings_ui.settings_header_title_checks
    entries = settings_ui.settings_header_title_entries
    assert set(checks) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert set(entries) == {
        "floating_portrait",
        "floating_landscape",
        "docked_portrait",
        "docked_landscape",
        "lockscreen_portrait",
        "lockscreen_landscape",
    }
    assert checks["floating_portrait"].get_active() is True
    assert checks["docked_portrait"].get_active() is True
    assert entries["floating_portrait"].get_text() == ""
    assert entries["docked_portrait"].get_text() == ""

    checks["floating_portrait"].set_active(False)
    pump()
    assert header_ui.get_header_title_visible("floating_portrait") is False
    assert header_ui.header.get_custom_title() is header_ui.empty_title_label
    assert keyboard.get_title() == "Viboard"
    assert header_ui.get_header_title_visible("docked_portrait") is True
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "center"
        ][0]["options"]["show"]
        is False
    )

    entries["floating_portrait"].set_text("Home keys")
    pump()
    assert header_ui.get_header_title_text("floating_portrait") == "Home keys"
    assert header_ui.header.get_custom_title() is header_ui.empty_title_label
    assert keyboard.get_title() == "Viboard"
    assert (
        keyboard.config["settings"]["appearance"]["floating_portrait"]["header"][
            "center"
        ][0]["options"]["text"]
        == "Home keys"
    )

    checks["floating_portrait"].set_active(True)
    pump()
    assert header_ui.get_header_title_visible("floating_portrait") is True
    assert header_ui.header.get_custom_title() is header_ui.title_label
    assert header_ui.title_label.get_text() == "Home keys"

    header_ui.set_header_title_text("floating_portrait", "Outside")
    settings_ui.sync_header_controls()
    pump()
    assert entries["floating_portrait"].get_text() == "Outside"
    header_ui.set_header_title_visible("floating_portrait", False)
    settings_ui.sync_header_controls()
    pump()
    assert checks["floating_portrait"].get_active() is False

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.settings_header_title_checks == {}
    assert settings_ui.settings_header_title_entries == {}


def test_settings_auto_visibility_explains_why_focus_reporting_is_unavailable(
    keyboard,
):
    from viboard.platform.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities(
        focus_reporting=False
    )
    keyboard.settings_ui.open_settings_dialog()
    pump()

    group = keyboard.settings_ui.settings_auto_visibility_group
    master = keyboard.settings_ui.settings_auto_visibility_check
    show = keyboard.settings_ui.settings_auto_show_check
    hide = keyboard.settings_ui.settings_auto_hide_check
    assert master.get_sensitive() is False
    assert show.get_sensitive() is False
    assert hide.get_sensitive() is False

    for widget in (group, master, show, hide):
        tooltip = widget.get_tooltip_text()
        assert tooltip is not None
        assert "does not report text input focus changes" in tooltip
        assert "KDE Plasma" in tooltip
        assert "manual show/hide still works" in tooltip

    keyboard.settings_ui.settings_dialog.destroy()
    pump()

def test_settings_disabled_controls_explain_unavailability(keyboard):
    from viboard.platform.desktop import DesktopCapabilities

    keyboard.desktop.capabilities = DesktopCapabilities()
    keyboard.panel_mode.panel_backend = type(
        "UnavailablePanelBackend",
        (),
        {"available": False, "reason": "test"},
    )()
    keyboard.settings_ui.open_settings_dialog()
    pump()

    settings_ui = keyboard.settings_ui
    visual_feedback = settings_ui.settings_visual_feedback_check
    assert visual_feedback.get_sensitive() is False
    tooltip = visual_feedback.get_tooltip_text()
    assert "Touch Typing is disabled" in tooltip
    assert "Enable Touch Typing" in tooltip

    lockscreen_height = settings_ui.settings_lockscreen_height
    assert lockscreen_height.get_sensitive() is False
    tooltip = lockscreen_height.get_tooltip_text()
    assert "does not support the lock-screen overlay" in tooltip
    assert "KDE Plasma Wayland" in tooltip

    support_button = settings_ui.support_button
    assert support_button.get_sensitive() is False
    tooltip = support_button.get_tooltip_text()
    assert "Desktop support actions are unavailable" in tooltip
    assert "KDE Plasma" in tooltip
    assert "GNOME Shell extension" in tooltip

    placement = settings_ui.settings_window_mode_combo
    tooltip = placement.get_tooltip_text()
    assert "Docked mode is unavailable" in tooltip
    assert "window will stay floating" in tooltip

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_gesture_algorithm_combo_lists_algorithms_and_follows_touch_typing(
    keyboard,
):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    combo = keyboard.settings_ui.settings_gesture_algorithm_combo
    assert combo is not None
    assert combo.get_active_id() == "shape-match"
    assert combo.get_sensitive() is False
    assert "Enable Touch Typing" in combo.get_tooltip_text()

    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.input.gesture_enabled = True
    keyboard.settings_ui.sync_gesture_controls()
    pump()

    assert combo.get_sensitive() is True
    assert "Shape Match" not in combo.get_tooltip_text()
    assert "template" in combo.get_tooltip_text().lower()

    combo.set_active_id("contour-match")
    pump()
    assert keyboard.input.gesture_algorithm_id == "contour-match"
    assert (
        keyboard.config["settings"]["gesture_algorithm"]
        == "contour-match"
    )

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_visual_feedback_tooltip_restores_when_touch_typing_enabled(keyboard):
    keyboard.settings_ui.open_settings_dialog()
    pump()

    visual_feedback = keyboard.settings_ui.settings_visual_feedback_check
    assert "Touch Typing is disabled" in visual_feedback.get_tooltip_text()

    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.input.gesture_enabled = True
    keyboard.settings_ui.sync_visual_feedback_controls()
    pump()

    assert visual_feedback.get_sensitive() is True
    assert "Requires Touch Typing" in visual_feedback.get_tooltip_text()
    assert "Touch Typing is disabled" not in visual_feedback.get_tooltip_text()

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


def test_touch_typing_requires_text_prediction(keyboard):
    keyboard.suggestions_ui.text_prediction_enabled = True
    keyboard.input.gesture_enabled = True
    keyboard.input.gesture_visual_feedback_enabled = True
    keyboard.settings_ui.open_settings_dialog()
    pump()

    ui = keyboard.settings_ui
    prediction_check = ui.settings_prediction_check
    gesture_check = ui.settings_gesture_check
    visual_feedback = ui.settings_visual_feedback_check
    algorithm_combo = ui.settings_gesture_algorithm_combo

    assert prediction_check.get_active() is True
    assert gesture_check.get_sensitive() is True
    assert gesture_check.get_active() is True
    assert visual_feedback.get_sensitive() is True
    assert algorithm_combo.get_sensitive() is True

    prediction_check.set_active(False)
    pump()

    assert keyboard.suggestions_ui.text_prediction_enabled is False
    assert keyboard.input.gesture_enabled is False
    assert gesture_check.get_sensitive() is False
    assert gesture_check.get_active() is False
    assert "Enable Text Prediction" in gesture_check.get_tooltip_text()
    assert visual_feedback.get_sensitive() is False
    assert algorithm_combo.get_sensitive() is False
    assert keyboard.suggestions_ui._needs_dictionary() is False
    assert (
        keyboard.suggestions_ui.suggestion_revealer.get_reveal_child()
        is False
    )

    prediction_check.set_active(True)
    pump()

    assert keyboard.suggestions_ui.text_prediction_enabled is True
    assert gesture_check.get_sensitive() is True
    assert gesture_check.get_active() is False
    assert keyboard.input.gesture_enabled is False
    assert keyboard.input.gesture_visual_feedback_enabled is True
    assert visual_feedback.get_active() is True
    assert visual_feedback.get_sensitive() is False

    keyboard.input.gesture_enabled = True
    ui.sync_gesture_controls()
    ui.sync_visual_feedback_controls()
    pump()
    assert visual_feedback.get_active() is True
    assert visual_feedback.get_sensitive() is True

    keyboard.settings_ui.settings_dialog.destroy()
    pump()


PROFILE_IDS = {
    "floating_portrait",
    "floating_landscape",
    "docked_portrait",
    "docked_landscape",
    "lockscreen_portrait",
    "lockscreen_landscape",
}


def test_settings_copy_controls_follow_the_selected_profile(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    appearance_combo = settings_ui.appearance_copy_combo
    appearance_button = settings_ui.appearance_copy_button
    header_combo = settings_ui.header_copy_combo
    header_button = settings_ui.header_copy_button
    assert appearance_combo is not None
    assert appearance_button is not None
    assert header_combo is not None
    assert header_button is not None

    def combo_ids(combo):
        original = combo.get_active_id()
        ids = set()
        for index in range(len(combo.get_model())):
            combo.set_active(index)
            ids.add(combo.get_active_id())
        combo.set_active_id(original)
        return ids

    assert combo_ids(appearance_combo) == PROFILE_IDS - {"floating_portrait"}
    assert combo_ids(header_combo) == PROFILE_IDS - {"floating_portrait"}
    assert appearance_button.get_sensitive()
    assert header_button.get_sensitive()

    settings_ui.settings_appearance_mode_stack.set_visible_child_name(
        "lockscreen_portrait"
    )
    pump()
    assert combo_ids(appearance_combo) == PROFILE_IDS - {"lockscreen_portrait"}
    assert combo_ids(header_combo) == PROFILE_IDS - {"lockscreen_portrait"}
    assert (
        settings_ui.settings_header_mode_stack.get_visible_child_name()
        == "lockscreen_portrait"
    )

    settings_ui.settings_header_mode_stack.set_visible_child_name(
        "lockscreen_landscape"
    )
    pump()
    assert combo_ids(appearance_combo) == PROFILE_IDS - {"lockscreen_landscape"}
    assert combo_ids(header_combo) == PROFILE_IDS - {"lockscreen_landscape"}
    assert (
        settings_ui.settings_appearance_mode_stack.get_visible_child_name()
        == "lockscreen_landscape"
    )

    settings_ui.settings_dialog.destroy()
    pump()
    assert settings_ui.appearance_copy_combo is None
    assert settings_ui.appearance_copy_button is None
    assert settings_ui.header_copy_combo is None
    assert settings_ui.header_copy_button is None


def test_settings_copy_buttons_copy_appearance_and_header_separately(
    keyboard, monkeypatch
):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    appearance_ui = keyboard.appearance_ui
    target = "docked_portrait"
    source = "floating_landscape"
    settings_ui.open_settings_dialog()
    pump()

    calls = []

    def allow(label, kind):
        calls.append((label, kind))
        return True

    monkeypatch.setattr(settings_ui, "confirm_profile_copy", allow)
    settings_ui.settings_appearance_mode_stack.set_visible_child_name(target)
    pump()

    appearance_ui.set_opacity(source, 0.40)
    appearance_ui.set_show_altgr_values(source, True)
    header_ui.set_header_height(target, 88)
    header_ui.set_header_show_close(target, False)

    appearance_combo = settings_ui.appearance_copy_combo
    appearance_combo.set_active_id(source)
    settings_ui.appearance_copy_button.emit("clicked")
    pump()

    assert calls[-1] == ("Docked · Portrait", "appearance")
    assert keyboard.appearance[target]["opacity"] == "0.40"
    assert keyboard.appearance[target]["show_altgr_values"] is True
    assert keyboard.appearance[target]["header"]["height"] == 88
    assert keyboard.appearance[target]["header"]["show_close"] is False
    assert appearance_ui.get_mode(target)["opacity"] == "0.40"

    header_ui.set_header_height(source, 80)
    header_ui.set_header_title_text(source, "Landscape header")
    settings_ui.settings_header_mode_stack.set_visible_child_name(target)
    pump()
    header_combo = settings_ui.header_copy_combo
    header_combo.set_active_id(source)
    settings_ui.header_copy_button.emit("clicked")
    pump()

    assert calls[-1] == ("Docked · Portrait", "header")
    assert keyboard.appearance[target]["header"]["height"] == 80
    assert header_ui.get_header_title_text(target) == "Landscape header"
    # Header copy leaves the previously copied appearance untouched.
    assert keyboard.appearance[target]["opacity"] == "0.40"
    assert keyboard.appearance[target]["show_altgr_values"] is True
    # The edited header page shows the copied values immediately.
    assert settings_ui.settings_header_height_spins[target].get_value() == 80
    assert (
        settings_ui.settings_header_title_entries[target].get_text()
        == "Landscape header"
    )

    header_ui.set_header_height(source, 96)
    header_combo.set_active_id(source)
    monkeypatch.setattr(
        settings_ui, "confirm_profile_copy", lambda label, kind: False
    )
    settings_ui.header_copy_button.emit("clicked")
    pump()
    assert keyboard.appearance[target]["header"]["height"] == 80

    settings_ui.settings_dialog.destroy()
    pump()


def test_settings_profile_switch_previews_profile_and_restores(keyboard):
    settings_ui = keyboard.settings_ui
    appearance_ui = keyboard.appearance_ui
    keyboard.hide()
    pump()
    settings_ui.open_settings_dialog()
    pump()

    appearance_ui.set_opacity("lockscreen_portrait", 0.55)
    appearance_ui.set_show_altgr_values("lockscreen_portrait", True)
    settings_ui.settings_appearance_mode_stack.set_visible_child_name(
        "lockscreen_portrait"
    )
    pump()

    assert keyboard.get_visible() is True
    assert keyboard.window_mode == "dock_bottom"
    assert appearance_ui.active_mode() == "lockscreen_portrait"
    assert keyboard.theme.opacity == "0.55"
    assert keyboard.show_altgr_values is True
    assert keyboard.appearance_profile_override == "lockscreen_portrait"
    assert settings_ui.appearance_preview_revealer.get_reveal_child() is True
    assert settings_ui.header_preview_revealer.get_reveal_child() is True
    assert "Previewing: Lock screen · Portrait" in (
        settings_ui.appearance_preview_label.get_text()
    )
    assert "Previewing: Lock screen · Portrait" in (
        settings_ui.header_preview_label.get_text()
    )
    assert "Preview: Lock screen · Portrait" in (
        settings_ui.settings_dialog.get_title()
    )

    # Switching the other tab's selector follows automatically.
    settings_ui.settings_header_mode_stack.set_visible_child_name(
        "floating_landscape"
    )
    pump()
    assert (
        settings_ui.settings_appearance_mode_stack.get_visible_child_name()
        == "floating_landscape"
    )
    assert keyboard.window_mode == "floating"
    assert appearance_ui.active_mode() == "floating_landscape"
    assert keyboard.appearance_profile_override == "floating_landscape"

    # Selecting the automatic profile ends preview without closing dialog.
    settings_ui.settings_appearance_mode_stack.set_visible_child_name(
        "floating_portrait"
    )
    pump()
    assert keyboard.window_mode == "floating"
    assert appearance_ui.active_mode() == "floating_portrait"
    assert keyboard.appearance_profile_override is None
    assert settings_ui.appearance_preview_revealer.get_reveal_child() is False
    assert settings_ui.header_preview_revealer.get_reveal_child() is False
    assert settings_ui.settings_dialog.get_title() == "Options for Viboard"

    # The return button in the preview bar restores the current profile too.
    settings_ui.settings_appearance_mode_stack.set_visible_child_name(
        "lockscreen_portrait"
    )
    pump()

    def button_labels(widget):
        labels = []
        if isinstance(widget, Gtk.Button):
            labels.append(widget.get_label())
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                labels.extend(button_labels(child))
        return labels

    assert "Return to current profile" in button_labels(
        settings_ui.appearance_preview_bar
    )
    assert "Return to current profile" in button_labels(
        settings_ui.header_preview_bar
    )
    settings_ui.appearance_preview_bar.emit(
        "response",
        settings_ui.PROFILE_PREVIEW_RETURN_RESPONSE,
    )
    pump()

    assert keyboard.window_mode == "floating"
    assert appearance_ui.active_mode() == "floating_portrait"
    assert keyboard.appearance_profile_override is None
    assert (
        settings_ui.settings_appearance_mode_stack.get_visible_child_name()
        == "floating_portrait"
    )
    assert (
        settings_ui.settings_header_mode_stack.get_visible_child_name()
        == "floating_portrait"
    )
    assert settings_ui.appearance_preview_revealer.get_reveal_child() is False
    assert settings_ui.header_preview_revealer.get_reveal_child() is False
    assert settings_ui.settings_dialog.get_title() == "Options for Viboard"

    settings_ui.settings_dialog.destroy()
    pump()


def test_settings_lockscreen_pages_edit_opacity_and_block_forbidden_items(
    keyboard,
):
    settings_ui = keyboard.settings_ui
    header_ui = keyboard.header_ui
    settings_ui.open_settings_dialog()
    pump()

    target = "lockscreen_portrait"
    settings_ui.settings_appearance_mode_stack.set_visible_child_name(target)
    pump()
    adjustment = settings_ui.appearance_opacity_adjustments[target]
    assert adjustment.get_value() == pytest.approx(1.00)
    adjustment.set_value(0.45)
    pump()
    assert keyboard.appearance[target]["opacity"] == "0.45"
    # The lockscreen profile is now being previewed live.
    assert keyboard.theme.opacity == "0.45"

    settings_ui.settings_header_mode_stack.set_visible_child_name(target)
    pump()
    add_button = settings_ui.settings_header_add_buttons[(target, "left")]
    menu_items = dict(_header_add_menu_labels(add_button))
    assert menu_items["Menu"].get_sensitive() is False
    assert menu_items["Automatic visibility"].get_sensitive() is False
    assert menu_items["Dock to bottom"].get_sensitive() is False
    assert menu_items["Dock to top"].get_sensitive() is False
    assert menu_items["Theme selector"].get_sensitive() is True
    assert menu_items["Separator"].get_sensitive() is True

    menu_items["Theme selector"].activate()
    pump()
    assert "theme_selector" in [
        item["id"] for item in header_ui.get_header_items(target, "left")
    ]
    assert not header_ui.add_header_item(target, "left", "menu")
    assert not header_ui.add_header_item(target, "left", "auto_visibility")

    settings_ui.settings_dialog.destroy()
    pump()
    assert keyboard.window_mode == "floating"
    assert keyboard.theme.opacity == "0.90"


def test_settings_profile_switch_switches_window_mode_and_keeps_state(
    keyboard, monkeypatch
):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    calls = {}

    class FakeApplication:
        def rebuild_normal_window(self, **kwargs):
            calls.update(kwargs)

    monkeypatch.setattr(keyboard, "get_application", lambda: FakeApplication())
    settings_ui.settings_appearance_mode_stack.set_visible_child_name(
        "docked_landscape"
    )
    pump()

    assert keyboard.window_mode == "dock_bottom"
    assert keyboard.appearance_profile_override == "docked_landscape"
    assert calls["profile_override"] == "docked_landscape"
    assert calls["force_show"] is True
    assert "dialog_state" not in calls
    # The Settings dialog is application-owned and survives the rebuild.
    assert settings_ui.settings_dialog is not None
    assert settings_ui.settings_dialog.get_transient_for() is None


def test_preview_is_discarded_on_settings_close_and_keyboard_hide(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()
    assert keyboard.window_mode == "floating"

    settings_ui.settings_appearance_mode_stack.set_visible_child_name(
        "lockscreen_portrait"
    )
    pump()
    assert keyboard.window_mode == "dock_bottom"
    assert keyboard.appearance_profile_override == "lockscreen_portrait"

    settings_ui.settings_dialog.destroy()
    pump()

    assert keyboard.window_mode == "floating"
    assert keyboard.appearance_profile_override is None
    assert keyboard.appearance_preview_original_mode is None

    keyboard.appearance_ui.preview_profile("lockscreen_portrait")
    pump()
    assert keyboard.get_visible() is True
    assert keyboard.window_mode == "dock_bottom"
    assert keyboard.appearance_profile_override == "lockscreen_portrait"

    keyboard.hide()
    pump()

    assert keyboard.get_visible() is False
    assert keyboard.window_mode == "floating"
    assert keyboard.appearance_profile_override is None
    assert keyboard.appearance_preview_original_mode is None


def test_destroy_cancels_pending_preview_cleanup(make_keyboard, monkeypatch):
    keyboard = make_keyboard()
    keyboard.appearance_ui.preview_profile("lockscreen_portrait")
    pump()
    calls = []
    monkeypatch.setattr(
        keyboard.appearance_ui,
        "end_preview",
        lambda *args, **kwargs: calls.append((args, kwargs)) or True,
    )

    keyboard.hide()
    keyboard.destroy()
    pump()

    assert calls == []


def test_settings_lockscreen_header_and_close_controls_are_locked(
    keyboard,
):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()

    for target in ("lockscreen_portrait", "lockscreen_landscape"):
        enabled = settings_ui.settings_header_enabled_checks[target]
        close = settings_ui.settings_header_show_close_checks[target]
        assert enabled.get_active() is True
        assert enabled.get_sensitive() is False
        assert "cannot be disabled" in enabled.get_tooltip_text()
        assert close.get_active() is True
        assert close.get_sensitive() is False
        assert "cannot be hidden" in close.get_tooltip_text()

    target = "lockscreen_portrait"
    enabled = settings_ui.settings_header_enabled_checks[target]
    close = settings_ui.settings_header_show_close_checks[target]
    enabled.set_active(False)
    close.set_active(False)
    pump()
    assert keyboard.header_ui.get_header_enabled(target) is True
    assert keyboard.header_ui.get_header_show_close(target) is True
    assert enabled.get_active() is True
    assert close.get_active() is True

    settings_ui.settings_dialog.destroy()
    pump()


def test_settings_dialog_is_independent_top_level_and_rebindable(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()
    dialog = settings_ui.settings_dialog
    assert dialog is not None
    assert dialog.get_transient_for() is None

    # A replacement keyboard window shares the same Settings controller.
    replacement = keyboard.__class__(
        role="normal",
        keyboard_settings=keyboard.keyboard_settings,
        desktop_backend=keyboard.desktop,
        settings_ui=settings_ui,
    )
    try:
        assert replacement.settings_ui is settings_ui
        settings_ui.rebind_host(replacement)
        pump()
        assert settings_ui.host is replacement
        assert settings_ui.settings_dialog is dialog
        assert dialog is not None
        assert dialog.get_visible() is True
    finally:
        settings_ui.rebind_host(keyboard)
        replacement.destroy()
        pump()


def test_dispose_settings_for_shutdown_skips_preview_restore(keyboard):
    settings_ui = keyboard.settings_ui
    settings_ui.open_settings_dialog()
    pump()
    settings_ui.settings_appearance_mode_stack.set_visible_child_name(
        "lockscreen_portrait"
    )
    pump()
    assert keyboard.appearance_profile_override == "lockscreen_portrait"

    settings_ui.dispose()
    pump()
    # dispose() is for application shutdown and skips preview restoration.
    assert keyboard.appearance_profile_override == "lockscreen_portrait"
    settings_ui.host.appearance_ui.end_preview(restore_mode=True)
    pump()


def test_switching_algorithm_replaces_the_active_gesture_controller_algorithm(
    keyboard,
):
    from viboard.gesture import GestureTypingController

    keyboard.layouts.set_keyboard_layout("qq-compact")
    controller = GestureTypingController(
        keyboard, keyboard.grid_ui.grid_overlay
    )
    keyboard.input.gesture_controller = controller
    keyboard.input.gesture_enabled = True
    assert controller.algorithm_id == "shape-match"

    keyboard.settings_ui.open_settings_dialog()
    pump()
    combo = keyboard.settings_ui.settings_gesture_algorithm_combo
    combo.set_active_id("contour-match")
    pump()

    assert controller.algorithm_id == "contour-match"
    assert controller.algorithm.__class__.__name__ == "ContourMatchAlgorithm"
    assert keyboard.input.gesture_algorithm_id == "contour-match"

    combo.set_active_id("shape-match")
    pump()
    assert controller.algorithm_id == "shape-match"
    assert controller.algorithm.__class__.__name__ == "ShapeMatchAlgorithm"

    controller.destroy()
    keyboard.input.gesture_controller = None
    keyboard.settings_ui.settings_dialog.destroy()
    pump()
