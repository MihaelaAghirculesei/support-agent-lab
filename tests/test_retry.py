import pytest

from llm import LLMError, LLMResponse, TransientLLMError
from llm.retry import RetryingClient

OK = LLMResponse(text="ok", model="m", input_tokens=1, output_tokens=1, latency_seconds=0.1)


class FlakyClient:
    """Fails with the given errors first, then answers."""

    def __init__(self, *errors: Exception) -> None:
        self._errors = list(errors)
        self.calls = 0

    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse:
        self.calls += 1
        if self._errors:
            raise self._errors.pop(0)
        return OK


def _retrying(inner: FlakyClient, waits: list[float], max_attempts: int = 4) -> RetryingClient:
    return RetryingClient(inner, max_attempts, base_delay_seconds=2, sleep=waits.append)


def test_transient_errors_are_retried_with_growing_waits() -> None:
    inner = FlakyClient(TransientLLMError("503"), TransientLLMError("504"))
    waits: list[float] = []

    assert _retrying(inner, waits).generate("hi") == OK
    assert inner.calls == 3
    assert waits == [2, 4]


def test_gives_up_after_max_attempts_with_clear_message() -> None:
    inner = FlakyClient(*[TransientLLMError("503")] * 3)
    waits: list[float] = []

    with pytest.raises(TransientLLMError, match="gave up after 3 attempts"):
        _retrying(inner, waits, max_attempts=3).generate("hi")
    assert waits == [2, 4]


def test_permanent_errors_are_not_retried() -> None:
    inner = FlakyClient(LLMError("400 invalid key"))

    with pytest.raises(LLMError, match="invalid key"):
        _retrying(inner, []).generate("hi")
    assert inner.calls == 1
