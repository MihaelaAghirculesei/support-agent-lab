import pytest

from evals.metrics import Prices


def test_prices_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PRICE_INPUT_USD_PER_MTOK", "0.30")
    monkeypatch.setenv("LLM_PRICE_OUTPUT_USD_PER_MTOK", "2.50")

    prices = Prices.from_env()

    assert prices.cost(1_000_000, 1_000_000) == pytest.approx(2.80)
