"""Document-level retrieval baseline: dense, dense+BM25 RRF, and existing RRF+reranker."""
import argparse
import json
import statistics
import time
from pathlib import Path

from langchain_chroma import Chroma

from app.embeddings import get_embeddings
from app.pipeline.rag_chain import retrieve_contexts
from app.retrieval.hybrid_rerank import bm25_search, reciprocal_rank_fusion, rerank_documents
from app.utils.index_state import get_active_collection_name

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "resources/test_data/golden_dataset.json"
DEFAULT_OUTPUT = ROOT / "resources/test_data/retrieval_baseline_results.json"
K_VALUES = (3, 5)
CANDIDATE_CHUNKS = 20
CONFIGS = ("dense", "hybrid_rrf", "hybrid_rrf_rerank")


def document_id(doc):
    source = (doc.metadata or {}).get("source", "")
    if source:
        return Path(source).stem
    for line in doc.page_content.splitlines():
        if line.lower().startswith("document id:"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def role_can_read(role, doc):
    doc_role = str((doc.metadata or {}).get("role", "general")).lower()
    return role == "admin" or doc_role in {role, "general"}


def open_store(db_path):
    return Chroma(collection_name=get_active_collection_name(db_path),
                  persist_directory=db_path, embedding_function=get_embeddings())


def retrieve_chunks(config, role, question, store, db_path):
    search_kwargs = {"k": CANDIDATE_CHUNKS}
    if role != "admin":
        search_kwargs["filter"] = {"$or": [{"role": role}, {"role": "general"}]}
    dense_docs = store.as_retriever(search_kwargs=search_kwargs).invoke(question)
    if config == "dense":
        return dense_docs
    sparse_docs = bm25_search(question, role, top_k=CANDIDATE_CHUNKS,
                              vectorstore=store, persist_directory=db_path)
    fused = reciprocal_rank_fusion(dense_docs, sparse_docs)
    candidates = [doc for doc, _score in fused[:CANDIDATE_CHUNKS]]
    if config == "hybrid_rrf":
        return candidates
    # Use the existing production cross-encoder ranking function without changing it.
    return rerank_documents(question, candidates, top_k=CANDIDATE_CHUNKS)


def unique_documents(chunks):
    seen, ids = set(), []
    for chunk in chunks:
        source = document_id(chunk)
        if source not in seen:
            seen.add(source)
            ids.append(source)
    return ids


def score(expected, found, k):
    expected = set(expected)
    ranked = found[:k]
    relevant = set(ranked) & expected
    recall = len(relevant) / len(expected) if expected else None
    precision = len(relevant) / min(k, len(ranked)) if ranked and expected else (0.0 if expected else None)
    mrr = next((1.0 / (rank + 1) for rank, doc_id in enumerate(ranked)
                if doc_id in expected), 0.0) if expected else None
    return recall, precision, mrr


def percentile_ms(seconds, pct):
    if not seconds:
        return None
    ordered = sorted(seconds)
    # Nearest-rank percentile (1-indexed), stable and easy to interpret for small samples.
    rank = max(1, int((pct / 100) * len(ordered) + 0.999999))
    return round(ordered[min(len(ordered), rank) - 1] * 1000, 2)


def run(db_path, output_path):
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    questions = dataset["questions"]
    scored_questions = [q for q in questions if q.get("expected_sources")]
    access_questions = [q for q in questions if not q.get("expected_sources")
                        and q.get("access_denied_sources")]
    if not scored_questions:
        raise ValueError("Golden dataset has no scored questions.")
    store = open_store(db_path)
    report = {
        "dataset": str(DATASET.relative_to(ROOT)),
        "total_questions": len(questions),
        "scored_questions": len(scored_questions),
        "separate_access_questions": len(access_questions),
        "methodology": {
            "ranking_configs": {
                "dense": "Dense vector retrieval",
                "hybrid_rrf": "Dense + BM25 merged using existing Reciprocal Rank Fusion",
                "hybrid_rrf_rerank": "Dense + BM25 RRF followed by existing cross-encoder reranking"
            },
            "evaluation_unit": "Document level; repeated chunks from the same source count once.",
            "k_values": list(K_VALUES),
            "candidate_chunk_count": CANDIDATE_CHUNKS,
            "scoring_excludes": "Questions with no expected source, including refusal/restricted questions.",
            "access_checks": "Reported separately; any returned document outside role-readable scope is unauthorized.",
            "latency": "Retrieval-only wall time, excluding one warm-up query per configuration; no LLM generation.",
            "sample_size_note": "The golden question set is small; results are directional and not statistically robust."
        },
        "metrics": {}, "failed_questions": {}, "access_results": {},
        "unauthorized_document_count": 0
    }

    for config in CONFIGS:
        # One warm-up retrieval per configuration; it is not scored or timed.
        warm = scored_questions[0]
        retrieve_chunks(config, warm["role"], warm["question"], store, db_path)
        rows, timings, failures = [], [], []
        for q in scored_questions:
            start = time.perf_counter()
            chunks = retrieve_chunks(config, q["role"], q["question"], store, db_path)
            timings.append(time.perf_counter() - start)
            found = unique_documents(chunks)
            expected = q["expected_sources"]
            unauthorized = sorted({document_id(doc) for doc in chunks
                                  if not role_can_read(q["role"], doc)})
            report["unauthorized_document_count"] += len(unauthorized)
            row = {"id": q["id"], "question": q["question"], "role": q["role"],
                   "expected_sources": expected, "retrieved_documents": found,
                   "unauthorized_documents": unauthorized}
            for k in K_VALUES:
                recall, precision, mrr = score(expected, found, k)
                row[f"recall@{k}"] = recall
                row[f"precision@{k}"] = precision
                row[f"mrr@{k}"] = mrr
            rows.append(row)
            if any(row[f"{metric}@{k}"] < 1.0
                   for k in K_VALUES for metric in ("recall", "precision", "mrr")):
                failures.append({"id": q["id"], "question": q["question"],
                                 "expected_sources": expected, "retrieved_documents": found})
        summary = {}
        for k in K_VALUES:
            for metric in ("recall", "precision", "mrr"):
                summary[f"{metric}@{k}"] = round(
                    statistics.mean(row[f"{metric}@{k}"] for row in rows), 4)
        summary["latency_p50_ms"] = percentile_ms(timings, 50)
        summary["latency_p90_ms"] = percentile_ms(timings, 90)
        report["metrics"][config] = {"summary": summary, "per_question": rows}
        report["failed_questions"][config] = failures

    # Refusal and restricted-access questions do not contribute to retrieval quality scores.
    for q in access_questions:
        config_results = {}
        for config in CONFIGS:
            chunks = retrieve_chunks(config, q["role"], q["question"], store, db_path)
            found = unique_documents(chunks)
            unauthorized = sorted({document_id(doc) for doc in chunks
                                   if not role_can_read(q["role"], doc)})
            restricted_hits = sorted(set(q["access_denied_sources"]) & set(found))
            report["unauthorized_document_count"] += len(unauthorized)
            config_results[config] = {
                "retrieved_documents": found,
                "unauthorized_documents": unauthorized,
                "restricted_expected_source_hits": restricted_hits,
                "unauthorized_count": len(unauthorized),
                "pass": not unauthorized and not restricted_hits
            }
        report["access_results"][q["id"]] = {
            "question": q["question"], "role": q["role"],
            "restricted_sources": q["access_denied_sources"],
            "configurations": config_results
        }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Results saved to: {output_path}")
    print(f"Quality-scored questions: {len(scored_questions)}; separate access checks: {len(access_questions)}")
    print("NOTE: Small golden question set; treat scores as directional, not statistically robust.")
    for config, values in report["metrics"].items():
        print(f"\n{config}: {values['summary']}")
        print("Failed questions:")
        if not report["failed_questions"][config]:
            print("  None")
        for item in report["failed_questions"][config]:
            print(f"  {item['id']}: {item['question']} | expected={item['expected_sources']} | got={item['retrieved_documents']}")
    print("\nSeparate access checks:")
    for qid, item in report["access_results"].items():
        print(f"  {qid} ({item['role']}): " + ", ".join(
            f"{name}={'PASS' if result['pass'] else 'FAIL'} unauthorized={result['unauthorized_count']} restricted_hits={result['restricted_expected_source_hits']}"
            for name, result in item["configurations"].items()))
    print(f"Total unauthorized document results: {report['unauthorized_document_count']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare retrieval configurations against the RBAC golden set.")
    parser.add_argument("--db-path", default="./chroma_db")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    run(args.db_path, Path(args.output))
