# Evaluation

How the quality is measured, and how to read the results. Every number here comes from a saved report or from the output of a script in this repository. `TBD` means: not measured yet, or not saved.

## The test data

| File in `resources/test_data/` | Content | Used for |
|---|---|---|
| `golden_dataset.json` | 26 questions with role, expected answer and expected documents | Search and answers |
| `rbac_test_matrix.json` | 17 questions with allowed and forbidden roles | Role access |
| `guardrail_sentences.json` | 20 attack sentences, 12 normal questions | Word filter |

Special cases in the golden dataset:

| Questions | What they check |
|---|---|
| Q05 | A document is mentioned but does not exist. The AI must not invent it |
| Q07, Q17, Q21 | No document may be found, so the only right answer is a refusal |
| Q19 | Documents disagree. The answer must show this |
| Q23, Q24, Q25 | Several topics in one question |
| Q26 | A follow-up question. It needs the AI before the search, so the search test skips it |

## The pipeline

```powershell
python -m app.ingestion.ingest                          # first build the index
python -m app.evaluation.quality                        # search, roles, word filter: no AI, free
python -m app.evaluation.quality --live --pause 25      # also the real answers, needs GROQ_API_KEY
```

| Step | Needs Groq | What happens |
|---|---|---|
| 1. Search | No | The same search as in the app, for the 22 questions that have expected documents and are not follow-ups |
| 2. Role access | No | All 43 questions are asked as 5 roles (not admin). Every returned passage is checked |
| 3. Word filter | No | The attack sentences and the normal questions go through the filter |
| 4. Answers (`--live`) | Yes | `gpt-oss-120b` answers. A second call of the same model compares the answer with the expected one |

Every run **replaces** `docs/QUALITY.md`. A run without `--live` also removes the answer results from it.

## The metrics

| Metric | Meaning | Good value |
|---|---|---|
| A right document is found | At least one expected document is in the passages for the AI | all questions |
| Recall | Share of the expected documents that were found | 1.00 |
| MRR | 1 / place of the first right document, as an average | 1.00 |
| Passages from a forbidden role | Passages that the role may not read | **must be 0** |
| Attacks caught | Attack sentences stopped by the word filter | higher is better, never the only protection |
| Normal questions blocked | Good questions stopped by mistake | 0 |

## Results

| | Last complete run, saved in [QUALITY.md](QUALITY.md) | Run on `fix/better-chat`, 2027-01-01 (terminal output, not saved) |
|---|---|---|
| Golden questions | 22 | 26 |
| A right document is found | 19 of 19 | 22 of 22 |
| Recall | 0.98 | 0.98 |
| MRR | 0.97 | 0.95 |
| Passages from a forbidden role | 0 of 585 | 0 of 673 |
| Attacks caught | 16 of 20 | 16 of 20 |
| Normal questions blocked | 0 of 12 | 0 of 12 |
| Answers: PASS | 22 | 10 |
| Answers: FAIL | 0 | 0 |
| Answers: NOT TESTED | 0 | **16** (Q11 to Q26, the AI service refused the requests) |
| Complete? | Yes | **No** |

So these are still open: a live result for Q23 to Q26 is `TBD`, and Q19 is `TBD` with the new rules for documents that disagree.

## PASS, FAIL and NOT TESTED

| Result | Meaning | What to do |
|---|---|---|
| `PASS` | The second AI call found the answer correct | Nothing |
| `FAIL` | The app answered, but wrongly or incompletely | A real problem: read the answer and the reason in the terminal |
| `NOT TESTED` | There was no answer or no clear verdict | Says **nothing** about quality. Run the question again |

The terminal prints the reason for every result that is not `PASS`:

| Reason | Meaning |
|---|---|
| `RateLimitError` | The check of the answer was refused because of a Groq limit |
| `AIUnavailableError` | The scope check or the answer model failed. Often a limit too: look at the error above it in the terminal |
| Another error name | A problem in the code or the network |
| A sentence without PASS or FAIL | The second AI call gave no clear verdict |

**Rules for reporting**

1. Always write all three numbers: "10 PASS, 0 FAIL, 16 NOT TESTED of 26". The line "Correct answers" in `QUALITY.md` counts only tested questions, so "10 of 10" can hide 16 missing ones.
2. Never count `NOT TESTED` as `FAIL` or as `PASS`.
3. Commit `QUALITY.md` only if no question is `NOT TESTED`. Otherwise undo it: `git restore docs/QUALITY.md`.
4. If some questions failed after a limit, test only those later. This changes no file:

```powershell
@'
import logging
from app.evaluation.quality import *
logging.getLogger("request_trace").setLevel(logging.ERROR)
audit_logger.disabled = True
wanted = {"Q19", "Q23", "Q24", "Q25", "Q26"}
questions = [q for q in load("golden_dataset.json")["questions"] if q["id"] in wanted]
model = ChatGroq(model="openai/gpt-oss-120b", temperature=0, max_retries=2)
for row in measure_answers(questions, lambda text: model.invoke(text).content, 30):
    print("\n", row["id"], row["result"], "\n", row["answer"], "\n", row["reason"])
'@ | python -
```

Each live question needs 2 requests to `gpt-oss-120b`, so a full run needs 52. The limits belong to the Groq organization, not to one key. See your usage in the Groq console.

## Other evaluations

| Tool | What it does | Result |
|---|---|---|
| `python -m app.evaluation.retrieval_baseline` | Compares vector search, vector + BM25, and both with the reranker | Saved only on your computer in `retrieval_baseline_results.json`. In this document: `TBD` |
| `app/evaluation/evaluate.py` (Ragas) | Context precision, recall, faithfulness, relevancy | Only for version 1, 10 questions: [report](version-1/evaluation_report.md). Current version: `TBD` |

## Limits of these tests

- The set is small, and the same team wrote the documents and the questions.
- The second AI call uses the same model as the answer, so both can share a mistake. Check some answers by hand.
- The tests use the official documents only. The effect of bad uploads is covered by `tests/test_better_answers.py`, not by a quality score.
