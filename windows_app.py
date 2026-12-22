#!/usr/bin/env python3
"""Sadovix for Windows — Dark floating voice & vision AI desktop agent.

Uses built-in Tkinter (zero GTK dependency on Windows), shares the same smart
config/provider/i18n core as Linux, and compiles cleanly to a single Sadovix.exe
via PyInstaller (`build_windows.bat` or GitHub Actions).
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Optional

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from core.config import ConfigManager, PROVIDER_PRESETS
from core.i18n import LANGUAGES, tr

VOICE_OPTIONS = [
    ("en-US-AriaNeural", "English — Aria (Female)"),
    ("en-US-AndrewNeural", "English — Andrew (Male)"),
    ("uz-UZ-MadinaNeural", "O'zbekcha — Madina (Female)"),
    ("uz-UZ-SardorNeural", "O'zbekcha — Sardor (Male)"),
    ("ru-RU-SvetlanaNeural", "Русский — Светлана (Female)"),
    ("ru-RU-DmitryNeural", "Русский — Дмитрий (Male)"),
]


def speak_edge_async(text: str, voice: str, on_done: Optional[Any] = None) -> None:
    def _run() -> None:
        tmp = Path(tempfile.gettempdir()) / f"sadovix_tts_{int(time.time() * 1000)}.mp3"
        try:
            import edge_tts  # type: ignore

            async def _gen() -> None:
                await edge_tts.Communicate(text=text, voice=voice).save(str(tmp))

            asyncio.run(_gen())
            if sys.platform == "win32" and tmp.exists():
                try:
                    import playsound  # type: ignore

                    playsound.playsound(str(tmp))
                except Exception:
                    os.startfile(str(tmp))  # type: ignore[attr-defined]
        except Exception:
            pass
        finally:
            if on_done:
                on_done()

    threading.Thread(target=_run, daemon=True).start()


def capture_screen_jpeg_bytes() -> bytes:
    import mss  # type: ignore
    from PIL import Image  # type: ignore

    with mss.mss() as sct:
        shot = sct.grab(sct.monitors[1])
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if img.width > 1280:
            ratio = 1280 / float(img.width)
            img = img.resize((1280, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=70)
        return buf.getvalue()


def ask_ai(config: ConfigManager, prompt: str, include_screen: bool = True) -> str:
    pid = config.get_provider_id()
    preset = config.get_preset(pid)
    lang = str(config.get("language", "en"))
    kind = preset.get("kind", "gemini")

    if kind == "local":
        return tr(lang, "offline_msg")
    api_key = config.get_api_key(pid)
    if preset.get("needs_key", True) and not api_key:
        return tr(lang, "no_key_msg", provider=pid.title())

    model = config.get_model(pid)
    sys_msg = (
        "You are Sadovix, a fast desktop AI assistant. "
        "Always reply in whatever language the user writes or speaks (English, Uzbek, Russian, etc.). "
        "Keep answers concise and speech-friendly."
    )

    if kind == "gemini":
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        parts: list[Any] = [types.Part.from_text(text=prompt)]
        if include_screen:
            try:
                parts.append(types.Part.from_bytes(data=capture_screen_jpeg_bytes(), mime_type="image/jpeg"))
            except Exception:
                pass
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents=[types.Content(role="user", parts=parts)],
            config=types.GenerateContentConfig(system_instruction=sys_msg, temperature=0.3),
        )
        return (resp.text or "Done.").strip()

    import requests

    base_url = config.get_base_url(pid)
    content: Any = prompt
    if include_screen and pid in {"openai", "openrouter"}:
        try:
            b64 = base64.b64encode(capture_screen_jpeg_bytes()).decode("ascii")
            content = [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
        except Exception:
            pass
    r = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key or 'ollama'}", "Content-Type": "application/json"},
        json={"model": model, "messages": [{"role": "system", "content": sys_msg}, {"role": "user", "content": content}], "temperature": 0.3},
        timeout=35,
    )
    r.raise_for_status()
    return (r.json()["choices"][0]["message"].get("content") or "Done.").strip()


class SadovixWindowsApp:
    def __init__(self) -> None:
        self.config = ConfigManager()
        self.root = tk.Tk()
        self.root.title("Sadovix")
        self.root.configure(bg="#0c101e")
        self.root.attributes("-topmost", True)
        self.root.geometry("460x210+120+80")
        self.root.minsize(380, 180)
        self._build_ui()

    def _t(self, key: str, **kw: object) -> str:
        return tr(str(self.config.get("language", "en")), key, **kw)

    def _build_ui(self) -> None:
        for w in self.root.winfo_children():
            w.destroy()

        top = tk.Frame(self.root, bg="#0c101e", padx=12, pady=8)
        top.pack(fill=tk.X)
        tk.Label(top, text="● Sadovix", fg="#38d6ff", bg="#0c101e", font=("Segoe UI", 13, "bold")).pack(side=tk.LEFT)
        self.status_lbl = tk.Label(top, text=self._t("ready", hk=self.config.get("hotkey", "F9")), fg="#93accf", bg="#0c101e", font=("Segoe UI", 9))
        self.status_lbl.pack(side=tk.LEFT, padx=10)
        tk.Button(top, text="⚙", bg="#1b2238", fg="#ffffff", bd=0, padx=8, pady=3, command=self.open_settings).pack(side=tk.RIGHT)

        self.reply_lbl = tk.Label(self.root, text="", fg="#edf3ff", bg="#13192d", wraplength=420, justify=tk.LEFT, anchor="w", padx=10, pady=8, font=("Segoe UI", 10))
        self.reply_lbl.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

        bottom = tk.Frame(self.root, bg="#0c101e", padx=12, pady=10)
        bottom.pack(fill=tk.X)
        self.entry = tk.Entry(bottom, bg="#192038", fg="#f4f8ff", insertbackground="#38d6ff", bd=0, font=("Segoe UI", 10))
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.send_command())
        tk.Button(bottom, text="Send", bg="#38d6ff", fg="#070b18", bd=0, padx=14, pady=6, font=("Segoe UI", 9, "bold"), command=self.send_command).pack(side=tk.RIGHT)

    def send_command(self) -> None:
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, tk.END)
        self.status_lbl.config(text=self._t("thinking"))

        def _work() -> None:
            try:
                ans = ask_ai(self.config, text, bool(self.config.get("send_screenshot_with_voice", True)))
            except Exception as exc:
                ans = f"Error: {exc}"
            self.root.after(0, lambda: self.reply_lbl.config(text=ans))
            self.root.after(0, lambda: self.status_lbl.config(text=self._t("ready", hk=self.config.get("hotkey", "F9"))))
            if self.config.get("speak_replies", True):
                speak_edge_async(ans, str(self.config.get("tts_voice", "en-US-AriaNeural")))

        threading.Thread(target=_work, daemon=True).start()

    def open_settings(self) -> None:
        win = tk.Toplevel(self.root)
        win.title(self._t("settings_title"))
        win.configure(bg="#0b0f1e")
        win.geometry("460x420")
        win.attributes("-topmost", True)

        lang_var = tk.StringVar(value=str(self.config.get("language", "en")))
        pid_var = tk.StringVar(value=self.config.get_provider_id())
        key_var = tk.StringVar(value=self.config.get_api_key(pid_var.get()))
        voice_var = tk.StringVar(value=str(self.config.get("tts_voice", "en-US-AriaNeural")))

        pad = {"padx": 16, "pady": 6, "fill": tk.X}
        tk.Label(win, text=self._t("ui_language"), fg="#6be2ff", bg="#0b0f1e", anchor="w").pack(**pad)
        ttk.Combobox(win, textvariable=lang_var, values=list(LANGUAGES.keys()), state="readonly").pack(**pad)

        tk.Label(win, text=self._t("card_ai"), fg="#6be2ff", bg="#0b0f1e", anchor="w").pack(**pad)
        p_combo = ttk.Combobox(win, textvariable=pid_var, values=list(PROVIDER_PRESETS.keys()), state="readonly")
        p_combo.pack(**pad)
        p_combo.bind("<<ComboboxSelected>>", lambda _e: (key_var.set(self.config.get_api_key(pid_var.get())), model_lbl.config(text=f"✨ {PROVIDER_PRESETS[pid_var.get()]['default_model'] or 'offline'}")))

        tk.Entry(win, textvariable=key_var, show="*", bg="#192038", fg="#ffffff", bd=0).pack(padx=16, pady=6, fill=tk.X, ipady=6)
        model_lbl = tk.Label(win, text=f"✨ {self.config.get_model(pid_var.get()) or 'offline'}", fg="#62f2bd", bg="#0b0f1e", anchor="w")
        model_lbl.pack(**pad)

        tk.Label(win, text=self._t("tts_voice"), fg="#6be2ff", bg="#0b0f1e", anchor="w").pack(**pad)
        v_row = tk.Frame(win, bg="#0b0f1e")
        v_row.pack(**pad)
        ttk.Combobox(v_row, textvariable=voice_var, values=[v[0] for v in VOICE_OPTIONS], state="readonly").pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Button(v_row, text=self._t("preview"), bg="#1b2238", fg="#ffffff", bd=0, padx=8, command=lambda: speak_edge_async(tr("uz" if voice_var.get().startswith("uz") else ("ru" if voice_var.get().startswith("ru") else "en"), "voice_sample"), voice_var.get())).pack(side=tk.RIGHT, padx=(6, 0))

        def _save() -> None:
            pid = pid_var.get()
            self.config.set("language", lang_var.get(), save=False)
            self.config.set("provider", pid, save=False)
            self.config.set_api_key(pid, key_var.get().strip(), save=False)
            self.config.set("tts_voice", voice_var.get(), save=True)
            win.destroy()
            self._build_ui()

        tk.Button(win, text=self._t("save"), bg="#7c5cff", fg="#ffffff", bd=0, padx=20, pady=8, font=("Segoe UI", 10, "bold"), command=_save).pack(pady=14)

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    SadovixWindowsApp().run()
