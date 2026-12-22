"""Instant zero-API-key single-step commands for Sadovix.

IMPORTANT: This module intentionally ONLY matches short, unambiguous single-step
commands. Multi-step or conversational requests (e.g. "YouTube och va Anilan Dublaj
deb qidirib 1ta video qo'y") ALWAYS return None so the full AI brain handles them
intelligently with screen vision and multi-step tool calling.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import datetime
from typing import Optional

from core.actions import ActionExecutor

UZ_MONTHS = ["", "yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]
UZ_WEEKDAYS = ["dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba"]

# If a request contains any multi-step / compound indicator, let the AI agent plan & execute it
MULTI_STEP_MARKERS = (
    " va ",
    " keyin ",
    " so'ng ",
    " song ",
    " qilib ",
    " qidirib ",
    " ochib ",
    " bosib ",
    " tanlab ",
    " qo'y",
    " qoy",
    " video",
    " play ",
    " then ",
    " and ",
    " click ",
    " open first",
    " потом ",
    " и ",
    " включи ",
    " нажми ",
    " открой перв",
    " deb ",
    ",",
)


def _is_multi_step(low: str) -> bool:
    if len(low.split()) > 6:
        return True
    return any(m in f" {low} " for m in MULTI_STEP_MARKERS)


def handle_local_intent(text: str, executor: ActionExecutor) -> Optional[str]:
    raw = (text or "").strip()
    if not raw:
        return None
    low = raw.lower().strip(" .!?")

    # Never intercept multi-step or complex requests
    if _is_multi_step(low):
        return None

    if re.fullmatch(r"(salom|assalomu alaykum|hi|hello|привет|hey|sadovix)", low):
        return "Salom! Men Sadovix. Nima qilay?"
    if re.fullmatch(r"(soat nech(chi|i)?|vaqt nech(chi|i)?|what time( is it)?|сколько врем(я|ени))", low):
        return f"Hozir soat {datetime.now().strftime('%H:%M')}."
    if re.fullmatch(r"(bugun nechinchi|qaysi sana|sana nech(chi|i)?|today'?s date|какое число)", low):
        now = datetime.now()
        return f"Bugun {now.day}-{UZ_MONTHS[now.month]}, {UZ_WEEKDAYS[now.weekday()]}."
    if re.fullmatch(r"(overlay|ramka|overlay ko'?rsat|demo)", low):
        sw, sh = executor.x11.screen_size
        executor.tool_highlight_area(250, 220, 500, 400, label="Sadovix Overlay!", coord_space="normalized", duration=3.5)
        return f"Mana ekran markazini belgiladim ({sw}x{sh})."
    if re.fullmatch(r"(skrinshot( ol)?|screenshot|take screenshot|скриншот)", low):
        res = executor.tool_take_screenshot()
        return f"Skrinshot saqlandi: {res['path']}" if res.get("ok") else "Skrinshot olib bo'lmadi."
    if re.fullmatch(r"(ovozni o'?chir|ovozsiz|mute|выключи звук)", low):
        executor.tool_set_volume("mute")
        return "Ovoz holati o'zgartirildi."
    if re.fullmatch(r"(ovozni ko'?tar|ovoz baland|volume up|громче)", low):
        executor.tool_set_volume("up", 15)
        return "Ovoz 15 foizga ko'tarildi."
    if re.fullmatch(r"(ovozni pasaytir|sekinroq|volume down|тише)", low):
        executor.tool_set_volume("down", 15)
        return "Ovoz 15 foizga pasaytirildi."

    # Simple single-step "open youtube" only
    if re.fullmatch(r"(youtube|youtube\.com)(ni)?\s*(och|open)?", low) or re.fullmatch(r"(open|och|открой)\s+youtube", low):
        executor.tool_open_url("https://www.youtube.com")
        return "YouTube ochildi."

    # Simple single-step app open
    app_triggers = {
        "terminal": ("terminal", "консоль", "терминал"),
        "browser": ("brauzer", "browser", "chrome", "браузер"),
        "firefox": ("firefox",),
        "files": ("fayllar", "thunar", "файлы"),
        "editor": ("bloknot", "mousepad", "notepad"),
        "calculator": ("kalkulyator", "calculator", "калькулятор"),
        "telegram": ("telegram",),
    }
    if re.fullmatch(r"(open|och|ishga tushir|открой)\s+[a-zа-яё']+", low) or re.fullmatch(r"[a-zа-яё']+(ni)?\s+(och|ishga tushir)", low):
        for app_key, keywords in app_triggers.items():
            if any(kw in low for kw in keywords):
                res = executor.tool_open_app(app_key)
                return f"{res['opened']} ochildi." if res.get("ok") else f"{app_key} ilovasini ochib bo'lmadi."

    return None
