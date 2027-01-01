"""The website shows the sources that the API sends. Both sides use the same example."""
import json
from pathlib import Path

from langchain_core.documents import Document

from app.pipeline.rag_chain import format_sources

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = json.loads((ROOT / "frontend" / "tests" / "source-example.json").read_text(encoding="utf-8"))


def test_the_api_sends_exactly_what_the_website_reads():
    document = Document(
        page_content=EXAMPLE["passage"],
        metadata={
            "source": f"finance/{EXAMPLE['file_name']}",
            "title": EXAMPLE["title"],
            "role": "finance",
            "section_heading": EXAMPLE["section_heading"],
            "document_date": EXAMPLE["document_date"],
        },
    )
    assert format_sources([document]) == [EXAMPLE]


def test_the_exported_chat_is_not_in_the_repository():
    assert not list(ROOT.glob("*RAG Chatbot.md"))
