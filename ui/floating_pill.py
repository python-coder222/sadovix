"""Floating glassmorphic pill window for Sadovix."""

from __future__ import annotations

import math
import threading
import time
from typing import Any, Optional

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from core.actions import ActionExecutor
from core.ai_brain import AIBrain
from core.config import ConfigManager
from core.i18n import tr
from core.live_gemini import GeminiLiveSession
from core.voice import VoiceEngine
from core.x11_control import X11Controller
from ui.overlay import ScreenOverlay
from ui.settings_dialog import SettingsDialog
from ui.styles import PILL_CSS

STATE_COLORS = {
    "idle": (0.35, 0.70, 1.0),
    "listening": (0.22, 0.84, 1.0),
    "thinking": (0.68, 0.50, 1.0),
    "speaking": (0.23, 0.91, 0.66),
    "acting": (1.0, 0.70, 0.25),
    "live": (0.22, 0.84, 1.0),
}


class VoiceOrb(Gtk.DrawingArea):
    def __init__(self) -> None:
        super().__init__()
        self.set_size_request(38, 38)
        self._state = "idle"
        self._level = 0.0
        self._smooth = 0.0
        self._phase = 0.0
        self.connect("draw", self._on_draw)
        GLib.timeout_add(40, self._animate)

    def set_state(self, state: str) -> None:
        self._state = state

    def set_level(self, level: float) -> None:
        self._level = max(0.0, min(1.0, level))

    def _animate(self) -> bool:
        self._phase += 0.10 if self._state == "idle" else 0.22
        self._smooth += (self._level - self._smooth) * 0.35
        self.queue_draw()
        return True

    def _on_draw(self, _widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cx, cy = w / 2.0, h / 2.0
        r, g, b = STATE_COLORS.get(self._state, STATE_COLORS["idle"])
        pulse = 0.5 + 0.5 * math.sin(self._phase)
        orb_r = min(15.5, 10.0 + (2.0 * pulse if self._state != "idle" else 0.7 * pulse) + self._smooth * 5.0)

        grad = cairo.RadialGradient(cx, cy, orb_r * 0.2, cx, cy, min(w, h) * 0.5)
        grad.add_color_stop_rgba(0.0, r, g, b, 0.85)
        grad.add_color_stop_rgba(0.55, r, g, b, 0.28 + 0.22 * self._smooth)
        grad.add_color_stop_rgba(1.0, r, g, b, 0.0)
        cr.set_source(grad)
        cr.arc(cx, cy, min(w, h) * 0.5, 0, math.tau)
        cr.fill()

        core = cairo.RadialGradient(cx - 3, cy - 3, 1.5, cx, cy, orb_r)
        core.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.95)
        core.add_color_stop_rgba(0.45, r, g, b, 0.95)
        core.add_color_stop_rgba(1.0, r * 0.45, g * 0.45, b * 0.65, 0.95)
        cr.set_source(core)
        cr.arc(cx, cy, orb_r, 0, math.tau)
        cr.fill()
        return False


