"""Reusable in-window warning banner.

The banner is a :class:`Gtk.Revealer` so showing and hiding it does not require
rebuilding the surrounding layout.  It is intentionally independent of the
keyboard: callers provide the message, an optional detail line and whether the
user may dismiss it.

The backend warning uses ``dismissible=False``: a keyboard that cannot emit
keys must not let the user close the only indication of the problem.
"""
from typing import Any, Callable

from ..gtk import Gtk


class WarningBanner(Gtk.Revealer):
    def __init__(self) -> None:
        super().__init__()

        self.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.set_transition_duration(150)
        # The revealer is kept out of ``show_all()`` so a dismissed banner
        # stays dismissed when the parent window is shown again.
        self.set_no_show_all(True)
        self.set_reveal_child(False)

        self.content_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8
        )
        self.content_box.set_name("warning-banner")

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text_box.set_hexpand(True)
        text_box.set_valign(Gtk.Align.CENTER)

        self.message_label = Gtk.Label(xalign=0)
        self.message_label.set_line_wrap(True)
        self.message_label.set_hexpand(True)
        self.message_label.get_style_context().add_class(
            "warning-banner-message"
        )

        self.detail_label = Gtk.Label(xalign=0)
        self.detail_label.set_line_wrap(True)
        self.detail_label.set_hexpand(True)
        self.detail_label.set_no_show_all(True)
        self.detail_label.get_style_context().add_class(
            "warning-banner-detail"
        )

        text_box.pack_start(self.message_label, False, False, 0)
        text_box.pack_start(self.detail_label, False, False, 0)
        self.content_box.pack_start(text_box, True, True, 0)

        self.close_button = Gtk.Button()
        self.close_button.set_name("warning-banner-close")
        self.close_button.set_relief(Gtk.ReliefStyle.NONE)
        self.close_button.set_valign(Gtk.Align.CENTER)
        self.close_button.set_can_focus(False)
        self.close_button.set_no_show_all(True)
        self.close_button.set_tooltip_text("Dismiss warning")
        self.close_button.set_image(
            Gtk.Image.new_from_icon_name(
                "window-close-symbolic", Gtk.IconSize.MENU
            )
        )
        self.close_button.connect("clicked", self._on_close_clicked)
        self.content_box.pack_end(self.close_button, False, False, 0)

        self.add(self.content_box)
        self._on_dismiss: Callable[[], None] | None = None

    def show_warning(
        self,
        message: str,
        detail: str | None = None,
        dismissible: bool = False,
        on_dismiss: Callable[[], None] | None = None,
    ) -> None:
        """Show ``message``, optionally with a smaller ``detail`` line.

        ``dismissible`` controls whether a close button is shown.  For a
        problem that makes the keyboard unusable, pass ``False``.
        ``on_dismiss`` is called only when the user closes the banner.
        """
        self._on_dismiss = on_dismiss
        self.message_label.set_text(f"⚠️ {message}")

        has_detail = bool(detail)
        self.detail_label.set_text(detail or "")

        self.content_box.show_all()
        # ``show_all`` skips widgets marked as no-show-all, so their
        # visibility is restored explicitly after it.
        self.detail_label.set_visible(has_detail)
        self.close_button.set_visible(bool(dismissible))

        self.show()
        self.set_reveal_child(True)

    def hide_warning(self, immediate: bool = False) -> None:
        self._on_dismiss = None
        self.set_reveal_child(False)
        if immediate:
            # Collapse the row before another widget takes its place (for
            # example the suggestion spinner). The slide animation would keep
            # both visible for a moment.
            self.hide()

    def is_showing(self) -> Any:
        return self.get_reveal_child()

    def _on_close_clicked(self, _widget: Any) -> None:
        callback = self._on_dismiss
        self.hide_warning()
        if callback is not None:
            callback()
