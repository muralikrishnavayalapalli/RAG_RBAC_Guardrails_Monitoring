from types import SimpleNamespace
from app.evaluation.retrieval_baseline import document_id, unique_documents, score

def doc(text,source):
    return SimpleNamespace(page_content=text,metadata={"source":source})

def test_document_id_comes_from_content_not_filename_prefix():
    assert document_id(doc("# Handbook\nDocument ID: ENG-001\nDetails","Support_Team_Handbook.md"))=="ENG-001"
    assert document_id(doc("# FAQ\nDocument ID: SAFE-001\nDetails","SAFE-001_security_and_reporting_faq.md"))=="SAFE-001"
    assert document_id(doc("# Legacy\nNo ID","OLD-001_legacy.md")) is None

def test_deduplicate_before_top_k_scoring_and_idless_is_nonmatching():
    chunks=[doc("Document ID: ENG-001","Support_Team_Handbook.md"),
      doc("Document ID: ENG-001","Support_Team_Handbook.md"),doc("Legacy without ID","old_policy.md"),
      doc("Document ID: POL-001","policy.md"),doc("Document ID: SAFE-001","security_faq.md"),
      doc("Document ID: MAN-001","manual.md")]
    docs=unique_documents(chunks); ids=[document_id(d) for d in docs]
    assert len(docs)==5
    assert score(["SAFE-001"],ids,3)==(0.0,0.0,0.0)
    assert score(["SAFE-001"],ids,5)==(1.0,0.2,0.25)
