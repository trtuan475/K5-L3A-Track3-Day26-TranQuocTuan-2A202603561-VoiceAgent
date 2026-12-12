from __future__ import annotations

import pytest

from voice_agent.config import ConfigError, load_config, mask_secret


def test_defaults_only_need_openai_key(base_env):
    cfg = load_config(base_env)
    cfg.validate()
    assert cfg.required_providers() == {"openai"}
    assert cfg.language == "vi"
    assert cfg.model_for("llm") == "gpt-4.1-mini"


def test_missing_key_for_selected_provider_is_reported(base_env):
    env = {**base_env, "LLM_PROVIDER": "anthropic"}
    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        load_config(env).validate()


def test_placeholder_key_counts_as_missing(base_env):
    env = {**base_env, "OPENAI_API_KEY": "sk-replace_me"}
    with pytest.raises(ConfigError, match="OPENAI_API_KEY"):
        load_config(env).validate()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LLM_TEMPERATURE", "5"),
        ("TTS_SPEED", "0"),
        ("VAD_STOP_SECS", "10"),
        ("VAD_CONFIDENCE", "1.5"),
        ("LLM_PROVIDER", "unknown"),
        ("STT_PROVIDER", "whisper-local"),
    ],
)
def test_out_of_range_or_unknown_values_rejected(base_env, name, value):
    with pytest.raises(ConfigError, match=name):
        load_config({**base_env, name: value}).validate()


def test_non_numeric_value_is_a_config_error(base_env):
    with pytest.raises(ConfigError, match="LLM_MAX_TOKENS"):
        load_config({**base_env, "LLM_MAX_TOKENS": "nhiều"})


def test_all_errors_reported_together(base_env):
    env = {**base_env, "LLM_TEMPERATURE": "9", "TTS_SPEED": "9"}
    with pytest.raises(ConfigError) as exc:
        load_config(env).validate()
    assert "LLM_TEMPERATURE" in str(exc.value) and "TTS_SPEED" in str(exc.value)


def test_cartesia_requires_uuid_voice(base_env):
    env = {
        **base_env,
        "TTS_PROVIDER": "cartesia",
        "CARTESIA_API_KEY": "ck-xyz",
        "TTS_VOICE": "coral",
    }
    with pytest.raises(ConfigError, match="UUID"):
        load_config(env).validate()


@pytest.mark.parametrize(("raw", "expected"), [("false", False), ("0", False), ("true", True)])
def test_interruptions_flag(base_env, raw, expected):
    assert load_config({**base_env, "ALLOW_INTERRUPTIONS": raw}).allow_interruptions is expected


def test_summary_never_leaks_api_key(base_env):
    cfg = load_config(base_env)
    rendered = repr(cfg) + str(cfg.summary())
    assert base_env["OPENAI_API_KEY"] not in rendered
    assert mask_secret("sk-replace_me") == "<chưa đặt>"


def test_openai_base_url_routes_all_openai_services(base_env):
    cfg = load_config({**base_env, "OPENAI_BASE_URL": "http://localhost:20128/v1"})
    assert cfg.base_url_for("llm") == "http://localhost:20128/v1"
    assert cfg.base_url_for("stt") == "http://localhost:20128/v1"
    assert cfg.base_url_for("tts") == ""  # Realtime TTS không dùng base URL
    # Realtime TTS (WebSocket) không đi qua router -> cảnh báo.
    assert any("openai_http" in w for w in cfg.warnings())


def test_llm_base_url_overrides_openai_base_url(base_env):
    cfg = load_config(
        {**base_env, "OPENAI_BASE_URL": "http://router/v1", "LLM_BASE_URL": "http://llm/v1"}
    )
    assert cfg.base_url_for("llm") == "http://llm/v1"
    assert cfg.base_url_for("stt") == "http://router/v1"


def test_openai_http_tts_shares_openai_key(base_env):
    cfg = load_config(
        {**base_env, "TTS_PROVIDER": "openai_http", "OPENAI_BASE_URL": "http://router/v1"}
    )
    cfg.validate()
    assert cfg.required_providers() == {"openai"}
    assert cfg.base_url_for("tts") == "http://router/v1"
    assert cfg.model_for("tts") == "gpt-4o-mini-tts"
    assert cfg.warnings() == []


def test_openai_http_warns_on_realtime_model(base_env):
    cfg = load_config(
        {**base_env, "TTS_PROVIDER": "openai_http", "TTS_MODEL": "gpt-realtime-2.1-mini"}
    )
    assert any("gpt-4o-mini-tts" in w for w in cfg.warnings())


def test_codex_stt_warns_when_language_sent(base_env):
    cfg = load_config({**base_env, "STT_MODEL": "cx/transcribe"})
    assert any("STT_SEND_LANGUAGE=false" in w for w in cfg.warnings())
    cfg = load_config({**base_env, "STT_MODEL": "cx/transcribe", "STT_SEND_LANGUAGE": "false"})
    assert cfg.warnings() == [] and cfg.stt_send_language is False


def test_no_base_url_by_default(base_env):
    cfg = load_config(base_env)
    assert cfg.base_url_for("stt") == "" and cfg.warnings() == []
