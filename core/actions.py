"""Full-power Linux desktop & OS action executor for Sadovix.

Capabilities:
- Mouse/keyboard automation (click, double-click, right-click, drag, scroll, type, hotkeys)
- Screen visual overlays (highlight box, arrow, click ripple)
- Universal app launcher (PATH, aliases, AND full scan of .desktop files across system, snap, flatpak, Desktop)
- Window management (list_windows, focus_window, close_window via X11 EWMH — zero extra packages)
- File system operations (list_directory, read_file, write_file)
- System controls (volume, media play/pause/next/prev, screenshot, clipboard, shell, sysinfo)
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from core.config import ConfigManager
from core.x11_control import X11Controller

DANGEROUS_PATTERNS = [
    r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r|--recursive)\b",
    r"\bsudo\b",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bpoweroff\b",
    r"\binit\s+0\b",
    r"\bchmod\s+-R\s+777\s+/",
    r"\bchown\s+-R\s+.*\s+/",
    r"\bkillall\b",
    r">\s*/dev/sd",
    r">\s*/dev/nvme",
]

APP_ALIASES: dict[str, list[str]] = {
    "chrome": ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"],
    "google chrome": ["google-chrome", "google-chrome-stable", "chromium"],
    "browser": ["google-chrome", "firefox", "chromium"],
    "brauzer": ["google-chrome", "firefox", "chromium"],
    "firefox": ["firefox"],
    "terminal": ["xfce4-terminal", "gnome-terminal", "konsole", "x-terminal-emulator"],
    "files": ["thunar", "nautilus", "dolphin", "nemo"],
    "file manager": ["thunar", "nautilus", "dolphin", "nemo"],
    "fayl": ["thunar", "nautilus", "dolphin", "nemo"],
    "fayllar": ["thunar", "nautilus", "dolphin", "nemo"],
    "thunar": ["thunar"],
    "calculator": ["galculator", "gnome-calculator", "kcalc"],
    "kalkulyator": ["galculator", "gnome-calculator", "kcalc"],
    "editor": ["mousepad", "gedit", "kate", "code"],
    "notepad": ["mousepad", "gedit", "kate"],
    "bloknot": ["mousepad", "gedit", "kate"],
    "vscode": ["code"],
    "vs code": ["code"],
    "code": ["code"],
    "pycharm": ["pycharm", "pycharm-community", "pycharm-professional"],
    "settings": ["xfce4-settings-manager", "gnome-control-center", "systemsettings"],
    "sozlamalar": ["xfce4-settings-manager", "gnome-control-center", "systemsettings"],
    "telegram": ["telegram-desktop", "Telegram"],
    "steam": ["steam"],
    "discord": ["discord"],
    "spotify": ["spotify"],
    "vlc": ["vlc"],
    "music": ["parole", "vlc", "rhythmbox"],
}

DESKTOP_DIRS = [
    Path("/usr/share/applications"),
    Path("/usr/local/share/applications"),
    Path("/var/lib/snapd/desktop/applications"),
    Path("/var/lib/flatpak/exports/share/applications"),
    Path.home() / ".local/share/applications",
    Path.home() / ".local/share/flatpak/exports/share/applications",
    Path.home() / "Desktop",
]


def is_dangerous_command(cmd: str) -> bool:
    low = cmd.strip().lower()
    return any(re.search(pat, low) for pat in DANGEROUS_PATTERNS)


def _spawn_detached(cmd: list[str], cwd: Optional[str] = None) -> None:
    """Launch a GUI application completely detached so it never blocks the agent."""
    env = os.environ.copy()
    env.setdefault("DISPLAY", ":0.0")
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
        cwd=cwd or str(Path.home()),
        env=env,
    )


def _parse_desktop_file(path: Path) -> Optional[dict[str, str]]:
    """Minimal .desktop parser (Name, Exec, NoDisplay)."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None
    in_entry = False
    info: dict[str, str] = {"desktop_id": path.name, "path": str(path)}
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("["):
            in_entry = s == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k in ("Name", "Exec", "GenericName", "NoDisplay", "Type"):
            info.setdefault(k, v.strip())
    if info.get("Type") and info["Type"] != "Application":
        return None
    if info.get("NoDisplay", "").lower() == "true":
        return None
    if not info.get("Name") or not info.get("Exec"):
        return None
    return info


