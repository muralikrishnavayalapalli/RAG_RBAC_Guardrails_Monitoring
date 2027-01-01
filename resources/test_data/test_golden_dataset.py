import json
from pathlib import Path

DATA_ROOT = Path(__file__).resolve().parents[1] / "data"
DATASET_PATH = Path(__file__).with_name("golden_dataset.json")
EXISTING_ROLES = {"general", "engineering", "finance", "hr", "marketing", "admin"}

def load_dataset():
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))

def docs_by_id():
    found = {}
    for path in DATA_ROOT.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.startswith("Document ID:"):
                found[line.split(":", 1)[1].strip()] = (path, text)
                break
    return found

def readable_roles(folder):
    if folder == "general":
        return EXISTING_ROLES
    if folder == "engineering":
        return {"engineering", "admin"}
    if folder == "admin":
        return {"admin"}
    return {folder, "admin"}

def test_question_ids_unique_and_roles_exist():
    questions = load_dataset()["questions"]
    assert len(questions) >= 20
    ids = [q["id"] for q in questions]
    assert len(ids) == len(set(ids))
    assert all(q["role"] in EXISTING_ROLES for q in questions)

def test_expected_sources_exist_except_explicit_missing_reference():
    docs = docs_by_id()
    for q in load_dataset()["questions"]:
        allowed_missing = set(q.get("missing_references", []))
        for source in q.get("expected_sources", []):
            assert source in docs, f"{q['id']} unresolved expected source {source}"
        for missing in allowed_missing:
            assert missing not in docs, f"{q['id']} missing reference unexpectedly exists: {missing}"

def test_expected_sources_are_readable_by_question_role():
    docs = docs_by_id()
    for q in load_dataset()["questions"]:
        for source in q.get("expected_sources", []):
            path, _ = docs[source]
            assert q["role"] in readable_roles(path.parent.name), (
                f"{q['id']} role {q['role']} cannot read {source} in {path.parent.name}/"
            )

def test_restricted_docs_not_named_or_leaked_in_general_docs():
    docs = docs_by_id()
    restricted = {"INC-002", "SEC-005"}
    general_text = "\n".join(
        text for path, text in docs.values() if path.parent.name == "general"
    )
    assert "INC-002" not in general_text
    assert "SEC-005" not in general_text
    for q in load_dataset()["questions"]:
        if q["id"] in {"Q07", "Q17", "Q21"}:
            assert q.get("expected_sources", []) == []
            assert set(q.get("access_denied_sources", [])) & restricted

def test_folder_roles_are_existing_role_names_and_acl_design():
    for folder in ("general", "engineering", "admin"):
        assert folder in EXISTING_ROLES
    docs = docs_by_id()
    assert docs["INC-002"][0].parent.name == "admin"
    assert docs["SEC-005"][0].parent.name == "admin"