class FloatingPillWindow(Gtk.Window):
    def __init__(self, config: ConfigManager) -> None:
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.config = config
        self.set_title("Sadovix")
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_resizable(False)
        self.get_style_context().add_class("sadovix-pill")

        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual and screen.is_composited():
            self.set_visual(visual)
        self.set_app_paintable(True)
        self._apply_css()

        self.x11 = X11Controller()
        self.overlay = ScreenOverlay()
        self.voice = VoiceEngine(on_level=self._on_audio_level)
        self.executor = ActionExecutor(
            x11=self.x11,
            config=self.config,
            on_overlay=self._on_overlay_event,
            on_status=lambda s: self._set_state("acting", s),
            confirm_callback=self._confirm_dialog_threadsafe,
        )
        self.brain = AIBrain(config=self.config, executor=self.executor, on_status=lambda s: self._set_state("thinking", s))
        self.live = GeminiLiveSession(
            config=self.config,
            executor=self.executor,
            on_status=lambda s: self._set_state("live", s),
            on_transcript=lambda r, t: self._show_transcript(user_text=t if r == "Siz" else None, agent_text=t if r != "Siz" else None),
            on_level=self._on_audio_level,
            on_stopped=self._on_live_stopped,
        )

        self._busy = False
        self._auto_listen_running = False
        self._drag_offset: Optional[tuple[int, int]] = None
        self._last_hk = False
        self._last_esc = False

        self._build_ui()
        self._position_window()
        self.connect("destroy", self._on_destroy)
        GLib.timeout_add(90, self._poll_hotkeys)
        if self.config.get("auto_listen", False):
            self._start_auto_listen()

    def _apply_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_data(PILL_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _t(self, key: str, **kwargs: object) -> str:
        return tr(str(self.config.get("language", "en")), key, **kwargs)

    def _refresh_i18n(self) -> None:
        hk = self.config.get("hotkey", "F9")
        self.sub_label.set_text(self._t("ready", hk=hk))
        self.mic_btn.set_tooltip_text(self._t("tip_mic", hk=hk))
        self.live_btn.set_tooltip_text(self._t("tip_live"))
        self.text_btn.set_tooltip_text(self._t("tip_text"))
        self.stop_btn.set_tooltip_text(self._t("tip_stop"))
        self.settings_btn.set_tooltip_text(self._t("tip_settings"))
        self.close_btn.set_tooltip_text(self._t("tip_quit"))
        self.entry.set_placeholder_text(self._t("entry_placeholder"))

    def _build_ui(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.add(outer)

        self.pill_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.pill_box.get_style_context().add_class("pill-container")

        drag_box = Gtk.EventBox()
        drag_box.set_visible_window(False)
        drag_box.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        drag_box.connect("button-press-event", self._on_drag_start)
        drag_box.connect("button-release-event", self._on_drag_end)
        drag_box.connect("motion-notify-event", self._on_drag_motion)

        lead = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.orb = VoiceOrb()
        lead.pack_start(self.orb, False, False, 0)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        t_lbl = Gtk.Label(label="Sadovix", xalign=0)
        t_lbl.get_style_context().add_class("pill-status-title")
        self.sub_label = Gtk.Label(label=self._t("ready", hk=self.config.get("hotkey", "F9")), xalign=0)
        self.sub_label.get_style_context().add_class("pill-status-sub")
        self.sub_label.set_max_width_chars(24)
        self.sub_label.set_ellipsize(3)
        col.pack_start(t_lbl, False, False, 0)
        col.pack_start(self.sub_label, False, False, 0)
        lead.pack_start(col, False, False, 0)
        drag_box.add(lead)
        self.pill_box.pack_start(drag_box, False, False, 2)

        self.mic_btn = self._make_btn("🎤", self._t("tip_mic", hk=self.config.get("hotkey", "F9")), self._on_mic_clicked)
        self.live_btn = self._make_btn("⚡", self._t("tip_live"), self._on_live_clicked)
        self.text_btn = self._make_btn("⌨", self._t("tip_text"), self._on_toggle_text)
        self.stop_btn = self._make_btn("■", self._t("tip_stop"), self._on_stop_clicked, "stop")
        self.settings_btn = self._make_btn("⚙", self._t("tip_settings"), self._on_settings_clicked)
        self.close_btn = self._make_btn("×", self._t("tip_quit"), lambda *_: Gtk.main_quit())
        for btn in (self.mic_btn, self.live_btn, self.text_btn, self.stop_btn, self.settings_btn, self.close_btn):
            self.pill_box.pack_start(btn, False, False, 0)
        outer.pack_start(self.pill_box, False, False, 0)

        self.drawer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.drawer.get_style_context().add_class("transcript-box")
        self.transcript_user = Gtk.Label(label="", xalign=0)
        self.transcript_user.set_line_wrap(True)
        self.transcript_user.set_max_width_chars(44)
        self.transcript_user.get_style_context().add_class("transcript-user")
        self.transcript_agent = Gtk.Label(label="", xalign=0)
        self.transcript_agent.set_line_wrap(True)
        self.transcript_agent.set_max_width_chars(44)
        self.transcript_agent.get_style_context().add_class("transcript-agent")
        self.entry = Gtk.Entry()
        self.entry.get_style_context().add_class("pill-entry")
        self.entry.set_placeholder_text(self._t("entry_placeholder"))
        self.entry.connect("activate", self._on_entry_activate)
        self.drawer.pack_start(self.transcript_user, False, False, 0)
        self.drawer.pack_start(self.transcript_agent, False, False, 0)
        self.drawer.pack_start(self.entry, False, False, 0)
        outer.pack_start(self.drawer, False, False, 0)

        self.drawer_visible = False
        self.show_all()
        self.drawer.hide()
        self.transcript_user.hide()
        self.transcript_agent.hide()

    def _make_btn(self, label: str, tooltip: str, handler: Any, extra: str = "") -> Gtk.Button:
        btn = Gtk.Button(label=label)
        btn.set_tooltip_text(tooltip)
        btn.get_style_context().add_class("pill-btn")
        if extra:
            btn.get_style_context().add_class(extra)
        btn.connect("clicked", handler)
        return btn

    def _position_window(self) -> None:
        saved = self.config.get("pill_position")
        if isinstance(saved, list) and len(saved) == 2:
            self.move(int(saved[0]), int(saved[1]))
            return
        disp = Gdk.Display.get_default()
        if disp and disp.get_n_monitors() > 0:
            geom = disp.get_monitor(0).get_geometry()
            self.move(max(12, geom.x + geom.width // 2 - 210), max(12, geom.y + 42))

    def _on_drag_start(self, _w: Gtk.Widget, e: Gdk.EventButton) -> bool:
        if e.button == 1:
            wx, wy = self.get_position()
            self._drag_offset = (int(e.x_root - wx), int(e.y_root - wy))
            return True
        return False

    def _on_drag_motion(self, _w: Gtk.Widget, e: Gdk.EventMotion) -> bool:
        if self._drag_offset is not None:
            self.move(int(e.x_root - self._drag_offset[0]), int(e.y_root - self._drag_offset[1]))
            return True
        return False

    def _on_drag_end(self, _w: Gtk.Widget, _e: Gdk.EventButton) -> bool:
        if self._drag_offset is not None:
            self.config.set("pill_position", list(self.get_position()), save=True)
            self._drag_offset = None
            return True
        return False

    def _set_state(self, state: str, subtitle: str) -> None:
        def _apply() -> bool:
            self.orb.set_state(state)
            self.sub_label.set_text(subtitle)
            ctx = self.pill_box.get_style_context()
            for cls in ("listening", "thinking", "speaking", "acting", "live"):
                ctx.remove_class(cls)
            if state != "idle":
                ctx.add_class(state)
            if self.config.get("show_overlay_border", True) and state in ("acting", "live", "listening"):
                self.overlay.set_active_border(True, STATE_COLORS.get(state, (0.22, 0.84, 1.0)))
            else:
                self.overlay.set_active_border(False)
            return False

        GLib.idle_add(_apply)

    def _show_transcript(self, user_text: Optional[str] = None, agent_text: Optional[str] = None) -> None:
        def _apply() -> bool:
            if not self.drawer_visible:
                self.drawer.show()
                self.drawer_visible = True
            if user_text is not None:
                self.transcript_user.set_text(f"{self._t('you')}: {user_text}")
                self.transcript_user.show()
            if agent_text is not None:
                self.transcript_agent.set_text(f"Sadovix: {agent_text}")
                self.transcript_agent.show()
            return False

        GLib.idle_add(_apply)

    def _on_audio_level(self, level: float) -> None:
        GLib.idle_add(self.orb.set_level, level)

    def _on_overlay_event(self, kind: str, payload: dict[str, Any]) -> None:
        self.overlay.add_event(kind, payload)

    def _confirm_dialog_threadsafe(self, title: str, message: str) -> bool:
        done = threading.Event()
        result = {"ok": False}

        def _show() -> bool:
            dlg = Gtk.MessageDialog(transient_for=self, flags=Gtk.DialogFlags.MODAL, message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.YES_NO, text=title)
            dlg.format_secondary_text(message)
            result["ok"] = dlg.run() == Gtk.ResponseType.YES
            dlg.destroy()
            done.set()
            return False

        GLib.idle_add(_show)
        done.wait(timeout=60.0)
        return result["ok"]

    def _poll_hotkeys(self) -> bool:
        pressed = self.x11.is_hotkey_combo_pressed(self.config.get("hotkey", "F9"))
        if pressed and not self._last_hk:
            self._on_mic_clicked()
        self._last_hk = pressed
        esc = self.x11.is_key_pressed("Escape")
        if esc and not self._last_esc and (self._busy or self.voice.is_recording or self.voice.is_speaking or self.live.is_running):
            self._on_stop_clicked()
        self._last_esc = esc
        return True

    def _on_toggle_text(self, *_args: Any) -> None:
        if self.drawer_visible and self.entry.get_visible():
            self.drawer.hide()
            self.drawer_visible = False
        else:
            self.drawer.show()
            self.entry.show()
            self.drawer_visible = True
            self.entry.grab_focus()

    def _on_entry_activate(self, entry: Gtk.Entry) -> None:
        text = entry.get_text().strip()
        if not text:
            return
        entry.set_text("")
        self.voice.stop_speaking()
        self._show_transcript(user_text=text)
        threading.Thread(target=self._process_payload, args=(text, None), daemon=True).start()

    def _on_mic_clicked(self, *_args: Any) -> None:
        if self.live.is_running:
            self.live.stop()
            return
        if self.voice.is_speaking:
            self.voice.stop_speaking()
        if self.voice.is_recording:
            self.voice.stop_recording()
            return
        if self._busy:
            self.brain.cancel()
            return
        threading.Thread(target=self._record_and_process, daemon=True).start()

    def _record_and_process(self) -> None:
        self._busy = True
        self._set_state("listening", "Tinglamoqda... (F9 = yuborish)")
        try:
            wav = self.voice.record_utterance(
                vad_threshold=float(self.config.get("vad_threshold", 0.025)),
                silence_seconds=float(self.config.get("silence_seconds", 1.3)),
                max_seconds=float(self.config.get("max_record_seconds", 25.0)),
                wait_for_speech=False,
            )
        except Exception as exc:
            self._busy = False
            self._set_state("idle", "Mikrofon xatosi")
            self._show_transcript(agent_text=str(exc))
            return
        if not wav:
            self._busy = False
            self._set_state("idle", f"Tayyor ({self.config.get('hotkey', 'F9')})")
            return
        self._show_transcript(user_text="🎤 [Ovozli buyruq]")
        self._process_payload(None, wav)

    def _process_payload(self, text: Optional[str], audio_wav: Optional[bytes]) -> None:
        self._busy = True
        self._set_state("thinking", "O'ylamoqda...")
        try:
            reply = self.brain.process_turn(text=text, audio_wav=audio_wav)
        except Exception as exc:
            reply = f"Xatolik: {exc}"
        self._show_transcript(agent_text=reply)
        if self.config.get("speak_replies", True) and not self.brain.stop_event.is_set():
            self._set_state("speaking", "Gapirmoqda...")
            self.voice.speak(reply, voice=self.config.get("tts_voice", "uz-UZ-MadinaNeural"), engine=self.config.get("tts_engine", "edge"), blocking=True)
        self._busy = False
        self._set_state("idle", f"Tayyor ({self.config.get('hotkey', 'F9')})")

    def _on_live_clicked(self, *_args: Any) -> None:
        if self.live.is_running:
            self.live.stop()
            return
        if not self.config.get_api_key("gemini"):
            self._show_transcript(agent_text="Live rejim uchun Sozlamalardan Gemini API kalitini kiriting.")
            self._on_settings_clicked()
            return
        self.voice.stop_all()
        self.brain.cancel()
        GLib.idle_add(self.live_btn.get_style_context().add_class, "active")
        self.live.start()

    def _on_live_stopped(self, err: Optional[str]) -> None:
        def _done() -> bool:
            self.live_btn.get_style_context().remove_class("active")
            if err:
                self._show_transcript(agent_text=self._t("live_closed", err=err))
            self._set_state("idle", self._t("ready", hk=self.config.get("hotkey", "F9")))
            return False

        GLib.idle_add(_done)

    def _start_auto_listen(self) -> None:
        if self._auto_listen_running:
            return
        self._auto_listen_running = True
        threading.Thread(target=self._auto_listen_loop, daemon=True).start()

    def _auto_listen_loop(self) -> None:
        while self._auto_listen_running and self.config.get("auto_listen", False):
            if self._busy or self.live.is_running or self.voice.is_speaking:
                time.sleep(0.25)
                continue
            try:
                wav = self.voice.record_utterance(
                    vad_threshold=float(self.config.get("vad_threshold", 0.025)),
                    silence_seconds=float(self.config.get("silence_seconds", 1.3)),
                    max_seconds=20.0,
                    wait_for_speech=True,
                )
            except Exception:
                time.sleep(1.0)
                continue
            if wav and self._auto_listen_running and not self.live.is_running:
                self._show_transcript(user_text="🎤 [Avto tinglandi]")
                self._process_payload(None, wav)
        self._auto_listen_running = False

    def _on_stop_clicked(self, *_args: Any) -> None:
        self.brain.cancel()
        self.voice.stop_all()
        if self.live.is_running:
            self.live.stop()
        self.overlay.clear()
        self._busy = False
        self._set_state("idle", "To'xtatildi")

    def _on_settings_clicked(self, *_args: Any) -> None:
        dlg = SettingsDialog(self, self.config, voice_engine=self.voice)
        if dlg.run() == Gtk.ResponseType.OK:
            was_auto = bool(self.config.get("auto_listen", False))
            dlg.apply_to_config()
            now_auto = bool(self.config.get("auto_listen", False))
            self._refresh_i18n()
            if now_auto and not was_auto:
                self._start_auto_listen()
            elif not now_auto:
                self._auto_listen_running = False
        dlg.destroy()

    def _on_destroy(self, *_args: Any) -> None:
        self._auto_listen_running = False
        self.brain.cancel()
        self.voice.stop_all()
        if self.live.is_running:
            self.live.stop()
        self.overlay.destroy()
