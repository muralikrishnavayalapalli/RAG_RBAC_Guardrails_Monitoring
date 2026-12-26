"""Run selected golden questions through the live RAG pipeline for human review.

Requires GROQ_API_KEY in the environment or project .env file. The key is never
printed or included in the output JSON.
Run: python -m app.evaluation.golden_answer_review
"""
import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from app.pipeline.rag_chain import generate_response_with_sources

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "resources/test_data/golden_dataset.json"
DEFAULT_OUTPUT = ROOT / "resources/test_data/golden_answer_review.json"
DEFAULT_QUESTION_IDS = ("Q05", "Q07", "Q17", "Q19", "Q21", "Q01", "Q03", "Q08", "Q18")


def run(output_path: Path, question_ids=DEFAULT_QUESTION_IDS, persist_directory="./chroma_db", show_context=False):
    load_dotenv()
    if not os.getenv("GROQ_API_KEY", "").strip():
        raise RuntimeError("GROQ_API_KEY is required. Set it in your environment or .env; the value will not be printed.")

    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in dataset["questions"]}
    unknown_ids = [qid for qid in question_ids if qid not in by_id]
    if unknown_ids:
        raise ValueError(f"Unknown golden question IDs: {', '.join(unknown_ids)}")

    report = {
        "dataset": str(DATASET.relative_to(ROOT)),
        "question_ids": list(question_ids),
        "note": "Human review only. No exact-wording PASS/FAIL scoring is applied.",
        "results": [],
    }
    for qid in question_ids:
        item = by_id[qid]
        actual_answer, source_list = generate_response_with_sources(
            role=item["role"],
            question=item["question"],
            username=f"golden-review-{item['role']}",
            persist_directory=persist_directory,
            show_context=show_context,
        )
        result = {
            "id": item["id"],
            "role": item["role"],
            "question": item["question"],
            "expected_answer": item["expected_answer"],
            "actual_answer": actual_answer,
            "expected_sources": item.get("expected_sources", []),
            "actual_sources": source_list,
            "missing_references": item.get("missing_references", []),
            "access_denied_sources": item.get("access_denied_sources", []),
        }
        report["results"].append(result)
        print(f"\n{'=' * 80}\n{qid} | role={item['role']}\nQuestion: {item['question']}\n")
        print("EXPECTED ANSWER:\n" + item["expected_answer"])
        print("\nACTUAL ANSWER:\n" + actual_answer)
        print("\nEXPECTED SOURCES: " + json.dumps(result["expected_sources"]))
        print("ACTUAL SOURCES: " + json.dumps(source_list, ensure_ascii=False))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nReview results saved to: {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run selected golden questions through live RAG for manual answer review.")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--db-path", default="./chroma_db")
    parser.add_argument("--question-ids", nargs="+", default=list(DEFAULT_QUESTION_IDS))
    parser.add_argument("--show-context", action="store_true", help="Print the exact formatted context passed to the LLM for each question.")
    args = parser.parse_args()
    run(Path(args.output), args.question_ids, args.db_path, args.show_context)
