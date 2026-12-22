"""Lightweight X11 screen capture and mouse/keyboard control for Linux (X11)."""

from __future__ import annotations

import base64
import io
import threading
import time
from typing import Optional, Tuple

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GLib  # noqa: E402
from PIL import Image  # noqa: E402

try:
    from Xlib import X, XK, display as xdisplay  # type: ignore
    from Xlib.ext import xtest  # type: ignore

    HAS_XLIB = True
except Exception:
    HAS_XLIB = False


KEY_ALIAS_MAP = {
    "enter": "Return",
    "return": "Return",
    "esc": "Escape",
    "escape": "Escape",
    "space": "space",
    "tab": "Tab",
    "backspace": "BackSpace",
    "bksp": "BackSpace",
    "delete": "Delete",
    "del": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "pageup": "Page_Up",
    "pgup": "Page_Up",
    "pagedown": "Page_Down",
    "pgdn": "Page_Down",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "ctrl": "Control_L",
    "control": "Control_L",
    "control_l": "Control_L",
    "control_r": "Control_R",
    "alt": "Alt_L",
    "alt_l": "Alt_L",
    "alt_r": "Alt_R",
    "shift": "Shift_L",
    "shift_l": "Shift_L",
    "shift_r": "Shift_R",
    "super": "Super_L",
    "win": "Super_L",
    "meta": "Super_L",
    "cmd": "Super_L",
    "capslock": "Caps_Lock",
    "plus": "plus",
    "minus": "minus",
    "equal": "equal",
    "slash": "slash",
    "backslash": "backslash",
    "comma": "comma",
    "period": "period",
    "dot": "period",
    **{f"f{i}": f"F{i}" for i in range(1, 13)},
}

BUTTON_MAP = {"left": 1, "middle": 2, "right": 3}


