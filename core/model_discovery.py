"""Automatic live model discovery for Sadovix providers.

Queries the provider's own API (e.g. Gemini `models.list()`, OpenAI-compatible
`/models`) to pick the best currently available model silently, and supports
excluding models that returned 404 (e.g. retired for new users).
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

import requests

# Ordered newest/best first for current Gemini accounts
GEMINI_PREFERENCE = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.5-pro",
    "gemini-3-flash",
    "gemini-3.0-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-pro-latest",
    "gemini-1.5-flash",
]

GEMINI_LIVE_PREFERENCE = [
    "native-audio",
    "live",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.0-flash-exp",
    "gemini-2.0-flash",
]

OPENAI_PREFERENCE = [
    "gpt-4o-mini",
    "gpt-4o",
    "gpt-4.1-mini",
    "gpt-4.1",
    "gpt-4-turbo",
]

OPENROUTER_PREFERENCE = [
    "google/gemini-2.5-flash-lite",
    "google/gemini-2.5-flash",
    "google/gemini-2.0-flash",
    "openai/gpt-4o-mini",
    "anthropic/claude-3.5-sonnet",
]

GROQ_PREFERENCE = [
    "llama-3.3-70b",
    "llama-4-scout",
    "llama-4-maverick",
    "llama-3.1-8b",
]

DEEPSEEK_PREFERENCE = [
    "deepseek-chat",
    "deepseek-reasoner",
]

EXCLUDE_GEMINI_TOKENS = (
    "embedding",
    "imagen",
    "veo",
    "aqa",
    "tts",
    "whisper",
    "bison",
    "gecko",
    "text-bison",
    "learnlm",
)


def _strip_models_prefix(name: str) -> str:
    return name.replace("models/", "").strip()


def extract_suggested_model(error_text: str) -> Optional[str]:
    """If an API 404 message suggests a replacement model, extract it."""
    m = re.search(r"use\s+(?:models/)?([a-zA-Z0-9._-]+(?:-[a-zA-Z0-9._-]+)+)", error_text or "", flags=re.IGNORECASE)
    if m:
        return _strip_models_prefix(m.group(1))
    return None


def _pick_best(candidates: list[str], preferred: list[str], exclude: set[str]) -> Optional[str]:
    filtered = [c for c in candidates if c.lower() not in exclude]
    if not filtered:
        return None
    low_map = [(c, c.lower()) for c in filtered]
    for pref in preferred:
        p = pref.lower()
        for orig, low in low_map:
            if low == p or low.startswith(p + "-"):
                return orig
    for pref in preferred:
        p = pref.lower()
        for orig, low in low_map:
            if p in low:
                return orig
    return filtered[0]


def discover_gemini_model(
    api_key: str,
    live: bool = False,
    exclude: Optional[Iterable[str]] = None,
) -> Optional[str]:
    """Return the best available Gemini model name from Google's live API."""
    if not api_key.strip():
        return None
    ex = {_strip_models_prefix(x).lower() for x in (exclude or [])}
    try:
        from google import genai  # type: ignore

        client = genai.Client(api_key=api_key.strip())
        models = list(client.models.list())
    except Exception:
        return None

    usable: list[str] = []
    for m in models:
        raw_name = _strip_models_prefix(str(getattr(m, "name", "") or ""))
        if not raw_name:
            continue
        low = raw_name.lower()
        if "gemini" not in low or low in ex:
            continue
        if any(tok in low for tok in EXCLUDE_GEMINI_TOKENS):
            continue
        methods = list(getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or [])
        methods_low = [str(x).lower() for x in methods]
        if live:
            if methods_low and not any("bidigeneratecontent" in x or "live" in x for x in methods_low):
                continue
        else:
            if methods_low and not any("generatecontent" in x for x in methods_low):
                continue
        usable.append(raw_name)

    if not usable and not live:
        for m in models:
            raw_name = _strip_models_prefix(str(getattr(m, "name", "") or ""))
            low = raw_name.lower()
            if raw_name and "gemini" in low and low not in ex and not any(tok in low for tok in EXCLUDE_GEMINI_TOKENS):
                usable.append(raw_name)

    pref = GEMINI_LIVE_PREFERENCE if live else GEMINI_PREFERENCE
    return _pick_best(usable, pref, ex)


def discover_openai_compat_model(
    provider_id: str,
    base_url: str,
    api_key: str,
    exclude: Optional[Iterable[str]] = None,
) -> Optional[str]:
    """Query an OpenAI-compatible `/models` endpoint and return the best model."""
    ex = {x.strip().lower() for x in (exclude or [])}
    url = base_url.rstrip("/") + "/models"
    headers = {"Authorization": f"Bearer {api_key or 'ollama'}"}
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            return None
        data = resp.json()
        items = data.get("data") if isinstance(data, dict) else []
        candidates = [str(it.get("id", "")).strip() for it in (items or []) if isinstance(it, dict) and it.get("id")]
    except Exception:
        return None

    chat_models = [
        c for c in candidates
        if not any(t in c.lower() for t in ("embed", "whisper", "tts", "dall-e", "moderation", "audio-preview", "realtime"))
    ] or candidates

    pref_map = {
        "openai": OPENAI_PREFERENCE,
        "openrouter": OPENROUTER_PREFERENCE,
        "groq": GROQ_PREFERENCE,
        "deepseek": DEEPSEEK_PREFERENCE,
    }
    return _pick_best(chat_models, pref_map.get(provider_id, []), ex)


def discover_best_model(
    provider_id: str,
    kind: str,
    api_key: str,
    base_url: str = "",
    live: bool = False,
    exclude: Optional[Iterable[str]] = None,
) -> Optional[str]:
    if kind == "local":
        return None
    if kind == "gemini":
        return discover_gemini_model(api_key, live=live, exclude=exclude)
    return discover_openai_compat_model(provider_id, base_url, api_key, exclude=exclude)
