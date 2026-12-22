"""Smart provider presets & configuration management for Sadovix."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "sadovix"
CONFIG_FILE = CONFIG_DIR / "config.json"

# Single source of truth for smart provider selection.
# Users only pick a provider + paste ONE API key; the best model is selected automatically.
PROVIDER_PRESETS: dict[str, dict[str, Any]] = {
    "gemini": {
        "label": "Google Gemini (Bepul kalit bor — Tavsiya etiladi)",
        "kind": "gemini",
        "needs_key": True,
        "key_placeholder": "AIza... (aistudio.google.com/apikey)",
        "key_url": "https://aistudio.google.com/apikey",
        "default_model": "gemini-3.5-flash-lite",
        "live_model": "gemini-2.5-flash-native-audio-preview-09-2025",
        "base_url": "",
        "env_vars": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "supports_live": True,
    },
    "openai": {
        "label": "OpenAI (ChatGPT API)",
        "kind": "openai",
        "needs_key": True,
        "key_placeholder": "sk-... (platform.openai.com/api-keys)",
        "key_url": "https://platform.openai.com/api-keys",
        "default_model": "gpt-4o-mini",
        "base_url": "https://api.openai.com/v1",
        "env_vars": ["OPENAI_API_KEY"],
        "supports_live": False,
    },
    "openrouter": {
        "label": "OpenRouter (Bitta kalit bilan 100+ model)",
        "kind": "openai",
        "needs_key": True,
        "key_placeholder": "sk-or-... (openrouter.ai/keys)",
        "key_url": "https://openrouter.ai/keys",
        "default_model": "google/gemini-2.5-flash",
        "base_url": "https://openrouter.ai/api/v1",
        "env_vars": ["OPENROUTER_API_KEY"],
        "supports_live": False,
    },
    "groq": {
        "label": "Groq (Juda tez, bepul limit bor)",
        "kind": "openai",
        "needs_key": True,
        "key_placeholder": "gsk_... (console.groq.com/keys)",
        "key_url": "https://console.groq.com/keys",
        "default_model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "base_url": "https://api.groq.com/openai/v1",
        "env_vars": ["GROQ_API_KEY"],
        "supports_live": False,
    },
    "deepseek": {
        "label": "DeepSeek API",
        "kind": "openai",
        "needs_key": True,
        "key_placeholder": "sk-... (platform.deepseek.com)",
        "key_url": "https://platform.deepseek.com/api_keys",
        "default_model": "deepseek-chat",
        "base_url": "https://api.deepseek.com/v1",
        "env_vars": ["DEEPSEEK_API_KEY"],
        "supports_live": False,
    },
    "ollama": {
        "label": "Ollama (Mahalliy kompyuterda, kalitsiz)",
        "kind": "openai",
        "needs_key": False,
        "key_placeholder": "",
        "key_url": "https://ollama.com",
        "default_model": "llama3.2",
        "base_url": "http://127.0.0.1:11434/v1",
        "env_vars": [],
        "supports_live": False,
    },
    "local": {
        "label": "Tezkor offline rejim (API siz, mahalliy buyruqlar)",
        "kind": "local",
        "needs_key": False,
        "key_placeholder": "",
        "key_url": "",
        "default_model": "",
        "base_url": "",
        "env_vars": [],
        "supports_live": False,
    },
}

DEFAULT_CONFIG: dict[str, Any] = {
    "provider": "gemini",
    "api_keys": {},  # provider_id -> key string
    "model_overrides": {},  # optional provider_id -> custom model
    "discovered_models": {},  # cached working model discovered from live API
    "ollama_url": "http://127.0.0.1:11434/v1",
    "language": "en",
    "tts_engine": "edge",
    "tts_voice": "en-US-AriaNeural",
    "auto_listen": False,
    "vad_threshold": 0.025,
    "silence_seconds": 1.3,
    "max_record_seconds": 25.0,
    "send_screenshot_with_voice": True,
    "screenshot_max_width": 1280,
    "screenshot_quality": 70,
    "max_agent_steps": 12,
    "confirm_dangerous_shell": True,
    "show_overlay_border": True,
    "show_click_ripples": True,
    "pill_position": None,
    "hotkey": "F9",
    "speak_replies": True,
    "agent_name": "Sadovix",
}


class ConfigManager:
    """Thread-safe JSON config store with per-provider API key memory & auto best-model."""

    def __init__(self, path: Path = CONFIG_FILE) -> None:
        self.path = path
        self.data: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.load()

    def load(self) -> dict[str, Any]:
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    merged = dict(DEFAULT_CONFIG)
                    merged.update(loaded)
                    if not isinstance(merged.get("api_keys"), dict):
                        merged["api_keys"] = {}
                    if not isinstance(merged.get("model_overrides"), dict):
                        merged["model_overrides"] = {}
                    self.data = merged
            except Exception:
                self.data = dict(DEFAULT_CONFIG)

        # Auto-import standard env keys if not yet saved
        keys: dict[str, str] = self.data.setdefault("api_keys", {})
        for pid, preset in PROVIDER_PRESETS.items():
            if not keys.get(pid):
                for ev in preset.get("env_vars", []):
                    val = os.environ.get(ev, "").strip()
                    if val:
                        keys[pid] = val
                        break
        return self.data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()

    def update(self, values: dict[str, Any], save: bool = True) -> None:
        self.data.update(values)
        if save:
            self.save()

    def get_provider_id(self) -> str:
        pid = str(self.data.get("provider", "gemini"))
        return pid if pid in PROVIDER_PRESETS else "gemini"

    def get_preset(self, provider_id: str | None = None) -> dict[str, Any]:
        pid = provider_id or self.get_provider_id()
        return PROVIDER_PRESETS.get(pid, PROVIDER_PRESETS["gemini"])

    def get_api_key(self, provider_id: str | None = None) -> str:
        pid = provider_id or self.get_provider_id()
        keys = self.data.get("api_keys") or {}
        return str(keys.get(pid, "")).strip()

    def set_api_key(self, provider_id: str, api_key: str, save: bool = False) -> None:
        keys = self.data.setdefault("api_keys", {})
        keys[provider_id] = api_key.strip()
        if save:
            self.save()

    def get_model(self, provider_id: str | None = None) -> str:
        pid = provider_id or self.get_provider_id()
        overrides = self.data.get("model_overrides") or {}
        custom = str(overrides.get(pid, "")).strip()
        if custom:
            return custom
        return str(self.get_preset(pid).get("default_model", ""))

    def set_model_override(self, provider_id: str, model: str, save: bool = False) -> None:
        overrides = self.data.setdefault("model_overrides", {})
        if model.strip():
            overrides[provider_id] = model.strip()
        else:
            overrides.pop(provider_id, None)
        if save:
            self.save()

    def get_base_url(self, provider_id: str | None = None) -> str:
        pid = provider_id or self.get_provider_id()
        if pid == "ollama":
            return str(self.data.get("ollama_url") or "http://127.0.0.1:11434/v1").rstrip("/")
        return str(self.get_preset(pid).get("base_url", "")).rstrip("/")

    def has_active_api_key(self) -> bool:
        pid = self.get_provider_id()
        preset = self.get_preset(pid)
        if not preset.get("needs_key", True):
            return preset.get("kind") != "local"
        return bool(self.get_api_key(pid))
