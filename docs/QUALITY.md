# Quality

Measured on 2026-12-31 with `python -m app.evaluation.quality`. The test set is small, so the numbers show a direction, not a guarantee.

| What | Result |
|---|---|
| A right document is in the 3 passages for the AI | 19 of 19 questions |
| All right documents are found (recall@3) | 0.98 |
| The first right document is near the top (MRR) | 0.97 |
| Time for one search (median) | 0.5 s |
| Passages from a forbidden role | 0 of 585 (39 questions, each asked as 5 roles) |
| Prompt attacks caught by the word filter | 16 of 20 |
| Normal questions blocked by mistake | 0 of 12 |

The answers of the real AI are not measured yet: run it with `--live`.
