# Operations: speed, memory and finding failures

Every number here comes from a saved report or from the output of a script in this repository. `TBD` means: not measured yet, or not saved.

## Speed

| Part | Measured | Where the time is recorded |
|---|---|---|
| One search, all steps together (median) | 0.3 s in [QUALITY.md](QUALITY.md), 0.2 s in the run of 2027-01-01 on `fix/better-chat` | `python -m app.evaluation.quality` |
| Vector search | `TBD` | trace step `dense_retrieval` |
| Keyword search (BM25) | `TBD` | trace step `bm25_retrieval` |
| Joining both lists | `TBD` | trace step `fusion` |
| Reranking, with adding the text around each passage | `TBD` | trace step `reranking` |
| Input checks, with the scope check by `gpt-oss-20b` and completing a follow-up question | `TBD` | trace step `input_guardrail` |
| Answer of `gpt-oss-120b` | `TBD` | trace step `generation` |
| Whole question | `TBD` | `total_ms` of the trace |
| Reading a PDF | `TBD` | not recorded, see below |
| Reading a Word file | `TBD` | not recorded, see below |
| All numbers on the Render server | `TBD` | the traces page of the live site |

The search times were measured on a developer computer. Render's free server has a much slower processor, so do not use them for the live site.

### How to measure

**Search and AI:** ask at least 20 different questions, then open **Request traces** as admin and click a row. Rules for a fair number:

- Leave out the first question after a start: it loads the two models.
- Leave out rows with **Cache hit: Yes**.
- `retrieval` already contains `dense_retrieval`, `bm25_retrieval`, `fusion` and `reranking`. Do not add them together.
- A question with several topics has these steps once for each topic. Topics that Python calculates have none.
- Write down the median and the slowest value, the computer, and the date.

**PDF and Word:** the reader is a separate program, so it can be timed directly. The time includes the start of Python, as in the app.

```powershell
Measure-Command { python -I app/documents/extract.py C:\path\to\file.pdf 150 | Out-Null }
```

## Memory: the 512 MB limit on Render

| Measurement | Value |
|---|---|
| API after the start, before the first question | `TBD` |
| Highest value with questions from several users | `TBD` |
| Highest value while a PDF is read | `TBD` |

Read the values in Render under **Metrics > Memory**.

What the code does to stay below the limit:

| Protection | Where |
|---|---|
| ONNX models instead of PyTorch | `app/embeddings/onnx_model.py` |
| Unused memory goes back to the system after model work | `give_memory_back` in `app/embeddings/onnx_model.py` |
| Only one PDF or Word file is read at a time, with at most 150 MB (`READER_MEMORY_MB`) | `app/documents/readers.py`, `app/documents/extract.py` |
| If the server has no memory left, Linux should stop the file reader first, not the API | `app/documents/extract.py` |
| Files up to 3 MB, 100 PDF pages, 50,000 characters | `app/documents/store.py`, `app/documents/extract.py` |

If Render reports too little memory:

1. Set `USE_RERANKER=false`. It saves the memory of one model, but the order of the results gets worse. The exact saving is `TBD`.
2. Lower `READER_MEMORY_MB`. Large PDF files are then refused.
3. Use a server with more memory.

## What is recorded

| | Audit log | Request trace | Rating |
|---|---|---|---|
| Question | Who did what, and which files were read? | Which step was slow or failed? | Which files lead to bad answers? |
| Page (admin only) | **Audit** | **Request traces** | **Audit** |
| API | `GET /api/v1/audit/summary` | `GET /api/v1/traces` | `POST /api/v1/feedback` |
| Saved in | File `security_audit.log`, 5 MB each, 5 old files | Memory, last 200 requests, and as JSON lines in the server log | The audit log, as `FEEDBACK` |
| After a restart | Stays with Docker, lost on free Render | The page is empty | Like the audit log |
| User name | Yes | No, only the role | Yes |
| Text of question or answer | **Never**, only the length | **Never** | **Never** |

**Audit actions:** `STREAM` (question on the website), `CHAT` (question to the API), `LOGIN`, `UPLOAD`, `REVIEW`, `DELETE`, `FEEDBACK`.

**Ratings:** each answer can be rated once, and only by the person who asked. The API remembers the last 500 answers until a restart. The Audit page counts the ratings and lists the files behind "Not helpful" answers. A rating is not linked to one trace: compare user, time and files.

**LangSmith** is optional and off by default (`LANGCHAIN_TRACING_V2=false`). Unlike the three records above, it stores full questions and passages on another company's server.

## How to find a failure

1. **Audit** > Recent events: find the time, the user and the result.
2. **Request traces**: open the request from the same time and read the steps from top to bottom.
3. **Server log** (Render > Logs, or `docker compose logs api`): the full error text is only here.

| What the user sees | What the trace shows | Likely cause | What to do |
|---|---|---|---|
| "The AI service is not available right now" | `generation` has status `error` | Groq limit, key or network | Read the log below "The answer model failed" |
| The same message | No `generation` step, last reason `ai_unavailable` | The scope check failed | Read the log below "Scope classifier request failed" |
| "Request could not be completed" | Reason `internal_error` | A bug or a broken index | Read the log below "Chat request failed", then open `/health/ready` |
| "Security Violation" or "Out-of-Scope" | Status `refused`, reason `prompt_injection`, `pii_detected` or `out_of_scope` | The filter worked, or blocked a good question | For a good question: add the sentence to `guardrail_sentences.json` and run the evaluation |
| "I don't have that information" | `final_decision` is `fallback` | The document is missing, belongs to another role, or was not found | Compare the document list of the trace with the document you expected |
| A wrong answer, rated "Not helpful" | `completed` | Wrong document found, or the AI misread it | Right file in the trace: check the prompt. Wrong file: check the search. Add the question to `golden_dataset.json` |
| "Too many questions" | No trace | More than `QUESTIONS_PER_MINUTE` | Wait one minute |
| An upload is refused or waits | No trace: uploads are not traced | See the message and the reasons on **Documents** | The audit log shows uploads that were saved, not refused ones |

## Files with secrets

`.env` holds the keys and is ignored by git. Zip archives of the project can contain it, so they are ignored too. Keep such archives outside the project folder, and replace the keys if an archive was shared with anybody.
