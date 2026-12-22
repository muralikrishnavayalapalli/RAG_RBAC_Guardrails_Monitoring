## Retrieval Baseline Evaluation

After ingesting the repository documents into the local Chroma index, run:

```bash
python -m app.evaluation.retrieval_baseline
```

This retrieval-only evaluation compares dense retrieval, dense + BM25 merged with Reciprocal Rank Fusion (RRF), and the existing hybrid RRF + cross-encoder reranking path. It uses the same golden questions, role scopes, candidate chunk count, and K values (3 and 5) for each configuration. Results are scored at document level: multiple chunks from one source document count once.

Questions with no expected source (refusal or restricted-access cases) are excluded from Recall@K, Precision@K, and MRR and reported separately. Any returned document outside the question role's readable scope is flagged unauthorized; access checks also verify restricted expected source IDs are absent.

Latency is retrieval-only, excludes LLM generation, and excludes one warm-up query per configuration. The golden question set is small, so results are directional rather than statistically robust. Per-question retrievals, failed questions, metric summaries, and access checks are saved to `resources/test_data/retrieval_baseline_results.json`.

The evaluator does not modify production retrieval logic or golden expected answers.
