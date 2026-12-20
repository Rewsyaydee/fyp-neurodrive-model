"""Single-owner stage audio playback for the emotion video stages.

The dashboard and overlay render the videos visually muted; this controller
plays the original stereo soundtrack once from the server process, so browser
autoplay policies and double playback cannot block or duplicate the audio.
Playback follows the protocol state (play / pause / resume / stop) and only
the four emotion stages have audio assets.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional


def _env_allows_audio() -> bool:
    raw = os.environ.get("NEURODRIVE_AUDIO")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off"}


class StageAudioPlayer:
    """Thin wrapper around pygame.mixer.music with safe lazy initialization."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        volume: float = 0.85,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.enabled = bool(enabled) and _env_allows_audio()
        try:
            self.volume = max(0.0, min(1.0, float(volume)))
        except (TypeError, ValueError):
            self.volume = 0.85
        self._log = log or (lambda message: None)
        self._mixer = None
        self._available: Optional[bool] = None
        self._current_track = ""
        self._current_path = ""
        self._paused = False
        self._warned_missing: set[str] = set()

    @property
    def current_track(self) -> str:
        return self._current_track

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def available(self) -> bool:
        return bool(self._available)

    def _ensure_ready(self) -> bool:
        if self._available is not None:
            return self._available
        if not self.enabled:
            self._available = False
            return False
        try:
            os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
            import pygame

            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=48000, size=-16, channels=2, buffer=1024)
            self._mixer = pygame.mixer
            self._available = True
        except Exception as exc:
            self._available = False
            self._log(f"Stage audio unavailable: {exc}")
        return bool(self._available)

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

    def pause(self) -> None:
        if not self._available or not self._current_track or self._paused:
            return
        try:
            self._mixer.music.pause()
            self._paused = True
        except Exception:
            pass

    def resume(self) -> None:
        if not self._available or not self._current_track or not self._paused:
            return
        try:
            self._mixer.music.unpause()
            self._paused = False
        except Exception:
            pass

    def stop(self) -> None:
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

    def close(self) -> None:
        self.stop()


__all__ = ["StageAudioPlayer"]
