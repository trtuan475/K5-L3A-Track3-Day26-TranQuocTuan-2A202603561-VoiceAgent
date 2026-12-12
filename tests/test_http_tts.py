from __future__ import annotations

import io
import math
import struct
import wave

import pytest

from voice_agent.http_tts import decode_to_pcm


def _tone_wav(rate: int, seconds: float = 0.5) -> bytes:
    n = int(rate * seconds)
    samples = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(n)
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples)
    return buf.getvalue()


@pytest.mark.parametrize(("src", "dst"), [(16000, 24000), (24000, 24000), (22050, 16000)])
def test_decode_container_resamples_to_pipeline_rate(src, dst):
    pcm = decode_to_pcm(_tone_wav(src, 0.5), dst)
    # 0.5 giây s16 mono ở dst Hz, cho phép lệch nhỏ do bộ resample.
    assert abs(len(pcm) / 2 - dst * 0.5) < dst * 0.02
    assert len(pcm) % 2 == 0


def test_raw_pcm_is_treated_as_24k():
    raw = b"\x00\x10" * 24000  # 1 giây PCM 24 kHz, không có header
    assert decode_to_pcm(raw, 24000) == raw
    resampled = decode_to_pcm(raw, 16000)
    assert abs(len(resampled) / 2 - 16000) < 400
