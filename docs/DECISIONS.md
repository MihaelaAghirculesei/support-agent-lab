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

## 013 – Free-tier budget: 500 requests per day
- **Found:** the v3 run stopped with HTTP 429 after ~500 requests of `gemini-3.5-flash-lite` in
  one day (limit reported by the API; not listed on the public rate-limit page).
- **Consequence:** a full dev run costs about 200 requests (agent + judge), so at most two
  versions per day. Runs resume from the cache after the daily reset, and quick checks use
  `--ids` on a few cases first.

## 014 – Embeddings: `gemini-embedding-001`, 768 dimensions
- **Why:** a probe on the compound-word case ranked the *Versandkosten* section first.
  `gemini-embedding-2` returned one vector for a list of three texts (it treats the list as one
  input), so the established model was chosen. 768 dimensions are a quarter of the full size
  and enough for 82 short sections.
- **How:** section vectors are computed once and cached on disk; queries use the
  `RETRIEVAL_QUERY` task type, sections `RETRIEVAL_DOCUMENT`.
- **Fair comparison:** v3 was run from a git worktree at its own commit, so later code changes
  (v4) could not leak into its numbers.

## 015 – Proposed actions instead of performed actions
- **Why:** with prompt v2 the agent told a customer "we have cancelled your order", although it
  cannot cancel anything. The final answer now carries a `proposed_action` (cancel, return label,
  refund...) that a human approves; the prompt forbids claiming completed actions, and an exact
  check flags such sentences in every run.
- **Also in code:** `get_order` returns the days since order, shipping and delivery, because
  the model miscounted deadlines.

## 016 – New checks are applied to all versions
- `uv run evals --rescore` re-applies the current exact checks to every saved run, without
  calling a model. When the claimed-action check was added, v1–v3 were rescored so all versions
  are judged by the same rules.

## 017 – Refund threshold: the model states the amount, code decides
- **Why:** in the v4 run the agent accepted a 1.263,90 € return without escalation. Three reruns
  of the same case passed, so the model applies the 150 € rule most of the time, not always.
  For a rule with money at stake, "most of the time" is not enough.
- **How:** `submit_reply` has a required `refund_amount_eur`. Above `AGENT_REFUND_THRESHOLD_EUR`
  the tool escalates the case itself and asks the model for a holding reply.
- **Why not the order total:** code alone could compare the order total with 150 €, but one
  returned 14,90 € item from a 663,90 € order (dev-23) would then be escalated for nothing, and
  so would a return the rules refuse. Only the model can tell which items and whether money is
  due; code then applies the limit, which the model cannot skip.
- **Known limit:** if the model states a wrong amount (e.g. 0 for a large refund), the rule does
  not fire. A probe on the five refund cases gave the correct amount in all five.
- **Measured as v5** (prompt v3 unchanged), so the effect of this change is not mixed with
  prompt edits.

## 018 – Repeated runs before choosing a version
- **Why:** v6 scored 79 % correct answers against 90 % for v5. On the same day, v5 itself
  failed 3 of 5 of the new v6 failures in one rerun and 0 of 5 in the next. With 35 cases one
  case is about 3 points, so a single run cannot tell a better version from a lucky one.
- **How:** an unchanged version is run again with `--repeat N`; the repeat number is part of the
  cache key, so repeats get fresh answers but an interrupted run still resumes. `--compare`
  averages the runs of a label, shows the range of correct answers, and refuses to average runs
  whose agent settings differ.
- **Cost:** about 150 requests per dev run, so at most three runs per day on the free tier. Only
  the two candidates (v5, v6) are repeated, three runs each; earlier versions stay single runs.

## 019 – Invented order numbers are caught by code
- **Why:** v6 wrote "LK-com" and "LK-Na" as order numbers. Any order number that is neither in
  the customer's email nor returned by `get_order` cannot be known to the agent.
- **How:** an exact check, counted as invented information next to the judge's flags. The
  documented format example `LK-12345` (contact page) is allowed: asking for a number "im Format
  LK-12345" is correct.
