"""Document-level retrieval baseline evaluator."""
import argparse, json, re, statistics, time
from pathlib import Path
from langchain_chroma import Chroma
from app.embeddings import get_embeddings
from app.retrieval.hybrid_rerank import bm25_search, reciprocal_rank_fusion, rerank_documents
from app.utils.index_state import get_active_collection_name

ROOT=Path(__file__).resolve().parents[2]
DATASET=ROOT/"resources/test_data/golden_dataset.json"
DEFAULT_OUTPUT=ROOT/"resources/test_data/retrieval_baseline_results.json"
K_VALUES=(3,5); CANDIDATE_CHUNKS=20
CONFIGS=("dense","hybrid_rrf","hybrid_rrf_rerank")
DOC_ID_PATTERN=re.compile(r"^\s*Document\s+ID\s*:\s*([A-Z]{2,}-\d{3})\s*$", re.IGNORECASE)

def document_id(doc):
    """Canonical ID comes from content, never a filename prefix."""
    for line in (doc.page_content or "").splitlines():
        match=DOC_ID_PATTERN.match(line)
        if match: return match.group(1).upper()
    return None

def document_key(doc):
    canonical=document_id(doc)
    if canonical: return ("id",canonical)
    source=(doc.metadata or {}).get("source","")
    return ("legacy",str(source) if source else (doc.page_content or "").strip())

def display_document(doc):
    canonical=document_id(doc)
    if canonical: return canonical
    source=(doc.metadata or {}).get("source","")
    return Path(source).stem if source else "legacy-document-without-id"

def role_can_read(role,doc):
    doc_role=str((doc.metadata or {}).get("role","general")).lower()
    return role=="admin" or doc_role in {role,"general"}

def open_store(db_path):
    return Chroma(collection_name=get_active_collection_name(db_path),persist_directory=db_path,embedding_function=get_embeddings())

def retrieve_chunks(config,role,question,store,db_path):
    kwargs={"k":CANDIDATE_CHUNKS}
    if role!="admin": kwargs["filter"]={"$or":[{"role":role},{"role":"general"}]}
    dense=store.as_retriever(search_kwargs=kwargs).invoke(question)
    if config=="dense": return dense
    sparse=bm25_search(question,role,top_k=CANDIDATE_CHUNKS,vectorstore=store,persist_directory=db_path)
    fused=reciprocal_rank_fusion(dense,sparse)
    candidates=[doc for doc,_score in fused[:CANDIDATE_CHUNKS]]
    if config=="hybrid_rrf": return candidates
    return rerank_documents(question,candidates,top_k=CANDIDATE_CHUNKS)

def unique_documents(chunks):
    seen,docs=set(),[]
    for chunk in chunks:
        key=document_key(chunk)
        if key not in seen: seen.add(key); docs.append(chunk)
    return docs

def score(expected,found,k):
    expected=set(expected); ranked=found[:k]
    relevant={doc_id for doc_id in ranked if doc_id is not None}&expected
    recall=len(relevant)/len(expected) if expected else None
    precision=len(relevant)/min(k,len(ranked)) if ranked and expected else (0.0 if expected else None)
    mrr=next((1.0/(rank+1) for rank,doc_id in enumerate(ranked) if doc_id in expected),0.0) if expected else None
    return recall,precision,mrr

def percentile_ms(seconds,pct):
    if not seconds:return None
    ordered=sorted(seconds); rank=max(1,int((pct/100)*len(ordered)+0.999999))
    return round(ordered[min(len(ordered),rank)-1]*1000,2)

