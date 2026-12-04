import pytest

from llm import LLMError, LLMSettings, create_client, load_settings


@pytest.fixture
def gemini_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("llm.config.load_dotenv", lambda: None)  # ignore the real .env
    monkeypatch.setenv("LLM_PROVIDER", "Gemini")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)


def test_load_settings_reads_env_and_applies_defaults(gemini_env: None) -> None:
    settings = load_settings()

    assert settings.provider == "gemini"
    assert settings.model == "test-model"
    assert settings.api_key == "fake-key"
    assert settings.temperature == 0.0


def test_missing_api_key_gives_actionable_error(
    gemini_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY")

    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        load_settings()


def test_unknown_provider_is_rejected() -> None:
    settings = LLMSettings("nope", "m", "k", temperature=0.0, timeout_seconds=1)

    with pytest.raises(LLMError, match="Unknown LLM_PROVIDER"):
        create_client(settings)