- **Rescore:** applied to all runs; it found v3 dev-14 ("LK-hiermit") and both v6 cases. No
  headline number of v1–v5 changed, so the check adds no false alarms on saved runs.

## 020 – A versioned prompt may be fixed until its first saved run
- Prompt v4 escalated defects within the 2-year legal warranty (dev-30, 3 of 3 runs). It was
  fixed in place instead of becoming v5, because no saved run used it yet. Once a run is saved
  with a prompt version, that file is frozen and any change gets a new version.

## 021 – How the final version is chosen (fixed before the repeated runs)
Written before the repeated v5 and v6 runs, so the result cannot shape the rule. Both versions
get three dev runs; the averages are compared in this order, and the first clear difference
decides:
1. **Missed escalations** (fewer wins): an angry customer or a large refund that never reaches a
   person is the most expensive error.
2. **Invented information after human review** (lower wins).
3. **Correct answers** (higher wins), only if the gap is larger than 3 points, about one case of
   35; smaller gaps are noise.
4. **Tie on all three:** keep v5, the simpler version that has been measured longer. A change
   has to be measurably better to replace it.

Only the chosen version is then run once on the test split.

## 022 – v6 is the final version
Rule 021 applied to three dev runs of each candidate:

| | v5 (prompt v3) | v6 (prompt v4) |
|---|---|---|
| Missed escalations (3 runs) | 2 (dev-31 twice) | 0 |
| Invented information, reviewed | 3 % | 3 % |
| Correct answers (range) | 87 % (83–90) | 86 % (79–97) |
| Unnecessary escalations (3 runs) | 6 | 6 |

- **Decision:** step 1 decides. v5 twice answered a defect outside the legal warranty (dev-31)
  instead of handing it to a person; v6 never missed an escalation. The other numbers are equal
  within noise.
- **Trade-off:** v6 is less stable (correct answers range from 79 % to 97 %) and escalates some
  routine cases (dev-28, dev-30). An unnecessary escalation costs a person a few minutes; a
  missed one can cost a customer, so this is the cheaper error.
- **Caveat:** 2 against 0 over 105 cases each is a small difference. It is reported as such,
  not as proof that v6 is safer in general.
- Written before the test split was run.

## 023 – v7 improves on dev; the test set is not run again
- **Change:** prompt v5 adds one rule: always give the tracking number that `get_order`
  returns (FAILURES F13). Nothing else changed.
- **Result, rule 021 over three dev runs each:** missed escalations 0 vs 0, invented
  information after review 3 % vs 3 %, correct answers **91 % (86–97) vs 86 % (79–97)**.
  The gap is above the 3-point noise threshold, so v7 is better on the dev set. dev-13 now
  passes 3 of 3 runs instead of 1 of 3.
- **Why no second test run:** the 15 test emails were used once to report v6. Running them
  again to confirm v7 would turn the test set into a second dev set. The reported test result
  stays v6; v7 is reported as a dev-set improvement. Confirming it needs new held-out emails.
- **Demo default stays v6**, the version with a test-set result, so the app and the results
  page describe the same agent.

## 024 – Dates are formatted in code (v8)
- **Change:** `get_order` gives order dates as German dates (02.12.2026) instead of ISO dates
  (2026-12-02). `days_since` is unchanged. Prompt and search are those of v6.
- **Why:** replies copied the ISO date, which reads oddly in a German email. The prompt tells
  the model to copy dates unchanged, so the format is fixed where the date comes from, in code,
  like the day counts (FAILURES F15).
- **Result, one dev run:** correct answers 86 % (v6: 79–97), missed escalations 0, invented
  information after review 0 %. ISO dates in replies: 0 (one in the last v6 and v7 runs). One
  run is enough to show nothing broke; it is not a claim of improvement.
- **Demo:** the change is in shared code, so the app runs v6's prompt and search with German
  dates (v8). The test-set result stays v6: the change affects how a date is written, not what
  the agent decides.

