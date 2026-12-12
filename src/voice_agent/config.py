"""Cấu hình agent đọc từ biến môi trường (.env).

Module này thuần Python, không import Pipecat, để test nhanh và không cần mạng.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

LLM_PROVIDERS = ("openai", "anthropic")
STT_PROVIDERS = ("openai", "deepgram")
# openai = Realtime API qua WebSocket; openai_http = /v1/audio/speech (đi qua router/proxy được).
TTS_PROVIDERS = ("openai", "openai_http", "cartesia")

# Provider dùng chung API key (và base URL) của provider khác.
KEY_PROVIDER = {"openai_http": "openai"}

# Provider -> biến môi trường chứa API key.
API_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "deepgram": "DEEPGRAM_API_KEY",
    "cartesia": "CARTESIA_API_KEY",
}

DEFAULT_MODELS = {
    ("llm", "openai"): "gpt-4.1-mini",
    ("llm", "anthropic"): "",  # để Pipecat chọn mặc định
    ("stt", "openai"): "gpt-4o-transcribe",
    ("stt", "deepgram"): "nova-3",
    ("tts", "openai"): "gpt-realtime-2.1-mini",
    ("tts", "openai_http"): "gpt-4o-mini-tts",
    ("tts", "cartesia"): "",  # để Pipecat chọn mặc định
}

PLACEHOLDER_KEYS = {"", "sk-replace_me", "replace_me"}


class ConfigError(ValueError):
    """Cấu hình không hợp lệ. Thông báo liệt kê mọi lỗi tìm thấy."""


@dataclass(frozen=True)
class AgentConfig:
    agent_name: str = "Trợ lý Day 26"
    language: str = "vi"
    greeting: str = ""
    persona: str = ""

    knowledge_path: Path = PROJECT_ROOT / "knowledge" / "faq.md"
    kb_top_k: int = 3
    kb_min_score: float = 0.2

    llm_provider: str = "openai"
    llm_model: str = ""
    llm_base_url: str = ""
    # Endpoint tương thích OpenAI dùng chung cho STT/LLM/TTS provider openai (vd: 9router).
    openai_base_url: str = ""
    llm_temperature: float = 0.3
    llm_max_tokens: int = 300

    stt_provider: str = "openai"
    stt_model: str = ""
    # Gửi tham số language cho STT. Một số endpoint (vd: 9router cx/transcribe) từ chối tham số này.
    stt_send_language: bool = True

    tts_provider: str = "openai"
    tts_model: str = ""
    tts_voice: str = "marin"
    tts_speed: float = 1.0
    tts_instructions: str = ""

    vad_stop_secs: float = 0.2
    vad_confidence: float = 0.7
    allow_interruptions: bool = True

    api_keys: Mapping[str, str] = field(default_factory=dict, repr=False)

    # ------------------------------------------------------------------ helpers
    def model_for(self, kind: str) -> str:
        """Model đã cấu hình, hoặc mặc định theo provider."""
        explicit = getattr(self, f"{kind}_model")
        provider = getattr(self, f"{kind}_provider")
        return explicit or DEFAULT_MODELS.get((kind, provider), "")

    def required_providers(self) -> set[str]:
        """Các provider cần API key (``openai_http`` dùng chung key với ``openai``)."""
        used = {self.llm_provider, self.stt_provider, self.tts_provider}
        return {KEY_PROVIDER.get(p, p) for p in used}

    def base_url_for(self, kind: str) -> str:
        """Base URL cho service ``kind`` (llm/stt/tts); rỗng = endpoint mặc định của provider."""
        configured = getattr(self, f"{kind}_provider")
        provider = KEY_PROVIDER.get(configured, configured)
        if kind == "llm" and self.llm_base_url:
            return self.llm_base_url
        if kind == "tts" and configured == "openai":
            return ""  # Realtime API (WebSocket) luôn gọi thẳng api.openai.com
        return self.openai_base_url if provider == "openai" else ""

    def warnings(self) -> list[str]:
        """Cấu hình hợp lệ nhưng nhiều khả năng không chạy — in ra khi ``voice-agent check``."""
        notes = []
        if self.tts_provider == "openai" and self.openai_base_url:
            notes.append(
                "OPENAI_BASE_URL được đặt nhưng TTS_PROVIDER=openai dùng Realtime API "
                "qua WebSocket, luôn gọi thẳng api.openai.com (router/proxy thường không hỗ trợ). "
                "Đặt TTS_PROVIDER=openai_http để TTS đi qua /v1/audio/speech của router."
            )
        if self.stt_model.startswith("cx/") and self.stt_send_language:
            notes.append(
                f"STT_MODEL={self.stt_model} (Codex qua 9router) từ chối tham số language. "
                "Đặt STT_SEND_LANGUAGE=false."
            )
        if self.tts_provider == "openai_http" and "realtime" in self.tts_model:
            notes.append(
                f"TTS_MODEL={self.tts_model} là model Realtime, không dùng được với "
                "/v1/audio/speech. Đặt TTS_MODEL=gpt-4o-mini-tts (hoặc để trống)."
            )
        return notes

    def api_key(self, provider: str) -> str:
        return self.api_keys.get(provider, "")

    def validate(self) -> None:
        """Ném ConfigError nếu cấu hình sai. Gom hết lỗi vào một thông báo."""
        errors: list[str] = []
        _check_choice(errors, "LLM_PROVIDER", self.llm_provider, LLM_PROVIDERS)
        _check_choice(errors, "STT_PROVIDER", self.stt_provider, STT_PROVIDERS)
        _check_choice(errors, "TTS_PROVIDER", self.tts_provider, TTS_PROVIDERS)
        _check_range(errors, "LLM_TEMPERATURE", self.llm_temperature, 0.0, 2.0)
        _check_range(errors, "LLM_MAX_TOKENS", self.llm_max_tokens, 16, 4096)
        _check_range(errors, "TTS_SPEED", self.tts_speed, 0.25, 1.5)
        _check_range(errors, "VAD_STOP_SECS", self.vad_stop_secs, 0.1, 3.0)
        _check_range(errors, "VAD_CONFIDENCE", self.vad_confidence, 0.0, 1.0)
        _check_range(errors, "KB_TOP_K", self.kb_top_k, 1, 20)
        _check_range(errors, "KB_MIN_SCORE", self.kb_min_score, 0.0, 1.0)

        if not self.agent_name.strip():
            errors.append("AGENT_NAME không được để trống")
        if not self.knowledge_path.is_file():
            errors.append(f"KNOWLEDGE_PATH không tồn tại: {self.knowledge_path}")
        if self.tts_provider == "cartesia" and not _looks_like_uuid(self.tts_voice):
            errors.append("TTS_VOICE với cartesia phải là voice id dạng UUID")

        for provider in sorted(self.required_providers()):
            env_name = API_KEY_ENV.get(provider)
            if env_name and self.api_key(provider).strip() in PLACEHOLDER_KEYS:
                errors.append(f"Thiếu {env_name} (provider '{provider}' đang được dùng)")

        if errors:
            raise ConfigError("Cấu hình không hợp lệ:\n  - " + "\n  - ".join(errors))

    def label(self) -> str:
        """Một dòng mô tả cấu hình tuning, dùng làm nhãn cho transcript."""
        return (
            f"llm={self.model_for('llm')} max_tokens={self.llm_max_tokens} "
            f"temp={self.llm_temperature} | stt={self.model_for('stt')} | "
            f"tts={self.model_for('tts')}:{self.tts_voice}@{self.tts_speed} | "
            f"vad_stop={self.vad_stop_secs} conf={self.vad_confidence} | "
            f"interruptions={self.allow_interruptions}"
        )

    def public_summary(self) -> dict[str, str]:
        """``summary()`` bỏ các dòng API key — an toàn để ghi vào log/transcript."""
        secrets = set(API_KEY_ENV.values())
        return {k: v for k, v in self.summary().items() if k not in secrets}

    def summary(self) -> dict[str, str]:
        """Bảng tóm tắt để in ra màn hình — key đã được che."""
        return {
            "agent": f"{self.agent_name} ({self.language})",
            "knowledge": str(self.knowledge_path),
            "llm": f"{self.llm_provider}:{self.model_for('llm') or 'default'}"
            + (f" @ {self.base_url_for('llm')}" if self.base_url_for("llm") else ""),
            "llm params": f"temperature={self.llm_temperature}, max_tokens={self.llm_max_tokens}",
            "stt": f"{self.stt_provider}:{self.model_for('stt') or 'default'}"
            + (f" @ {self.base_url_for('stt')}" if self.base_url_for("stt") else ""),
            "tts": f"{self.tts_provider}:{self.model_for('tts') or 'default'} "
            f"voice={self.tts_voice} speed={self.tts_speed}"
            + (f" @ {self.base_url_for('tts')}" if self.base_url_for("tts") else ""),
            "vad": f"stop_secs={self.vad_stop_secs}, confidence={self.vad_confidence}",
            "interruptions": str(self.allow_interruptions),
            **{
                API_KEY_ENV[p]: mask_secret(self.api_key(p))
                for p in sorted(self.required_providers())
            },
        }


# ---------------------------------------------------------------------- loading
def load_config(env: Mapping[str, str] | None = None) -> AgentConfig:
    """Đọc cấu hình từ ``env`` (mặc định: os.environ sau khi nạp .env)."""
    if env is None:
        from dotenv import load_dotenv

        load_dotenv(PROJECT_ROOT / ".env", override=False)
        env = os.environ

    def get(name: str, default: str = "") -> str:
        return env.get(name, default).strip()

    errors: list[str] = []
    knowledge = Path(get("KNOWLEDGE_PATH", "knowledge/faq.md"))
    if not knowledge.is_absolute():
        knowledge = PROJECT_ROOT / knowledge

    cfg = AgentConfig(
        agent_name=get("AGENT_NAME", "Trợ lý Day 26"),
        language=get("AGENT_LANGUAGE", "vi") or "vi",
        greeting=get("AGENT_GREETING"),
        persona=get("AGENT_PERSONA"),
        knowledge_path=knowledge,
        kb_top_k=_parse(errors, "KB_TOP_K", get("KB_TOP_K", "3"), int),
        kb_min_score=_parse(errors, "KB_MIN_SCORE", get("KB_MIN_SCORE", "0.2"), float),
        llm_provider=get("LLM_PROVIDER", "openai").lower() or "openai",
        llm_model=get("LLM_MODEL"),
        llm_base_url=get("LLM_BASE_URL"),
        openai_base_url=get("OPENAI_BASE_URL"),
        llm_temperature=_parse(errors, "LLM_TEMPERATURE", get("LLM_TEMPERATURE", "0.3"), float),
        llm_max_tokens=_parse(errors, "LLM_MAX_TOKENS", get("LLM_MAX_TOKENS", "300"), int),
        stt_provider=get("STT_PROVIDER", "openai").lower() or "openai",
        stt_model=get("STT_MODEL"),
        stt_send_language=_parse_bool(errors, "STT_SEND_LANGUAGE", get("STT_SEND_LANGUAGE")),
        tts_provider=get("TTS_PROVIDER", "openai").lower() or "openai",
        tts_model=get("TTS_MODEL"),
        tts_voice=get("TTS_VOICE", "marin"),
        tts_speed=_parse(errors, "TTS_SPEED", get("TTS_SPEED", "1.0"), float),
        tts_instructions=get("TTS_INSTRUCTIONS"),
        vad_stop_secs=_parse(errors, "VAD_STOP_SECS", get("VAD_STOP_SECS", "0.2"), float),
        vad_confidence=_parse(errors, "VAD_CONFIDENCE", get("VAD_CONFIDENCE", "0.7"), float),
        allow_interruptions=_parse_bool(errors, "ALLOW_INTERRUPTIONS", get("ALLOW_INTERRUPTIONS")),
        api_keys={p: get(name) for p, name in API_KEY_ENV.items()},
    )
    if errors:
        raise ConfigError("Cấu hình không hợp lệ:\n  - " + "\n  - ".join(errors))
    return cfg


def mask_secret(value: str) -> str:
    value = value.strip()
    if value in PLACEHOLDER_KEYS:
        return "<chưa đặt>"
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}…{value[-4:]}"


# ---------------------------------------------------------------------- private
def _parse(errors: list[str], name: str, raw: str, cast: type):
    try:
        return cast(raw)
    except ValueError:
        errors.append(f"{name}={raw!r} không phải {cast.__name__}")
        return cast(0)


def _parse_bool(errors: list[str], name: str, raw: str) -> bool:
    if raw == "":
        return True
    lowered = raw.lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    errors.append(f"{name}={raw!r} phải là true/false")
    return True


def _check_choice(errors: list[str], name: str, value: str, allowed: tuple[str, ...]) -> None:
    if value not in allowed:
        errors.append(f"{name}={value!r} không hỗ trợ; chọn một trong {', '.join(allowed)}")


def _check_range(errors: list[str], name: str, value: float, lo: float, hi: float) -> None:
    if not lo <= value <= hi:
        errors.append(f"{name}={value} phải nằm trong [{lo}, {hi}]")


def _looks_like_uuid(value: str) -> bool:
    parts = value.split("-")
    return [len(p) for p in parts] == [8, 4, 4, 4, 12]