class X11Controller:
    """Thread-safe X11 automation controller (no sudo or xdotool needed)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._dpy = None
        self._root = None
        self._screen_w = 1920
        self._screen_h = 1080
        self._init_display()

    def _init_display(self) -> None:
        if HAS_XLIB:
            try:
                self._dpy = xdisplay.Display()
                self._root = self._dpy.screen().root
                geom = self._root.get_geometry()
                self._screen_w = int(geom.width)
                self._screen_h = int(geom.height)
                return
            except Exception:
                self._dpy = None
        try:
            disp = Gdk.Display.get_default()
            if disp and disp.get_n_monitors() > 0:
                g = disp.get_monitor(0).get_geometry()
                self._screen_w = int(g.width)
                self._screen_h = int(g.height)
        except Exception:
            pass

    @property
    def screen_size(self) -> Tuple[int, int]:
        return (self._screen_w, self._screen_h)

    @property
    def available(self) -> bool:
        return self._dpy is not None

    def get_pointer(self) -> Tuple[int, int]:
        with self._lock:
            if not self._dpy or not self._root:
                return (0, 0)
            data = self._root.query_pointer()
            return (int(data.root_x), int(data.root_y))

    def clamp_coords(self, x: int, y: int) -> Tuple[int, int]:
        return (max(0, min(self._screen_w - 1, int(x))), max(0, min(self._screen_h - 1, int(y))))

    def move_mouse(self, x: int, y: int, smooth: bool = False) -> Tuple[int, int]:
        tx, ty = self.clamp_coords(x, y)
        if not self._dpy:
            raise RuntimeError("X11 XTest mavjud emas (python-xlib kerak).")
        if smooth:
            sx, sy = self.get_pointer()
            steps = 10
            for i in range(1, steps + 1):
                nx = int(sx + (tx - sx) * (i / steps))
                ny = int(sy + (ty - sy) * (i / steps))
                with self._lock:
                    xtest.fake_input(self._dpy, X.MotionNotify, x=nx, y=ny)
                    self._dpy.sync()
                time.sleep(0.012)
        else:
            with self._lock:
                xtest.fake_input(self._dpy, X.MotionNotify, x=tx, y=ty)
                self._dpy.sync()
        return (tx, ty)

    def click(self, x: Optional[int] = None, y: Optional[int] = None, button: str = "left", clicks: int = 1) -> Tuple[int, int]:
        if x is not None and y is not None:
            cx, cy = self.move_mouse(x, y, smooth=True)
            time.sleep(0.04)
        else:
            cx, cy = self.get_pointer()
        btn = BUTTON_MAP.get(button.lower(), 1)
        with self._lock:
            if not self._dpy:
                raise RuntimeError("X11 XTest mavjud emas.")
            for i in range(max(1, clicks)):
                xtest.fake_input(self._dpy, X.ButtonPress, btn)
                self._dpy.sync()
                time.sleep(0.03)
                xtest.fake_input(self._dpy, X.ButtonRelease, btn)
                self._dpy.sync()
                if i + 1 < clicks:
                    time.sleep(0.07)
        return (cx, cy)

    def drag(self, x1: int, y1: int, x2: int, y2: int, button: str = "left", steps: int = 16) -> None:
        self.move_mouse(x1, y1, smooth=False)
        btn = BUTTON_MAP.get(button.lower(), 1)
        tx, ty = self.clamp_coords(x2, y2)
        with self._lock:
            if not self._dpy:
                raise RuntimeError("X11 XTest mavjud emas.")
            xtest.fake_input(self._dpy, X.ButtonPress, btn)
            self._dpy.sync()
        time.sleep(0.05)
        for i in range(1, max(2, steps) + 1):
            nx = int(x1 + (tx - x1) * (i / steps))
            ny = int(y1 + (ty - y1) * (i / steps))
            with self._lock:
                xtest.fake_input(self._dpy, X.MotionNotify, x=nx, y=ny)
                self._dpy.sync()
            time.sleep(0.014)
        with self._lock:
            xtest.fake_input(self._dpy, X.ButtonRelease, btn)
            self._dpy.sync()

    def scroll(self, clicks: int = -3, x: Optional[int] = None, y: Optional[int] = None) -> None:
        if x is not None and y is not None:
            self.move_mouse(x, y, smooth=False)
        btn = 4 if clicks > 0 else 5
        with self._lock:
            if not self._dpy:
                raise RuntimeError("X11 XTest mavjud emas.")
            for _ in range(max(1, abs(int(clicks)))):
                xtest.fake_input(self._dpy, X.ButtonPress, btn)
                self._dpy.sync()
                xtest.fake_input(self._dpy, X.ButtonRelease, btn)
                self._dpy.sync()
                time.sleep(0.025)

    def _keysym_for_name(self, name: str) -> int:
        clean = name.strip()
        mapped = KEY_ALIAS_MAP.get(clean.lower(), clean)
        sym = XK.string_to_keysym(mapped)
        if sym == 0 and len(clean) == 1:
            code = ord(clean)
            sym = (0x01000000 | code) if code >= 0x80 else code
        return sym

    def _type_char(self, ch: str) -> bool:
        if not self._dpy:
            return False
        if ch == "\n":
            return self.press_key("Return")
        if ch == "\t":
            return self.press_key("Tab")
        sym = self._keysym_for_name(ch)
        if sym == 0:
            return False
        kc = self._dpy.keysym_to_keycode(sym)
        if kc == 0:
            return False
        kc_normal = self._dpy.keycode_to_keysym(kc, 0)
        kc_shifted = self._dpy.keycode_to_keysym(kc, 1)
        need_shift = (sym != kc_normal and sym == kc_shifted) or (ch.isupper() and kc_normal != sym)
        shift_kc = self._dpy.keysym_to_keycode(XK.XK_Shift_L)
        with self._lock:
            if need_shift and shift_kc:
                xtest.fake_input(self._dpy, X.KeyPress, shift_kc)
                self._dpy.sync()
            xtest.fake_input(self._dpy, X.KeyPress, kc)
            self._dpy.sync()
            xtest.fake_input(self._dpy, X.KeyRelease, kc)
            self._dpy.sync()
            if need_shift and shift_kc:
                xtest.fake_input(self._dpy, X.KeyRelease, shift_kc)
                self._dpy.sync()
        return True

    def type_text(self, text: str, interval: float = 0.015) -> bool:
        if not self._dpy:
            raise RuntimeError("X11 XTest mavjud emas.")
        missing = False
        for ch in text:
            if not self._type_char(ch):
                missing = True
                break
            if interval > 0:
                time.sleep(interval)
        if missing:
            if self.set_clipboard(text):
                time.sleep(0.08)
                self.hotkey("ctrl", "v")
                return True
            return False
        return True

    def press_key(self, key_name: str) -> bool:
        if not self._dpy:
            raise RuntimeError("X11 XTest mavjud emas.")
        sym = self._keysym_for_name(key_name)
        if sym == 0:
            return False
        kc = self._dpy.keysym_to_keycode(sym)
        if kc == 0:
            return False
        with self._lock:
            xtest.fake_input(self._dpy, X.KeyPress, kc)
            self._dpy.sync()
            time.sleep(0.025)
            xtest.fake_input(self._dpy, X.KeyRelease, kc)
            self._dpy.sync()
        return True

    def hotkey(self, *keys: str) -> bool:
        if not self._dpy or not keys:
            return False
        codes = []
        for k in keys:
            for part in k.split("+"):
                part = part.strip()
                if not part:
                    continue
                sym = self._keysym_for_name(part)
                if sym == 0:
                    return False
                kc = self._dpy.keysym_to_keycode(sym)
                if kc == 0:
                    return False
                codes.append(kc)
        if not codes:
            return False
        with self._lock:
            for kc in codes:
                xtest.fake_input(self._dpy, X.KeyPress, kc)
                self._dpy.sync()
                time.sleep(0.02)
            for kc in reversed(codes):
                xtest.fake_input(self._dpy, X.KeyRelease, kc)
                self._dpy.sync()
                time.sleep(0.015)
        return True

    def set_clipboard(self, text: str) -> bool:
        done = threading.Event()
        result = {"ok": False}

        def _do() -> bool:
            try:
                gi.require_version("Gtk", "3.0")
                from gi.repository import Gtk

                cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                cb.set_text(text, -1)
                cb.store()
                result["ok"] = True
            except Exception:
                result["ok"] = False
            finally:
                done.set()
            return False

        GLib.idle_add(_do)
        done.wait(timeout=1.5)
        return result["ok"]

    def capture_screen_pil(self, max_width: int = 1280) -> Image.Image:
        if self._dpy and self._root:
            try:
                with self._lock:
                    raw = self._root.get_image(0, 0, self._screen_w, self._screen_h, X.ZPixmap, 0xFFFFFFFF)
                img = Image.frombytes("RGB", (self._screen_w, self._screen_h), raw.data, "raw", "BGRX")
                if max_width and img.width > max_width:
                    ratio = max_width / float(img.width)
                    img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)
                return img
            except Exception:
                pass

        result: dict[str, Optional[Image.Image]] = {"img": None}
        done = threading.Event()

        def _capture_gdk() -> bool:
            try:
                win = Gdk.get_default_root_window()
                w, h = win.get_width(), win.get_height()
                pb = Gdk.pixbuf_get_from_window(win, 0, 0, w, h)
                if pb is not None:
                    data = pb.get_pixels()
                    stride = pb.get_rowstride()
                    n_chan = pb.get_n_channels()
                    mode = "RGBA" if n_chan == 4 else "RGB"
                    img = Image.frombytes(mode, (w, h), data, "raw", mode, stride)
                    if mode == "RGBA":
                        img = img.convert("RGB")
                    if max_width and img.width > max_width:
                        ratio = max_width / float(img.width)
                        img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)
                    result["img"] = img
            finally:
                done.set()
            return False

        GLib.idle_add(_capture_gdk)
        done.wait(timeout=3.0)
        if result["img"] is None:
            raise RuntimeError("Ekranni suratga olib bo'lmadi.")
        return result["img"]

    def capture_screen_jpeg(self, max_width: int = 1280, quality: int = 70) -> Tuple[bytes, int, int, float]:
        img = self.capture_screen_pil(max_width=max_width)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        scale = self._screen_w / float(img.width) if img.width else 1.0
        return (buf.getvalue(), img.width, img.height, scale)

    def capture_screen_b64(self, max_width: int = 1280, quality: int = 70) -> Tuple[str, int, int]:
        raw, w, h, _ = self.capture_screen_jpeg(max_width=max_width, quality=quality)
        return (base64.b64encode(raw).decode("ascii"), w, h)

    def is_key_pressed(self, key_name: str) -> bool:
        if not self._dpy:
            return False
        sym = self._keysym_for_name(key_name)
        if sym == 0:
            return False
        with self._lock:
            try:
                kc = self._dpy.keysym_to_keycode(sym)
                if not kc:
                    return False
                keymap = self._dpy.query_keymap()
                return bool(keymap[kc // 8] & (1 << (kc % 8)))
            except Exception:
                return False

    def is_hotkey_combo_pressed(self, combo: str) -> bool:
        parts = [p.strip() for p in combo.split("+") if p.strip()]
        return bool(parts) and all(self.is_key_pressed(p) for p in parts)

    def save_screenshot(self, path: str) -> str:
        self.capture_screen_pil(max_width=0).save(path, format="PNG")
        return path
