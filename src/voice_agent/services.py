"""Factory tạo service STT / LLM / TTS / VAD từ AgentConfig.

Muốn thêm provider mới: thêm nhánh trong hàm tương ứng, thêm tên vào
``*_PROVIDERS`` trong config.py, thêm API key vào ``API_KEY_ENV`` và viết test.
Constructor của Pipecat không mở kết nối mạng, nên test được với key giả.
"""

from __future__ import annotations

from typing import Any

from .config import AgentConfig


def _language(code: str):
    from pipecat.transcriptions.language import Language

    return Language(code)


def _drop_empty(**kwargs: Any) -> dict[str, Any]:
    return {k: v for k, v in kwargs.items() if v not in (None, "")}


def build_stt(cfg: AgentConfig):
    model = cfg.model_for("stt")
    if cfg.stt_provider == "openai":
        from pipecat.services.openai.stt import OpenAISTTService

        if not cfg.stt_send_language:
            return _openai_stt_without_language(cfg, model)
        return OpenAISTTService(
            **_drop_empty(api_key=cfg.api_key("openai"), base_url=cfg.base_url_for("stt")),
            settings=OpenAISTTService.Settings(
                **_drop_empty(model=model, language=_language(cfg.language))
            ),
        )
    if cfg.stt_provider == "deepgram":
        from pipecat.services.deepgram.stt import DeepgramSTTService

        return DeepgramSTTService(
            api_key=cfg.api_key("deepgram"),
            settings=DeepgramSTTService.Settings(
                **_drop_empty(model=model, language=_language(cfg.language))
            ),
        )
    raise ValueError(f"STT provider không hỗ trợ: {cfg.stt_provider}")


def _openai_stt_without_language(cfg: AgentConfig, model: str):
    """OpenAISTTService luôn gửi ``language``; bản này bỏ tham số đó khi gọi API."""
    from pipecat.services.openai.stt import OpenAISTTService

    class OpenAISTTNoLanguage(OpenAISTTService):
        async def _transcribe(self, audio: bytes):
            return await self._client.audio.transcriptions.create(
                file=("audio.wav", audio, "audio/wav"), model=model
            )

    return OpenAISTTNoLanguage(
        **_drop_empty(api_key=cfg.api_key("openai"), base_url=cfg.base_url_for("stt")),
        settings=OpenAISTTService.Settings(
            **_drop_empty(model=model, language=_language(cfg.language))
        ),
    )


def build_llm(cfg: AgentConfig, system_instruction: str):
    common = _drop_empty(
        model=cfg.model_for("llm"),
        system_instruction=system_instruction,
        temperature=cfg.llm_temperature,
        max_tokens=cfg.llm_max_tokens,
    )
    if cfg.llm_provider == "openai":
        from pipecat.services.openai.llm import OpenAILLMService

        return OpenAILLMService(
            **_drop_empty(api_key=cfg.api_key("openai"), base_url=cfg.base_url_for("llm")),
            settings=OpenAILLMService.Settings(**common),
        )
    if cfg.llm_provider == "anthropic":
        from pipecat.services.anthropic.llm import AnthropicLLMService

        return AnthropicLLMService(
            api_key=cfg.api_key("anthropic"),
            settings=AnthropicLLMService.Settings(**common),
        )
    raise ValueError(f"LLM provider không hỗ trợ: {cfg.llm_provider}")


def build_tts(cfg: AgentConfig):
    model = cfg.model_for("tts")
    if cfg.tts_provider == "openai":
        from pipecat.services.openai.tts import OpenAIRealtimeTTSService

        return OpenAIRealtimeTTSService(
            api_key=cfg.api_key("openai"),
            settings=OpenAIRealtimeTTSService.Settings(
                **_drop_empty(
                    model=model,
                    voice=cfg.tts_voice,
                    language=_language(cfg.language),
                    speed=cfg.tts_speed,
                    instructions=cfg.tts_instructions,
                )
            ),
        )
    if cfg.tts_provider == "openai_http":
        # /v1/audio/speech qua HTTP: đi qua được router tương thích OpenAI (OPENAI_BASE_URL),
        # giải mã MP3/WAV/PCM mà router trả về (xem http_tts.py).
        from .http_tts import build_http_tts_service

        return build_http_tts_service(
            api_key=cfg.api_key("openai"),
            base_url=cfg.base_url_for("tts"),
            model=model,
            voice=cfg.tts_voice,
            speed=cfg.tts_speed,
            instructions=cfg.tts_instructions,
        )
    if cfg.tts_provider == "cartesia":
        from pipecat.services.cartesia.tts import CartesiaTTSService

        return CartesiaTTSService(
            api_key=cfg.api_key("cartesia"),
            settings=CartesiaTTSService.Settings(
                **_drop_empty(model=model, voice=cfg.tts_voice, language=_language(cfg.language))
            ),
        )
    raise ValueError(f"TTS provider không hỗ trợ: {cfg.tts_provider}")


def build_vad(cfg: AgentConfig):
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.audio.vad.vad_analyzer import VADParams

    return SileroVADAnalyzer(
        params=VADParams(confidence=cfg.vad_confidence, stop_secs=cfg.vad_stop_secs)
    )
