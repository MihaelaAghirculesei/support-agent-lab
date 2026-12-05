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

## Observed during development (manual runs before the evals)

| # | What happened | Cause | Status |
|---|---------------|-------|--------|
| 1 | Query "Was kostet der Versand nach Österreich?" does not return the section *Versandkosten*. | BM25 matches whole words only; German compounds do not match. | In the eval the agent compensated with a second search (dev-01 passes). Embeddings planned. |
| 2 | Escalated angry-customer reply repeats the customer's "rechtliche Drohung" back to them. | Prompt says when to escalate, not what to leave out. | See F5. |
| 3 | `gemini-3.8-flash` returned 503/504 for hours on the free tier. | Provider overload. | Retries (005); evals on Flash-Lite (010). |
