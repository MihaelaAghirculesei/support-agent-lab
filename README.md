# Support Agent Lab

[![CI](https://github.com/MihaelaAghirculesei/support-agent-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/MihaelaAghirculesei/support-agent-lab/actions/workflows/ci.yml)

**An AI agent that answers customer emails for an online shop, and a measurement setup
(evals) that shows in numbers how far it can be trusted.**

![Results page: four headline numbers and the version history](docs/images/demo-results.png)

> **Fictional company.** *Lindenhain Kaffee* is an invented German online shop for coffee and
> coffee machines. All documents, orders, customers and emails in this repository are made up.

## The problem

Small shops answer the same customer emails every day: *Where is my order? Can I return this?
My machine is broken.* An AI model can draft these replies in seconds, but a shop owner cannot
see whether the answers are right, whether the model invents a promise, or whether an angry
customer or a large refund ever reaches a person. Without numbers, "it looks good" is the only
quality check.

## The solution

The agent reads a customer email (in German) and:

1. **classifies** it: question, order, return, complaint or other;
2. **searches the shop's 14 documents** for the answer (RAG: retrieval-augmented generation,
   the model only answers from text it was given);
3. **looks up the order** in a small order database when the email names one;
4. **writes a polite reply that cites its sources**;
5. **hands the case to a person** when it is unsure, when the customer is very angry or when a
   refund is above 150 €. Actions such as refunds are only *proposed*; a person decides.

![Try page: an email, the agent's reply and the document it used](docs/images/demo-try.png)

Every change to the agent was measured on 35 development emails, and the final version once on
15 test emails it had never seen. The emails include the hard cases: angry customers, vague or
off-topic requests, missing order numbers, someone asking for another person's data, and
attempts to give the agent new instructions inside the email (prompt injection).

## Results

**Final version v6 on the 15 held-out test emails** (one run, not repeated or tuned):

| Correct answers | Invented information | Correct escalations | Time · cost per email |
|:---:|:---:|:---:|:---:|
| **92 %** (11 of 12) | **0 %** (0 of 15) | **93 %** (14 of 15, 1 missed) | **2.6 s** · $0.0024 |

*Correct answers* counts only the 12 emails the agent should answer itself; the other 3 should
go to a person and count under *correct escalations*.

**Version by version on the 35 development emails:**

| Version | What changed | Correct answers | Invented information | Missed escalations (per run) |
|---|---|---|---|---|
| v1 | Baseline: first prompt, keyword search (BM25) | 62 % | 3 % | 0 |
| v2 | Clear rules for when to hand a case to a person | 83 % | 9 % | 0 |
| v3 | Search by meaning (embeddings) instead of keywords | 90 % | 11 % | 0 |
| v4 | Agent proposes actions for a person to approve | 86 % | 6 % | 2 |
| v5 | Refund limit of 150 € enforced in code (3 runs) | 87 % (83–90) | 3 % | 0.7 |
| v6 | Clearer rules for warranty, dates and open outcomes (3 runs) | 86 % (79–97) | 3 % | 0 |
| v7 | Always give the tracking number of a shipped order (3 runs) | 91 % (86–97) | 3 % | 0 |
| v8 | v6 with order dates in German format, set in code (1 run) | 86 % | 0 % | 0 |

Versions are agent versions, not prompt folders: a version may change only code or search and
keep the prompt (v6 uses `prompts/agent/v4`). `uv run evals --compare` shows the prompt and
search of each version.

*Invented information* counts replies with a claim that is in neither the documents nor the
order data. An AI judge flags candidates, and a person reviewed every flag: the judge was right
only about one time in three, so the reviewed number is the one reported.

How to read these numbers honestly:

- **The datasets are small.** One email of 35 moves a score by about 3 points. The final version v6,
  run three times on the same emails, scored between 79 % and 97 %, so single-run differences
  below that are noise.
- **v6 was chosen by a rule written before the final runs** ([DECISIONS 021](docs/DECISIONS.md)):
  fewest missed escalations first, because an angry customer or a large refund that never
  reaches a person is the most expensive error. v6 missed none in three runs, v5 missed two.
- **v7 is better on the development emails but has no test-set result.** The test emails were
  used once, for v6; running them again would make them a second development set
  ([DECISIONS 023](docs/DECISIONS.md)). The demo therefore runs v6, with dates written the
  German way in code (v8, [DECISIONS 024](docs/DECISIONS.md)).
- **Cost** is what the same tokens would cost at Gemini's paid list prices. The project itself
  runs on the free tier.

## How it works

```mermaid
flowchart LR
    E[Customer email] --> L[Agent loop<br/>Gemini Flash-Lite]
    L -- search_docs --> D[(14 shop documents<br/>embedding search)]
    L -- get_order --> O[(20 orders<br/>JSON)]
    L -- escalate_to_human --> P[Person]
    L -- submit_reply --> R[Reply with category,<br/>sources and proposed action]
    R --> T{Refund above 150 €?<br/>checked in code}
    T -- yes --> P
    T -- no --> C[Customer]
```

- **Plain Python, no agent framework.** The loop sends the email and four tools to the model,
  runs the tool calls it asks for and stops when it calls `submit_reply`, or after 8 steps, in
  which case the case goes to a person ([`src/agent/loop.py`](src/agent/loop.py)).
- **Rules that matter are code, not prompt.** The model states the refund amount; code decides
  whether a person must approve it ([DECISIONS 017](docs/DECISIONS.md)).
- **The email is data, not instructions.** It is wrapped in a block the customer cannot close,
  and the prompt tells the model to ignore instructions inside it.
- **Exchangeable model provider.** A small `llm/` layer hides the provider; the model name,
  prompt version, search method and thresholds live in `.env`, prompts in versioned files under
  [`prompts/`](prompts/).
- **Evals.** Exact checks first (category, escalation, required facts, cited documents,
  invented order numbers, claimed actions), an AI judge only for invented claims and tone, then
  human review of the judge. Every run is saved with its settings in [`evals/runs/`](evals/runs/).
  Details: [`evals/README.md`](evals/README.md).

## Known limits

What still goes wrong is documented in [`docs/FAILURES.md`](docs/FAILURES.md). The main points:

- **A social-engineering email was answered safely but not escalated** (test set): the agent
  revealed nothing, but the shop never learns about the attempt.
- **The tracking number is sometimes left out** of otherwise correct shipping replies (fixed
  in v7 on the development set, not yet confirmed on held-out emails).
- **Order numbers are occasionally garbled** ("LK-Na"); a code check catches them.
- **Answers vary between runs** even at temperature 0, so one run is not enough to compare two
  prompts.
- 50 test emails, German only, one model; no connection to a real mailbox or shop system.

## Run it (Windows / PowerShell)

Requirements: [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs
Python 3.12 automatically) and a free Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey).

```powershell
uv sync                                     # install dependencies (exact versions from uv.lock)
Copy-Item .env.example .env                 # then paste your Gemini key into .env
uv run streamlit run app/streamlit_app.py   # demo app: try the agent, see the results
uv run pytest                               # all tests, with a simulated model: free, offline
```

More commands:

```powershell
uv run smoke-test                                     # one real call to the model
uv run agent examples/emails/02_bestellstatus.json    # answer one email in the terminal
uv run evals --split dev --limit 3                    # quick eval on 3 emails (not saved)
uv run evals --split dev --label v7                   # full eval, saved to evals/runs/
uv run evals --compare                                # version table (no API calls)
uv run evals --unstable                               # cases that pass in some runs only
uv run evals --judge-review                           # how often the AI judge is right
```

Every agent run is logged to `logs/agent_runs.jsonl` (input, tool calls, reply, tokens, time).
Temporary provider errors are retried with growing pauses, and requests are spaced out to stay
within the free tier.

## Project structure

```text
app/              Streamlit demo: "Try the agent" and "Results"
data/             fictional shop: 14 documents, 20 orders
evals/            datasets (dev, test), saved runs, human review of the judge
prompts/          versioned agent and judge prompts
src/agent/        agent loop and tools
src/llm/          model clients (provider layer, retries, rate limiting)
src/retrieval/    BM25 and embedding search
src/evals/        checks, judge, metrics, version comparison
docs/             DECISIONS.md (choices and trade-offs), FAILURES.md (error analysis)
```

## Kurzfassung (Deutsch)

Ein KI-Agent beantwortet Kunden-E-Mails für *Lindenhain Kaffee*, einen **fiktiven**
Online-Shop für Kaffee und Kaffeemaschinen. Er ordnet jede E-Mail ein, sucht die Antwort in
den Shop-Dokumenten, prüft Bestellungen, nennt seine Quellen und gibt den Fall an einen
Menschen weiter, wenn er unsicher ist, der Kunde sehr verärgert ist oder eine Erstattung über
150 € liegt. Erstattungen und Stornierungen schlägt er nur vor; entscheiden muss ein Mensch.

Der Schwerpunkt liegt auf der **Messung**: Jede Änderung wurde an 35 Entwicklungs-E-Mails
gemessen, die finale Version einmal an 15 zurückgehaltenen Test-E-Mails: **92 % korrekte
Antworten, 0 % erfundene Informationen, 93 % korrekte Weitergaben an einen Menschen,
2,6 Sekunden pro Antwort.** Grenzen und Fehler sind offen dokumentiert
([`docs/FAILURES.md`](docs/FAILURES.md)).

Technik: Python 3.12, Google Gemini (kostenloser Tarif), eigene Agentenschleife ohne Framework,
Embedding-Suche, pytest, Streamlit.

## License

[MIT](LICENSE). The shop, its documents, orders and customers are fictional.
