# Decisions

Short records of technical choices and their trade-offs.

## 001 – Python 3.12 managed by uv
- **Why:** uv installs the exact Python version and locks every dependency (`uv.lock`),
  so the project installs identically on any machine.
- **Trade-off:** one extra tool to install; `venv` + `pip` remains a fallback.

## 002 – Gemini `gemini-3.8-flash` on the free tier
- **Why:** newest stable Flash model on the free tier (checked in the official model list,
  2026-12). Preview models were excluded because they can be removed with two weeks' notice.
- **How:** model name lives only in `.env`, never in code.

## 003 – Own thin `llm/` layer instead of a framework
- **Why:** a small `LLMClient` protocol plus a provider registry keeps the agent independent of
  any vendor. Switching provider means changing `LLM_PROVIDER` in `.env`.
- **Trade-off:** we write the provider adapters ourselves (a few dozen lines each).

## 004 – Pinned dependency ranges
- `google-genai>=3.7,<4`: major version 3 changed defaults (API v1, new HTTP client),
  so we stay on 3.x until we deliberately upgrade.
