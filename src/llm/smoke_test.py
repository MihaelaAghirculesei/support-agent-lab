"""One real call to the configured model, to check that key and setup work."""

import logging
import sys

from llm.base import LLMError
from llm.config import load_settings
from llm.factory import create_client


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    try:
        settings = load_settings()
        response = create_client(settings).generate(
            "Antworte in einem kurzen Satz: Wofür ist ein Kundenservice da?"
        )
    except LLMError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Provider : {settings.provider}")
    print(f"Model    : {response.model}")
    print(f"Answer   : {response.text.strip()}")
    print(f"Tokens   : {response.input_tokens} in / {response.output_tokens} out")
    print(f"Latency  : {response.latency_seconds:.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
