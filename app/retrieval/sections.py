"""Parent-child retrieval: the search compares small passages (children), the AI reads what is around them (the parent).

The parent is the whole document if it is short, otherwise the whole section.
"""
from langchain_core.documents import Document

MAX_PARENT = 2_000  # characters


def _join(pieces: list) -> str:
    """Neighbours share up to 200 characters. They must not appear twice."""
    text = pieces[0]
    for piece in pieces[1:]:
        shared = next((size for size in range(min(len(text), len(piece), 250), 10, -1) if text.endswith(piece[:size])), 0)
        text += piece[shared:] if shared else f"\n{piece}"
    return text


def _record(doc) -> tuple:
    return doc.metadata.get("document_version_id"), doc.metadata.get("record_index")


def _parent_of(doc, pieces: list) -> str:
    texts = [piece.page_content for piece in pieces]
    if doc.page_content not in texts:
        return doc.page_content
    if sum(map(len, texts)) <= MAX_PARENT:
        return _join(texts)
    first = last = texts.index(doc.page_content)
    # A piece that does not begin with a heading was cut in the middle of a section.
    while not texts[first].lstrip().startswith("#") and first > 0 and sum(map(len, texts[first - 1:last + 1])) <= MAX_PARENT:
        first -= 1
    while last + 1 < len(texts) and not texts[last + 1].lstrip().startswith("#") and sum(map(len, texts[first:last + 2])) <= MAX_PARENT:
        last += 1
    return _join(texts[first:last + 1])


def with_parents(found: list, all_docs: list) -> list:
    """`all_docs` are only the pieces this role may read, so a parent can never contain forbidden text."""
    records = {}
    for doc in all_docs:
        if doc.metadata.get("document_version_id"):
            records.setdefault(_record(doc), []).append(doc)
    parents = []
    for doc in found:
        pieces = sorted(records.get(_record(doc), []), key=lambda piece: piece.metadata.get("chunk_index", 0))
        text = _parent_of(doc, pieces)
        if not any(doc.page_content in parent.page_content for parent in parents):
            parents.append(Document(page_content=text, metadata=doc.metadata))
    return parents