def run(db_path,output_path):
    dataset=json.loads(DATASET.read_text(encoding="utf-8")); questions=dataset["questions"]
    scored=[q for q in questions if q.get("expected_sources")]
    access=[q for q in questions if not q.get("expected_sources") and q.get("access_denied_sources")]
    if not scored: raise ValueError("Golden dataset has no scored questions.")
    store=open_store(db_path)
    report={"dataset":str(DATASET.relative_to(ROOT)),"total_questions":len(questions),"scored_questions":len(scored),
      "separate_access_questions":len(access),"methodology":{"ranking_configs":{"dense":"Dense vector retrieval",
      "hybrid_rrf":"Dense + BM25 existing Reciprocal Rank Fusion","hybrid_rrf_rerank":"Dense + BM25 RRF + existing cross-encoder reranking"},
      "evaluation_unit":"Document-level; duplicate chunks from a document count once.",
      "document_id_source":"Document ID inside content; filenames are display/dedup keys only for legacy docs without IDs.",
      "k_values":list(K_VALUES),"candidate_chunk_count":CANDIDATE_CHUNKS,
      "scoring_excludes":"Questions without expected sources, including refusal/restricted cases.",
      "access_checks":"Reported separately; documents outside role-readable scope flagged unauthorized.",
      "latency":"Retrieval only, one warm-up per config excluded; no LLM generation.",
      "sample_size_note":"Small golden set; scores are directional, not statistically robust."},
      "metrics":{},"failed_questions":{},"access_results":{},"unauthorized_document_count":0}
    for config in CONFIGS:
        retrieve_chunks(config,scored[0]["role"],scored[0]["question"],store,db_path)
        rows,timings,failures=[],[],[]
        for q in scored:
            start=time.perf_counter(); chunks=retrieve_chunks(config,q["role"],q["question"],store,db_path)
            timings.append(time.perf_counter()-start); docs=unique_documents(chunks)
            found=[document_id(d) for d in docs]; expected=q["expected_sources"]
            unauthorized=sorted({display_document(d) for d in docs if not role_can_read(q["role"],d)})
            report["unauthorized_document_count"]+=len(unauthorized)
            top5=[display_document(d) for d in docs[:5]]
            row={"id":q["id"],"question":q["question"],"role":q["role"],"expected_sources":expected,
                 "retrieved_documents":top5,"unauthorized_documents":unauthorized}
            for k in K_VALUES:
                recall,precision,mrr=score(expected,found,k)
                row[f"recall@{k}"]=recall; row[f"precision@{k}"]=precision; row[f"mrr@{k}"]=mrr
            rows.append(row)
            if not set(expected).issubset(set(found[:5])):
                failures.append({"id":q["id"],"question":q["question"],"expected_sources":expected,"retrieved_documents":top5})
        summary={}
        for k in K_VALUES:
            for metric in ("recall","precision","mrr"):
                summary[f"{metric}@{k}"]=round(statistics.mean(row[f"{metric}@{k}"] for row in rows),4)
        summary["latency_p50_ms"]=percentile_ms(timings,50); summary["latency_p90_ms"]=percentile_ms(timings,90)
        report["metrics"][config]={"summary":summary,"per_question":rows}; report["failed_questions"][config]=failures
    for q in access:
        results={}
        for config in CONFIGS:
            docs=unique_documents(retrieve_chunks(config,q["role"],q["question"],store,db_path))
            found=[document_id(d) for d in docs]
            unauthorized=sorted({display_document(d) for d in docs if not role_can_read(q["role"],d)})
            restricted=sorted(set(q["access_denied_sources"])&set(found))
            report["unauthorized_document_count"]+=len(unauthorized)
            results[config]={"retrieved_documents":[display_document(d) for d in docs[:5]],
              "unauthorized_documents":unauthorized,"restricted_expected_source_hits":restricted,
              "unauthorized_count":len(unauthorized),"pass":not unauthorized and not restricted}
        report["access_results"][q["id"]]={"question":q["question"],"role":q["role"],
          "restricted_sources":q["access_denied_sources"],"configurations":results}
    output_path.parent.mkdir(parents=True,exist_ok=True); output_path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(f"Results saved to: {output_path}")
    print(f"Quality-scored questions: {len(scored)}; separate access checks: {len(access)}")
    print("NOTE: Small golden set; scores are directional, not statistically robust.")
    for config,values in report["metrics"].items():
        print(f"\n{config}: {values['summary']}"); print("Failed questions:")
        if not report["failed_questions"][config]: print("  None")
        for item in report["failed_questions"][config]:
            print(f"  {item['id']}: {item['question']} | expected={item['expected_sources']} | got={item['retrieved_documents']}")
    print("\nSeparate access checks:")
    for qid,item in report["access_results"].items():
        print(f"  {qid} ({item['role']}): "+", ".join(
          f"{name}={'PASS' if result['pass'] else 'FAIL'} unauthorized={result['unauthorized_count']} restricted_hits={result['restricted_expected_source_hits']}"
          for name,result in item["configurations"].items()))
    print(f"Total unauthorized document results: {report['unauthorized_document_count']}")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Compare retrieval configurations against RBAC golden set.")
    parser.add_argument("--db-path",default="./chroma_db"); parser.add_argument("--output",default=str(DEFAULT_OUTPUT))
    args=parser.parse_args(); run(args.db_path,Path(args.output))
