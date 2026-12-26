from types import SimpleNamespace

from app.pipeline.rag_chain import NEUTRAL_FALLBACK, RAG_PROMPT, format_docs, generate_response_with_sources


def test_format_docs_includes_document_id_from_content():
    doc = SimpleNamespace(
        page_content="Document ID: OPS-003\nEscalate incidents to Security on-call.",
        metadata={"role": "engineering"},
    )
    formatted = format_docs([doc])
    assert "[1] Source Document ID: OPS-003" in formatted
    assert "Escalate incidents to Security on-call." in formatted


def test_format_docs_prefers_document_id_in_body_over_hash_metadata():
    doc = SimpleNamespace(
        page_content="Document ID: SAFE-001\nPolicy content chunk.",
        metadata={"document_id": "a1b2c3d4e5f67890"},
    )
    assert "[1] Source Document ID: SAFE-001" in format_docs([doc])


def test_format_docs_uses_source_filename_when_body_has_no_document_id():
    doc = SimpleNamespace(
        page_content="Some source content.",
        metadata={"document_id": "POL-001", "source": "employee_handbook.md"},
    )
    formatted = format_docs([doc])
    assert "[1] Source Document ID: employee_handbook.md" in formatted
    assert "[1] Source Document ID: POL-001" not in formatted


def test_prompt_uses_general_missing_reference_and_conflict_rules():
    assert "If a readable source refers to a document that is not available" in RAG_PROMPT
    assert "state that the referenced document is unavailable by its name" in RAG_PROMPT
    assert "Do not invent its contents" in RAG_PROMPT
    assert "state each conflicting value separately" in RAG_PROMPT
    assert "identify its supporting Document ID" in RAG_PROMPT
    assert "Do not omit a source, silently choose one value" in RAG_PROMPT
    for test_specific in ("SEC-004", "Q19", "POL-001", "MAN-001", "HB-002", "8:00 PM", "9:00 PM", "8:30 PM"):
        assert test_specific not in RAG_PROMPT


def test_neutral_fallback_returns_no_source_list(monkeypatch):
    doc = SimpleNamespace(page_content="Document ID: INC-002\nRestricted incident details.", metadata={"role": "admin", "source": "INC-002.md"})
    monkeypatch.setattr("app.pipeline.rag_chain.check_input_guardrail", lambda _question: None)
    monkeypatch.setattr("app.pipeline.rag_chain._cache_lookup_entry", lambda *_args: None)
    monkeypatch.setattr("app.pipeline.rag_chain.retrieve_contexts", lambda *_args, **_kwargs: [doc])
    monkeypatch.setattr("app.pipeline.rag_chain._build_prompt_chain", lambda: SimpleNamespace(
        invoke=lambda *_args, **_kwargs: NEUTRAL_FALLBACK
    ))
    monkeypatch.setattr("app.pipeline.rag_chain._cache_store", lambda *_args, **_kwargs: None)

    answer, sources = generate_response_with_sources("engineering", "Ask restricted details", input_guardrail_checked=True)
    assert answer == NEUTRAL_FALLBACK
    assert sources == []
