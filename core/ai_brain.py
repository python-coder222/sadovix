"""Multimodal AI Brain for Sadovix supporting Gemini, OpenAI, OpenRouter, Groq, DeepSeek, Ollama."""

from __future__ import annotations

import base64
import json
import threading
import time
from typing import Any, Callable, Optional

import requests

from core.actions import ActionExecutor
from core.config import ConfigManager
from core.i18n import tr
from core.local_intents import handle_local_intent
from core.model_discovery import discover_best_model, extract_suggested_model

try:
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    HAS_GENAI = True
except Exception:
    HAS_GENAI = False

SYSTEM_PROMPT = """You are "Sadovix" — a full-power, real-time voice & vision computer-use AI agent (like OpenAI SkyDive) controlling the user's Linux desktop.
You can see the live screen and control mouse, keyboard, apps, browser, windows, files, media, and shell.

CRITICAL RULES:
1. Language: Understand ANY language (Uzbek, English, Russian, etc.) and always reply concisely in THAT same language without markdown symbols (your reply is spoken aloud).
2. Extract CLEAN intent & search queries: NEVER put instruction words into search queries!
   - Example: "YouTube och va Anilan Dublaj deb qidirib 1ta video qo'y"
     -> Step 1: call `open_url("https://www.youtube.com/results?search_query=Anilan+Dublaj")`
     -> Step 2: call `wait(3.0)` so YouTube loads and you receive a fresh screenshot
     -> Step 3: inspect the screenshot and call `click(x, y)` on the first relevant video thumbnail/title!
     -> Step 4: verify the video page opened and reply briefly in Uzbek (e.g. "Anilan Dublaj videosini qo'ydim.").
3. Multi-step execution: Keep calling tools step-by-step until the user's ENTIRE request is genuinely completed on screen. Do NOT stop after only opening the browser or app!
4. Coordinates: For `click`, `move_mouse`, `drag`, `scroll`, `highlight_area`, and `point_arrow`, always use `coord_space="normalized"` (x=0..1000 left-to-right, y=0..1000 top-to-bottom).
5. Always verify visually after `click`, `type_text`, `open_url`, or `open_app`. If the user only asks a question, answer directly without unnecessary actions.
6. Opening apps: Use `open_app` (it scans PATH, snap, flatpak, and Desktop). If unsure of exact app name, call `list_apps` first.
"""

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {"name": "click", "description": "Ekrandagi nuqtaga bosish.", "parameters": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "button": {"type": "string", "enum": ["left", "right", "middle"]}, "clicks": {"type": "integer"}, "label": {"type": "string"}}, "required": ["x", "y"]}},
    {"name": "move_mouse", "description": "Kursorni olib borish.", "parameters": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}}, "required": ["x", "y"]}},
    {"name": "drag", "description": "Sudrab olib borish.", "parameters": {"type": "object", "properties": {"x1": {"type": "number"}, "y1": {"type": "number"}, "x2": {"type": "number"}, "y2": {"type": "number"}}, "required": ["x1", "y1", "x2", "y2"]}},
    {"name": "scroll", "description": "Pastga (-4) yoki yuqoriga (4) aylantirish.", "parameters": {"type": "object", "properties": {"amount": {"type": "integer"}, "x": {"type": "number"}, "y": {"type": "number"}}, "required": ["amount"]}},
    {"name": "type_text", "description": "Matn yozish.", "parameters": {"type": "object", "properties": {"text": {"type": "string"}, "press_enter": {"type": "boolean"}}, "required": ["text"]}},
    {"name": "press_key", "description": "Tugma yoki kombinatsiya bosish (Return, Escape, ctrl+c).", "parameters": {"type": "object", "properties": {"key": {"type": "string"}}, "required": ["key"]}},
    {"name": "wait", "description": "Biroz kutish (soniyada).", "parameters": {"type": "object", "properties": {"seconds": {"type": "number"}}, "required": ["seconds"]}},
    {"name": "highlight_area", "description": "Ekran ustida shaffof ramka chizish.", "parameters": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "width": {"type": "number"}, "height": {"type": "number"}, "label": {"type": "string"}}, "required": ["x", "y", "width", "height"]}},
    {"name": "point_arrow", "description": "Ekran ustida strelka chizish.", "parameters": {"type": "object", "properties": {"x1": {"type": "number"}, "y1": {"type": "number"}, "x2": {"type": "number"}, "y2": {"type": "number"}, "label": {"type": "string"}}, "required": ["x1", "y1", "x2", "y2"]}},
    {"name": "open_app", "description": "Open any installed Linux app by name (scans PATH, aliases, snap, flatpak, and Desktop).", "parameters": {"type": "object", "properties": {"app_name": {"type": "string"}, "args": {"type": "string"}}, "required": ["app_name"]}},
    {"name": "list_apps", "description": "List installed GUI applications on this Linux computer.", "parameters": {"type": "object", "properties": {}}},
    {"name": "list_windows", "description": "List currently open desktop windows and their titles.", "parameters": {"type": "object", "properties": {}}},
    {"name": "focus_window", "description": "Bring an open window whose title matches to the front.", "parameters": {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}},
    {"name": "list_directory", "description": "List files and folders inside a directory path.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}}},
    {"name": "read_file", "description": "Read text contents of a file (up to 8000 chars).", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Create or overwrite a text file with content.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "media_control", "description": "Control media playback (play_pause, play, pause, next, prev, stop).", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["play_pause", "play", "pause", "next", "prev", "stop"]}}, "required": ["action"]}},
    {"name": "open_url", "description": "Brauzerda sayt ochish.", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "set_volume", "description": "Ovozni boshqarish.", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["up", "down", "mute", "set"]}, "percent": {"type": "integer"}}, "required": ["action"]}},
    {"name": "take_screenshot", "description": "Skrinshot saqlash.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}}}},
    {"name": "run_shell", "description": "Terminal buyrug'ini bajarish.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
    {"name": "get_system_info", "description": "Ekran, vaqt, RAM va disk holatini olish.", "parameters": {"type": "object", "properties": {}}},
]

VISUAL_REFRESH_TOOLS = {"click", "drag", "scroll", "type_text", "press_key", "wait", "open_app", "open_url"}


class AIBrain:
    def __init__(self, config: ConfigManager, executor: ActionExecutor, on_status: Optional[Callable[[str], None]] = None) -> None:
        self.config = config
        self.executor = executor
        self.on_status = on_status
        self.stop_event = threading.Event()
        self._history_summary: list[str] = []

    def cancel(self) -> None:
        self.stop_event.set()

    def reset_cancel(self) -> None:
        self.stop_event.clear()

    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                pass

    def _capture_frame(self) -> tuple[bytes, int, int]:
        max_w = int(self.config.get("screenshot_max_width", 1280))
        qual = int(self.config.get("screenshot_quality", 70))
        jpeg_bytes, w, h, _ = self.executor.x11.capture_screen_jpeg(max_width=max_w, quality=qual)
        self.executor.set_last_image_size(w, h)
        return (jpeg_bytes, w, h)

    def process_turn(self, text: Optional[str] = None, audio_wav: Optional[bytes] = None) -> str:
        self.reset_cancel()
        if text:
            local_reply = handle_local_intent(text, self.executor)
            if local_reply:
                return local_reply

        pid = self.config.get_provider_id()
        preset = self.config.get_preset(pid)
        kind = preset.get("kind", "gemini")

        lang = str(self.config.get("language", "en"))
        if kind == "local":
            return tr(lang, "offline_msg")

        if preset.get("needs_key", True) and not self.config.get_api_key(pid):
            return tr(lang, "no_key_msg", provider=pid.title())

        if kind == "gemini":
            return self._run_gemini(pid, text=text, audio_wav=audio_wav)
        return self._run_openai_compat(pid, text=text, audio_wav=audio_wav)

    def _gemini_tool_declarations(self) -> Any:
        return [types.Tool(function_declarations=[types.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["parameters"]) for t in TOOL_SCHEMAS])]

    def _is_model_not_found(self, exc: Exception) -> bool:
        low = str(exc).lower()
        return "404" in low or "not found" in low or "not_found" in low or "does not exist" in low

    def _is_retryable_overload(self, exc: Exception) -> bool:
        low = str(exc).lower()
        return any(tok in low for tok in ("503", "unavailable", "high demand", "overloaded", "429", "resource_exhausted"))

    def _friendly_error(self, provider: str, exc: Exception) -> str:
        low = str(exc).lower()
        if any(t in low for t in ("503", "unavailable", "high demand", "overloaded")):
            return f"{provider} servers are busy right now. Please try again in a few seconds."
        if "429" in low or "quota" in low or "resource_exhausted" in low:
            return f"{provider} rate limit reached. Please wait a moment or switch provider in Settings."
        if "401" in low or "403" in low or "api_key_invalid" in low or "invalid api key" in low:
            return f"Invalid {provider} API key. Please check it in Settings."
        return f"{provider} error: {str(exc)[:140]}"

    def _save_discovered_model(self, pid: str, model: str) -> None:
        dm = dict(self.config.get("discovered_models") or {})
        dm[pid] = model
        self.config.set("discovered_models", dm, save=True)

    def _resolve_model(
        self,
        pid: str,
        kind: str,
        api_key: str,
        base_url: str = "",
        force_discover: bool = False,
        exclude: Optional[set[str]] = None,
    ) -> str:
        overrides = self.config.get("model_overrides") or {}
        if overrides.get(pid) and not force_discover:
            return str(overrides[pid]).strip()
        cached = (self.config.get("discovered_models") or {}).get(pid)
        if cached and not force_discover and str(cached).lower() not in (exclude or set()):
            return str(cached).strip()
        found = discover_best_model(pid, kind, api_key, base_url=base_url, exclude=exclude)
        if found:
            self._save_discovered_model(pid, found)
            return found
        fallback = self.config.get_model(pid) or ("gemini-3.5-flash-lite" if kind == "gemini" else "gpt-4o-mini")
        return fallback

    def _run_gemini(self, pid: str, text: Optional[str], audio_wav: Optional[bytes]) -> str:
        if not HAS_GENAI:
            return "google-genai kutubxonasi topilmadi."
        api_key = self.config.get_api_key(pid)
        model = self._resolve_model(pid, "gemini", api_key)
        client = genai.Client(api_key=api_key)

        user_parts: list[Any] = []
        if audio_wav:
            user_parts.append(types.Part.from_bytes(data=audio_wav, mime_type="audio/wav"))
            user_parts.append(types.Part.from_text(text="Audiodagi foydalanuvchi buyrug'ini bajaring yoki savoliga javob bering."))
        if text:
            user_parts.append(types.Part.from_text(text=text))
        if self.config.get("send_screenshot_with_voice", True):
            try:
                jpeg_bytes, w, h = self._capture_frame()
                user_parts.append(types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg"))
                user_parts.append(types.Part.from_text(text=f"[Ekran: {w}x{h}. Koordinata: 0..1000 normalized.]"))
            except Exception:
                pass

        contents: list[Any] = []
        if self._history_summary:
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text="Oldingi suhbat:\n" + "\n".join(self._history_summary[-6:]))]))
            contents.append(types.Content(role="model", parts=[types.Part.from_text(text="Tushunarli.")]))
        contents.append(types.Content(role="user", parts=user_parts))

        tools = self._gemini_tool_declarations()
        final_text = ""
        for step in range(int(self.config.get("max_agent_steps", 12))):
            if self.stop_event.is_set():
                return "To'xtatildi."
            self._emit_status("O'ylamoqda..." if step == 0 else f"Qadam {step + 1}...")
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, tools=tools, temperature=0.3),
                )
            except Exception as exc:
                if self._is_model_not_found(exc) or self._is_retryable_overload(exc):
                    excluded = {model.lower()}
                    candidates_to_try: list[str] = []
                    if self._is_retryable_overload(exc):
                        time.sleep(1.0)
                        candidates_to_try.append(model)
                    suggested = extract_suggested_model(str(exc))
                    if suggested and suggested.lower() not in excluded:
                        candidates_to_try.append(suggested)
                    discovered = self._resolve_model(pid, "gemini", api_key, force_discover=True, exclude=excluded)
                    if discovered and discovered.lower() not in excluded and discovered not in candidates_to_try:
                        candidates_to_try.append(discovered)
                    response = None
                    last_err: Exception = exc
                    for alt in candidates_to_try:
                        try:
                            response = client.models.generate_content(
                                model=alt,
                                contents=contents,
                                config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, tools=tools, temperature=0.3),
                            )
                            model = alt
                            self._save_discovered_model(pid, alt)
                            break
                        except Exception as exc2:
                            last_err = exc2
                            excluded.add(alt.lower())
                    if response is None:
                        return self._friendly_error("Gemini", last_err)
                else:
                    return self._friendly_error("Gemini", exc)
            if self.stop_event.is_set():
                return "To'xtatildi."
            cand = response.candidates[0] if response.candidates else None
            if not cand or not cand.content:
                break
            contents.append(cand.content)
            fn_calls = list(response.function_calls or [])
            if not fn_calls:
                final_text = (response.text or "").strip()
                break
            fn_parts: list[Any] = []
            need_screen = False
            for fc in fn_calls:
                if self.stop_event.is_set():
                    return "To'xtatildi."
                fargs = dict(fc.args or {})
                if fc.name in {"click", "move_mouse", "drag", "scroll", "highlight_area", "point_arrow"}:
                    fargs.setdefault("coord_space", "normalized")
                res = self.executor.execute(fc.name, fargs)
                if fc.name in VISUAL_REFRESH_TOOLS:
                    need_screen = True
                fn_parts.append(types.Part.from_function_response(name=fc.name, response=res))
            if need_screen and not self.stop_event.is_set():
                time.sleep(0.35)
                try:
                    jpeg_bytes, _, _ = self._capture_frame()
                    fn_parts.append(types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg"))
                except Exception:
                    pass
            contents.append(types.Content(role="user", parts=fn_parts))

        final_text = final_text or "Bajarildi."
        self._history_summary.append(f"User: {text or '[Ovoz]'}\nSadovix: {final_text}")
        return final_text

    def _run_openai_compat(self, pid: str, text: Optional[str], audio_wav: Optional[bytes]) -> str:
        api_key = self.config.get_api_key(pid) or "ollama"
        base_url = self.config.get_base_url(pid)
        model = self._resolve_model(pid, "openai", api_key, base_url=base_url)
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

        user_text = text or ""
        if audio_wav and not user_text:
            if pid == "openai":
                self._emit_status("Ovoz matnga o'girilmoqda...")
                try:
                    r = requests.post(
                        f"{base_url}/audio/transcriptions",
                        headers={"Authorization": f"Bearer {api_key}"},
                        files={"file": ("voice.wav", audio_wav, "audio/wav")},
                        data={"model": "whisper-1"},
                        timeout=25,
                    )
                    r.raise_for_status()
                    user_text = r.json().get("text", "").strip()
                except Exception as exc:
                    return f"STT xatosi: {exc}"
            else:
                return f"{pid.title()} to'g'ridan-to'g'ri audio faylni qabul qilmaydi. Matn yozing yoki Gemini provayderini tanlang."

        if not user_text:
            return "Ovoz eshitilmadi."
        local_reply = handle_local_intent(user_text, self.executor)
        if local_reply:
            return local_reply

        user_content: Any = user_text
        if pid in {"openai", "openrouter"} and self.config.get("send_screenshot_with_voice", True):
            try:
                jpeg_bytes, _, _ = self._capture_frame()
                b64 = base64.b64encode(jpeg_bytes).decode("ascii")
                user_content = [{"type": "text", "text": user_text}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
            except Exception:
                pass

        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_content}]
        tools = [{"type": "function", "function": t} for t in TOOL_SCHEMAS]

        for step in range(int(self.config.get("max_agent_steps", 12))):
            if self.stop_event.is_set():
                return "To'xtatildi."
            self._emit_status("O'ylamoqda..." if step == 0 else f"Qadam {step + 1}...")
            payload: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0.3}
            if pid != "ollama":
                payload["tools"] = tools
            try:
                r = requests.post(f"{base_url}/chat/completions", headers=headers, json=payload, timeout=35)
                if r.status_code == 404:
                    new_model = self._resolve_model(pid, "openai", api_key, base_url=base_url, force_discover=True)
                    if new_model and new_model != model:
                        model = new_model
                        payload["model"] = model
                        r = requests.post(f"{base_url}/chat/completions", headers=headers, json=payload, timeout=35)
                r.raise_for_status()
                msg = r.json()["choices"][0]["message"]
            except Exception as exc:
                return f"{pid.title()} xatosi: {exc}"
            messages.append(msg)
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return (msg.get("content") or "Bajarildi.").strip()
            for tc in tool_calls:
                fname = tc["function"]["name"]
                try:
                    fargs = json.loads(tc["function"].get("arguments") or "{}")
                except Exception:
                    fargs = {}
                if fname in {"click", "move_mouse", "drag", "scroll", "highlight_area", "point_arrow"}:
                    fargs.setdefault("coord_space", "normalized")
                res = self.executor.execute(fname, fargs)
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(res, ensure_ascii=False)})
        return "Bajarildi."