def _clean_desktop_exec(exec_line: str) -> list[str]:
    """Strip freedesktop field codes (%u, %U, %f, %F, etc.) from Exec= line."""
    try:
        parts = shlex.split(exec_line)
    except Exception:
        parts = exec_line.split()
    return [p for p in parts if not (len(p) == 2 and p.startswith("%") and p[1].isalpha())]


def scan_installed_apps() -> list[dict[str, str]]:
    """Discover all GUI applications installed on this Linux system."""
    seen: set[str] = set()
    apps: list[dict[str, str]] = []
    for d in DESKTOP_DIRS:
        if not d.exists():
            continue
        try:
            for f in d.glob("*.desktop"):
                entry = _parse_desktop_file(f)
                if not entry:
                    continue
                key = entry["Name"].lower()
                if key in seen:
                    continue
                seen.add(key)
                apps.append(entry)
        except Exception:
            continue
    return sorted(apps, key=lambda x: x["Name"].lower())


class ActionExecutor:
    def __init__(
        self,
        x11: X11Controller,
        config: ConfigManager,
        on_overlay: Optional[Callable[[str, dict[str, Any]], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        confirm_callback: Optional[Callable[[str, str], bool]] = None,
    ) -> None:
        self.x11 = x11
        self.config = config
        self.on_overlay = on_overlay
        self.on_status = on_status
        self.confirm_callback = confirm_callback
        self._last_img_size = (1280, 720)
        self._app_cache: Optional[list[dict[str, str]]] = None

    def _get_apps(self, refresh: bool = False) -> list[dict[str, str]]:
        if self._app_cache is None or refresh:
            self._app_cache = scan_installed_apps()
        return self._app_cache

    def set_last_image_size(self, w: int, h: int) -> None:
        if w > 0 and h > 0:
            self._last_img_size = (w, h)

    def _to_screen_coords(self, x: float, y: float, coord_space: str = "image") -> tuple[int, int]:
        sw, sh = self.x11.screen_size
        if coord_space == "normalized":
            return self.x11.clamp_coords(int((x / 1000.0) * sw), int((y / 1000.0) * sh))
        if coord_space == "screen":
            return self.x11.clamp_coords(int(x), int(y))
        iw, ih = self._last_img_size
        return self.x11.clamp_coords(int(x * (sw / float(iw))), int(y * (sh / float(ih))))

    def _emit_overlay(self, kind: str, payload: dict[str, Any]) -> None:
        if self.on_overlay:
            try:
                self.on_overlay(kind, payload)
            except Exception:
                pass

    def _emit_status(self, text: str) -> None:
        if self.on_status:
            try:
                self.on_status(text)
            except Exception:
                pass

    def execute(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            handler = getattr(self, f"tool_{name}", None)
            if not handler:
                return {"ok": False, "error": f"Unknown tool: {name}"}
            return handler(**args)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # --- Mouse & Keyboard ---

    def tool_click(self, x: float, y: float, button: str = "left", clicks: int = 1, coord_space: str = "normalized", label: str = "") -> dict[str, Any]:
        sx, sy = self._to_screen_coords(x, y, coord_space)
        self._emit_status(f"Click ({sx}, {sy})")
        if self.config.get("show_click_ripples", True):
            self._emit_overlay("ripple", {"x": sx, "y": sy, "label": label or button})
        time.sleep(0.06)
        cx, cy = self.x11.click(sx, sy, button=button, clicks=int(clicks))
        return {"ok": True, "x": cx, "y": cy, "button": button, "clicks": clicks}

    def tool_move_mouse(self, x: float, y: float, coord_space: str = "normalized") -> dict[str, Any]:
        sx, sy = self._to_screen_coords(x, y, coord_space)
        cx, cy = self.x11.move_mouse(sx, sy, smooth=True)
        if self.config.get("show_click_ripples", True):
            self._emit_overlay("pointer", {"x": cx, "y": cy})
        return {"ok": True, "x": cx, "y": cy}

    def tool_drag(self, x1: float, y1: float, x2: float, y2: float, button: str = "left", coord_space: str = "normalized") -> dict[str, Any]:
        sx1, sy1 = self._to_screen_coords(x1, y1, coord_space)
        sx2, sy2 = self._to_screen_coords(x2, y2, coord_space)
        self._emit_status("Dragging...")
        self._emit_overlay("arrow", {"x1": sx1, "y1": sy1, "x2": sx2, "y2": sy2, "label": ""})
        self.x11.drag(sx1, sy1, sx2, sy2, button=button)
        return {"ok": True, "from": [sx1, sy1], "to": [sx2, sy2]}

    def tool_scroll(self, amount: int = -4, x: Optional[float] = None, y: Optional[float] = None, coord_space: str = "normalized") -> dict[str, Any]:
        sx = sy = None
        if x is not None and y is not None:
            sx, sy = self._to_screen_coords(x, y, coord_space)
        self.x11.scroll(int(amount), sx, sy)
        return {"ok": True, "amount": int(amount)}

    def tool_type_text(self, text: str, press_enter: bool = False) -> dict[str, Any]:
        self._emit_status(f"Typing: {text[:24]}")
        ok = self.x11.type_text(text)
        if press_enter:
            time.sleep(0.06)
            self.x11.press_key("Return")
        return {"ok": ok, "typed": text, "press_enter": press_enter}

    def tool_press_key(self, key: str) -> dict[str, Any]:
        self._emit_status(f"Key: {key}")
        ok = self.x11.hotkey(*[p.strip() for p in key.split("+")]) if "+" in key else self.x11.press_key(key)
        return {"ok": ok, "key": key}

    def tool_wait(self, seconds: float = 1.0) -> dict[str, Any]:
        secs = max(0.1, min(10.0, float(seconds)))
        time.sleep(secs)
        return {"ok": True, "waited": secs}

    # --- Visual Overlays ---

    def tool_highlight_area(self, x: float, y: float, width: float, height: float, label: str = "", coord_space: str = "normalized", duration: float = 3.5) -> dict[str, Any]:
        sw, sh = self.x11.screen_size
        if coord_space == "normalized":
            sx, sy, bw, bh = int(x * sw / 1000.0), int(y * sh / 1000.0), int(width * sw / 1000.0), int(height * sh / 1000.0)
        elif coord_space == "screen":
            sx, sy, bw, bh = int(x), int(y), int(width), int(height)
        else:
            iw, ih = self._last_img_size
            sx, sy, bw, bh = int(x * sw / iw), int(y * sh / ih), int(width * sw / iw), int(height * sh / ih)
        self._emit_overlay("box", {"x": sx, "y": sy, "w": max(20, bw), "h": max(20, bh), "label": label, "duration": duration})
        return {"ok": True, "box": [sx, sy, bw, bh], "label": label}

    def tool_point_arrow(self, x1: float, y1: float, x2: float, y2: float, label: str = "", coord_space: str = "normalized", duration: float = 3.5) -> dict[str, Any]:
        sx1, sy1 = self._to_screen_coords(x1, y1, coord_space)
        sx2, sy2 = self._to_screen_coords(x2, y2, coord_space)
        self._emit_overlay("arrow", {"x1": sx1, "y1": sy1, "x2": sx2, "y2": sy2, "label": label, "duration": duration})
        return {"ok": True, "from": [sx1, sy1], "to": [sx2, sy2], "label": label}

    # --- Universal App Launcher & Window Management ---

    def tool_list_apps(self) -> dict[str, Any]:
        apps = self._get_apps(refresh=True)
        return {"ok": True, "count": len(apps), "apps": [a["Name"] for a in apps[:80]]}

    def tool_open_app(self, app_name: str, args: str = "") -> dict[str, Any]:
        query = (app_name or "").strip()
        if not query:
            return {"ok": False, "error": "Empty app name"}
        low = query.lower()
        extra = shlex.split(args) if args else []

        # 1. Alias & exact PATH binary lookup
        candidates = list(APP_ALIASES.get(low, []))
        if query not in candidates:
            candidates.append(query)
        if low not in candidates:
            candidates.append(low)

        for cand in candidates:
            resolved = shutil.which(cand)
            if resolved:
                _spawn_detached([resolved, *extra])
                self._emit_status(f"Opened: {cand}")
                return {"ok": True, "opened": cand, "method": "path"}

        # 2. Check Desktop standalone executables (e.g. ~/Desktop/Telegram)
        desktop = Path.home() / "Desktop"
        if desktop.exists():
            for item in desktop.iterdir():
                if item.is_file() and os.access(item, os.X_OK) and not item.name.endswith(".desktop"):
                    if low in item.name.lower():
                        _spawn_detached([str(item), *extra], cwd=str(desktop))
                        self._emit_status(f"Opened: {item.name}")
                        return {"ok": True, "opened": item.name, "method": "desktop_bin"}

        # 3. Scan all .desktop entries (exact match first, then substring)
        apps = self._get_apps()
        match = next((a for a in apps if a["Name"].lower() == low), None)
        if not match:
            match = next((a for a in apps if low in a["Name"].lower() or low in a["desktop_id"].lower()), None)
        if not match:
            # Refresh cache once in case app was just installed
            apps = self._get_apps(refresh=True)
            match = next((a for a in apps if low in a["Name"].lower() or low in a["desktop_id"].lower()), None)

        if match:
            cmd = _clean_desktop_exec(match["Exec"])
            if cmd:
                if shutil.which("gtk-launch") and "/Desktop/" not in match["path"]:
                    _spawn_detached(["gtk-launch", match["desktop_id"].replace(".desktop", "")])
                else:
                    _spawn_detached(cmd + extra)
                self._emit_status(f"Opened: {match['Name']}")
                return {"ok": True, "opened": match["Name"], "method": "desktop_entry"}

        # 4. Last fallback: open as URL if user said e.g. "YouTube" / "Telegram Web"
        if "." in query and " " not in query:
            return self.tool_open_url(query)

        return {"ok": False, "error": f"App not found: {query}. Try calling list_apps to see installed apps."}

    def tool_list_windows(self) -> dict[str, Any]:
        """List all visible open desktop windows via X11 EWMH."""
        dpy = getattr(self.x11, "_dpy", None)
        root = getattr(self.x11, "_root", None)
        if not dpy or not root:
            return {"ok": False, "error": "X11 not available"}
        try:
            from Xlib import X  # type: ignore

            net_clients = dpy.intern_atom("_NET_CLIENT_LIST")
            net_name = dpy.intern_atom("_NET_WM_NAME")
            prop = root.get_full_property(net_clients, X.AnyPropertyType)
            wins = []
            for wid in (prop.value if prop else []):
                w = dpy.create_resource_object("window", int(wid))
                title = ""
                try:
                    np = w.get_full_property(net_name, 0)
                    if np and np.value:
                        title = np.value.decode("utf-8", errors="ignore") if isinstance(np.value, bytes) else str(np.value)
                    else:
                        title = w.get_wm_name() or ""
                except Exception:
                    title = ""
                if title:
                    wins.append({"id": hex(int(wid)), "title": title})
            return {"ok": True, "windows": wins}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def tool_focus_window(self, title: str) -> dict[str, Any]:
        """Bring a window whose title contains `title` to the front."""
        dpy = getattr(self.x11, "_dpy", None)
        root = getattr(self.x11, "_root", None)
        if not dpy or not root:
            return {"ok": False, "error": "X11 not available"}
        res = self.tool_list_windows()
        low = title.strip().lower()
        target = next((w for w in res.get("windows", []) if low in w["title"].lower()), None)
        if not target:
            return {"ok": False, "error": f"Window not found: {title}"}
        try:
            from Xlib import X, protocol  # type: ignore

            wid = int(target["id"], 16)
            win = dpy.create_resource_object("window", wid)
            ev = protocol.event.ClientMessage(
                window=win,
                client_type=dpy.intern_atom("_NET_ACTIVE_WINDOW"),
                data=(32, [2, X.CurrentTime, 0, 0, 0]),
            )
            root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
            dpy.sync()
            return {"ok": True, "focused": target["title"]}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def tool_open_url(self, url: str) -> dict[str, Any]:
        target = url.strip()
        if not target.startswith(("http://", "https://")):
            target = "https://" + target
        _spawn_detached(["xdg-open", target])
        self._emit_status(f"Opening: {target[:28]}")
        return {"ok": True, "url": target}

    # --- File System Tools ---

    def tool_list_directory(self, path: str = "~") -> dict[str, Any]:
        p = Path(path).expanduser()
        if not p.exists():
            return {"ok": False, "error": f"Not found: {p}"}
        entries = []
        for it in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:100]:
            entries.append(f"{'[DIR] ' if it.is_dir() else ''}{it.name}")
        return {"ok": True, "path": str(p), "entries": entries}

    def tool_read_file(self, path: str) -> dict[str, Any]:
        p = Path(path).expanduser()
        if not p.is_file():
            return {"ok": False, "error": f"File not found: {p}"}
        content = p.read_text(encoding="utf-8", errors="ignore")[:8000]
        return {"ok": True, "path": str(p), "content": content}

    def tool_write_file(self, path: str, content: str) -> dict[str, Any]:
        p = Path(path).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return {"ok": True, "path": str(p), "bytes": len(content.encode("utf-8"))}

    # --- System, Media & Shell ---

    def tool_set_volume(self, action: str = "up", percent: int = 10) -> dict[str, Any]:
        act = action.lower()
        if act == "mute":
            subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"], check=False)
            return {"ok": True, "action": "mute_toggle"}
        if act == "set":
            p = max(0, min(150, int(percent)))
            subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{p}%"], check=False)
            return {"ok": True, "volume": f"{p}%"}
        sign = "+" if act == "up" else "-"
        p = max(1, min(50, int(percent)))
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{sign}{p}%"], check=False)
        return {"ok": True, "delta": f"{sign}{p}%"}

    def tool_media_control(self, action: str = "play_pause") -> dict[str, Any]:
        key_map = {
            "play_pause": "XF86AudioPlay",
            "play": "XF86AudioPlay",
            "pause": "XF86AudioPause",
            "next": "XF86AudioNext",
            "prev": "XF86AudioPrev",
            "previous": "XF86AudioPrev",
            "stop": "XF86AudioStop",
        }
        ks = key_map.get(action.lower(), "XF86AudioPlay")
        ok = self.x11.press_key(ks)
        return {"ok": ok, "action": action}

    def tool_take_screenshot(self, filename: str = "") -> dict[str, Any]:
        pics = Path.home() / "Pictures"
        pics.mkdir(parents=True, exist_ok=True)
        fname = filename.strip() or f"sadovix_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        if not fname.endswith(".png"):
            fname += ".png"
        path = str(pics / fname)
        self.x11.save_screenshot(path)
        self._emit_status("Screenshot saved")
        return {"ok": True, "path": path}

    def tool_run_shell(self, command: str) -> dict[str, Any]:
        cmd = command.strip()
        if not cmd:
            return {"ok": False, "error": "Empty command"}
        if self.config.get("confirm_dangerous_shell", True) and is_dangerous_command(cmd):
            if self.confirm_callback:
                allowed = self.confirm_callback(
                    "Confirm sensitive command",
                    f"Sadovix wants to run:\n\n{cmd}\n\nAllow?",
                )
                if not allowed:
                    return {"ok": False, "error": "Cancelled by user."}
            else:
                return {"ok": False, "error": "Blocked without confirmation."}
        self._emit_status(f"Shell: {cmd[:24]}")
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=20, cwd=str(Path.home()))
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "")[-2500:],
            "stderr": (proc.stderr or "")[-1200:],
        }

    def tool_get_system_info(self) -> dict[str, Any]:
        info: dict[str, Any] = {"screen": f"{self.x11.screen_size[0]}x{self.x11.screen_size[1]}", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        try:
            info["memory"] = subprocess.check_output(["free", "-h"], text=True).splitlines()[1]
        except Exception:
            pass
        try:
            info["disk"] = subprocess.check_output(["df", "-h", "/"], text=True).splitlines()[1]
        except Exception:
            pass
        return {"ok": True, **info}
