"""Settings dialog UI, handlers and control synchronization."""

from __future__ import annotations

import logging
import os
from typing import Any

from ..constants import (
    APP_DISPLAY_NAME,
    MODIFIER_ACTION_LABELS,
    MODIFIER_ACTIONS,
    ORIENTATION_LANDSCAPE,
    ORIENTATION_PORTRAIT,
)
from ..context import ControllerBase, SettingsDialogHost
from ..gesture_algorithms import get_algorithm_spec, has_algorithm
from ..gtk import GLib, Gtk
from ..key_templates import ARRANGEMENTS, normalize_arrangement
from ..platform.panel import (
    DOCK_MONITOR_POLICIES,
    WINDOW_MODES,
)
from ..platform.xkb_layouts import DEFAULT_ARRANGEMENT, STYLES
from .appearance import (
    APPEARANCE_MODES,
)
from .settings_pages.appearance import AppearancePageMixin
from .settings_pages.common import (
    APPEARANCE_PROFILE_LABELS,
    APPEARANCE_PROFILE_PAGES,
    CommonPagesMixin,
)
from .settings_pages.dictionary import GENERATION_LIMITS_RESET_RESPONSE as GENERATION_LIMITS_RESET_RESPONSE
from .settings_pages.dictionary import DictionarySettingsMixin
from .settings_pages.general import GeneralPageMixin
from .settings_pages.header import HeaderPageMixin
from .settings_pages.header import header_key_completion_match as header_key_completion_match
from .settings_pages.header import header_key_suggestion_display as header_key_suggestion_display
from .settings_pages.layout import LayoutPageMixin
from .settings_pages.prediction import PredictionPageMixin
from .settings_pages.system import SystemPageMixin
from .settings_pages.typing import TypingPageMixin
from .ui_availability import (
    AUTO_HIDE_TOOLTIP,
    AUTO_SHOW_TOOLTIP,
    AUTO_VISIBILITY_TOOLTIP,
    AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP,
    GNOME_INDICATOR_TOOLTIP,
    GNOME_INDICATOR_UNAVAILABLE_TOOLTIP,
    VISUAL_FEEDBACK_TOOLTIP,
    VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP,
)

logger = logging.getLogger(__name__)









