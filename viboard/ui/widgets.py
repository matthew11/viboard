"""Small reusable GTK widgets used by the keyboard window."""

from ..gtk import GLib, Gtk, Pango


def resolve_menu_icon_name(icon_name):
    """Return the first icon name available in the current icon theme."""
    if isinstance(icon_name, str):
        candidates = (icon_name,)
    else:
        candidates = tuple(name for name in icon_name if name)
    if not candidates:
        return None
    theme = Gtk.IconTheme.get_default()
    if theme is not None:
        for name in candidates:
            if theme.has_icon(name):
                return name
    return candidates[0]


def create_image_menu_item(label, icon_name, callback=None):
    """Build a menu item with a symbolic icon and an optional handler."""
    item = Gtk.ImageMenuItem.new_with_label(label)
    item.set_always_show_image(True)
    set_menu_item_icon(item, icon_name)
    if callback is not None:
        item.connect("activate", callback)
    return item


def set_menu_item_icon(item, icon_name):
    resolved = resolve_menu_icon_name(icon_name)
    if not resolved:
        item.set_image(None)
        return
    item.set_image(
        Gtk.Image.new_from_icon_name(resolved, Gtk.IconSize.MENU)
    )


class ShrinkableLabel(Gtk.Label):
    MULTILINE_SCALE = 0.6
    MULTILINE_LINE_HEIGHT = 0.8
    FIT_INSET = 0
    FIT_SAFETY = 0.98
    MIN_FIT_SCALE = 0.0

    def __init__(self, *args, **kwargs):
        self._font_scale = float(kwargs.pop("font_scale", 1.0))
        self._min_fit_scale = float(
            kwargs.pop("min_fit_scale", self.MIN_FIT_SCALE)
        )
        super().__init__(*args, **kwargs)
        self._fit_scale = 1.0
        self._fit_key = None
        self._fit_font = None
        self._base_font = None

    @property
    def fit_font(self):
        """The fitted Pango font description, or None before fitting."""
        return self._fit_font

    @property
    def fit_scale(self) -> float:
        """The scale factor applied by the latest text fit."""
        return self._fit_scale

    @property
    def min_fit_scale(self) -> float:
        """The lower bound applied to the fitted scale factor."""
        return self._min_fit_scale

    @property
    def key_label_role(self):
        """The semantic role of this label inside a key overlay."""
        return getattr(self, "_key_label_role", None)

    @key_label_role.setter
    def key_label_role(self, role) -> None:
        self._key_label_role = role

    def reset_font_override(self):
        self.override_font(None)
        self._fit_scale = 1.0
        self._fit_key = None
        self._fit_font = None

    def do_get_preferred_width(self):
        _minimum, natural = Gtk.Label.do_get_preferred_width(self)
        return 1, natural

    def do_get_preferred_height(self):
        _minimum, natural = Gtk.Label.do_get_preferred_height(self)
        return 1, natural

    def set_label_text(self, text):
        try:
            _valid, attrs, parsed, _accel = Pango.parse_markup(text, -1, "\0")
        except GLib.Error:
            parsed = text
            attrs = None

        line_count = parsed.count("\n") + 1
        if line_count > 1:
            if attrs is None:
                attrs = Pango.AttrList.new()
            attrs.insert(
                Pango.attr_scale_new(
                    min(1.0, self.MULTILINE_SCALE / (line_count - 1))
                )
            )
            attrs.insert(
                Pango.attr_line_height_new(self.MULTILINE_LINE_HEIGHT)
            )

        self.set_text(parsed)
        self.set_attributes(attrs)
        self._fit_scale = 1.0
        self._fit_key = None
        self._fit_font = None

    def fit_text(self, font_size, font_family=None):
        allocation = self.get_allocation()
        if allocation.width <= 1 or allocation.height <= 1:
            return

        context = self.get_pango_context()
        current_font = context.get_font_description()
        if current_font is None:
            return
        if self._base_font is None:
            self._base_font = current_font.copy()

        attrs = self.get_attributes()
        attrs_string = attrs.to_string() if attrs is not None else ""
        text = self.get_text()
        effective_font_size = font_size * self._font_scale

        key = (
            font_size,
            self._font_scale,
            allocation.width,
            allocation.height,
            text,
            attrs_string,
            font_family or "",
        )
        if self._fit_key == key and self._fit_font is not None:
            return

        full_font = self._base_font.copy()
        if font_family:
            full_font.set_family(font_family)
        full_font.set_absolute_size(effective_font_size * Pango.SCALE)
        layout = Pango.Layout.new(context)
        layout.set_font_description(full_font)
        layout.set_text(text, -1)
        if attrs is not None:
            layout.set_attributes(attrs)
        _ink, logical = layout.get_pixel_extents()
        if logical.width <= 0 or logical.height <= 0:
            return

        available_width = max(1, allocation.width - 2 * self.FIT_INSET)
        available_height = max(1, allocation.height - 2 * self.FIT_INSET)
        self._fit_scale = max(
            self._min_fit_scale,
            min(
                1.0,
                available_width / logical.width,
                available_height / logical.height,
            )
            * self.FIT_SAFETY,
        )
        target_font = full_font.copy()
        target_font.set_absolute_size(
            max(
                1,
                int(
                    round(
                        effective_font_size * self._fit_scale * Pango.SCALE
                    )
                ),
            )
        )
        if not current_font.equal(target_font):
            self.override_font(target_font)
        # Some GTK versions only expose the new font after the next style
        # recomputation, so cache the requested font instead of reading the
        # (possibly stale) context back immediately.
        self._fit_key = key
        self._fit_font = target_font.copy()

    def set_text_scale(self, scale):
        """Apply a relative font scale without overriding the widget font.

        Suggestion labels get their base size from theme CSS, so shrinking
        them with Pango attributes keeps the CSS font family and weight while
        allowing a uniform strip-wide scale.
        """
        scale = max(0.01, float(scale))
        attrs = Pango.AttrList.new()
        if abs(scale - 1.0) > 1e-6:
            attrs.insert(Pango.attr_scale_new(scale))
        self.set_attributes(attrs)

    def measure_text_width(self, text, font_size):
        """Measure ``text`` width in pixels at an explicit font size."""
        context = self.get_pango_context()
        current_font = context.get_font_description()
        if current_font is None:
            return 0
        font = current_font.copy()
        font.set_absolute_size(max(1, int(font_size)) * Pango.SCALE)
        layout = Pango.Layout.new(context)
        layout.set_font_description(font)
        layout.set_text(text or " ", -1)
        _ink, logical = layout.get_pixel_extents()
        return max(0, int(logical.width))

    def measure_text_size(self):
        font = self._fit_font
        if font is None:
            font = self.get_pango_context().get_font_description()
        if font is None:
            return 0, 0

        layout = Pango.Layout.new(self.get_pango_context())
        layout.set_font_description(font)
        layout.set_text(self.get_text(), -1)
        attrs = self.get_attributes()
        if attrs is not None:
            layout.set_attributes(attrs)
        _ink, logical = layout.get_pixel_extents()
        return max(1, logical.width), max(1, logical.height)


class SuggestionHeightSpacer(Gtk.DrawingArea):
    """Invisible widget that drives the suggestion strip's natural height.

    The minimum height stays tiny so the strip does not raise the window's
    minimum size; only the natural height grows with the key rows.
    """

    def __init__(self):
        super().__init__()
        self._target_height = 1

    def set_target_height(self, height):
        height = max(1, int(round(height)))
        if height == self._target_height:
            return
        self._target_height = height
        self.queue_resize()

    @property
    def target_height(self) -> int:
        """The requested natural strip height."""
        return self._target_height

    def do_get_preferred_width(self):
        return 0, 0

    def do_get_preferred_height(self):
        return 1, self._target_height
