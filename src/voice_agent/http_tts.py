"""TTS qua endpoint ``/v1/audio/speech`` tương thích OpenAI (vd: 9router).

``OpenAITTSService`` của Pipecat chỉ nhận đúng tên giọng của OpenAI và giả định server trả PCM
24 kHz. Router như 9router lại có thể chuyển tiếp sang provider khác (vd: ``edge-tts``) và trả
**MP3** bất kể ``response_format``. Service này gửi request, rồi giải mã bất kỳ định dạng nào
(MP3 / WAV / OGG…) thành PCM 16-bit mono đúng sample rate của pipeline bằng PyAV — PyAV đã có sẵn
vì Pipecat WebRTC phụ thuộc vào nó. Nếu dữ liệu không giải mã được (server trả PCM thô như OpenAI
với ``response_format=pcm``), coi đó là PCM 24 kHz.
"""

from __future__ import annotations

import io
from collections.abc import AsyncGenerator

RAW_PCM_SAMPLE_RATE = 24000  # OpenAI trả PCM 24 kHz khi response_format=pcm


def decode_to_pcm(data: bytes, sample_rate: int) -> bytes:
    """Giải mã audio (MP3/WAV/…) thành PCM s16le mono ở ``sample_rate``.

    Dữ liệu không phải container audio được coi là PCM s16le mono 24 kHz và chỉ resample.
    """
    import av

    try:
        container = av.open(io.BytesIO(data))
    except av.error.FFmpegError:
        return _resample_raw_pcm(data, RAW_PCM_SAMPLE_RATE, sample_rate)

    resampler = av.AudioResampler(format="s16", layout="mono", rate=sample_rate)
    out = bytearray()
    with container:
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                out += _frame_bytes(resampled)
    for resampled in resampler.resample(None):  # xả phần còn lại trong bộ đệm
        out += _frame_bytes(resampled)
    return bytes(out)


def _frame_bytes(frame) -> bytes:
    # s16 mono là định dạng "packed": plane 0 chứa toàn bộ mẫu (có thể có padding ở cuối).
    return bytes(frame.planes[0])[: frame.samples * 2]


def _resample_raw_pcm(data: bytes, src_rate: int, dst_rate: int) -> bytes:
    if src_rate == dst_rate or not data:
        return data
    import av
    import numpy as np

    samples = np.frombuffer(data[: len(data) // 2 * 2], dtype="<i2").reshape(1, -1)
    frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
    frame.sample_rate = src_rate
    resampler = av.AudioResampler(format="s16", layout="mono", rate=dst_rate)
    out = bytearray()
    for resampled in [*resampler.resample(frame), *resampler.resample(None)]:
        out += _frame_bytes(resampled)
    return bytes(out)


def build_http_tts_service(
    *,
    api_key: str,
    base_url: str,
    model: str,
    voice: str,
    speed: float | None = None,
    instructions: str | None = None,
):
    """Tạo service Pipecat. Import Pipecat ở đây để ``decode_to_pcm`` test được độc lập."""
    import httpx
    from loguru import logger
    from pipecat.frames.frames import ErrorFrame, Frame, TTSAudioRawFrame
    from pipecat.services.settings import TTSSettings
    from pipecat.services.tts_service import TTSService

    url = (base_url or "https://api.openai.com/v1").rstrip("/") + "/audio/speech"

    class HttpSpeechTTSService(TTSService):
        def __init__(self) -> None:
            super().__init__(
                push_start_frame=True,
                push_stop_frames=True,
                settings=TTSSettings(model=model, voice=voice, language=None),
            )
            self._client = httpx.AsyncClient(timeout=30)

        def can_generate_metrics(self) -> bool:
            return True

        async def cleanup(self) -> None:
            await super().cleanup()
            await self._client.aclose()

        async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame, None]:
            payload: dict[str, object] = {
                "model": model,
                "voice": voice,
                "input": text,
                "response_format": "pcm",
            }
            if speed:
                payload["speed"] = speed
            if instructions:
                payload["instructions"] = instructions
            try:
                response = await self._client.post(
                    url, json=payload, headers={"Authorization": f"Bearer {api_key}"}
                )
            except httpx.HTTPError as exc:
                yield ErrorFrame(error=f"TTS request failed: {exc.__class__.__name__}")
                return
            if response.status_code != 200:
                logger.error("{} TTS HTTP {}: {}", self, response.status_code, response.text[:200])
                yield ErrorFrame(error=f"TTS HTTP {response.status_code}")
                return

            pcm = decode_to_pcm(response.content, self.sample_rate)
            await self.stop_ttfb_metrics()
            await self.start_tts_usage_metrics(text)
            step = self.chunk_size
            for start in range(0, len(pcm), step):
                yield TTSAudioRawFrame(
                    pcm[start : start + step], self.sample_rate, 1, context_id=context_id
                )

    return HttpSpeechTTSService()