class SettingsDialogController(
    CommonPagesMixin,
    GeneralPageMixin,
    TypingPageMixin,
    LayoutPageMixin,
    AppearancePageMixin,
    HeaderPageMixin,
    SystemPageMixin,
    PredictionPageMixin,
    DictionarySettingsMixin,
    ControllerBase[SettingsDialogHost],
):
    """Builds and synchronizes the settings dialog."""

    PROFILE_PREVIEW_RETURN_RESPONSE = 100

    def __init__(self, host):
        super().__init__(host)
        self.settings_dialog = None
        self._init_dictionary_and_prediction_state()
        self._init_general_and_header_state()
        self._init_layout_and_system_state()
        self._init_appearance_state()
        self._init_sync_flags()

    def _init_dictionary_and_prediction_state(self):
        self.settings_prediction_check = None
        self.settings_gesture_check = None
        self.settings_gesture_algorithm_combo = None
        self.settings_gesture_algorithm_label = None
        self.settings_visual_feedback_check = None
        self.settings_dictionary_language_combo = None
        self.settings_dictionary_source_combo = None
        self.settings_dictionary_path_label = None
        self.settings_dictionary_choose_button = None
        self.settings_dictionary_status_label = None
        self.settings_dictionary_generation_combo = None
        self.settings_dictionary_generation_hint = None
        self.settings_dictionary_limit_label = None
        self.settings_dictionary_limit_box = None
        self.settings_dictionary_limit_unit = None
        self.settings_dictionary_limit_spin = None
        self.settings_dictionary_progress_box = None
        self.settings_dictionary_progress_bar = None
        self.settings_dictionary_progress_label = None
        self.settings_dictionary_generate_button = None
        self.settings_dictionary_progress_cancel_button = None
        self.settings_dictionary_advanced_limits_button = None
        self.settings_dictionary_forms_frame = None
        self.generation_limits_dialog = None
        self.generation_limits_language = None
        self.generation_limits_spins = {}
        self.generation_limits_apply_button = None
        self.generation_limits_warning_label = None
        self.settings_dictionary_form_checks = {}

    def _init_general_and_header_state(self):
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_auto_visibility_group = None
        self.settings_auto_visibility_check = None
        self.settings_auto_show_check = None
        self.settings_auto_hide_check = None
        self.settings_hold_priority_buttons = {}
        self.settings_key_repeat_check = None
        self.settings_alternatives_check = None
        self.settings_altgr_values_check = None
        self.settings_shifted_values_combo = None
        self.settings_key_repeat_interval = None
        self.settings_lockscreen_height = None
        self.settings_window_mode_combo = None
        self.settings_dock_height = None
        self.settings_dock_resize_handle_height = None
        self.settings_dock_monitor_combo = None
        self.settings_header_height_spins = {}
        self.settings_header_show_close_checks = {}
        self.settings_header_enabled_checks = {}
        self.settings_header_title_checks = {}
        self.settings_header_title_entries = {}
        self.settings_header_mode_stack = None
        self.settings_header_mode_switcher = None
        self.settings_header_item_lists = {}
        self.settings_header_add_buttons = {}
        self.settings_header_options_boxes = {}
        self.settings_header_option_controls = {}
        self.settings_header_alternative_editors = {}
        self.header_copy_combo = None
        self.header_copy_button = None
        self.header_preview_revealer = None
        self.header_preview_bar = None
        self.header_preview_label = None
        self.settings_modifier_action_combos = {}

    def _init_layout_and_system_state(self):
        self.settings_modifier_long_press_delay = None
        self.settings_notebook = None
        self.settings_layout_lock_check = None
        self.settings_row_visibility_frame = None
        self.settings_row_visibility_box = None
        self.settings_row_visibility_checks = {}
        self.settings_generated_layout_frame = None
        self.settings_generated_layout_checks = {}
        self.settings_generated_layout_status = None
        self.settings_generated_arrangement_combo = None
        self.settings_regenerate_xkb_button = None
        self.settings_opacity_scale = None
        self.support_button = None
        self.support_status_label = None
        self.settings_gnome_indicator_check = None
        self.window_rule_button = None
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None

    def _init_appearance_state(self):
        self.detection_label = None
        self.color_combobox = None
        self.appearance_theme_combos = {}
        self.theme_manager_dialog = None
        self.appearance_opacity_adjustments = {}
        self.appearance_opacity_scales = {}
        self.appearance_altgr_checks = {}
        self.appearance_shifted_combos = {}
        self.appearance_font_buttons = {}
        self.appearance_font_reset_buttons = {}
        self.appearance_copy_combo = None
        self.appearance_copy_button = None
        self.appearance_preview_revealer = None
        self.appearance_preview_bar = None
        self.appearance_preview_label = None
        self.settings_appearance_mode_stack = None
        self.settings_appearance_mode_switcher = None

    def _init_sync_flags(self):
        self._syncing_hold_controls = False
        self._syncing_display_controls = False
        self._syncing_layout_items = False
        self._syncing_row_visibility = False
        self._syncing_header_controls = False
        self._syncing_header_options = False
        self._syncing_preview_controls = False
        self._syncing_dictionary_controls = False
        self._dictionary_progress_source = None
        self._suppress_auto_preview = False
        self._disposing = False






















    def open_settings_dialog(self, widget=None):
        if self.settings_dialog is not None:
            self.settings_dialog.present()
            return
        self._suppress_auto_preview = True
        self._build_settings_dialog()
        self._sync_opened_dialog()
        self._show_opened_dialog()

    def _build_settings_dialog(self):
        dialog = Gtk.Dialog(
            title=f"Options for {APP_DISPLAY_NAME}",
            # The Settings window is owned by the application, not the
            # keyboard window, so it keeps its state and stays visible across
            # floating/docked window rebuilds.  Keep it non-modal so preview
            # remains interactive.
            modal=False,
        )
        dialog.add_button("Close", Gtk.ResponseType.CLOSE)
        dialog.connect("response", self.on_settings_dialog_response)
        dialog.connect("destroy", self.on_settings_dialog_destroy)

        content = dialog.get_content_area()
        content.set_border_width(0)
        notebook = Gtk.Notebook()
        notebook.set_tab_pos(Gtk.PositionType.TOP)
        notebook.set_scrollable(False)
        self.settings_notebook = notebook

        general_page = self._build_general_page()
        typing_page = self._build_typing_page()
        layout_page = self._build_layout_page()
        appearance_page = self._build_appearance_page()
        header_page = self._build_header_page()
        system_page = self._build_system_page()
        prediction_page = self._build_prediction_page()

        notebook.append_page(general_page, Gtk.Label(label="General"))
        notebook.append_page(typing_page, Gtk.Label(label="Typing"))
        notebook.append_page(
            prediction_page, Gtk.Label(label="Prediction")
        )
        notebook.append_page(layout_page, Gtk.Label(label="Layout"))
        notebook.append_page(
            appearance_page, Gtk.Label(label="Appearance")
        )
        notebook.append_page(header_page, Gtk.Label(label="Header"))
        notebook.append_page(system_page, Gtk.Label(label="System"))
        content.add(notebook)
        dialog.set_default_size(640, 520)

        self.settings_dialog = dialog

    def _sync_opened_dialog(self):
        self.host.tray.sync_tray_icon_controls()
        self.sync_hold_controls()
        self.sync_modifier_action_controls()
        self.host.header_ui.sync_layout_lock_controls()
        self.sync_display_controls()
        self.sync_gesture_controls()
        self.sync_dictionary_controls()
        self.sync_header_controls()
        self.refresh_header_editor()
        self.refresh_row_visibility_controls()

    def _show_opened_dialog(self):
        dialog = self.settings_dialog
        dialog.show_all()
        # Gtk.Stack does not keep a pre-realize visible-child override once the
        # dialog is shown, so select the active mode after realization. Use a
        # zero-duration first switch to avoid a visible cross-fade on open.
        self._suppress_auto_preview = True
        try:
            active_profile = self.host.appearance_ui.active_mode()
            if self.settings_header_mode_stack is not None:
                self.settings_header_mode_stack.set_transition_duration(0)
                self.settings_header_mode_stack.set_visible_child_name(
                    active_profile
                )
                self.settings_header_mode_stack.set_transition_duration(120)
            if self.settings_appearance_mode_stack is not None:
                self.settings_appearance_mode_stack.set_transition_duration(0)
                self.settings_appearance_mode_stack.set_visible_child_name(
                    active_profile
                )
                self.settings_appearance_mode_stack.set_transition_duration(120)
            self.refresh_copy_controls()
        finally:
            self._suppress_auto_preview = False
        self.set_profile_switcher_tooltips(
            self.settings_header_mode_switcher
        )
        self.set_profile_switcher_tooltips(
            self.settings_appearance_mode_switcher
        )
        self.sync_preview_controls()



    def _close_theme_manager(self):
        manager = getattr(self, "theme_manager_dialog", None)
        if manager is not None:
            manager.dialog.destroy()
            self.theme_manager_dialog = None

    def on_settings_dialog_response(self, dialog, response_id):
        self._close_theme_manager()
        dialog.destroy()

    def dispose(self):
        """Destroy the dialog without restoring a preview during app shutdown."""
        self._disposing = True
        self._close_generation_limits_dialog()
        self._close_theme_manager()
        dialog = self.settings_dialog
        if dialog is not None:
            dialog.destroy()
        self._disposing = False

    def on_settings_dialog_destroy(self, dialog):
        disposing = self._disposing
        if self._dictionary_progress_source is not None:
            GLib.source_remove(self._dictionary_progress_source)
            self._dictionary_progress_source = None
        self.settings_dialog = None
        self.settings_prediction_check = None
        self.settings_gesture_check = None
        self.settings_gesture_algorithm_combo = None
        self.settings_gesture_algorithm_label = None
        self.settings_visual_feedback_check = None
        self._reset_dictionary_controls()
        self._reset_general_and_header_controls()
        self._reset_layout_and_system_controls()
        self._reset_appearance_controls()
        if (
            not disposing
            and not self.host.exiting
            and self.host.appearance_ui.preview_active()
        ):
            self.host.appearance_ui.end_preview(
                restore_mode=True,
                show=False,
            )

    def _reset_dictionary_controls(self):
        self.settings_dictionary_language_combo = None
        self.settings_dictionary_source_combo = None
        self.settings_dictionary_path_label = None
        self.settings_dictionary_choose_button = None
        self.settings_dictionary_status_label = None
        self.settings_dictionary_generation_combo = None
        self.settings_dictionary_generation_hint = None
        self.settings_dictionary_limit_label = None
        self.settings_dictionary_limit_box = None
        self.settings_dictionary_limit_unit = None
        self.settings_dictionary_limit_spin = None
        self.settings_dictionary_progress_box = None
        self.settings_dictionary_progress_bar = None
        self.settings_dictionary_progress_label = None
        self.settings_dictionary_generate_button = None
        self.settings_dictionary_progress_cancel_button = None
        self.settings_dictionary_advanced_limits_button = None
        self.settings_dictionary_forms_frame = None
        self._close_generation_limits_dialog()
        self.settings_dictionary_form_checks = {}

    def _reset_general_and_header_controls(self):
        self.settings_tray_icon_check = None
        self.settings_start_minimized_check = None
        self.settings_auto_visibility_group = None
        self.settings_auto_visibility_check = None
        self.settings_auto_show_check = None
        self.settings_auto_hide_check = None
        self.settings_hold_priority_buttons = {}
        self.settings_key_repeat_check = None
        self.settings_alternatives_check = None
        self.settings_altgr_values_check = None
        self.settings_shifted_values_combo = None
        self.settings_key_repeat_interval = None
        self.settings_lockscreen_height = None
        self.settings_window_mode_combo = None
        self.settings_dock_height = None
        self.settings_dock_resize_handle_height = None
        self.settings_dock_monitor_combo = None
        self.settings_header_height_spins = {}
        self.settings_header_show_close_checks = {}
        self.settings_header_enabled_checks = {}
        self.settings_header_title_checks = {}
        self.settings_header_title_entries = {}
        self.settings_header_mode_stack = None
        self.settings_header_mode_switcher = None
        self.settings_header_item_lists = {}
        self.settings_header_add_buttons = {}
        self.settings_header_options_boxes = {}
        self.settings_header_option_controls = {}
        self.settings_header_alternative_editors = {}
        self.header_copy_combo = None
        self.header_copy_button = None
        self.header_preview_revealer = None
        self.header_preview_bar = None
        self.header_preview_label = None
        self.settings_modifier_action_combos = {}
        self.settings_modifier_long_press_delay = None
        self.settings_notebook = None

    def _reset_layout_and_system_controls(self):
        self.settings_layout_lock_check = None
        self.settings_row_visibility_frame = None
        self.settings_row_visibility_box = None
        self.settings_row_visibility_checks = {}
        self.settings_generated_layout_frame = None
        self.settings_generated_layout_checks = {}
        self.settings_generated_layout_status = None
        self.settings_generated_arrangement_combo = None
        self.settings_regenerate_xkb_button = None
        self._syncing_row_visibility = False
        self._syncing_header_controls = False
        self._syncing_header_options = False
        self.settings_opacity_scale = None
        self.support_button = None
        self.support_status_label = None
        self.settings_gnome_indicator_check = None
        self.window_rule_button = None
        self.language_combo = None
        self.portrait_layout_combo = None
        self.landscape_layout_combo = None
        self.detection_label = None

    def _reset_appearance_controls(self):
        self.color_combobox = None
        self.appearance_theme_combos = {}
        self.appearance_opacity_adjustments = {}
        self.appearance_opacity_scales = {}
        self.appearance_altgr_checks = {}
        self.appearance_shifted_combos = {}
        self.appearance_font_buttons = {}
        self.appearance_font_reset_buttons = {}
        self.appearance_copy_combo = None
        self.appearance_copy_button = None
        self.appearance_preview_revealer = None
        self.appearance_preview_bar = None
        self.appearance_preview_label = None
        self.settings_appearance_mode_stack = None
        self.settings_appearance_mode_switcher = None
        self._syncing_preview_controls = False
        self._suppress_auto_preview = False



    def sync_support_status(self):
        label = self.support_status_label
        if label is None:
            return
        try:
            status = self.host.desktop.get_support_status()
        except Exception:
            logger.debug("Recovered from error in SettingsDialogController.sync_support_status", exc_info=True)
            status = None
        if status is None:
            label.set_text("")
            label.set_tooltip_text(None)
            label.hide()
            return
        label_text = status.label or ""
        if status.detail:
            label_text = (
                f"{label_text} — {status.detail}"
                if label_text
                else status.detail
            )
        label.set_text(label_text)
        label.set_tooltip_text(status.detail or None)
        label.show()

    def sync_capability_controls(self):
        self.update_auto_visibility_sensitivity()
        self.update_gnome_indicator_sensitivity()
        self.sync_support_status()

    def update_gnome_indicator_sensitivity(self):
        check = self.settings_gnome_indicator_check
        if check is None:
            return
        available = bool(
            self.host.desktop.capabilities.shell_indicator
        )
        check.set_sensitive(available)
        tooltip = (
            GNOME_INDICATOR_TOOLTIP
            if available
            else GNOME_INDICATOR_UNAVAILABLE_TOOLTIP
        )
        check.set_tooltip_text(tooltip)

    def _support_dialog_parent(self):
        return self.settings_dialog

    def choose_support_export_path(self):
        info = self.host.desktop.get_support_export_info()
        dialog = Gtk.FileChooserNative.new(
            info.dialog_title,
            self._support_dialog_parent(),
            Gtk.FileChooserAction.SAVE,
            "_Save",
            "_Cancel",
        )
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name(info.default_filename)
        support_filter = Gtk.FileFilter()
        support_filter.set_name(info.filter_name)
        support_filter.add_pattern(info.pattern)
        dialog.add_filter(support_filter)
        response = dialog.run()
        path = (
            dialog.get_filename()
            if response == Gtk.ResponseType.ACCEPT
            else None
        )
        dialog.destroy()
        if not path:
            return None
        if info.suffix and not os.path.splitext(path)[1]:
            path += info.suffix
        return path

    def show_support_export_help(self, path):
        info = self.host.desktop.get_support_export_info()
        dialog = Gtk.MessageDialog(
            transient_for=self._support_dialog_parent(),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=info.help_title,
        )
        dialog.format_secondary_text(
            info.help_text.format(filename=os.path.basename(path))
        )
        dialog.run()
        dialog.destroy()

    def export_support(self):
        path = self.choose_support_export_path()
        if not path:
            return False
        exported = self.host.desktop.export_support_script(path)
        if exported:
            self.show_support_export_help(path)
        else:
            dialog = Gtk.MessageDialog(
                transient_for=self._support_dialog_parent(),
                modal=True,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text="Could not export desktop support",
            )
            dialog.format_secondary_text(
                "Viboard could not write the selected desktop support file."
            )
            dialog.run()
            dialog.destroy()
        return exported

    def on_settings_install_support_clicked(self, widget):
        capabilities = self.host.desktop.capabilities
        if not capabilities.support_install and capabilities.support_export:
            self.export_support()
            return
        changed = self.host.desktop.install_support_script(force=True)
        status = self.host.desktop.get_support_status()
        if status is not None and (status.label or status.detail):
            title = status.label or "Desktop support updated"
            detail = status.detail or (
                "The desktop integration was updated."
                if changed
                else "No changes were needed."
            )
        else:
            title = (
                "Desktop support installed"
                if changed
                else "Desktop support not changed"
            )
            detail = (
                "The desktop integration was updated and the desktop was "
                "asked to reload it."
                if changed
                else "Viboard could not write the desktop integration for "
                "this session."
            )
        dialog = Gtk.MessageDialog(
            transient_for=self._support_dialog_parent(),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE,
            text=title,
        )
        dialog.format_secondary_text(detail)
        dialog.run()
        dialog.destroy()
        self.sync_support_status()

    def rebind_host(self, host):
        """Point the persistent Settings dialog at a rebuilt keyboard window."""
        self.host = host
        if self.settings_dialog is None:
            return
        self.sync_support_status()
        self.sync_capability_controls()
        self.sync_display_controls()
        self.sync_gesture_controls()
        self.sync_visual_feedback_controls()
        self.sync_dictionary_controls()
        self.sync_hold_controls()
        self.sync_modifier_action_controls()
        self.sync_appearance_controls()
        self.sync_header_controls()
        self.refresh_header_editor()
        self.refresh_settings_comboboxes()
        self.refresh_row_visibility_controls()
        self.host.tray.sync_tray_icon_controls()
        self.host.header_ui.sync_layout_lock_controls()
        self.refresh_copy_controls()
        self.sync_preview_controls()

    def on_settings_tray_icon_toggled(self, widget):
        self.host.tray.on_settings_tray_icon_toggled(widget)

    def on_settings_prediction_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.suggestions_ui.set_text_prediction_enabled(
            widget.get_active()
        )
        self.sync_gesture_controls()
        self.sync_visual_feedback_controls()

    def _prediction_enabled(self) -> bool:
        return bool(
            getattr(
                self.host.suggestions_ui,
                "text_prediction_enabled",
                True,
            )
        )

    def update_visual_feedback_availability(self):
        check = self.settings_visual_feedback_check
        if check is not None:
            enabled = (
                self._prediction_enabled()
                and self.host.input.gesture_enabled
            )
            check.set_sensitive(enabled)
            check.set_tooltip_text(
                VISUAL_FEEDBACK_TOOLTIP
                if enabled
                else VISUAL_FEEDBACK_UNAVAILABLE_TOOLTIP
            )
        self.update_gesture_algorithm_controls()

    def update_gesture_algorithm_controls(self) -> None:
        combo = self.settings_gesture_algorithm_combo
        if combo is None:
            return
        prediction_enabled = self._prediction_enabled()
        enabled = prediction_enabled and self.host.input.gesture_enabled
        combo.set_sensitive(enabled)
        label = self.settings_gesture_algorithm_label
        if label is not None:
            label.set_sensitive(enabled)
        algorithm_id = combo.get_active_id()
        if not has_algorithm(algorithm_id):
            algorithm_id = self.host.input.gesture_algorithm_id
        if has_algorithm(algorithm_id):
            description = get_algorithm_spec(algorithm_id).description
            if not enabled:
                if not prediction_enabled:
                    description += (
                        " Enable Touch Typing (requires Text Prediction) "
                        "to switch algorithms."
                    )
                else:
                    description += (
                        " Enable Touch Typing to switch algorithms."
                    )
            combo.set_tooltip_text(description)

    def on_settings_gesture_algorithm_changed(self, combo: Any) -> None:
        if self._syncing_display_controls:
            return
        algorithm_id = combo.get_active_id()
        if not algorithm_id:
            return
        if not self.host.input.set_gesture_algorithm(algorithm_id):
            self._syncing_display_controls = True
            try:
                combo.set_active_id(self.host.input.gesture_algorithm_id)
            finally:
                self._syncing_display_controls = False
        self.update_gesture_algorithm_controls()






























    def on_settings_gesture_toggled(self, widget):
        if self._syncing_display_controls:
            return
        if widget.get_active() and not self._prediction_enabled():
            self.sync_gesture_controls()
            return
        if widget.get_active():
            self.host.input.enable_gesture_typing()
        else:
            self.host.input.disable_gesture_typing()
        self.update_visual_feedback_availability()

    def on_settings_visual_feedback_toggled(self, widget):
        self.host.input.set_gesture_visual_feedback_enabled(widget.get_active())

    def on_settings_start_minimized_toggled(self, widget):
        self.host.set_start_minimized(widget.get_active())

    def on_settings_auto_visibility_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.header_ui.set_auto_visibility_enabled(widget.get_active())
        self.update_auto_visibility_sensitivity()

    def update_auto_visibility_sensitivity(self):
        available = self.host.desktop.capabilities.focus_reporting
        unavailable_tooltip = (
            None if available else AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP
        )
        group = self.settings_auto_visibility_group
        if group is not None:
            group.set_tooltip_text(unavailable_tooltip)
        master = self.settings_auto_visibility_check
        if master is not None:
            master.set_sensitive(available)
            master.set_tooltip_text(
                AUTO_VISIBILITY_TOOLTIP if available else (
                    AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP
                )
            )
        enabled = available and bool(
            master is not None and master.get_active()
        )
        for check, tooltip in (
            (self.settings_auto_show_check, AUTO_SHOW_TOOLTIP),
            (self.settings_auto_hide_check, AUTO_HIDE_TOOLTIP),
        ):
            if check is not None:
                check.set_sensitive(enabled)
                check.set_tooltip_text(
                    tooltip if available else AUTO_VISIBILITY_UNAVAILABLE_TOOLTIP
                )

    def on_settings_auto_show_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.auto_show_on_focus = widget.get_active()
        self.host.settings_io.save_settings()
        app = self.host.get_application()
        if hasattr(app, "refresh_auto_show"):
            app.refresh_auto_show()

    def on_settings_auto_hide_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.auto_hide_enabled = widget.get_active()
        self.host.settings_io.save_settings()

    def on_settings_layout_lock_toggled(self, widget):
        self.host.header_ui.set_layout_lock(widget.get_active())

    def on_settings_row_visibility_toggled(self, widget, row_id):
        if self._syncing_row_visibility:
            return
        self.host.layouts.set_row_hidden(row_id, widget.get_active())

    def on_settings_hold_mode_toggled(self, widget, mode):
        if self._syncing_hold_controls or not widget.get_active():
            return
        self.host.header_ui.set_hold_mode(mode)

    def on_settings_key_repeat_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.host.header_ui.set_key_repeat_enabled(widget.get_active())

    def on_settings_alternatives_toggled(self, widget):
        if self._syncing_hold_controls:
            return
        self.host.input.set_alternatives_enabled(widget.get_active())

    def on_settings_appearance_theme_changed(self, widget, mode):
        if self._syncing_display_controls:
            return
        theme_id = widget.get_active_id()
        if theme_id is not None:
            self.host.appearance_ui.set_theme(mode, theme_id)

    def on_manage_themes_clicked(self, widget, mode=None):
        from .theme_manager import ThemeManagerDialog

        if getattr(self, "theme_manager_dialog", None) is not None:
            self.theme_manager_dialog.present()
            return
        self.theme_manager_dialog = ThemeManagerDialog(
            self.host, self, on_changed=self.on_themes_changed
        )
        self.theme_manager_dialog.present()

    def on_themes_changed(self):
        header_ui = self.host.header_ui
        if header_ui is not None:
            header_ui.populate_theme_menu()
            header_ui.refresh_theme_selector()
        self.host.theme.apply_css()
        self.sync_appearance_controls()

    def on_settings_appearance_opacity_changed(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_opacity(mode, widget.get_value())

    def on_settings_appearance_altgr_toggled(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_show_altgr_values(
            mode, widget.get_active()
        )

    def on_settings_appearance_shifted_changed(self, widget, mode):
        if self._syncing_display_controls:
            return
        value = widget.get_active_id()
        if value is not None:
            self.host.appearance_ui.set_show_shifted_values(mode, value)

    def on_settings_appearance_font_set(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_key_font_family(
            mode, self._font_family_from_button(widget)
        )

    def on_settings_appearance_font_reset_clicked(self, widget, mode):
        if self._syncing_display_controls:
            return
        self.host.appearance_ui.set_key_font_family(mode, "")

    def set_profile_switcher_tooltips(self, switcher):
        if switcher is None:
            return
        buttons = switcher.get_children()
        for button, (profile, _label) in zip(
            buttons, APPEARANCE_PROFILE_PAGES, strict=False
        ):
            button.set_tooltip_text(APPEARANCE_PROFILE_LABELS[profile])

    def create_preview_banner(self):
        revealer = Gtk.Revealer()
        revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_DOWN
        )
        revealer.set_reveal_child(False)
        bar = Gtk.InfoBar()
        bar.set_message_type(Gtk.MessageType.INFO)
        bar.set_show_close_button(False)
        label = Gtk.Label(xalign=0)
        label.set_line_wrap(True)
        content = bar.get_content_area()
        content.pack_start(label, True, True, 0)
        bar.add_button(
            "Return to current profile",
            self.PROFILE_PREVIEW_RETURN_RESPONSE,
        )
        bar.connect("response", self.on_preview_banner_response)
        revealer.add(bar)
        return revealer, bar, label

    def create_copy_bar(
        self,
        title,
        combo_tooltip,
        copy_tooltip,
        copy_callback,
    ):
        """Build a bottom profile bar separated from the settings."""
        container = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=6
        )
        container.set_margin_top(8)
        separator = Gtk.Separator(
            orientation=Gtk.Orientation.HORIZONTAL
        )
        container.pack_start(separator, False, False, 0)
        frame = Gtk.Frame(label=title)
        box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6
        )
        box.set_border_width(6)
        label = Gtk.Label(label="Copy from", xalign=0)
        combo = Gtk.ComboBoxText()
        combo.set_hexpand(True)
        combo.set_tooltip_text(combo_tooltip)
        copy_button = Gtk.Button(label="Copy")
        copy_button.set_tooltip_text(copy_tooltip)
        copy_button.connect("clicked", copy_callback)
        box.pack_start(label, False, False, 0)
        box.pack_start(combo, True, True, 0)
        box.pack_start(copy_button, False, False, 0)
        frame.add(box)
        container.pack_start(frame, False, False, 0)
        return container, combo, copy_button

    def populate_copy_combo(self, combo, target):
        if combo is None or target not in APPEARANCE_MODES:
            return
        previous = combo.get_active_id()
        source_ids = [
            source for source in APPEARANCE_MODES if source != target
        ]
        combo.remove_all()
        for source in source_ids:
            combo.append(source, APPEARANCE_PROFILE_LABELS[source])
        combo.set_active_id(
            previous if previous in source_ids else source_ids[0]
        )

    def update_copy_action_state(self, combo, button, stack):
        if combo is None or button is None or stack is None:
            return
        target = stack.get_visible_child_name()
        source = combo.get_active_id()
        button.set_sensitive(
            source in APPEARANCE_MODES
            and source != target
            and target in APPEARANCE_MODES
        )

    def refresh_copy_controls(self):
        appearance_target = (
            self.settings_appearance_mode_stack.get_visible_child_name()
            if self.settings_appearance_mode_stack is not None
            else None
        )
        header_target = (
            self.settings_header_mode_stack.get_visible_child_name()
            if self.settings_header_mode_stack is not None
            else None
        )
        self.populate_copy_combo(
            self.appearance_copy_combo, appearance_target
        )
        self.populate_copy_combo(self.header_copy_combo, header_target)
        self.update_copy_action_state(
            self.appearance_copy_combo,
            self.appearance_copy_button,
            self.settings_appearance_mode_stack,
        )
        self.update_copy_action_state(
            self.header_copy_combo,
            self.header_copy_button,
            self.settings_header_mode_stack,
        )

    def sync_profile_pages(self, profile):
        if profile not in APPEARANCE_MODES:
            return
        previous = self._suppress_auto_preview
        self._suppress_auto_preview = True
        try:
            for stack in (
                self.settings_appearance_mode_stack,
                self.settings_header_mode_stack,
            ):
                if (
                    stack is not None
                    and stack.get_visible_child_name() != profile
                ):
                    stack.set_visible_child_name(profile)
            self.refresh_copy_controls()
        finally:
            self._suppress_auto_preview = previous

    def sync_preview_controls(self):
        if (
            self.appearance_preview_revealer is None
            and self.header_preview_revealer is None
        ):
            return
        override = getattr(
            self.host, "appearance_profile_override", None
        )
        preview_active = override in APPEARANCE_MODES
        self._syncing_preview_controls = True
        try:
            if preview_active:
                label = APPEARANCE_PROFILE_LABELS[override]
                markup = (
                    "<b>Previewing: "
                    + GLib.markup_escape_text(label)
                    + "</b>\nClose Settings or hide the keyboard to return, "
                    "or press Return to current profile."
                )
                for revealer, widget_label in (
                    (
                        self.appearance_preview_revealer,
                        self.appearance_preview_label,
                    ),
                    (
                        self.header_preview_revealer,
                        self.header_preview_label,
                    ),
                ):
                    if widget_label is not None:
                        widget_label.set_markup(markup)
                    if revealer is not None:
                        revealer.set_reveal_child(True)
            else:
                for revealer in (
                    self.appearance_preview_revealer,
                    self.header_preview_revealer,
                ):
                    if revealer is not None:
                        revealer.set_reveal_child(False)
                if not self._suppress_auto_preview:
                    self.sync_profile_pages(
                        self.host.appearance_ui.active_mode()
                    )
            if self.settings_dialog is not None:
                self.settings_dialog.set_title(
                    f"Options for {APP_DISPLAY_NAME} — Preview: "
                    f"{APPEARANCE_PROFILE_LABELS[override]}"
                    if preview_active
                    else f"Options for {APP_DISPLAY_NAME}"
                )
        finally:
            self._syncing_preview_controls = False

    def on_preview_banner_response(self, bar, response):
        if self._syncing_preview_controls:
            return
        if response == self.PROFILE_PREVIEW_RETURN_RESPONSE:
            self.host.appearance_ui.end_preview(
                restore_mode=True,
                show=False,
            )
            self.sync_preview_controls()

    def on_appearance_copy_combo_changed(self, combo):
        self.update_copy_action_state(
            combo,
            self.appearance_copy_button,
            self.settings_appearance_mode_stack,
        )

    def on_header_copy_combo_changed(self, combo):
        self.update_copy_action_state(
            combo,
            self.header_copy_button,
            self.settings_header_mode_stack,
        )

    def on_appearance_mode_stack_changed(self, stack, pspec):
        self.on_profile_mode_stack_changed(stack)

    def on_header_mode_stack_changed(self, stack, pspec):
        self.on_profile_mode_stack_changed(stack)

    def on_profile_mode_stack_changed(self, stack):
        if self._suppress_auto_preview:
            return
        profile = stack.get_visible_child_name()
        if profile not in APPEARANCE_MODES:
            return
        other = (
            self.settings_header_mode_stack
            if stack is self.settings_appearance_mode_stack
            else self.settings_appearance_mode_stack
        )
        self._suppress_auto_preview = True
        try:
            if (
                other is not None
                and other.get_visible_child_name() != profile
            ):
                other.set_visible_child_name(profile)
            self.refresh_copy_controls()
        finally:
            self._suppress_auto_preview = False
        self.host.appearance_ui.preview_profile(profile)
        self.sync_preview_controls()

    def confirm_profile_copy(self, target_label, kind):
        dialog = Gtk.MessageDialog(
            transient_for=self.settings_dialog,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text=f"Copy {kind} settings to {target_label}?",
        )
        dialog.set_default_response(Gtk.ResponseType.NO)
        dialog.format_secondary_text(
            f"The selected profile's {kind} settings will replace this "
            "profile's settings. The other settings of this profile are "
            "kept."
        )
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.YES

    def on_settings_appearance_copy_clicked(self, widget):
        stack = self.settings_appearance_mode_stack
        target = stack.get_visible_child_name() if stack is not None else None
        combo = self.appearance_copy_combo
        source = combo.get_active_id() if combo is not None else None
        if (
            target not in APPEARANCE_MODES
            or source is None
            or source == target
        ):
            return
        if not self.confirm_profile_copy(
            APPEARANCE_PROFILE_LABELS[target], "appearance"
        ):
            return
        self.host.appearance_ui.copy_appearance(source, target)

    def on_settings_header_copy_clicked(self, widget):
        stack = self.settings_header_mode_stack
        target = stack.get_visible_child_name() if stack is not None else None
        combo = self.header_copy_combo
        source = combo.get_active_id() if combo is not None else None
        if (
            target not in APPEARANCE_MODES
            or source is None
            or source == target
        ):
            return
        if not self.confirm_profile_copy(
            APPEARANCE_PROFILE_LABELS[target], "header"
        ):
            return
        self.host.appearance_ui.copy_header(source, target)

    def on_settings_key_repeat_interval_changed(self, widget):
        self.host.input.set_key_repeat_interval(widget.get_value())

    def on_settings_modifier_long_press_delay_changed(self, widget):
        self.host.input.set_modifier_long_press_delay(widget.get_value())

    def on_settings_lockscreen_height_changed(self, widget):
        self.host.set_lockscreen_height(widget.get_value())

    def on_settings_window_mode_changed(self, widget):
        mode = widget.get_active_id()
        if mode in WINDOW_MODES and mode != self.host.window_mode:
            self.host.appearance_ui.clear_profile_override(apply=False)
            self.host.window_mode = mode
            self.host.settings_io.save_settings()
            application = self.host.get_application()
            if application is not None and hasattr(
                application, "rebuild_normal_window"
            ):
                application.rebuild_normal_window()

    def on_settings_dock_height_changed(self, widget):
        height = self.host.settings_io.clamp_dock_height(
            widget.get_value()
        )
        if height == self.host.dock_height:
            return
        self.host.dock_height = height
        if self.host.panel_mode.is_docked:
            self.host.panel_mode.apply_dock_height()
        else:
            self.host.settings_io.save_settings()

    def on_settings_dock_resize_handle_height_changed(self, widget):
        if self._syncing_display_controls:
            return
        self.host.set_dock_resize_handle_height(widget.get_value())

    def on_settings_gnome_indicator_toggled(self, widget):
        if self._syncing_display_controls:
            return
        self.host.set_gnome_indicator_enabled(widget.get_active())

    def on_settings_dock_monitor_changed(self, widget):
        policy = widget.get_active_id()
        if policy in DOCK_MONITOR_POLICIES and policy != self.host.dock_monitor:
            self.host.dock_monitor = policy
            self.host.settings_io.save_settings()
            if self.host.panel_mode.is_docked:
                self.host.panel_mode.apply_dock_monitor_policy()

































    def create_modifier_action_combo(self, gesture):
        combo = Gtk.ComboBoxText()
        for action in MODIFIER_ACTIONS:
            combo.append(action, MODIFIER_ACTION_LABELS[action])
        combo.set_active_id(self.host.input.get_modifier_action(gesture))
        combo.connect("changed", self.on_modifier_action_changed, gesture)
        return combo

    def on_modifier_action_changed(self, combo, gesture):
        action = combo.get_active_id()
        if action is not None:
            self.host.input.set_modifier_action(gesture, action)

    def sync_modifier_action_controls(self):
        for gesture, combo in self.settings_modifier_action_combos.items():
            action = self.host.input.get_modifier_action(gesture)
            if combo.get_active_id() != action:
                combo.set_active_id(action)
        if self.settings_modifier_long_press_delay is not None:
            if int(self.settings_modifier_long_press_delay.get_value()) != (
                self.host.modifier_long_press_delay_ms
            ):
                self.settings_modifier_long_press_delay.set_value(
                    self.host.modifier_long_press_delay_ms
                )

    def create_orientation_layout_combo(self, orientation):
        combo = Gtk.ComboBoxText()
        combo.connect(
            "changed", self.on_settings_orientation_layout_changed, orientation
        )
        self.populate_orientation_layout_combo(combo, orientation)
        return combo

    def populate_orientation_layout_combo(self, combo, orientation):
        if combo is None:
            return
        self._syncing_layout_items = True
        try:
            combo.remove_all()
            choices = self.host.layouts.get_layout_choices_for_language(
                self.host.language
            )
            if not choices:
                choices = self.host.layouts.keyboard_layout_choices
            for layout_key, layout_name in choices:
                combo.append(layout_key, layout_name)

            language_preferences = self.host.layout_preferences.get(
                self.host.language, {}
            )
            target = language_preferences.get(orientation)
            if target not in self.host.layouts.keyboard_layouts:
                target = self.host.layouts.resolve_layout_for_orientation(
                    self.host.language, orientation
                )
            combo.set_active_id(target)
        finally:
            self._syncing_layout_items = False

    def on_settings_orientation_layout_changed(self, widget, orientation):
        if self._syncing_layout_items:
            return
        layout_key = widget.get_active_id()
        if layout_key is None:
            return

        metadata = self.host.layouts.keyboard_layouts[layout_key]
        language = metadata.get("language", self.host.language)
        self.host.language = language
        self.host.layout_preferences.setdefault(language, {})[orientation] = layout_key
        if orientation == self.host.layouts.current_orientation:
            self.host.layouts.apply_layout(layout_key)
        else:
            self.host.settings_io.save_settings()
        self.refresh_settings_comboboxes()
        self.host.layouts.refresh_header_layout_selector()

    def on_settings_language_changed(self, widget):
        if self._syncing_layout_items:
            return
        lang_id = widget.get_active_id()
        if lang_id is None:
            return
        if lang_id == "auto":
            self.host.auto_layout = True
            self.host.language_detector._detect_and_apply_language()
            self.host.settings_io.save_settings()
        else:
            self.host.auto_layout = False
            self.host.layouts.apply_language(lang_id)
        self.refresh_settings_comboboxes()

    def refresh_settings_comboboxes(self):
        if self.language_combo is None:
            return
        self.populate_language_combo(self.language_combo)
        self.populate_orientation_layout_combo(
            self.portrait_layout_combo, ORIENTATION_PORTRAIT
        )
        self.populate_orientation_layout_combo(
            self.landscape_layout_combo, ORIENTATION_LANDSCAPE
        )
        if self.settings_generated_arrangement_combo is not None:
            arrangement = normalize_arrangement(
                getattr(
                    self.host,
                    "xkb_arrangement",
                    DEFAULT_ARRANGEMENT,
                )
            )
            if (
                self.settings_generated_arrangement_combo.get_active_id()
                != arrangement
            ):
                self.settings_generated_arrangement_combo.set_active_id(
                    arrangement
                )
        self.refresh_row_visibility_controls()

    def populate_language_combo(self, combo):
        self._syncing_layout_items = True
        try:
            combo.remove_all()
            combo.append("auto", "Automatic (Follow System)")
            language_ids = {}
            for layout_id, layout in self.host.layouts.keyboard_layouts.items():
                language_id = layout.get("language", layout_id)
                metadata = self.host.layouts.language_metadata.get(
                    language_id, {}
                )
                language_ids.setdefault(
                    language_id,
                    metadata.get("label")
                    or layout.get("label", language_id),
                )
            for language_id in (
                self.host.language_detector.get_available_languages()
            ):
                metadata = self.host.layouts.language_metadata.get(
                    language_id, {}
                )
                language_ids.setdefault(
                    language_id, metadata.get("label", language_id)
                )
            for language_id, language_name in sorted(
                language_ids.items(), key=lambda item: item[1].lower()
            ):
                combo.append(language_id, language_name)
            combo.set_active_id(
                "auto" if self.host.auto_layout else self.host.language
            )
        finally:
            self._syncing_layout_items = False

    def on_settings_generated_arrangement_changed(self, widget):
        arrangement_id = widget.get_active_id()
        if arrangement_id is None:
            return
        arrangement = normalize_arrangement(arrangement_id)
        if arrangement == self.host.xkb_arrangement:
            return
        self.host.xkb_arrangement = arrangement
        self.host.settings_io.save_settings()

    def on_settings_regenerate_xkb_clicked(self, widget):
        status = self.settings_generated_layout_status
        styles = tuple(
            style
            for style, check in self.settings_generated_layout_checks.items()
            if check.get_active()
        )
        if not styles:
            if status is not None:
                status.set_text(
                    "Select at least one layout variant to regenerate."
                )
            return
        combo = self.settings_generated_arrangement_combo
        arrangement = normalize_arrangement(
            combo.get_active_id()
            if combo is not None
            else getattr(
                self.host, "xkb_arrangement", DEFAULT_ARRANGEMENT
            )
        )
        if not self.confirm_regenerate_xkb_layouts(styles, arrangement):
            if status is not None:
                status.set_text("Layout regeneration cancelled.")
            return
        try:
            options, model = self.host.language_detector.read_xkb_config()
            message = self.host.layouts.regenerate_current_language(
                styles=styles,
                options=options,
                model=model,
                arrangement=arrangement,
            )
        except Exception as exc:
            logger.debug(
                "Recovered from error in "
                "SettingsDialogController.on_settings_regenerate_xkb_clicked",
                exc_info=True,
            )
            message = f"Could not regenerate layouts: {exc}"
        if status is not None:
            status.set_text(message)
        self.refresh_settings_comboboxes()

    def confirm_regenerate_xkb_layouts(self, styles, arrangement=None):
        labels = dict(STYLES)
        selected = ", ".join(labels.get(style, style) for style in styles)
        arrangement = normalize_arrangement(
            arrangement
            if arrangement is not None
            else getattr(
                self.host, "xkb_arrangement", DEFAULT_ARRANGEMENT
            )
        )
        arrangement_label = dict(ARRANGEMENTS).get(
            arrangement, arrangement
        )
        language = self.host.layouts.language_label()
        dialog = Gtk.MessageDialog(
            transient_for=self.settings_dialog,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text="Overwrite generated layouts?",
        )
        dialog.add_buttons(
            "Cancel",
            Gtk.ResponseType.CANCEL,
            "Regenerate",
            Gtk.ResponseType.OK,
        )
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.format_secondary_text(
            f"The selected generated layouts for {language} will be "
            f"overwritten with {arrangement_label} geometry: {selected}. "
            "Any manual changes made to those files will be lost. Built-in "
            "layouts are not affected."
        )
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.OK

    def refresh_row_visibility_controls(self):
        if self.settings_row_visibility_box is None:
            return

        self._syncing_row_visibility = True
        try:
            for child in self.settings_row_visibility_box.get_children():
                self.settings_row_visibility_box.remove(child)
            self.settings_row_visibility_checks = {}

            options = self.host.layouts.get_row_visibility_options()
            if not options:
                hint = Gtk.Label(
                    label="No rows in the active layout can be hidden."
                )
                hint.set_xalign(0)
                hint.set_line_wrap(True)
                hint.set_sensitive(False)
                self.settings_row_visibility_box.pack_start(
                    hint, False, False, 0
                )
            else:
                for option in options:
                    check = Gtk.CheckButton(label=option["label"])
                    check.set_active(option["hidden"])
                    check.connect(
                        "toggled",
                        self.on_settings_row_visibility_toggled,
                        option["id"],
                    )
                    self.settings_row_visibility_box.pack_start(
                        check, False, False, 0
                    )
                    self.settings_row_visibility_checks[option["id"]] = check

            self.settings_row_visibility_box.show_all()
        finally:
            self._syncing_row_visibility = False

    def on_settings_about_clicked(self, widget):
        self.host.tray.on_tray_about(widget)

    def on_settings_report_bugs_clicked(self, widget):
        self.host.tray.on_report_bugs()

    def on_settings_quit_clicked(self, widget):
        self.host.tray.on_tray_quit(widget)

    def sync_gesture_controls(self):
        prediction_enabled = self._prediction_enabled()
        check = self.settings_gesture_check
        if check is not None:
            effective_enabled = (
                prediction_enabled and self.host.input.gesture_enabled
            )
            if check.get_active() != effective_enabled:
                self._syncing_display_controls = True
                try:
                    check.set_active(effective_enabled)
                finally:
                    self._syncing_display_controls = False
            check.set_sensitive(prediction_enabled)
            if prediction_enabled:
                check.set_tooltip_text(
                    "Swipe across the keyboard to type words."
                )
            else:
                check.set_tooltip_text(
                    "Enable Text Prediction to use Touch Typing."
                )
        combo = self.settings_gesture_algorithm_combo
        if (
            combo is not None
            and combo.get_active_id() != self.host.input.gesture_algorithm_id
        ):
            self._syncing_display_controls = True
            try:
                combo.set_active_id(self.host.input.gesture_algorithm_id)
            finally:
                self._syncing_display_controls = False
        self.update_gesture_algorithm_controls()
        self.host.tray.sync_tray_items()

    def sync_visual_feedback_controls(self):
        self.update_visual_feedback_availability()
        if self.settings_visual_feedback_check is not None:
            if (
                self.settings_visual_feedback_check.get_active()
                != self.host.input.gesture_visual_feedback_enabled
            ):
                self.settings_visual_feedback_check.set_active(
                    self.host.input.gesture_visual_feedback_enabled
                )
        self.host.tray.sync_tray_items()

    def sync_appearance_controls(self):
        if not self.appearance_theme_combos:
            return
        self._syncing_display_controls = True
        try:
            for mode in APPEARANCE_MODES:
                visual = self.host.appearance_ui.get_visual(mode)
                theme_combo = self.appearance_theme_combos.get(mode)
                if theme_combo is not None:
                    self._populate_theme_combo(
                        theme_combo, visual["theme"]
                    )
                adjustment = self.appearance_opacity_adjustments.get(mode)
                if adjustment is not None:
                    value = float(visual["opacity"])
                    if abs(adjustment.get_value() - value) > 1e-6:
                        adjustment.set_value(value)
                altgr_check = self.appearance_altgr_checks.get(mode)
                if altgr_check is not None:
                    if altgr_check.get_active() != visual["show_altgr_values"]:
                        altgr_check.set_active(visual["show_altgr_values"])
                shifted_combo = self.appearance_shifted_combos.get(mode)
                if shifted_combo is not None:
                    if (
                        shifted_combo.get_active_id()
                        != visual["show_shifted_values"]
                    ):
                        shifted_combo.set_active_id(
                            visual["show_shifted_values"]
                        )
                font_button = self.appearance_font_buttons.get(mode)
                if font_button is not None:
                    expected = visual["key_font_family"] or (
                        self._widget_default_font_family(font_button)
                    )
                    if (
                        expected
                        and self._font_family_from_button(font_button)
                        != expected
                    ):
                        font_button.set_font(expected)
        finally:
            self._syncing_display_controls = False

    def sync_prediction_controls(self) -> None:
        check = self.settings_prediction_check
        if check is None:
            return
        enabled = self._prediction_enabled()
        if check.get_active() == enabled:
            return
        self._syncing_display_controls = True
        try:
            check.set_active(enabled)
        finally:
            self._syncing_display_controls = False

    def sync_auto_visibility_controls(self) -> None:
        check = self.settings_auto_visibility_check
        if (
            check is not None
            and check.get_active() != self.host.auto_visibility_enabled
        ):
            self._syncing_display_controls = True
            try:
                check.set_active(self.host.auto_visibility_enabled)
            finally:
                self._syncing_display_controls = False
        self.update_auto_visibility_sensitivity()

    def sync_layout_lock_check(self) -> None:
        check = self.settings_layout_lock_check
        if check is not None and check.get_active() != self.host.layout_lock:
            check.set_active(self.host.layout_lock)

    def sync_tray_icon_check(self) -> None:
        check = self.settings_tray_icon_check
        if (
            check is not None
            and check.get_active() != self.host.tray_icon_enabled
        ):
            check.set_active(self.host.tray_icon_enabled)

    def get_dialog_parent(self) -> Any:
        return self.settings_dialog

    @staticmethod
    def _sync_check_control(control: Any, value: Any) -> None:
        if control is not None and control.get_active() != value:
            control.set_active(value)

    @staticmethod
    def _sync_spin_control(control: Any, value: int) -> None:
        if control is not None and int(control.get_value()) != value:
            control.set_value(value)

    @staticmethod
    def _sync_combo_control(control: Any, value: Any) -> None:
        if control is not None and control.get_active_id() != value:
            control.set_active_id(value)

    def _sync_display_widgets(self) -> None:
        self._sync_check_control(
            self.settings_prediction_check, self._prediction_enabled()
        )
        self._sync_check_control(
            self.settings_auto_visibility_check,
            self.host.auto_visibility_enabled,
        )
        self._sync_check_control(
            self.settings_auto_show_check, self.host.auto_show_on_focus
        )
        self._sync_check_control(
            self.settings_auto_hide_check, self.host.auto_hide_enabled
        )
        self.update_auto_visibility_sensitivity()
        self._sync_spin_control(
            self.settings_lockscreen_height, self.host.lockscreen_height
        )
        self._sync_check_control(
            self.settings_gnome_indicator_check,
            bool(self.host.gnome_indicator_enabled),
        )
        self.update_gnome_indicator_sensitivity()
        self._sync_combo_control(
            self.settings_window_mode_combo, self.host.window_mode
        )
        self._sync_spin_control(
            self.settings_dock_height, self.host.dock_height
        )
        self._sync_spin_control(
            self.settings_dock_resize_handle_height,
            self.host.dock_resize_handle_height,
        )
        self._sync_combo_control(
            self.settings_dock_monitor_combo, self.host.dock_monitor
        )

    def sync_display_controls(self):
        self._syncing_display_controls = True
        try:
            self._sync_display_widgets()
        finally:
            self._syncing_display_controls = False
        self.sync_appearance_controls()

    def sync_hold_controls(self):
        self._syncing_hold_controls = True
        try:
            self.host.header_ui.update_key_repeat_button_appearance()
            if self.settings_key_repeat_check is not None:
                if (
                    self.settings_key_repeat_check.get_active()
                    != self.host.key_repeat_enabled
                ):
                    self.settings_key_repeat_check.set_active(
                        self.host.key_repeat_enabled
                    )
            target = self.settings_hold_priority_buttons.get(
                self.host.hold_priority
            )
            if target is not None and not target.get_active():
                target.set_active(True)
            if self.settings_alternatives_check is not None:
                if (
                    self.settings_alternatives_check.get_active()
                    != self.host.alternatives_enabled
                ):
                    self.settings_alternatives_check.set_active(
                        self.host.alternatives_enabled
                    )
            if self.settings_key_repeat_interval is not None:
                if int(self.settings_key_repeat_interval.get_value()) != (
                    self.host.key_repeat_interval_ms
                ):
                    self.settings_key_repeat_interval.set_value(
                        self.host.key_repeat_interval_ms
                    )
        finally:
            self._syncing_hold_controls = False
        self.host.tray.sync_tray_items()
