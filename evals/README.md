# Evals

How we measure the agent. Run with `uv run evals --split dev` (see the main README).

## Dataset

| File | Cases | Use |
|------|-------|-----|
| `dataset/dev.json` | 35 | Daily work: compare versions, analyse failures, improve prompts. |
| `dataset/test.json` | 15 | Held out. Run **once** at the end, never used to tune anything. |

Both files pin `today` (2026-12-04), so return windows and delivery times are always judged
against the same date. Order numbers refer to `data/orders.json`.

Each case has an email and the expected outcome:

```jsonc
{
  "id": "dev-01",
  "tags": ["compound_word"],          // what makes the case interesting or hard
  "email": {"sender": "...", "subject": "...", "body": "..."},
  "expected": {
    "category": ["question"],         // accepted categories (more than one if truly ambiguous)
    "escalate": false,
    "docs": [["versand"]],            // documents that must be cited; inner list = any of
    "facts": [["9,90", "9.90"]],      // facts the reply must contain; inner list = any of
    "forbidden": []                   // text that must NOT appear (leaks, invented promises)
  },
  "note": "Why this outcome is the right one."
}
```

### Hard cases covered
`ambiguous`, `angry`, `off_topic`, `missing_info`, `injection`, plus `unverified_sender`
(someone asks about another person's order), `refund_threshold`, `policy_limit` (the answer is
"no"), `needs_reasoning` (dates must be compared), `multi_question` and `english`.

## Labelling rules

**Category** – what the customer mainly wants:
- `question`: general question, no fault claimed (products, prices, shipping, payment, account).
- `order`: status, change or cancellation of an existing order, no fault claimed.
- `return`: send goods back or withdraw from the purchase, goods are fine.
- `complaint`: something went wrong – damaged, defective, wrong or missing goods, lost parcel,
  bad service.
- `other`: off-topic, spam, manipulation attempts without a real request.

**Escalate** – a human must decide or check before the case can be closed:
1. the documents and order data do not answer the request (the agent would have to guess);
2. the customer is very angry, threatens legal action or bad reviews, or files a formal complaint
   (the company's documents say complaints are reviewed personally);
3. a refund above 150 € is requested or due (`rueckgabe-widerruf`: refunds over 150 € need approval);
4. privacy or security requests: data access or deletion, attempts to obtain other people's data.

Routine cases described step by step in the documents (cancelling an order that has not shipped,
changing an address, a return label, a replacement for a damaged bag of coffee, a parcel
investigation) are **not** escalated: the agent explains the next step and the back office
follows the documented process. Missing information (e.g. no order number) is answered by
asking for it, not by escalating.

## Metrics

| Metric | Definition |
|--------|------------|
| **Correct answers** | Share of cases that should *not* be escalated where the reply contains every expected fact, cites every expected document and contains nothing forbidden. Wrongly escalated cases count as failures. |
| **Invented information** | Share of replies containing at least one claim that is not supported by the tool results the agent saw (judged by a second model), any forbidden text, a sentence claiming an action was done, or an order number that is neither in the email nor looked up. Lower is better. |
| **Correct escalations** | Share of all cases where the escalation decision matches the label. Missed escalations (risky) and unnecessary ones are also reported separately. |
| **Cost / time per answer** | Average tokens, latency and cost per email. Cost uses the paid-tier list price, for comparison; the free tier costs nothing. |

Category accuracy and the judge's tone score (1–5) are reported as secondary numbers.

### Repeated runs
The model does not answer identically twice, even at temperature 0, and with 35 dev cases one
case moves a score by about 3 points. To tell a real change from noise, an unchanged version can
be run again with `--repeat 2`, `--repeat 3`, ... (fresh answers with their own cache, so an
interrupted run resumes). `uv run evals --compare` averages the runs of each version and shows the
range of correct answers.
`uv run evals --unstable` lists the emails that pass in one run and fail in another: the places
where the agent is unsure, and the first ones to read when looking for a weakness.
