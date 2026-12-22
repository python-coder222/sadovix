"""Voice capture (VAD) and interruptible neural TTS for Sadovix."""

from __future__ import annotations

import array
import asyncio
import io
import math
import os
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Callable, Optional

try:
    import edge_tts  # type: ignore

    HAS_EDGE_TTS = True
except Exception:
    HAS_EDGE_TTS = False


def compute_rms(pcm_bytes: bytes) -> float:
    if len(pcm_bytes) < 2:
        return 0.0
    samples = array.array("h")
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    samples.frombytes(pcm_bytes[:usable])
    if not samples:
        return 0.0
    sq_sum = 0.0
    for s in samples:
        sq_sum += s * s
    return math.sqrt(sq_sum / len(samples)) / 32768.0


def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 16000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class VoiceEngine:
    SAMPLE_RATE = 16000
    CHUNK_SECONDS = 0.08
    CHUNK_BYTES = int(SAMPLE_RATE * 2 * CHUNK_SECONDS)

    def __init__(self, on_level: Optional[Callable[[float], None]] = None) -> None:
        self.on_level = on_level
        self._rec_proc: Optional[subprocess.Popen[bytes]] = None
        self._play_proc: Optional[subprocess.Popen[bytes]] = None
        self._stop_record = threading.Event()
        self._stop_speak = threading.Event()
        self._play_lock = threading.Lock()
        self._rec_lock = threading.Lock()
        self._is_speaking = False
        self._is_recording = False
        self._tmp_dir = Path(tempfile.gettempdir()) / "sadovix-audio"
        self._tmp_dir.mkdir(parents=True, exist_ok=True)

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    def stop_speaking(self) -> None:
        self._stop_speak.set()
        with self._play_lock:
            proc = self._play_proc
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=0.3)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            self._play_proc = None
        self._is_speaking = False

    def stop_recording(self) -> None:
        self._stop_record.set()
        with self._rec_lock:
            proc = self._rec_proc
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass

    def stop_all(self) -> None:
        self.stop_recording()
        self.stop_speaking()

    def _emit_level(self, level: float) -> None:
        if self.on_level:
            try:
                self.on_level(max(0.0, min(1.0, level)))
            except Exception:
                pass

    def record_utterance(
        self,
        vad_threshold: float = 0.025,
        silence_seconds: float = 1.3,
        max_seconds: float = 25.0,
        wait_for_speech: bool = True,
        min_speech_seconds: float = 0.35,
    ) -> Optional[bytes]:
        self._stop_record.clear()
        self._is_recording = True
        cmd = ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(self.SAMPLE_RATE), "-c", "1"]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            self._is_recording = False
            raise RuntimeError("`arecord` topilmadi. alsa-utils kerak.")

        with self._rec_lock:
            self._rec_proc = proc

        pre_roll: list[bytes] = []
        captured: list[bytes] = []
        speech_started = not wait_for_speech
        speech_duration = 0.0
        silence_duration = 0.0
        total_duration = 0.0
        start_time = time.monotonic()

        try:
            assert proc.stdout is not None
            while not self._stop_record.is_set():
                chunk = proc.stdout.read(self.CHUNK_BYTES)
                if not chunk:
                    break
                rms = compute_rms(chunk)
                self._emit_level(min(1.0, rms * 10.0))
                is_loud = rms >= vad_threshold
                if not speech_started:
                    pre_roll.append(chunk)
                    if len(pre_roll) > 5:
                        pre_roll.pop(0)
                    if is_loud:
                        speech_started = True
                        captured.extend(pre_roll)
                        captured.append(chunk)
                        speech_duration += self.CHUNK_SECONDS
                        silence_duration = 0.0
                        total_duration = self.CHUNK_SECONDS
                    elif (time.monotonic() - start_time) > max_seconds:
                        break
                else:
                    captured.append(chunk)
                    total_duration += self.CHUNK_SECONDS
                    if is_loud:
                        speech_duration += self.CHUNK_SECONDS
                        silence_duration = 0.0
                    else:
                        silence_duration += self.CHUNK_SECONDS
                    if speech_duration >= min_speech_seconds and silence_duration >= silence_seconds:
                        break
                    if total_duration >= max_seconds:
                        break
        finally:
            self._emit_level(0.0)
            self._is_recording = False
            with self._rec_lock:
                self._rec_proc = None
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=0.4)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

        if not captured:
            return None
        if speech_duration < 0.16 and not (not wait_for_speech and total_duration >= 0.45):
            return None
        return pcm_to_wav(b"".join(captured), sample_rate=self.SAMPLE_RATE, channels=1)

    def play_file(self, audio_path: str) -> None:
        if not audio_path or not os.path.exists(audio_path):
            return
        self._stop_speak.clear()
        self._is_speaking = True
        try:
            proc = subprocess.Popen(
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", audio_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            with self._play_lock:
                self._play_proc = proc
            while proc.poll() is None and not self._stop_speak.is_set():
                time.sleep(0.04)
        except FileNotFoundError:
            pass
        finally:
            self._is_speaking = False
            with self._play_lock:
                self._play_proc = None

    def _synthesize_edge(self, text: str, voice: str, out_path: str) -> bool:
        if not HAS_EDGE_TTS:
            return False

        async def _run() -> None:
            await edge_tts.Communicate(text=text, voice=voice).save(out_path)

        try:
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(_run())
            finally:
                loop.close()
            return os.path.exists(out_path) and os.path.getsize(out_path) > 200
        except Exception:
            return False

    def speak(
        self,
        text: str,
        voice: str = "uz-UZ-MadinaNeural",
        engine: str = "edge",
        blocking: bool = True,
    ) -> None:
        clean = (text or "").strip()
        if not clean or engine == "off":
            return
        for token in ("**", "__", "`", "###", "##", "#"):
            clean = clean.replace(token, "")
        clean = clean.replace("\n", ". ").strip()

        def _do_speak() -> None:
            self.stop_speaking()
            self._stop_speak.clear()
            self._is_speaking = True
            mp3_path = str(self._tmp_dir / f"reply_{int(time.time() * 1000)}.mp3")
            try:
                ok = False
                if engine == "edge" and HAS_EDGE_TTS:
                    ok = self._synthesize_edge(clean, voice, mp3_path)
                if self._stop_speak.is_set():
                    return
                if ok:
                    self.play_file(mp3_path)
                else:
                    lang = "uz" if voice.startswith("uz") else ("ru" if voice.startswith("ru") else "en")
                    proc = subprocess.Popen(
                        ["espeak", "-v", lang, "-s", "155", clean],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    with self._play_lock:
                        self._play_proc = proc
                    while proc.poll() is None and not self._stop_speak.is_set():
                        time.sleep(0.05)
            except Exception:
                pass
            finally:
                self._is_speaking = False
                with self._play_lock:
                    self._play_proc = None
                try:
                    if os.path.exists(mp3_path):
                        os.remove(mp3_path)
                except Exception:
                    pass

        if blocking:
            _do_speak()
        else:
            threading.Thread(target=_do_speak, daemon=True).start()


class LiveAudioPlayer:
    def __init__(self, sample_rate: int = 24000) -> None:
        self.sample_rate = sample_rate
        self._proc: Optional[subprocess.Popen[bytes]] = None
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return
            try:
                self._proc = subprocess.Popen(
                    [
                        "ffplay", "-nodisp", "-loglevel", "quiet",
                        "-fflags", "nobuffer", "-flags", "low_delay",
                        "-f", "s16le", "-ar", str(self.sample_rate), "-ac", "1", "-i", "pipe:0",
                    ],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            except Exception:
                self._proc = None

    def write(self, pcm_bytes: bytes) -> None:
        if not pcm_bytes:
            return
        with self._lock:
            if not self._proc or self._proc.poll() is not None:
                self.start()
            if self._proc and self._proc.stdin:
                try:
                    self._proc.stdin.write(pcm_bytes)
                    self._proc.stdin.flush()
                except Exception:
                    self._proc = None

    def clear_and_stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=0.3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
