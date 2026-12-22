"""Resilient, self-healing real-time Gemini Live streaming mode for Sadovix.

Automatically handles WebSocket drops (1011 Internal error, 1006, 1008), rotates
across available Live models & API versions (v1beta / v1alpha), and keeps audio
and screen streaming smoothly without crashing the session.
"""

from __future__ import annotations

import asyncio
import subprocess
import threading
from typing import Any, Callable, Optional

from core.actions import ActionExecutor
from core.ai_brain import SYSTEM_PROMPT, TOOL_SCHEMAS
from core.config import ConfigManager
from core.model_discovery import discover_gemini_model
from core.voice import LiveAudioPlayer, compute_rms

try:
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    HAS_GENAI = True
except Exception:
    HAS_GENAI = False


class GeminiLiveSession:
    MAX_RECONNECTS = 6

    def __init__(
        self,
        config: ConfigManager,
        executor: ActionExecutor,
        on_status: Optional[Callable[[str], None]] = None,
        on_transcript: Optional[Callable[[str, str], None]] = None,
        on_level: Optional[Callable[[float], None]] = None,
        on_stopped: Optional[Callable[[Optional[str]], None]] = None,
    ) -> None:
        self.config = config
        self.executor = executor
        self.on_status = on_status
        self.on_transcript = on_transcript
        self.on_level = on_level
        self.on_stopped = on_stopped
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._player = LiveAudioPlayer(sample_rate=24000)

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._player.clear_and_stop()

    def _emit_status(self, s: str) -> None:
        if self.on_status:
            try:
                self.on_status(s)
            except Exception:
                pass

    def _emit_transcript(self, role: str, text: str) -> None:
        if self.on_transcript and text.strip():
            try:
                self.on_transcript(role, text.strip())
            except Exception:
                pass

    def _friendly_live_error(self, exc: Exception) -> str:
        low = str(exc).lower()
        if "1011" in low or "internal error" in low:
            return "Google Live server had a temporary error. Please try again in a few seconds."
        if "1008" in low or "not found" in low or "unsupported" in low:
            return "Live model is currently unavailable for this API key."
        if "401" in low or "403" in low or "invalid" in low:
            return "Invalid Gemini API key. Check Settings."
        if "429" in low or "quota" in low:
            return "Live rate limit reached. Wait a moment and retry."
        return str(exc)[:100]

    def _thread_main(self) -> None:
        err: Optional[str] = None
        try:
            asyncio.run(self._run_async())
        except Exception as exc:
            err = self._friendly_live_error(exc)
        finally:
            self._player.clear_and_stop()
            if self.on_stopped:
                try:
                    self.on_stopped(err)
                except Exception:
                    pass

    def _build_config(self) -> Any:
        decls = [
            types.FunctionDeclaration(
                name=t["name"],
                description=t["description"],
                parameters_json_schema=t["parameters"],
            )
            for t in TOOL_SCHEMAS
        ]
        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=types.Content(parts=[types.Part.from_text(text=SYSTEM_PROMPT)]),
            tools=[types.Tool(function_declarations=decls)],
        )

    async def _run_async(self) -> None:
        if not HAS_GENAI:
            raise RuntimeError("google-genai library is missing.")
        api_key = self.config.get_api_key("gemini")
        if not api_key:
            raise RuntimeError("Gemini API key is not configured.")

        excluded_models: set[str] = set()
        api_versions = ["v1beta", "v1alpha"]
        live_cfg = self._build_config()
        last_exc: Optional[Exception] = None

        model = discover_gemini_model(api_key, live=True) or "gemini-2.5-flash-native-audio-preview-09-2025"

        for attempt in range(self.MAX_RECONNECTS):
            if self._stop_event.is_set():
                return
            api_ver = api_versions[attempt % len(api_versions)]
            if attempt > 0:
                self._emit_status(f"Reconnecting ({attempt}/{self.MAX_RECONNECTS})...")
                await asyncio.sleep(min(4.0, 1.0 + attempt * 0.7))
            else:
                self._emit_status("Live connecting...")

            try:
                client = genai.Client(api_key=api_key, http_options={"api_version": api_ver})
                async with client.aio.live.connect(model=model, config=live_cfg) as session:
                    self._emit_status("Live active — speak!")
                    self._player.start()
                    await self._run_session_tasks(session)
                    if self._stop_event.is_set():
                        return
            except Exception as exc:
                last_exc = exc
                low = str(exc).lower()
                # Rotate model if server says 1008 / not found / repeated 1011
                if ("1008" in low or "not found" in low or "404" in low or "1011" in low or "internal error" in low):
                    if attempt >= 1:
                        excluded_models.add(model.lower())
                        alt = discover_gemini_model(api_key, live=True, exclude=excluded_models)
                        if alt and alt.lower() not in excluded_models:
                            model = alt
                # Auth errors should stop immediately
                if "401" in low or "403" in low or "api_key_invalid" in low:
                    raise exc
                continue

        if last_exc is not None:
            raise last_exc

    async def _run_session_tasks(self, session: Any) -> None:
        mic_task = asyncio.create_task(self._mic_sender(session))
        screen_task = asyncio.create_task(self._screen_sender(session))
        recv_task = asyncio.create_task(self._receiver(session))
        try:
            done, pending = await asyncio.wait(
                {mic_task, screen_task, recv_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for t in done:
                exc = t.exception()
                if exc and not self._stop_event.is_set():
                    raise exc
        finally:
            for t in (mic_task, screen_task, recv_task):
                if not t.done():
                    t.cancel()

    async def _mic_sender(self, session: Any) -> None:
        proc = subprocess.Popen(
            ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        try:
            loop = asyncio.get_running_loop()
            assert proc.stdout is not None
            while not self._stop_event.is_set():
                chunk = await loop.run_in_executor(None, proc.stdout.read, 3200)
                if not chunk:
                    await asyncio.sleep(0.05)
                    continue
                if self.on_level:
                    try:
                        self.on_level(min(1.0, compute_rms(chunk) * 10.0))
                    except Exception:
                        pass
                await session.send_realtime_input(
                    audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                )
        finally:
            if self.on_level:
                self.on_level(0.0)
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=0.4)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    async def _screen_sender(self, session: Any) -> None:
        loop = asyncio.get_running_loop()
        # Give WebSocket a moment to stabilize before sending video frames
        await asyncio.sleep(1.5)
        while not self._stop_event.is_set():
            try:
                jpeg_bytes, w, h, _ = await loop.run_in_executor(
                    None, self.executor.x11.capture_screen_jpeg, 960, 55
                )
                self.executor.set_last_image_size(w, h)
                await session.send_realtime_input(
                    video=types.Blob(data=jpeg_bytes, mime_type="image/jpeg")
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                # Ignore transient frame capture/send errors instead of dropping Live
                pass
            await asyncio.sleep(2.5)

    async def _receiver(self, session: Any) -> None:
        loop = asyncio.get_running_loop()
        while not self._stop_event.is_set():
            async for response in session.receive():
                if self._stop_event.is_set():
                    break
                sc = getattr(response, "server_content", None)
                if sc:
                    if getattr(sc, "interrupted", False):
                        self._player.clear_and_stop()
                        self._player.start()
                        self._emit_status("Listening...")
                    mt = getattr(sc, "model_turn", None)
                    if mt and getattr(mt, "parts", None):
                        for part in mt.parts:
                            inline = getattr(part, "inline_data", None)
                            if inline and getattr(inline, "data", None):
                                self._emit_status("Speaking...")
                                self._player.write(inline.data)
                            txt = getattr(part, "text", None)
                            if txt:
                                self._emit_transcript("Sadovix", txt)
                tc = getattr(response, "tool_call", None)
                if tc and getattr(tc, "function_calls", None):
                    responses = []
                    for fc in tc.function_calls:
                        fargs = dict(fc.args or {})
                        if fc.name in {"click", "move_mouse", "drag", "scroll", "highlight_area", "point_arrow"}:
                            fargs.setdefault("coord_space", "normalized")
                        self._emit_status(f"Running: {fc.name}")
                        try:
                            res = await asyncio.wait_for(
                                loop.run_in_executor(None, self.executor.execute, fc.name, fargs),
                                timeout=12.0,
                            )
                        except asyncio.TimeoutError:
                            res = {"ok": False, "error": f"Tool {fc.name} timed out after 12s"}
                        except Exception as exc:
                            res = {"ok": False, "error": str(exc)}
                        responses.append(types.FunctionResponse(id=getattr(fc, "id", None), name=fc.name, response=res))
                    await session.send_tool_response(function_responses=responses)
                    self._emit_status("Live active — speak!")
            await asyncio.sleep(0.02)
