from llm import LLMResponse
from llm.throttle import ThrottledClient

OK = LLMResponse(text="ok", model="m", input_tokens=1, output_tokens=1, latency_seconds=0.1)


class EchoClient:
    def generate(self, prompt: str, system_prompt: str | None = None) -> LLMResponse:
        return OK


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0
        self.waits: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


def test_requests_are_spaced_by_the_minimum_interval() -> None:
    clock = FakeClock()
    client = ThrottledClient(EchoClient(), 4.0, clock=clock, sleep=clock.sleep)

    client.generate("a")  # first request: no wait
    clock.now += 1.0  # the caller spends 1 s on other work
    client.generate("b")

    assert clock.waits == [3.0]


def test_no_wait_when_enough_time_has_passed() -> None:
    clock = FakeClock()
    client = ThrottledClient(EchoClient(), 4.0, clock=clock, sleep=clock.sleep)

    client.generate("a")
    clock.now += 10.0
    client.generate("b")

    assert clock.waits == []
