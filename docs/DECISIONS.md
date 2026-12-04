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

## 005 – Own retry with exponential backoff
- **Why:** the free tier often answers 503 (overloaded) or 504 (deadline). Temporary errors are
  retried with growing waits (2 s, 4 s, 8 s); permanent ones (bad key, unknown model) fail at once.
- **Trade-off:** the SDK has built-in retries, but ours works for every provider and is tested.

## 006 – Final answer through a `submit_reply` tool
- **Why:** the model must call a tool on every turn and finishes by "filling in a form"
  (category, reply, sources). No fragile parsing of free text, and every run has the same shape.
- **Trade-off:** a fourth tool next to `search_docs`, `get_order` and `escalate_to_human`.

## 007 – Safety checks in code, not only in the prompt
- `get_order` reveals order details only if the sender's email matches the order.
- `submit_reply` keeps only sources that `search_docs` really returned in that run.
- The email is wrapped in `<email>` tags as data; tags inside the email text are neutralised.
- If the agent does not finish within `AGENT_MAX_STEPS`, the case goes to a human with a safe
  holding reply.
- **Why:** a prompt can be ignored by the model; code cannot.

## 008 – BM25 written out instead of a library
- **Why:** ~40 transparent lines, no dependency. Documents are split into sections (`## `),
  so each hit is a precise, citable source such as `rueckgabe-widerruf#erstattung`.
- **Known limit:** keyword search misses German compounds (`kostet` vs. `Versandkosten`).
  Embeddings (v2) should fix this; the evals will show by how much.

## 009 – Fixed "today" for evals
- Return windows and delivery times depend on the date. `AGENT_TODAY` pins it, so eval results
  do not change from one day to the next.
