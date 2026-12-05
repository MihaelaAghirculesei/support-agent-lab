# Failure analysis

Analysed agent errors, grouped by cause. Each section names the run it refers to.

## v1 on the dev set (`evals/runs/20261205-073742_v1_dev.json`)

Model `gemini-3.5-flash-lite`, prompt v1, BM25 (top 3). 35 cases, 22 pass every check.

| Metric | v1 |
|--------|----|
| Correct answers | 62 % |
| Invented information (judge) | 9 % (manual review: 1 of 3 flags is real, see F4) |
| Correct escalations | 71 % (0 missed, 10 unnecessary) |
| Median time / avg cost per email | 7.6 s / $0.0022 |
| Category accuracy | 94 % |
| Tone (judge, 1–5) | 4.91 |

### F1 – Over-escalation of routine cases (10 of 13 failures)
Cases: dev-12, 14, 15, 21, 23, 27, 28, 30, 33, 35.
The agent hands to a human cases that the documents describe step by step: cancelling an order
that has not shipped (dev-14), changing an address (dev-15), a return that the rules refuse
(dev-21, dev-23), a torn bag or a wrong item (dev-27, dev-33), even an off-topic recipe request
(dev-35) and "do you ship to the UK?" (dev-12, answered in `versand`).
**Cause:** prompt v1 tells the agent to escalate any "action you cannot take (refunds,
cancellations, exceptions)" and whenever it is "not sure". That contradicts the labelling rules
in `evals/README.md`, where documented routine processes are not escalated.
**Good news:** no missed escalation. The agent errs on the safe side: no angry customer and no
refund above 150 € slipped through.
**Planned fix:** prompt v2 with the escalation policy spelled out (when yes, when no, examples).

### F2 – Agent runs out of steps (dev-30)
Eight searches for a grinder that "only hums" (`Mahlwerk brummt`), never submitting a reply;
the step limit triggered the safe fallback. The documents do not describe this fault, so BM25
kept returning loosely related sections and the agent kept trying new words.
**Planned fix:** tell the agent to stop after a few searches and answer with what it has
(here: the warranty process); embeddings (v3) for better recall.

### F3 – Incomplete answers (dev-05, dev-12)
dev-05 explains gift delivery correctly but omits the gift-wrapping price (3,50 €).
dev-12 escalates instead of naming the three delivery countries.
**Planned fix:** prompt v2 asks to answer every question in the email with concrete figures.

### F4 – The judge is noisy
Of the three replies flagged as "invented information", manual review found:
- dev-28: false alarm – the 7-day rule *was* in the evidence (`transportschaden-reklamation`).
- dev-18: false alarm – asking for the order number is a request, not a claim.
- dev-25: real – the reply promises that a colleague will "arrange the payout", although a
  refund above 150 € must first be approved.

Between the first and second scoring of the *same* replies (after giving the judge the sender
address), dev-01 went from flagged to clean and dev-18/dev-25 from clean to flagged: the judge
is not fully deterministic even at temperature 0.
**Planned fix:** measure the judge itself (agreement with manual labels), then try a stronger
judge model or a majority vote of several judgments.

### F5 – Holding replies repeat internal reasons
dev-28 tells the customer the claim is "outside our regular reporting deadline" while handing it
to a colleague who may still accept it. Similar to the first manual run ("rechtliche Drohung").
**Planned fix:** prompt v2: holding replies stay neutral and promise nothing.

### Measurement notes
- One request (dev-35) stalled for 24 minutes while the laptop was asleep. The median is
  therefore the headline time; the mean (51.8 s) stays in the run file.
