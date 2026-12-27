"""Compositor backdrop effects requested by the active theme style."""

import math

from .gtk import GLib


def rounded_region_rects(width, height, radius=0):
    """Return window-local rectangles approximating a rounded rectangle."""
    width = int(width)
    height = int(height)
    if width <= 0 or height <= 0:
        return []
    radius = max(0, int(radius))
    radius = min(radius, width // 2, height // 2)
    if radius <= 0:
        return [(0, 0, width, height)]
    rects = []
    # Top and bottom corner rows as thin horizontal slices, then the middle.
    for y in range(radius):
        dy = radius - y - 0.5
        inset = radius - int(math.sqrt(max(0.0, radius * radius - dy * dy)))
        rect_w = width - 2 * inset
        if rect_w > 0:
            rects.append((inset, y, rect_w, 1))
            rects.append((inset, height - 1 - y, rect_w, 1))
    if height > 2 * radius:
        rects.append((0, radius, width, height - 2 * radius))
    return rects


class BackdropController:
    """Apply or clear the active theme's backdrop effect on the window."""

    def __init__(self, host):
        self.host = host
        self._style = None
        self._params = {}
        self._opacity = 0.9
        self._backend = None
        self._backend_failed = False
        self._last_region = None
        self._warned = False
        self._retry_pending = False
        self._retry_attempts = 0
        self._connecting()
        try:
            host.connect("destroy", self._on_destroy)
        except (AttributeError, TypeError):
            pass

    def _connecting(self):
        try:
            self.host.connect("size-allocate", self._on_size_allocate)
            self.host.connect("map-event", self._on_map_event)
            self.host.connect("unmap-event", self._on_unmap_event)
            self.host.connect("notify::visible", self._on_visible_changed)
        except (AttributeError, TypeError):
            pass

    def _on_size_allocate(self, _widget, _allocation):
        if self._should_apply():
            self._apply_region()
        return False

    def _on_map_event(self, _widget, _event):
        self._refresh()
        return False

    def _schedule_retry(self):
        if self._retry_pending or self._retry_attempts >= 3:
            return
        self._retry_attempts += 1
        self._retry_pending = True
        GLib.idle_add(self._retry_apply_region)

    def _retry_apply_region(self):
        self._retry_pending = False
        if self._should_apply() and self._last_region is None:
            self._apply_region()
        return False

    def _suspend_backend(self):
        """Forget the compositor region without touching an unmapping surface."""
        self._last_region = None
        self._retry_attempts = 0
        backend = self._backend
        if backend is None:
            return
        suspend = getattr(backend, "suspend", None)
        if suspend is None:
            return
        try:
            suspend()
        except Exception:
            pass

    def _on_unmap_event(self, _widget, _event):
        self._suspend_backend()
        return False

    def _on_visible_changed(self, _widget, _pspec):
        if self._should_apply():
            self._refresh()
        else:
            self._suspend_backend()
        return False

    def _on_destroy(self, _widget):
        self.close()

    def close(self):
        backend = self._backend
        self._backend = None
        self._last_region = None
        if backend is not None:
            try:
                backend.clear()
            except Exception:
                pass
            try:
                backend.close()
            except Exception:
                pass

    def update(self, style, params, opacity=0.9):
        """Remember the active style and apply its backdrop effects."""
        self._style = style
        self._params = dict(params or {})
        try:
            self._opacity = max(0.0, min(1.0, float(opacity)))
        except (TypeError, ValueError):
            self._opacity = 0.9
        self._retry_attempts = 0
        self._refresh()

    def _effects(self):
        style = self._style
        resolver = getattr(style, "resolve_effects", None)
        if resolver is None:
            return {}
        try:
            effects = resolver(self._params)
        except Exception as exc:
            print(f"Theme effect error: {exc}")
            return {}
        return effects if isinstance(effects, dict) else {}

    def _requested_blur(self):
        return bool(self._effects().get("backdrop_blur", False))

    def _is_visible(self):
        try:
            if self.host.get_mapped():
                return True
        except (AttributeError, TypeError):
            pass
        try:
            return bool(
                self.host.get_visible()
                and self.host.get_window() is not None
            )
        except (AttributeError, TypeError):
            return False

    def _should_apply(self):
        if getattr(self.host, "lockscreen_mode", False):
            return False
        # Global opacity below 1 temporarily suspends blur; it is restored
        # when the global opacity returns to 1.00.
        if self._opacity < 0.9995:
            return False
        if not self._requested_blur():
            return False
        return self._is_visible()

    def _warn_unavailable(self, detail):
        if self._warned:
            return
        self._warned = True
        banner = getattr(self.host, "theme_warning_banner", None)
        if banner is not None:
            banner.show_warning(
                "Backdrop blur is not available",
                detail=detail,
                dismissible=True,
            )

    def _refresh(self):
        if not self._should_apply():
            self._clear()
            return
        capabilities = getattr(
            getattr(self.host, "desktop", None), "capabilities", None
        )
        if not getattr(capabilities, "backdrop_blur", False):
            self._clear()
            self._warn_unavailable(
                "The active theme requests a blurred background, but the "
                "current desktop compositor does not support it. The theme "
                "is shown without blur."
            )
            return
        if self._backend is None:
            if self._backend_failed:
                return
            creator = getattr(
                getattr(self.host, "desktop", None),
                "create_backdrop_blur",
                None,
            )
            backend = None
            if creator is not None:
                try:
                    backend = creator(self.host)
                except Exception as exc:
                    print(f"Backdrop backend error: {exc}")
            if backend is None:
                self._backend_failed = True
                self._warn_unavailable(
                    "The active theme requests a blurred background, but the "
                    "compositor blur backend could not be initialized."
                )
                return
            self._backend = backend
        self._apply_region()

    def _apply_region(self):
        if self._backend is None:
            return
        try:
            width = int(self.host.get_allocated_width())
            height = int(self.host.get_allocated_height())
        except (AttributeError, TypeError, ValueError):
            return
        if width <= 0 or height <= 0:
            self._clear()
            return
        radius = int(self._effects().get("backdrop_radius", 0) or 0)
        region = rounded_region_rects(width, height, radius)
        if not region:
            self._clear()
            return
        if region == self._last_region:
            return
        try:
            applied = self._backend.set_region(region)
        except Exception as exc:
            print(f"Backdrop blur update failed: {exc}")
            applied = False
        if not applied:
            # The window surface may not be ready yet during a map event;
            # retry silently on idle instead of showing a false warning.
            self._last_region = None
            self._schedule_retry()
            return
        self._last_region = region
        self._retry_attempts = 0

    def _clear(self):
        self._last_region = None
        backend = self._backend
        if backend is not None:
            try:
                backend.clear()
            except Exception:
                pass
