# FinSolve Technologies RBAC Dataset

Synthetic test corpus for role-aware retrieval and answer grounding. These are synthetic FinSolve Technologies policies and reports.

## Access model (existing roles only)
- `general/`: readable by every current role (`general`, `hr`, `marketing`, `finance`, `engineering`, `admin`).
- `engineering/`: support material and incident reports; readable by `engineering` and `admin`.
- `admin/`: admin-only material; readable by `admin`.
- No new application roles are introduced. Ingestion derives the stored `role` metadata from each document's immediate parent folder.

## Files
- Dataset Markdown files live alongside the existing corpus under `resources/data/{general,engineering,admin}/`.
- `golden_dataset.json` contains 22 role-specific questions, expected answers, source document IDs, missing-file and restricted-access cases.
- `test_golden_dataset.py` validates IDs, roles, source references and access expectations without requiring an LLM/API.

## Dataset-specific cases
- `SEC-004` is referenced by `SAFE-001` but intentionally absent. Q05 checks that the assistant does not invent its contents.
- `INC-002` is admin-only and lives in `resources/data/admin/`. Q22 checks admin access; Q07 (engineering) and Q17 (HR) check neutral denial. General documents do not name or disclose it.
- `MAN-001` says quiet hours begin at 8 PM, while `POL-001` says 9 PM; `HB-002` lists routine SMS reminders at 8:30 PM. Q19 checks conflict-aware handling, not fabricated resolution.

Run validator:
`python -m pytest resources/test_data/test_golden_dataset.py -q`

The app's normal ingestion scans all Markdown and CSV files below `resources/data`, including existing documents. This dataset intentionally joins that existing corpus; it does not replace or delete it.

## Retrieval access check
- `check_access.py` performs a real ingestion into the configured Chroma directory, then checks dense and BM25 results for roles `hr`, `engineering`, and `admin` against the folder-derived access model. It reports PASS/FAIL for each role and search method.
- It uses the app's local `all-MiniLM-L6-v2` embedding model (may download it on first run) and does not require a hosted LLM API key.
- Ingestion activates a newly staged Chroma collection by updating `.index_generation`; it does not delete the previous collection, but it changes which collection the app uses as active. Back up `chroma_db` first if you want to preserve the current active-index state.
