"""Ultra-simple, modern dark Settings dialog for Sadovix with EN/UZ/RU i18n."""

from __future__ import annotations

import threading
from typing import Optional

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from core.config import ConfigManager, PROVIDER_PRESETS
from core.i18n import LANGUAGES, tr
from core.model_discovery import discover_best_model, extract_suggested_model
from core.voice import VoiceEngine

VOICE_OPTIONS = [
    ("en-US-AriaNeural", "English — Aria (Female, natural)"),
    ("en-US-AndrewNeural", "English — Andrew (Male, natural)"),
    ("uz-UZ-MadinaNeural", "O'zbekcha — Madina (Ayol, tabiiy)"),
    ("uz-UZ-SardorNeural", "O'zbekcha — Sardor (Erkak, tabiiy)"),
    ("ru-RU-SvetlanaNeural", "Русский — Светлана (Женский)"),
    ("ru-RU-DmitryNeural", "Русский — Дмитрий (Мужской)"),
]

HOTKEY_OPTIONS = ["F9", "F8", "F10", "Super+Space", "ctrl+alt+n"]


class SettingsDialog(Gtk.Dialog):
    def __init__(self, parent: Gtk.Window | None, config: ConfigManager, voice_engine: Optional[VoiceEngine] = None) -> None:
        self._lang = str(config.get("language", "en"))
        if self._lang not in LANGUAGES:
            self._lang = "en"

        super().__init__(title=tr(self._lang, "settings_title"), transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.config = config
        self.voice_engine = voice_engine or VoiceEngine()
        self._current_pid = config.get_provider_id()
        self._draft_keys: dict[str, str] = dict(config.get("api_keys") or {})
        self._draft_overrides: dict[str, str] = dict(config.get("model_overrides") or {})

        self.set_default_size(530, 610)
        self.set_border_width(14)
        self.get_style_context().add_class("settings-window")

        self.add_button(tr(self._lang, "cancel"), Gtk.ResponseType.CANCEL)
        save_btn = self.add_button(tr(self._lang, "save"), Gtk.ResponseType.OK)
        save_btn.get_style_context().add_class("suggested-action")

        content = self.get_content_area()
        content.set_spacing(12)

        # Hero Banner
        hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        hero.get_style_context().add_class("settings-hero")
        hero_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_lbl = Gtk.Label(label="Sadovix", xalign=0)
        t_lbl.get_style_context().add_class("settings-title")
        badge = Gtk.Label(label="v1.1")
        badge.get_style_context().add_class("settings-badge")
        title_row.pack_start(t_lbl, False, False, 0)
        title_row.pack_start(badge, False, False, 0)
        s_lbl = Gtk.Label(label=tr(self._lang, "hero_sub"), xalign=0)
        s_lbl.get_style_context().add_class("settings-hint")
        hero_text.pack_start(title_row, False, False, 0)
        hero_text.pack_start(s_lbl, False, False, 0)
        hero.pack_start(hero_text, True, True, 0)
        content.pack_start(hero, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(390)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroll.add(body)
        content.pack_start(scroll, True, True, 0)

        def make_card(heading: str) -> Gtk.Box:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
            card.get_style_context().add_class("settings-card")
            lbl = Gtk.Label(label=heading, xalign=0)
            lbl.get_style_context().add_class("settings-heading")
            card.pack_start(lbl, False, False, 0)
            body.pack_start(card, False, False, 0)
            return card

        # Card 1: AI Provider & Auto Best Model
        c1 = make_card(tr(self._lang, "card_ai"))
        self.provider_combo = Gtk.ComboBoxText()
        for pid in PROVIDER_PRESETS:
            self.provider_combo.append(pid, tr(self._lang, f"p_{pid}"))
        self.provider_combo.set_active_id(self._current_pid)
        self.provider_combo.connect("changed", self._on_provider_changed)
        c1.pack_start(self.provider_combo, False, False, 0)

        self.key_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.key_label = Gtk.Label(label="API Key:", xalign=0)
        self.api_key_entry = Gtk.Entry()
        self.api_key_entry.set_visibility(False)
        key_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        key_row.pack_start(self.api_key_entry, True, True, 0)
        self.show_key_btn = Gtk.ToggleButton(label="👁")
        self.show_key_btn.connect("toggled", lambda b: self.api_key_entry.set_visibility(b.get_active()))
        key_row.pack_start(self.show_key_btn, False, False, 0)
        self.key_box.pack_start(self.key_label, False, False, 0)
        self.key_box.pack_start(key_row, False, False, 0)
        c1.pack_start(self.key_box, False, False, 0)

        self.ollama_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.ollama_box.pack_start(Gtk.Label(label=tr(self._lang, "ollama_url"), xalign=0), False, False, 0)
        self.ollama_url_entry = Gtk.Entry()
        self.ollama_url_entry.set_text(config.get("ollama_url", "http://127.0.0.1:11434/v1"))
        self.ollama_box.pack_start(self.ollama_url_entry, False, False, 0)
        c1.pack_start(self.ollama_box, False, False, 0)

        # Test connection button + status
        test_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.test_btn = Gtk.Button(label=tr(self._lang, "test_conn"))
        self.test_btn.connect("clicked", self._on_test_connection)
        self.test_status_lbl = Gtk.Label(label="", xalign=0)
        self.test_status_lbl.set_line_wrap(True)
        self.test_status_lbl.get_style_context().add_class("settings-hint")
        test_row.pack_start(self.test_btn, False, False, 0)
        test_row.pack_start(self.test_status_lbl, True, True, 0)
        c1.pack_start(test_row, False, False, 0)

        self.adv_exp = Gtk.Expander(label=tr(self._lang, "adv_model"))
        adv_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        adv_box.set_margin_top(6)
        self.custom_model_entry = Gtk.Entry()
        self.custom_model_entry.set_placeholder_text(tr(self._lang, "adv_placeholder"))
        adv_box.pack_start(self.custom_model_entry, False, False, 0)
        self.adv_exp.add(adv_box)
        c1.pack_start(self.adv_exp, False, False, 0)

        # Card 2: Voice & Language
        c2 = make_card(tr(self._lang, "card_voice"))
        g2 = Gtk.Grid(column_spacing=12, row_spacing=8)
        c2.pack_start(g2, False, False, 0)

        self.lang_combo = Gtk.ComboBoxText()
        for code, name in LANGUAGES.items():
            self.lang_combo.append(code, name)
        self.lang_combo.set_active_id(self._lang)
        self.lang_combo.set_hexpand(True)
        g2.attach(Gtk.Label(label=tr(self._lang, "ui_language"), xalign=0), 0, 0, 1, 1)
        g2.attach(self.lang_combo, 1, 0, 1, 1)

        voice_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.voice_combo = Gtk.ComboBoxText()
        for vid, vlabel in VOICE_OPTIONS:
            self.voice_combo.append(vid, vlabel)
        self.voice_combo.set_active_id(config.get("tts_voice", "en-US-AriaNeural"))
        voice_row.pack_start(self.voice_combo, True, True, 0)

        self.preview_btn = Gtk.Button(label=tr(self._lang, "preview"))
        self.preview_btn.connect("clicked", self._on_preview_voice)
        voice_row.pack_start(self.preview_btn, False, False, 0)

        stop_p = Gtk.Button(label="■")
        stop_p.set_tooltip_text(tr(self._lang, "stop_preview"))
        stop_p.connect("clicked", lambda *_: self.voice_engine.stop_speaking())
        voice_row.pack_start(stop_p, False, False, 0)
        voice_row.set_hexpand(True)
        g2.attach(Gtk.Label(label=tr(self._lang, "tts_voice"), xalign=0), 0, 1, 1, 1)
        g2.attach(voice_row, 1, 1, 1, 1)

        def add_switch(grid: Gtk.Grid, row: int, label: str, active: bool) -> Gtk.Switch:
            sw = Gtk.Switch()
            sw.set_active(active)
            sw.set_halign(Gtk.Align.START)
            grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 1, 1)
            grid.attach(sw, 1, row, 1, 1)
            return sw

        self.speak_switch = add_switch(g2, 2, tr(self._lang, "speak_replies"), bool(config.get("speak_replies", True)))
        self.auto_listen_switch = add_switch(g2, 3, tr(self._lang, "auto_listen"), bool(config.get("auto_listen", False)))
        self.screenshot_switch = add_switch(g2, 4, tr(self._lang, "send_screen"), bool(config.get("send_screenshot_with_voice", True)))

        self.hotkey_combo = Gtk.ComboBoxText()
        for hk in HOTKEY_OPTIONS:
            self.hotkey_combo.append(hk, hk)
        self.hotkey_combo.set_active_id(config.get("hotkey", "F9"))
        g2.attach(Gtk.Label(label=tr(self._lang, "hotkey"), xalign=0), 0, 5, 1, 1)
        g2.attach(self.hotkey_combo, 1, 5, 1, 1)

        # Card 3: Safety & Visuals
        c3 = make_card(tr(self._lang, "card_safety"))
        g3 = Gtk.Grid(column_spacing=12, row_spacing=8)
        c3.pack_start(g3, False, False, 0)
        self.confirm_shell_switch = add_switch(g3, 0, tr(self._lang, "confirm_shell"), bool(config.get("confirm_dangerous_shell", True)))
        self.border_switch = add_switch(g3, 1, tr(self._lang, "overlay_border"), bool(config.get("show_overlay_border", True)))

        hint = Gtk.Label(label=tr(self._lang, "keys_note"), xalign=0)
        hint.set_line_wrap(True)
        hint.get_style_context().add_class("settings-hint")
        content.pack_start(hint, False, False, 0)

        self.connect("response", lambda *_: self.voice_engine.stop_speaking())
        self.show_all()
        self._sync_provider_ui(self._current_pid)

    def _save_current_draft(self) -> None:
        preset = PROVIDER_PRESETS.get(self._current_pid, PROVIDER_PRESETS["gemini"])
        if preset.get("needs_key", False):
            self._draft_keys[self._current_pid] = self.api_key_entry.get_text().strip()
        self._draft_overrides[self._current_pid] = self.custom_model_entry.get_text().strip()

    def _on_provider_changed(self, combo: Gtk.ComboBoxText) -> None:
        self._save_current_draft()
        self._current_pid = combo.get_active_id() or "gemini"
        self.test_status_lbl.set_text("")
        self._sync_provider_ui(self._current_pid)

    def _sync_provider_ui(self, pid: str) -> None:
        preset = PROVIDER_PRESETS.get(pid, PROVIDER_PRESETS["gemini"])
        needs_key = bool(preset.get("needs_key", False))
        self.key_box.set_visible(needs_key)
        self.ollama_box.set_visible(pid == "ollama")
        self.adv_exp.set_visible(preset.get("kind") != "local")
        if needs_key:
            self.key_label.set_text(tr(self._lang, "api_key_label", provider=pid.title()))
            self.api_key_entry.set_placeholder_text(preset.get("key_placeholder", "API key..."))
            self.api_key_entry.set_text(self._draft_keys.get(pid, ""))
        self.custom_model_entry.set_text(self._draft_overrides.get(pid, ""))

    def _on_preview_voice(self, *_args: object) -> None:
        voice = self.voice_combo.get_active_id() or "en-US-AriaNeural"
        sample_lang = "uz" if voice.startswith("uz") else ("ru" if voice.startswith("ru") else "en")
        sample = tr(sample_lang, "voice_sample")
        self.preview_btn.set_sensitive(False)
        self.preview_btn.set_label("⏳...")

        def _speak() -> None:
            try:
                self.voice_engine.speak(sample, voice=voice, engine="edge", blocking=True)
            finally:
                GLib.idle_add(lambda: (self.preview_btn.set_sensitive(True), self.preview_btn.set_label(tr(self._lang, "preview")), False)[-1])

        threading.Thread(target=_speak, daemon=True).start()

    def _on_test_connection(self, *_args: object) -> None:
        self._save_current_draft()
        pid = self._current_pid
        preset = PROVIDER_PRESETS.get(pid, PROVIDER_PRESETS["gemini"])
        if preset.get("kind") == "local":
            self.test_status_lbl.set_text(tr(self._lang, "offline_ready"))
            return
        api_key = self._draft_keys.get(pid, "").strip()
        custom_model = self._draft_overrides.get(pid, "").strip()
        base_url = (self.ollama_url_entry.get_text().strip() if pid == "ollama" else str(preset.get("base_url", ""))).rstrip("/")
        if preset.get("needs_key", False) and not api_key:
            self.test_status_lbl.set_text(tr(self._lang, "enter_key_first"))
            return
        self.test_btn.set_sensitive(False)
        self.test_status_lbl.set_text(tr(self._lang, "testing"))

        def _check() -> None:
            msg = ""
            try:
                kind = str(preset.get("kind", "openai"))
                model = custom_model or discover_best_model(pid, kind, api_key, base_url=base_url) or str(preset.get("default_model", ""))
                if kind == "gemini":
                    from google import genai  # type: ignore

                    client = genai.Client(api_key=api_key)
                    tried: set[str] = set()
                    cur = model
                    r = None
                    last_exc: Exception | None = None
                    for _ in range(3):
                        if not cur or cur.lower() in tried:
                            break
                        tried.add(cur.lower())
                        try:
                            r = client.models.generate_content(model=cur, contents="Say OK")
                            model = cur
                            break
                        except Exception as exc:
                            last_exc = exc
                            if "404" in str(exc) or "not found" in str(exc).lower():
                                cur = extract_suggested_model(str(exc)) or discover_best_model(pid, kind, api_key, exclude=tried) or ""
                            else:
                                raise
                    if r is not None and (r.text or "").strip():
                        dm = dict(self.config.get("discovered_models") or {})
                        dm[pid] = model
                        self.config.set("discovered_models", dm, save=True)
                        msg = "✓ Connected!"
                    elif last_exc is not None:
                        raise last_exc
                    else:
                        msg = "✗ Empty response."
                else:
                    import requests

                    resp = requests.post(
                        f"{base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {api_key or 'ollama'}", "Content-Type": "application/json"},
                        json={"model": model, "messages": [{"role": "user", "content": "Say OK"}], "max_tokens": 5},
                        timeout=15,
                    )
                    if resp.status_code == 200:
                        dm = dict(self.config.get("discovered_models") or {})
                        dm[pid] = model
                        self.config.set("discovered_models", dm, save=True)
                        msg = "✓ Connected!"
                    else:
                        msg = f"✗ HTTP {resp.status_code}"
            except Exception as exc:
                msg = f"✗ {str(exc)[:75]}"
            GLib.idle_add(lambda: (self.test_btn.set_sensitive(True), self.test_status_lbl.set_text(msg), False)[-1])

        threading.Thread(target=_check, daemon=True).start()

    def apply_to_config(self) -> None:
        self._save_current_draft()
        clean_overrides = {k: v for k, v in self._draft_overrides.items() if v}
        self.config.update(
            {
                "language": self.lang_combo.get_active_id() or "en",
                "provider": self._current_pid,
                "api_keys": self._draft_keys,
                "model_overrides": clean_overrides,
                "ollama_url": self.ollama_url_entry.get_text().strip() or "http://127.0.0.1:11434/v1",
                "tts_voice": self.voice_combo.get_active_id() or "en-US-AriaNeural",
                "speak_replies": self.speak_switch.get_active(),
                "auto_listen": self.auto_listen_switch.get_active(),
                "send_screenshot_with_voice": self.screenshot_switch.get_active(),
                "hotkey": self.hotkey_combo.get_active_id() or "F9",
                "confirm_dangerous_shell": self.confirm_shell_switch.get_active(),
                "show_overlay_border": self.border_switch.get_active(),
            },
            save=True,
        )
