"""An answer may be used again only for the same question. Similar questions can need different answers."""
import pytest
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

from app.pipeline import rag_chain


@pytest.fixture
def ask(monkeypatch):
    """Runs the real pipeline. Only the search and the AI are replaced, and every AI call is counted."""
    calls = []
    generation = {"value": "documents-v1"}

    def answer(value):
        calls.append(value["question"])
        return ask.reply or f"Answer to: {value['question']}"

    def ask(question, role="finance"):
        return rag_chain.generate_response_with_sources(role, question, input_guardrail_checked=True)

    ask.calls, ask.generation, ask.reply = calls, generation, None
    document = Document(page_content="Some text", metadata={"source": "finance/a.md", "role": "finance"})
    monkeypatch.setattr(rag_chain, "retrieve_contexts", lambda *_args, **_kwargs: [document])
    monkeypatch.setattr(rag_chain, "_build_prompt_chain", lambda: RunnableLambda(answer))
    monkeypatch.setattr(rag_chain, "get_index_generation", lambda *_args: generation["value"])
    # Every question looks the same to this embedding, like Q1 and Q2 almost do to the real one.
    monkeypatch.setattr(rag_chain, "get_embeddings", lambda: type("E", (), {"embed_query": lambda self, text: [1.0]})(), raising=False)
    rag_chain.clear_answer_cache()
    yield ask
    rag_chain.clear_answer_cache()


@pytest.mark.parametrize("first, second", [
    ("What was the revenue in Q1 2024?", "What was the revenue in Q2 2024?"),
    ("What is the salary of FINEMP1001?", "What is the salary of FINEMP1002?"),
    ("Can a campaign launch without approval?", "Can a campaign launch with approval?"),
])
def test_a_similar_question_gets_its_own_answer(ask, first, second):
    ask(first)
    assert ask(second)[0] == f"Answer to: {second}"


@pytest.mark.parametrize("again", [
    "What was the revenue in Q1 2024?", "  what was the  revenue in q1 2024 ", "What was the revenue in Q1 2024",
])
def test_the_same_question_is_answered_once(ask, again):
    first = ask("What was the revenue in Q1 2024?")
    assert ask(again) == first
    assert len(ask.calls) == 1


def test_another_role_never_gets_a_saved_answer(ask):
    ask("How much budget is left?", role="finance")
    ask("How much budget is left?", role="hr")
    assert len(ask.calls) == 2


def test_new_documents_make_old_answers_invalid(ask):
    ask("How much budget is left?")
    ask.generation["value"] = "documents-v2"
    ask("How much budget is left?")
    assert len(ask.calls) == 2


def test_i_do_not_know_is_not_saved(ask):
    ask.reply = rag_chain.NEUTRAL_FALLBACK
    ask("How much budget is left?")
    ask("How much budget is left?")
    assert len(ask.calls) == 2


def test_changing_a_result_does_not_change_the_saved_one(ask):
    ask("How much budget is left?")[1][0]["title"] = "changed"
    assert ask("How much budget is left?")[1][0]["title"] != "changed"


def test_the_cache_forgets_the_oldest_answer(ask, monkeypatch):
    monkeypatch.setattr(rag_chain, "ANSWER_CACHE_MAX_SIZE", 2)
    for question in ("one", "two", "three", "two", "one"):
        ask(question)
    assert ask.calls == ["one", "two", "three", "one"]
