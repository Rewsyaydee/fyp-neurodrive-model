"""Non-blocking text-to-speech announcements for the protocol.

Protocol cues normally play pre-generated neural WAV files through
:class:`neurodrive.audio.StageAudioPlayer`. This module is the fallback: when a
cue file is missing or cannot be played, announcements are spoken with Windows
SAPI via PowerShell (no extra pip dependency). Speech runs on a single daemon
worker thread so stage transitions and EEG capture are never blocked. Tests can
inject a custom runner and keep the queue disabled via config or
``NEURODRIVE_TTS=0``.
"""

from __future__ import annotations

import base64
import inspect
import os
import subprocess
import sys
import threading
import time
from collections import deque
from typing import Callable, Deque, Optional


def _env_allows_tts() -> bool:
    raw = os.environ.get("NEURODRIVE_TTS")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _terminate_process(process: subprocess.Popen) -> None:
    try:
        process.terminate()
    except Exception:
        pass
    try:
        process.wait(timeout=0.5)
        return
    except Exception:
        pass
    try:
        process.kill()
    except Exception:
        pass
    try:
        process.wait(timeout=0.5)
    except Exception:
        pass


def _sapi_speak(
    text: str,
    rate: int,
    volume: int,
    voice: str,
    cancel_event: Optional[threading.Event] = None,
    timeout: float = 40.0,
) -> None:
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
        process = subprocess.Popen(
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
            creationflags=creation_flags,
        )
    except Exception:
        return
    deadline = time.monotonic() + timeout
    while True:
        if cancel_event is not None and cancel_event.is_set():
            _terminate_process(process)
            return
        if process.poll() is not None:
            return
        if time.monotonic() >= deadline:
            _terminate_process(process)
            return
        if cancel_event is not None:
            try:
                cancel_event.wait(0.05)
            except Exception:
                time.sleep(0.05)
        else:
            time.sleep(0.05)


def _accepts_cancel(runner: Callable[..., None]) -> bool:
    try:
        signature = inspect.signature(runner)
    except (TypeError, ValueError):
        return False
    positional = 0
    for parameter in signature.parameters.values():
        if parameter.kind == inspect.Parameter.VAR_POSITIONAL:
            return True
        if parameter.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ):
            positional += 1
    return positional >= 5


class SpeechQueue:
    """Single background speech worker with cancellable announcements."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        rate: int = 0,
        volume: int = 100,
        voice: str = "",
        runner: Optional[Callable[..., None]] = None,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.enabled = bool(enabled) and _env_allows_tts()
        self.rate = int(rate)
        self.volume = int(volume)
        self.voice = str(voice or "")
        self._runner = runner or _sapi_speak
        self._runner_accepts_cancel = _accepts_cancel(self._runner)
        self._log = log or (lambda message: None)
        self._condition = threading.Condition()
        self._pending: Deque[str] = deque()
        self._thread: Optional[threading.Thread] = None
        self._start_lock = threading.Lock()
        self._stopped = False
        self._busy = False
        self._cancel_event: Optional[threading.Event] = None

    def _ensure_worker(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        with self._start_lock:
            if self._stopped:
                return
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
            with self._condition:
                if self._stopped:
                    return
                self._pending.append(clean)
                self._condition.notify()
        except Exception as exc:  # pragma: no cover - defensive
            self._log(f"TTS queue error: {exc}")

    def _worker(self) -> None:
        while True:
            with self._condition:
                while not self._pending and not self._stopped:
                    self._condition.wait(timeout=0.5)
                if self._stopped:
                    self._pending.clear()
                    break
                text = self._pending.popleft()
                cancel_event = threading.Event()
                self._cancel_event = cancel_event
                self._busy = True
            try:
                if self._runner_accepts_cancel:
                    self._runner(text, self.rate, self.volume, self.voice, cancel_event)
                else:
                    self._runner(text, self.rate, self.volume, self.voice)
            except Exception as exc:  # pragma: no cover - defensive
                self._log(f"TTS worker error: {exc}")
            finally:
                with self._condition:
                    if self._cancel_event is cancel_event:
                        self._cancel_event = None
                    self._busy = False
                    self._condition.notify_all()

    def clear(self) -> None:
        """Drop pending announcements and stop the current one cleanly."""
        with self._condition:
            self._pending.clear()
            cancel = self._cancel_event
            if cancel is not None:
                cancel.set()
            self._condition.notify_all()

    cancel = clear

    def stop(self) -> None:
        with self._condition:
            self._stopped = True
            self._pending.clear()
            cancel = self._cancel_event
            if cancel is not None:
                cancel.set()
            self._condition.notify_all()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    def pending(self) -> int:
        with self._condition:
            return len(self._pending)


__all__ = ["SpeechQueue"]
