"""Click-through transparent GTK3/Cairo overlay for Sadovix."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402


@dataclass
class OverlayItem:
    kind: str
    data: dict[str, Any]
    created_at: float = field(default_factory=time.monotonic)
    duration: float = 1.0


class ScreenOverlay(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_app_paintable(True)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_can_focus(False)

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual and screen.is_composited():
            self.set_visual(visual)

        self._width, self._height = 1920, 1080
        disp = Gdk.Display.get_default()
        if disp and disp.get_n_monitors() > 0:
            geom = disp.get_monitor(0).get_geometry()
            self._width, self._height = geom.width, geom.height
            self.move(geom.x, geom.y)
        self.set_default_size(self._width, self._height)
        self.resize(self._width, self._height)

        self._items: list[OverlayItem] = []
        self._active_border = False
        self._border_color = (0.22, 0.84, 1.0)
        self._timer_id: int | None = None

        self.connect("draw", self._on_draw)
        self.connect("realize", self._on_realize)

    def _on_realize(self, *_args: Any) -> None:
        win = self.get_window()
        if win:
            win.input_shape_combine_region(cairo.Region(), 0, 0)
            win.set_pass_through(True)

    def _ensure_timer(self) -> None:
        if self._timer_id is None:
            self._timer_id = GLib.timeout_add(33, self._tick)

    def set_active_border(self, active: bool, color: tuple[float, float, float] = (0.22, 0.84, 1.0)) -> None:
        def _apply() -> bool:
            self._active_border = active
            self._border_color = color
            if active or self._items:
                if not self.get_visible():
                    self.show_all()
                    self._on_realize()
                self._ensure_timer()
                self.queue_draw()
            else:
                self.hide()
            return False

        GLib.idle_add(_apply)

    def add_event(self, kind: str, data: dict[str, Any]) -> None:
        def _apply() -> bool:
            dur = float(data.get("duration", 0.9 if kind == "ripple" else (0.7 if kind == "pointer" else 3.2)))
            self._items.append(OverlayItem(kind=kind, data=dict(data), duration=dur))
            if not self.get_visible():
                self.show_all()
                self._on_realize()
            self._ensure_timer()
            self.queue_draw()
            return False

        GLib.idle_add(_apply)

    def clear(self) -> None:
        def _apply() -> bool:
            self._items.clear()
            self._active_border = False
            self.queue_draw()
            self.hide()
            return False

        GLib.idle_add(_apply)

    def _tick(self) -> bool:
        now = time.monotonic()
        self._items = [it for it in self._items if (now - it.created_at) < it.duration]
        self.queue_draw()
        if not self._items and not self._active_border:
            self.hide()
            self._timer_id = None
            return False
        return True

    def _on_draw(self, _widget: Gtk.Widget, cr: cairo.Context) -> bool:
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        now = time.monotonic()
        if self._active_border:
            r, g, b = self._border_color
            pulse = 0.55 + 0.30 * math.sin(now * 3.5)
            cr.set_line_width(4.0)
            cr.set_source_rgba(r, g, b, 0.55 * pulse)
            cr.rectangle(2, 2, self._width - 4, self._height - 4)
            cr.stroke()
            cr.set_line_width(12.0)
            cr.set_source_rgba(r, g, b, 0.14 * pulse)
            cr.rectangle(6, 6, self._width - 12, self._height - 12)
            cr.stroke()

        for it in self._items:
            t = min(1.0, max(0.0, (now - it.created_at) / max(0.05, it.duration)))
            alpha = 1.0 - (t * t)
            if it.kind == "ripple":
                x, y = float(it.data.get("x", 0)), float(it.data.get("y", 0))
                rad = 12.0 + 48.0 * t
                cr.set_source_rgba(0.22, 0.84, 1.0, 0.85 * alpha)
                cr.set_line_width(3.0)
                cr.arc(x, y, rad, 0, math.tau)
                cr.stroke()
                if it.data.get("label"):
                    self._draw_badge(cr, x + 16, y - 22, str(it.data["label"]), alpha)
            elif it.kind == "pointer":
                cr.set_source_rgba(0.68, 0.50, 1.0, 0.75 * alpha)
                cr.set_line_width(2.5)
                cr.arc(float(it.data.get("x", 0)), float(it.data.get("y", 0)), 14, 0, math.tau)
                cr.stroke()
            elif it.kind == "box":
                x, y, w, h = float(it.data.get("x", 0)), float(it.data.get("y", 0)), float(it.data.get("w", 100)), float(it.data.get("h", 60))
                fade = min(1.0, alpha * 1.4)
                cr.set_source_rgba(0.22, 0.84, 1.0, 0.14 * fade)
                cr.rectangle(x, y, w, h)
                cr.fill()
                cr.set_source_rgba(0.22, 0.84, 1.0, 0.92 * fade)
                cr.set_line_width(3.0)
                cr.rectangle(x, y, w, h)
                cr.stroke()
                if it.data.get("label"):
                    self._draw_badge(cr, x, max(24, y - 8), str(it.data["label"]), fade)
            elif it.kind == "arrow":
                x1, y1, x2, y2 = float(it.data.get("x1", 0)), float(it.data.get("y1", 0)), float(it.data.get("x2", 0)), float(it.data.get("y2", 0))
                fade = min(1.0, alpha * 1.4)
                cr.set_source_rgba(1.0, 0.70, 0.25, 0.95 * fade)
                cr.set_line_width(4.0)
                cr.set_line_cap(cairo.LINE_CAP_ROUND)
                cr.move_to(x1, y1)
                cr.line_to(x2, y2)
                cr.stroke()
                ang = math.atan2(y2 - y1, x2 - x1)
                cr.move_to(x2, y2)
                cr.line_to(x2 - 16 * math.cos(ang - 0.45), y2 - 16 * math.sin(ang - 0.45))
                cr.move_to(x2, y2)
                cr.line_to(x2 - 16 * math.cos(ang + 0.45), y2 - 16 * math.sin(ang + 0.45))
                cr.stroke()
                if it.data.get("label"):
                    self._draw_badge(cr, (x1 + x2) / 2, (y1 + y2) / 2 - 12, str(it.data["label"]), fade)
        return False

    def _draw_badge(self, cr: cairo.Context, x: float, y: float, text: str, alpha: float) -> None:
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(13)
        ext = cr.text_extents(text)
        bw, bh = ext.width + 16, ext.height + 10
        bx = max(8, min(self._width - bw - 8, x))
        by = max(8, min(self._height - bh - 8, y - bh))
        cr.set_source_rgba(0.05, 0.08, 0.16, 0.90 * alpha)
        cr.rectangle(bx, by, bw, bh)
        cr.fill()
        cr.set_source_rgba(0.22, 0.84, 1.0, 0.90 * alpha)
        cr.set_line_width(1.2)
        cr.rectangle(bx, by, bw, bh)
        cr.stroke()
        cr.set_source_rgba(0.95, 0.97, 1.0, alpha)
        cr.move_to(bx + 8, by + bh - 6)
        cr.show_text(text)
