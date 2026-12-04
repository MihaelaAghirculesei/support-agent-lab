# Failure analysis

Analysed agent errors, grouped by cause. Systematic analysis starts with the evals (Phase 3);
below are first observations from manual runs.

## Observed during development (v1, manual runs)

| # | What happened | Cause | Planned fix |
|---|---------------|-------|-------------|
| 1 | Query "Was kostet der Versand nach Österreich?" does not return the section *Versandkosten*. | BM25 matches whole words only; German compound words (`Versandkosten`) do not match `kostet`/`Versand`. | v2: embeddings; measure on the dev set. |
| 2 | Escalated angry-customer reply mentions the customer's "rechtliche Drohung" (legal threat) back to them. | Prompt says when to escalate but not what to leave out of the holding reply. | Prompt v2: holding replies stay neutral and do not repeat internal reasons. |
| 3 | `gemini-3.8-flash` returned 503/504 for hours on the free tier. | Provider overload, not our code. | Retries (decision 005); a lighter model can be set in `.env` (`LLM_MODEL`). |
