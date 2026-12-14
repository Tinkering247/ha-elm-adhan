"""Measure how loud a live stream is, with Home Assistant's ffmpeg.

A Mixlr channel can stay "live" for days with the mosque's mixer silent. The
API and the stream both look healthy, so the only way to tell is to listen.
"""

from __future__ import annotations

import asyncio
import logging
import re

_LOGGER = logging.getLogger(__name__)

_MAX_VOLUME_RE = re.compile(r"max_volume:\s*(-?(?:\d+(?:\.\d+)?|inf))\s*dB")
# ffmpeg reports a sample of pure digital silence as -91 dB (16-bit floor).
_FLOOR_DB = -91.0


def parse_volumedetect(stderr: str) -> float | None:
    """Return max_volume (dB) from ffmpeg's volumedetect output, if present."""
    match = _MAX_VOLUME_RE.search(stderr)
    if not match:
        return None
    value = match.group(1)
    return _FLOOR_DB if value.endswith("inf") else float(value)


async def async_max_volume(
    binary: str, url: str, seconds: int = 5, timeout: float = 20
) -> float | None:
    """Listen to `seconds` of the stream and return its peak level in dB.

    Returns None if it could not be measured (ffmpeg missing, the stream
    failed, or it took too long), so a failed check never mutes the adhan.
    """
    args = [
        "-hide_banner",
        "-nostats",
        "-rw_timeout",
        str(int(timeout * 1_000_000)),
        "-t",
        str(seconds),
        "-i",
        url,
        "-vn",
        "-af",
        "volumedetect",
        "-f",
        "null",
        "-",
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            binary,
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as err:
        _LOGGER.debug("cannot run %s: %s", binary, err)
        return None

    try:
        async with asyncio.timeout(timeout):
            _, stderr = await proc.communicate()
    except TimeoutError:
        _LOGGER.debug("loudness check of %s timed out", url)
        proc.kill()
        await proc.wait()
        return None

    level = parse_volumedetect(stderr.decode(errors="replace"))
    if level is None:
        _LOGGER.debug(
            "no level from ffmpeg (exit %s) for %s", proc.returncode, url
        )
    return level
