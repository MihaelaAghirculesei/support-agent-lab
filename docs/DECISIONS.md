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

## 010 – Evals run on `gemini-3.5-flash-lite`
- **Why:** `gemini-3.8-flash` answered 503/504 for hours on the free tier (2026-12-04), while
  Flash-Lite was stable. Every version must be measured on the same model, otherwise a v1 → v2
  difference could come from the model and not from our change.
- **Trade-off:** a smaller model makes more mistakes, which also leaves more room to show
  measured improvements. Switching model later means re-running all versions.
- Free-tier requests may be used by Google to improve its products; the data here is fictional.

## 011 – Exact checks first, LLM judge second
- **Why:** category, escalation, required facts, cited documents and forbidden text are checked
  by plain code: free, instant and repeatable. A second model is used only for what code cannot
  check: claims not backed by the tool results ("invented information") and tone.
- **Caveat:** the judge is the same model as the agent, so it may share its blind spots.
  Forbidden-text checks give an independent signal; a stronger judge model can be set with
  `EVAL_JUDGE_MODEL`.

## 012 – Reproducible eval runs
- Fixed dataset with a pinned date, temperature 0, and every run file stores model, prompt
  version, retriever, settings and a fingerprint of code, prompts and data.
- Results are cached by that fingerprint, so re-running unchanged code costs nothing, and the
  held-out test split refuses to run without `--final`.
- Latency counts model and tool time only, not free-tier pauses and retries.
