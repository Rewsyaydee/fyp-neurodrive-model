"""Single-owner stage audio and spoken-cue playback.

The dashboard and overlay render the videos visually muted; this controller
plays the original stereo soundtrack once from the server process, so browser
autoplay policies and double playback cannot block or duplicate the audio.
Playback follows the protocol state (play / pause / resume / stop) and only
the four emotion stages have soundtrack assets.

It also owns a dedicated preloaded cue channel for the pre-generated neural
TTS WAV files. Cues are stopped on stage changes, user pauses and exits; the
completion cue is allowed to finish because the session finalizes at the same
instant it starts.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable, Dict, Iterable, Optional


def _env_allows_audio() -> bool:
    raw = os.environ.get("NEURODRIVE_AUDIO")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _env_allows_tts() -> bool:
    raw = os.environ.get("NEURODRIVE_TTS")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off"}


class StageAudioPlayer:
    """Thin wrapper around pygame.mixer.music with a preloaded cue channel."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        volume: float = 0.85,
        cue_enabled: Optional[bool] = None,
        cue_volume: Optional[float] = None,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.enabled = bool(enabled) and _env_allows_audio()
        if cue_enabled is None:
            cue_enabled = bool(enabled)
        self.cue_enabled = bool(cue_enabled) and _env_allows_tts()
        try:
            self.volume = max(0.0, min(1.0, float(volume)))
        except (TypeError, ValueError):
            self.volume = 0.85
        try:
            self.cue_volume = max(0.0, min(1.0, float(cue_volume if cue_volume is not None else self.volume)))
        except (TypeError, ValueError):
            self.cue_volume = self.volume
        self._log = log or (lambda message: None)
        self._lock = threading.RLock()
        self._mixer = None
        self._available: Optional[bool] = None
        self._current_track = ""
        self._current_path = ""
        self._paused = False
        self._current_cue = ""
        self._cue_channel = None
        self._cue_sounds: Dict[str, object] = {}
        self._warned_missing: set[str] = set()

    @property
    def current_track(self) -> str:
        return self._current_track

    @property
    def current_cue(self) -> str:
        return self._current_cue

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def available(self) -> bool:
        return bool(self._available)

    def _ensure_ready(self) -> bool:
        with self._lock:
            if self._available is not None:
                return self._available
            if not self.enabled and not self.cue_enabled:
                self._available = False
                return False
            try:
                os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
                import pygame

                if not pygame.mixer.get_init():
                    pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=1024)
                try:
                    pygame.mixer.set_reserved(1)
                except Exception:
                    pass
                try:
                    self._cue_channel = pygame.mixer.Channel(0)
                except Exception:
                    self._cue_channel = None
                self._mixer = pygame.mixer
                self._available = True
            except Exception as exc:
                self._available = False
                self._log(f"Stage audio unavailable: {exc}")
            return bool(self._available)

    def _load_cue_sound(self, target: Path) -> Optional[object]:
        if self._mixer is None:
            return None
        key = str(target)
        sound = self._cue_sounds.get(key)
        if sound is not None:
            return sound
        try:
            sound = self._mixer.Sound(key)
        except Exception as exc:
            self._log(f"Could not load TTS cue {target.name}: {exc}")
            return None
        self._cue_sounds[key] = sound
        return sound

    def prepare(self, paths: Iterable[object]) -> int:
        """Pre-initialize the mixer and preload cue WAV files into memory."""
        if not self._ensure_ready():
            return 0
        if not self.cue_enabled:
            return 0
        loaded = 0
        with self._lock:
            for raw in paths:
                text = str(raw or "").strip()
                if not text:
                    continue
                target = Path(text)
                if not target.is_file():
                    continue
                if self._load_cue_sound(target) is not None:
                    loaded += 1
        return loaded

    def play(self, track: str, path: str) -> bool:
        if not self.enabled:
            return False
        if not self._ensure_ready():
            return False
        target = Path(path)
        if not target.is_file():
            if track not in self._warned_missing:
                self._warned_missing.add(track)
                self._log(f"Stage audio file missing for {track}: {target}")
            return False
        with self._lock:
            try:
                music = self._mixer.music
                try:
                    music.stop()
                except Exception:
                    pass
                music.load(str(target))
                music.set_volume(self.volume)
                music.play()
                self._current_track = str(track)
                self._current_path = str(target)
                self._paused = False
                return True
            except Exception as exc:
                self._log(f"Could not play stage audio {track}: {exc}")
                self._current_track = ""
                self._current_path = ""
                self._paused = False
                return False

    def play_cue(self, cue_id: str, path: str) -> bool:
        """Play a preloaded TTS cue, replacing any cue currently speaking."""
        if not self.cue_enabled:
            return False
        if not self._ensure_ready():
            return False
        target = Path(path)
        missing_key = f"cue:{cue_id}"
        if not target.is_file():
            if missing_key not in self._warned_missing:
                self._warned_missing.add(missing_key)
                self._log(f"TTS cue file missing for {cue_id}: {target}")
            return False
        with self._lock:
            try:
                sound = self._load_cue_sound(target)
                if sound is None:
                    return False
                try:
                    sound.set_volume(self.cue_volume)
                except Exception:
                    pass
                channel = self._cue_channel
                if channel is None:
                    channel = sound.play()
                    if channel is None:
                        return False
                    self._cue_channel = channel
                else:
                    try:
                        channel.stop()
                    except Exception:
                        pass
                    channel.play(sound)
                self._current_cue = str(cue_id)
                return True
            except Exception as exc:
                self._log(f"Could not play TTS cue {cue_id}: {exc}")
                self._current_cue = ""
                return False

    def pause(self) -> None:
        with self._lock:
            if not self._available or not self._current_track or self._paused:
                return
            try:
                self._mixer.music.pause()
                self._paused = True
            except Exception:
                pass

    def resume(self) -> None:
        with self._lock:
            if not self._available or not self._current_track or not self._paused:
                return
            try:
                self._mixer.music.unpause()
                self._paused = False
            except Exception:
                pass

    def stop_music(self) -> None:
        with self._lock:
            if self._available and self._mixer is not None:
                try:
                    self._mixer.music.stop()
                    try:
                        self._mixer.music.unload()
                    except Exception:
                        pass
                except Exception:
                    pass
            self._current_track = ""
            self._current_path = ""
            self._paused = False

    def stop_cue(self) -> None:
        with self._lock:
            channel = self._cue_channel
            if channel is not None:
                try:
                    channel.stop()
                except Exception:
                    pass
            self._current_cue = ""

    def stop(self) -> None:
        self.stop_music()
        self.stop_cue()

    def close(self) -> None:
        self.stop()
        with self._lock:
            self._cue_sounds.clear()
            self._cue_channel = None


__all__ = ["StageAudioPlayer"]
