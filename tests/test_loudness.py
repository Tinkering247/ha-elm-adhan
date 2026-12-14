"""Tests for the loudness check."""

from __future__ import annotations

import shutil
import subprocess

import pytest

from custom_components.elm_adhan.loudness import async_max_volume, parse_volumedetect

# ffmpeg's output for ELM's silent broadcast on 14 Dec 2026.
SILENT_OUTPUT = """\
  Stream #0:0: Audio: aac (HE-AACv2), 44100 Hz, stereo, fltp, 20 kb/s
[Parsed_volumedetect_0 @ 0xf3a8b0001630] n_samples: 1323000
[Parsed_volumedetect_0 @ 0xf3a8b0001630] mean_volume: -90.3 dB
[Parsed_volumedetect_0 @ 0xf3a8b0001630] max_volume: -70.3 dB
[Parsed_volumedetect_0 @ 0xf3a8b0001630] histogram_70db: 12
"""


def test_parse_silent() -> None:
    assert parse_volumedetect(SILENT_OUTPUT) == -70.3


def test_parse_loud() -> None:
    assert parse_volumedetect("[Parsed_volumedetect_0 @ 0x1] max_volume: 0.0 dB") == 0.0


def test_parse_pure_zeros() -> None:
    assert parse_volumedetect("[Parsed_volumedetect_0 @ 0x1] max_volume: -inf dB") == -91.0


@pytest.mark.parametrize("text", ["", "Connection refused", "max_volume: lots dB"])
def test_parse_nothing(text: str) -> None:
    assert parse_volumedetect(text) is None


async def test_missing_binary() -> None:
    assert await async_max_volume("/nonexistent/ffmpeg", "http://x/") is None


requires_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def _make(tmp_path, name: str, source: str) -> str:
    path = tmp_path / name
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", source,
         "-t", "3", "-c:a", "aac", str(path)],
        check=True,
    )
    return str(path)


@requires_ffmpeg
async def test_real_silence(tmp_path) -> None:
    path = _make(tmp_path, "silence.aac", "anullsrc=r=44100:cl=stereo")
    level = await async_max_volume(shutil.which("ffmpeg"), path, seconds=2)
    assert level is not None and level < -60


@requires_ffmpeg
async def test_real_tone(tmp_path) -> None:
    path = _make(tmp_path, "tone.aac", "sine=frequency=440:sample_rate=44100")
    level = await async_max_volume(shutil.which("ffmpeg"), path, seconds=2)
    assert level is not None and level > -30
