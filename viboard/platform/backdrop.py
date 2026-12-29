"""Compositor backdrop effects requested by the active theme style."""

from __future__ import annotations

import logging
import math
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import Any

from ..gtk import GLib
from ..styles.base import StyleSpec

logger = logging.getLogger(__name__)

BackdropRect = tuple[int, int, int, int]


class BackdropBackend(ABC):
    """Contract for compositor blur backends."""

    @abstractmethod
    def set_region(self, rects: Sequence[BackdropRect]) -> bool:
        """Apply blur behind the given window-local rectangles."""

    @abstractmethod
    def clear(self) -> bool:
        """Remove the blur region from the window."""

    @abstractmethod
    def close(self) -> None:
        """Release compositor resources."""

    def suspend(self) -> None:
        """Optional hook called before the window surface is unmapped."""


def rounded_region_rects(
    width: int, height: int, radius: int = 0
) -> list[BackdropRect]:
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

    def __init__(self, host: Any) -> None:
        self.host = host
        self._style: StyleSpec | None = None
        self._params: dict[str, Any] = {}
        self._opacity: float = 0.9
        self._backend: BackdropBackend | None = None
        self._backend_failed: bool = False
        self._last_region: list[BackdropRect] | None = None
        self._warned: bool = False
        self._retry_pending: bool = False
        self._retry_attempts: int = 0
        self._reapply_source: int | None = None
        self._connecting()
        try:
            host.connect("destroy", self._on_destroy)
        except (AttributeError, TypeError):
            pass

    @property
    def backend(self) -> BackdropBackend | None:
        """The active compositor blur backend, if created."""
        return self._backend

    @property
    def last_region(self) -> list[BackdropRect] | None:
        """The blur region most recently applied to the backend."""
        if self._last_region is None:
            return None
        return list(self._last_region)

    def _connecting(self) -> None:
        try:
            self.host.connect("size-allocate", self.on_size_allocate)
            self.host.connect("map-event", self._on_map_event)
            self.host.connect("unmap-event", self._on_unmap_event)
            self.host.connect("notify::visible", self._on_visible_changed)
        except (AttributeError, TypeError):
            pass

    def _cancel_reapply(self) -> None:
        if self._reapply_source is None:
            return
        try:
            GLib.source_remove(self._reapply_source)
        except Exception:
            logger.debug(
                "Could not remove backdrop reapply source", exc_info=True
            )
        self._reapply_source = None

    def _schedule_region_reapply(self) -> None:
        self._cancel_reapply()
        self._reapply_source = GLib.timeout_add(
            80, self._delayed_reapply_region
        )

    def _delayed_reapply_region(self) -> bool:
        self._reapply_source = None
        if not self._should_apply():
            return False
        # Re-send the same geometry after GTK has committed the resized
        # buffer; some compositors retain the blur shape from the previous
        # frame if the blur region was updated during size-allocate.
        self._last_region = None
        self._apply_region()
        return False

    def on_size_allocate(self, _widget: Any, allocation: Any = None) -> bool:
        """Apply the blur region for the supplied widget allocation."""
        if self._should_apply():
            width = getattr(allocation, "width", None)
            height = getattr(allocation, "height", None)
            self._apply_region(width, height)
            self._schedule_region_reapply()
        return False

    def _on_map_event(self, _widget: Any, _event: Any) -> bool:
        self._refresh()
        return False

    def _schedule_retry(self) -> None:
        if self._retry_pending or self._retry_attempts >= 3:
            return
        self._retry_attempts += 1
        self._retry_pending = True
        GLib.idle_add(self._retry_apply_region)

    def _retry_apply_region(self) -> bool:
        self._retry_pending = False
        if self._should_apply() and self._last_region is None:
            self._apply_region()
        return False

    def _suspend_backend(self) -> None:
        """Forget the compositor region without touching an unmapping surface."""
        self._cancel_reapply()
        self._last_region = None
        self._retry_attempts = 0
        backend = self._backend
        if backend is None:
            return
        try:
            backend.suspend()
        except Exception:
            logger.debug("Could not suspend backdrop backend", exc_info=True)

    def _on_unmap_event(self, _widget: Any, _event: Any) -> bool:
        self._suspend_backend()
        return False

    def _on_visible_changed(self, _widget: Any, _pspec: Any) -> bool:
        if self._should_apply():
            self._refresh()
        else:
            self._suspend_backend()
        return False

    def _on_destroy(self, _widget: Any) -> None:
        self.close()

    def close(self) -> None:
        self._cancel_reapply()
        backend = self._backend
        self._backend = None
        self._last_region = None
        if backend is not None:
            try:
                backend.clear()
            except Exception:
                logger.debug(
                    "Could not clear backdrop backend", exc_info=True
                )
            try:
                backend.close()
            except Exception:
                logger.debug(
                    "Could not close backdrop backend", exc_info=True
                )

    def refresh(self) -> None:
        """Re-apply the current effect using the latest window geometry."""
        self._refresh()

    def update(
        self,
        style: StyleSpec,
        params: Mapping[str, Any] | None,
        opacity: float = 0.9,
    ) -> None:
        """Remember the active style and apply its backdrop effects."""
        self._cancel_reapply()
        self._style = style
        self._params = dict(params or {})
        try:
            self._opacity = max(0.0, min(1.0, float(opacity)))
        except (TypeError, ValueError):
            self._opacity = 0.9
        self._retry_attempts = 0
        self._refresh()

    def _effects(self) -> dict[str, Any]:
        style = self._style
        if style is None:
            return {}
        try:
            effects = style.resolve_effects(self._params)
        except Exception as exc:
            logger.warning("Theme effect error: %s", exc)
            return {}
        return effects if isinstance(effects, dict) else {}

    def _requested_blur(self) -> bool:
        return bool(self._effects().get("backdrop_blur", False))

    def _is_visible(self) -> bool:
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

    def _should_apply(self) -> bool:
        if self.host.lockscreen_mode:
            return False
        # Global opacity below 1 temporarily suspends blur; it is restored
        # when the global opacity returns to 1.00.
        if self._opacity < 0.9995:
            return False
        if not self._requested_blur():
            return False
        return self._is_visible()

    def _warn_unavailable(self, detail: str) -> None:
        if self._warned:
            return
        self._warned = True
        # Warning banners are created later in the window construction order.
        banner = getattr(self.host, "theme_warning_banner", None)
        if banner is not None:
            banner.show_warning(
                "Backdrop blur is not available",
                detail=detail,
                dismissible=True,
            )

    def _refresh(self) -> None:
        if not self._should_apply():
            self._clear()
            return
        desktop = self.host.desktop
        if not desktop.capabilities.backdrop_blur:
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
            backend = None
            try:
                backend = desktop.create_backdrop_blur(self.host)
            except Exception as exc:
                logger.warning("Backdrop backend error: %s", exc)
            if backend is not None and not isinstance(
                backend, BackdropBackend
            ):
                logger.warning(
                    "Backdrop backend error: create_backdrop_blur() "
                    "returned an object that does not implement "
                    "BackdropBackend."
                )
                backend = None
            if backend is None:
                self._backend_failed = True
                self._warn_unavailable(
                    "The active theme requests a blurred background, but the "
                    "compositor blur backend could not be initialized."
                )
                return
            self._backend = backend
        self._apply_region()

    def _apply_region(
        self, width: int | None = None, height: int | None = None
    ) -> None:
        if self._backend is None:
            return
        try:
            if width is None:
                width = self.host.get_allocated_width()
            if height is None:
                height = self.host.get_allocated_height()
            width = int(width)
            height = int(height)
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
            logger.warning("Backdrop blur update failed: %s", exc)
            applied = False
        if not applied:
            # The window surface may not be ready yet during a map event;
            # retry silently on idle instead of showing a false warning.
            self._last_region = None
            self._schedule_retry()
            return
        self._last_region = region
        self._retry_attempts = 0

    def _clear(self) -> None:
        self._cancel_reapply()
        self._last_region = None
        backend = self._backend
        if backend is not None:
            try:
                backend.clear()
            except Exception:
                logger.debug(
                    "Could not clear backdrop backend", exc_info=True
                )
