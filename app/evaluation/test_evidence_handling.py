from types import SimpleNamespace

from app.pipeline.rag_chain import NEUTRAL_FALLBACK, RAG_PROMPT, format_docs, generate_response_with_sources


def test_format_docs_includes_document_id_from_content():
    doc = SimpleNamespace(
        page_content="Document ID: OPS-003\nEscalate incidents to Security on-call.",
        metadata={"role": "engineering"},
    )
    formatted = format_docs([doc])
    assert "[Source Document ID: OPS-003]" in formatted
    assert "Escalate incidents to Security on-call." in formatted


def test_format_docs_uses_metadata_document_id_when_body_has_none():
    doc = SimpleNamespace(page_content="Some source content.", metadata={"document_id": "POL-001"})
    assert "[Source Document ID: POL-001]" in format_docs([doc])


def test_prompt_rules_missing_refs_conflicts_and_neutral_refusal():
    assert "MISSING-REFERENCE DECISION (apply before the general fallback)" in RAG_PROMPT
    assert "If no readable source explicitly refers to the missing document, use the exact neutral fallback" in RAG_PROMPT
    assert "same neutral fallback" in RAG_PROMPT
    assert "enumerate every relevant time or schedule claim separately" in RAG_PROMPT
    assert "POL-001: 9:00 PM quiet-hours start" in RAG_PROMPT
    assert "identify its supporting Document ID" in RAG_PROMPT
    assert "Do not hint that a restricted or unknown document exists" in RAG_PROMPT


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
