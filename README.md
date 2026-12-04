# Support Agent Lab

A customer support AI agent for *Lindenhain Kaffee*, a **fictional company** (a small German
online coffee shop, see [`data/`](data/README.md)): it classifies customer emails,
answers from company documents (RAG), checks orders, cites its sources and escalates to a human
when unsure. The focus is on **evals**: measuring how reliable the agent is, version after version.

> Work in progress. Full documentation, results and demo will follow.

## Quickstart (Windows / PowerShell)

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 automatically).

```powershell
uv sync                         # install dependencies
Copy-Item .env.example .env     # then paste your free Gemini key into .env
uv run smoke-test               # one real call to the model
uv run agent examples/emails/02_bestellstatus.json   # answer one customer email
uv run pytest                   # tests (mocked model: free and offline)
```

Every agent run is appended to `logs/agent_runs.jsonl` (input, tool calls, reply, tokens, time).
If the model is overloaded (HTTP 503), the agent retries automatically; you can also switch to a
lighter model for one terminal session: `$env:LLM_MODEL='gemini-3.5-flash-lite'`.
