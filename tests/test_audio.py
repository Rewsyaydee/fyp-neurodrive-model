"""Tests for the single-owner stage audio and spoken-cue player."""

from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Any, List
from unittest import mock

from neurodrive.audio import StageAudioPlayer


class FakeChannel:
    def __init__(self, index: int) -> None:
        self.index = index
        self.played: List[Any] = []
        self.stops = 0

    def stop(self) -> None:
        self.stops += 1

    def play(self, sound: Any) -> None:
        self.played.append(sound)


class FakeSound:
    def __init__(self, path: str) -> None:
        self.path = path
        self.volume = None

    def set_volume(self, value: float) -> None:
        self.volume = value

    def play(self) -> FakeChannel:
        return FakeChannel(99)


class FakeMusic:
    def __init__(self) -> None:
        self.calls: List[Any] = []

    def stop(self) -> None:
        self.calls.append("stop")

    def load(self, path: str) -> None:
        self.calls.append(("load", path))

    def set_volume(self, value: float) -> None:
        self.calls.append(("set_volume", value))

    def play(self) -> None:
        self.calls.append("play")

    def pause(self) -> None:
        self.calls.append("pause")

    def unpause(self) -> None:
        self.calls.append("unpause")

    def unload(self) -> None:
        self.calls.append("unload")


class FakeMixer:
    def __init__(self) -> None:
        self.initialized = False
        self.init_calls: List[dict[str, Any]] = []
        self.reserved: List[int] = []
        self.channels: dict[int, FakeChannel] = {}
        self.sounds: dict[str, FakeSound] = {}
        self.music = FakeMusic()

    def get_init(self) -> bool:
        return self.initialized

    def init(self, **kwargs: Any) -> None:
        self.initialized = True
        self.init_calls.append(kwargs)

    def set_reserved(self, count: int) -> None:
        self.reserved.append(count)

    def Channel(self, index: int) -> FakeChannel:
        if index not in self.channels:
            self.channels[index] = FakeChannel(index)
        return self.channels[index]

    def Sound(self, path: str) -> FakeSound:
        if "bad" in Path(path).name:
            raise RuntimeError("unreadable audio")
        sound = FakeSound(path)
        self.sounds[path] = sound
        return sound


@contextmanager
def fake_pygame():
    module = types.ModuleType("pygame")
    mixer = FakeMixer()
    module.mixer = mixer
    with mock.patch.dict(sys.modules, {"pygame": module}), mock.patch.dict(
        os.environ, {"NEURODRIVE_AUDIO": "1", "NEURODRIVE_TTS": "1"}
    ):
        yield mixer


class StageAudioPlayerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        self.cue_one = self.root / "one.wav"
        self.cue_two = self.root / "two.wav"
        self.music = self.root / "music.ogg"
        for path in (self.cue_one, self.cue_two, self.music):
            path.write_bytes(b"RIFF-fake-audio")

    def tearDown(self) -> None:
        self._temp.cleanup()

    def test_prepare_play_cue_and_stop_lifecycle(self) -> None:
        with fake_pygame() as mixer:
            player = StageAudioPlayer(
                enabled=True,
                volume=0.5,
                cue_enabled=True,
                cue_volume=0.7,
            )
            loaded = player.prepare(
                [self.cue_one, self.cue_two, self.root / "missing.wav", ""]
            )
            self.assertEqual(loaded, 2)
            self.assertTrue(player.available)
            self.assertEqual(mixer.init_calls[0]["frequency"], 48000)
            self.assertEqual(mixer.init_calls[0]["channels"], 2)
            self.assertEqual(mixer.reserved, [1])
            channel = mixer.channels[0]

            self.assertTrue(player.play_cue("one", str(self.cue_one)))
            self.assertEqual(player.current_cue, "one")
            self.assertEqual(channel.played[-1].path, str(self.cue_one))
            self.assertEqual(channel.played[-1].volume, 0.7)

            self.assertTrue(player.play_cue("two", str(self.cue_two)))
            self.assertGreaterEqual(channel.stops, 1)
            self.assertEqual(channel.played[-1].path, str(self.cue_two))
            self.assertEqual(player.current_cue, "two")

            self.assertTrue(player.play("happy", str(self.music)))
            self.assertEqual(player.current_track, "happy")
            self.assertIn(("load", str(self.music)), mixer.music.calls)
            self.assertIn(("set_volume", 0.5), mixer.music.calls)
            player.pause()
            self.assertTrue(player.is_paused)
            self.assertIn("pause", mixer.music.calls)
            player.resume()
            self.assertFalse(player.is_paused)
            self.assertIn("unpause", mixer.music.calls)

            player.stop_cue()
            self.assertEqual(player.current_cue, "")
            stops_before = channel.stops
            self.assertTrue(player.play_cue("one", str(self.cue_one)))
            player.stop_music()
            self.assertEqual(player.current_track, "")
            self.assertEqual(player.current_cue, "one")
            self.assertEqual(channel.stops, stops_before + 1)

            player.close()
            self.assertEqual(player.current_cue, "")
            self.assertEqual(player._cue_sounds, {})

    def test_missing_and_unplayable_cues_return_false_and_log(self) -> None:
        logs: List[str] = []
        bad = self.root / "bad.wav"
        bad.write_bytes(b"not audio")
        missing = self.root / "missing.wav"
        with fake_pygame():
            player = StageAudioPlayer(enabled=True, cue_enabled=True, log=logs.append)
            self.assertEqual(player.prepare([bad, missing]), 0)
            self.assertFalse(player.play_cue("bad", str(bad)))
            self.assertFalse(player.play_cue("missing", str(missing)))
            self.assertFalse(player.play_cue("missing", str(missing)))
            self.assertEqual(player.current_cue, "")
            self.assertEqual(sum("missing" in line for line in logs), 1)
            self.assertTrue(any("Could not load TTS cue" in line for line in logs))

    def test_prepare_initializes_mixer_when_only_music_enabled(self) -> None:
        with fake_pygame() as mixer:
            player = StageAudioPlayer(enabled=True, cue_enabled=False)
            self.assertEqual(player.prepare([self.cue_one]), 0)
            self.assertTrue(player.available)
            self.assertTrue(mixer.initialized)
            self.assertFalse(player.play_cue("one", str(self.cue_one)))
            self.assertTrue(player.play("happy", str(self.music)))

    def test_tts_env_var_mutes_cues(self) -> None:
        with fake_pygame(), mock.patch.dict(os.environ, {"NEURODRIVE_TTS": "0"}):
            player = StageAudioPlayer(enabled=True, cue_enabled=True)
            self.assertFalse(player.cue_enabled)
            self.assertFalse(player.play_cue("one", str(self.cue_one)))


if __name__ == "__main__":
    unittest.main()
