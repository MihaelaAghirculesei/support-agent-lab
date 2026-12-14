# Support Agent Lab

[![CI](https://github.com/MihaelaAghirculesei/support-agent-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/MihaelaAghirculesei/support-agent-lab/actions/workflows/ci.yml)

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
uv run streamlit run app/streamlit_app.py           # demo app: try the agent, see the results
uv run evals --split dev --limit 3                   # quick eval on 3 emails (not saved)
uv run evals --split dev --label v1                  # full eval, saved to evals/runs/
uv run evals --compare                               # version table v1 -> vN (no API calls)
uv run evals --judge-review                          # how often the judge model is right (no API calls)
uv run pytest                   # tests (mocked model: free and offline)
```

How the agent is measured (dataset, labelling rules, metrics): [`evals/README.md`](evals/README.md).

Every agent run is appended to `logs/agent_runs.jsonl` (input, tool calls, reply, tokens, time).
If the model is overloaded (HTTP 503), the agent retries automatically; you can also switch to a
lighter model for one terminal session: `$env:LLM_MODEL='gemini-3.5-flash-lite'`.