- The first scoring of this run was discarded because the judge did not see the sender address
  and flagged the customer's own name as invented (fixed in `fix(evals): show the sender to the
  judge`). The agent's replies were not re-generated: they came from the cache.

## v2 → v4 on the dev set

All runs use `gemini-3.5-flash-lite`, the same 35 cases and the same checks (v1–v3 were
rescored when the claimed-action check was added, see DECISIONS 016).

| Version | Change | Correct answers | Invented information | Correct escalations (missed) | Median time |
|---------|--------|-----------------|----------------------|------------------------------|-------------|
| v1 | prompt v1, BM25 | 62 % | 9 % | 71 % (0) | 7.6 s |
| v2 | prompt v2: explicit escalation policy | 83 % | 9 % | 91 % (0) | 7.8 s |
| v3 | v2 + embedding search | 90 % | 11 % | 94 % (0) | 4.4 s |
| v4 | prompt v3: proposed actions, days since order/delivery | 86 % | 14 % | 91 % (**2**) | 3.8 s |

Runs: `20261205-075845_v2_dev`, `20261205-103551_v3_dev`, `20261205-165147_v4_dev`.

### What worked
- **Escalation policy (v2)** removed 7 of the 10 unnecessary escalations (F1) and every
  off-topic, English and missing-information case now passes. Its "at most 3 searches" rule
  also ended F2: since v2 no case runs out of steps.
- **Embeddings (v3)** cut the median time from 7.8 s to 4.4 s: the agent finds the right
  section with fewer searches.
- **Proposed actions (v4)** fixed what they were built for: no reply claims a completed action
  any more (2 in v2 and v3: "Stornierung durchgeführt", "Lieferadresse geändert").
- **Days since delivery (v4)** fixed date arithmetic. v2 refused dev-33 as "older than 7 days"
  although delivery was 6 days earlier; v4 counts correctly.

### F6 – Missed refund escalation (v4, dev-22) – the riskiest failure
A 1.263,90 € machine return is accepted without escalation. The policy (refunds above 150 €
need approval) is unchanged in the prompt. Three reruns without cache passed, so the model
applies the rule inconsistently (1 miss in 4 runs) rather than not at all; dev-31 (F7) missed
in 2 of 4 runs.
v3 escalated the same case **for the wrong reason**: it miscounted the delivery date and
believed the 30-day window had passed, then added the amount. With correct dates (v4) the
amount alone did not trigger the rule. A threshold that matters this much should not depend on
the model remembering it.
**Fix (v5):** the model states the refund amount, code escalates above the threshold
(DECISIONS 017). The order total was rejected as trigger: it would escalate dev-23 for nothing.

### F7 – Missed warranty escalation and a wrong year (v4, dev-31)
A 2,5-year-old machine "drips": the agent answers that the warranty has expired, although the
voluntary 3-year guarantee may apply (registration unknown), and writes "17.05.2004" instead of
2024. Category `question` instead of `complaint`. The ambiguous tag passes 0 of 1.
**Planned fix:** same idea as F6 (unknown eligibility for a paid repair → human), and tell the
model to copy dates from `get_order` rather than retype them.

### F8 – Promises that depend on a human decision (v4, dev-20, dev-28)
With an action to propose, the agent now writes as if the colleague will certainly agree:
dev-28 promises a free replacement although the 7-day window has passed ("still checked, not
guaranteed"); dev-20 says the return is refused and in the next paragraph that a label is on its
way. v2 and v3 escalated dev-28 instead, which is also wrong but safe.
**Planned fix:** prompt rule: describe the proposed action as a request being checked, never as
a promise, when a rule says "case by case".

### F9 – Judge false alarms persist
Of the 5 v4 replies flagged as invented, 3 are real (dev-20, dev-28, dev-31) and 2 are not:
dev-21 "kostenlos" (free returns from Germany are in `rueckgabe-widerruf`) and dev-33 (the judge
mixed up the customer's claim with the order contents). The invented-information number is
therefore an upper bound; see F4.

### Measurement notes
- With 35 cases one case is about 3 percentage points, and the judge alone moved cases between
  scorings (F4). The v3 → v4 drop in correct answers (90 % → 86 %) is one case plus noise; the
  two **missed escalations** are the real regression, because they are found by exact checks.
- A single run hides this kind of instability: an exact-check failure should be rerun a few
  times before it is called a regression. Repeated runs per case (pass rate over k runs) would
  make the headline numbers more robust, at k times the free-tier cost.
- v3 → v4 changed two things at once (prompt and `get_order` output). That was a shortcut to
  save free-tier quota; it makes it impossible to say which change caused F6.

## Observed during development (manual runs before the evals)

| # | What happened | Cause | Status |
|---|---------------|-------|--------|
| 1 | Query "Was kostet der Versand nach Österreich?" does not return the section *Versandkosten*. | BM25 matches whole words only; German compounds do not match. | In the eval the agent compensated with a second search (dev-01 passes). Embeddings planned. |
| 2 | Escalated angry-customer reply repeats the customer's "rechtliche Drohung" back to them. | Prompt says when to escalate, not what to leave out. | See F5. |
| 3 | `gemini-3.8-flash` returned 503/504 for hours on the free tier. | Provider overload. | Retries (005); evals on Flash-Lite (010). |
