"""Non-blocking text-to-speech announcements for the protocol.

Primary backend is Windows SAPI via PowerShell (no extra pip dependency).
Speech runs on a single daemon worker thread so stage transitions and EEG
capture are never blocked. Tests can inject a custom runner and keep the queue
disabled via config or ``NEURODRIVE_TTS=0``.
"""

from __future__ import annotations

import base64
import os
import queue
import subprocess
import sys
import threading
from typing import Any, Callable, Optional


def _env_allows_tts() -> bool:
    raw = os.environ.get("NEURODRIVE_TTS")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _sapi_speak(text: str, rate: int, volume: int, voice: str, timeout: float = 40.0) -> None:
    if sys.platform != "win32":
        return
    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    voice_line = ""
    if voice:
        voice_b64 = base64.b64encode(str(voice).encode("utf-8")).decode("ascii")
        voice_line = (
            "$voiceName = [System.Text.Encoding]::UTF8.GetString("
            f"[Convert]::FromBase64String('{voice_b64}')); "
            "try { $s.SelectVoice($voiceName) } catch {}; "
        )
    command = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "Add-Type -AssemblyName System.Speech; "
        f"$text = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{payload}')); "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"{voice_line}"
        f"try {{ $s.Rate = {int(rate)} }} catch {{}}; "
        f"try {{ $s.Volume = {int(volume)} }} catch {{}}; "
        "$s.Speak($text); "
        "$s.Dispose();"
    )
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                command,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
            creationflags=creation_flags,
        )
    except Exception:
        pass


class SpeechQueue:
    """Single background speech worker with a small announcement queue."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        rate: int = 0,
        volume: int = 100,
        voice: str = "",
        runner: Optional[Callable[[str, int, int, str], None]] = None,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.enabled = bool(enabled) and _env_allows_tts()
        self.rate = int(rate)
        self.volume = int(volume)
        self.voice = str(voice or "")
        self._runner = runner or _sapi_speak
        self._log = log or (lambda message: None)
        self._queue: "queue.Queue[Optional[str]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._start_lock = threading.Lock()
        self._stopped = False

    def _ensure_worker(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        with self._start_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._worker, name="neurodrive-tts", daemon=True)
            self._thread.start()

    def speak(self, text: str) -> None:
        if not self.enabled:
            return
        clean = " ".join(str(text or "").split())
        if not clean:
            return
        try:
            self._ensure_worker()
            self._queue.put(clean)
        except Exception as exc:  # pragma: no cover - defensive
            self._log(f"TTS queue error: {exc}")

    def _worker(self) -> None:
        while not self._stopped:
            try:
                text = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if text is None:
                break
            try:
                self._runner(text, self.rate, self.volume, self.voice)
            except Exception as exc:  # pragma: no cover - defensive
                self._log(f"TTS worker error: {exc}")
            finally:
                self._queue.task_done()

    def stop(self) -> None:
        self._stopped = True
        if self.enabled and self._thread is not None and self._thread.is_alive():
            try:
                self._queue.put_nowait(None)
            except Exception:
                pass

    def pending(self) -> int:
        try:
            return self._queue.qsize()
        except Exception:
            return 0


__all__ = ["SpeechQueue"]
