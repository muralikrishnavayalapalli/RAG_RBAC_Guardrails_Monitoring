# Frontend

A Next.js App Router frontend for the role-aware RAG API. Browser requests go through Next.js route handlers; browser JavaScript never reads the bearer token.

## Local setup

1. Install Node.js 20 or later.
2. From the repository root, enter the frontend directory: `cd frontend`
3. Install dependencies: `npm install`
4. Copy `.env.example` to `.env.local` and set `RAG_API_BASE_URL` to the FastAPI server origin.
5. Start the frontend: `npm run dev`

The FastAPI service should be available at `http://127.0.0.1:8000` unless configured otherwise.

## Login/session contract

The login route forwards credentials to `POST /api/v1/auth/login`. On success, it stores the returned bearer token, username, and role in an HttpOnly, SameSite=Lax cookie. The browser receives only username and role. Logout clears the cookie. The session endpoint reports the stored identity for UI display; it does not independently validate JWT expiry.

## Chat stream proxy

The browser calls `GET /api/chat/stream?question=...` on the Next.js server. The route reads the HttpOnly session cookie and forwards the question to the existing FastAPI `GET /api/v1/chat/stream?question=...` endpoint with an `Authorization: Bearer` header and `Accept: text/event-stream`. It returns the upstream response body stream directly, with no buffering or event transformation. FastAPI remains responsible for authentication, current role resolution, guardrails, retrieval, answer generation, and source selection.

The UI handles the existing `metadata`, `checking`, `processing`, `token`, `done`, and `error` events. `sources` is a list of objects (number, title, file name, department, section, date and passage); `lib/sources.mjs` reads them, and `tests/source-example.json` is checked by the API tests too. The exact no-information response is recognized as a distinct UI state. A guardrail refusal currently arrives as an SSE `error` event, consistent with the API stream contract.

## Admin audit summary

The admin page reads the existing `GET /api/v1/audit/summary` contract through a Next.js route handler. The handler forwards the HttpOnly cookie's bearer token and returns the upstream status and payload without inventing API parameters or changing the summary schema. The page presents aggregate totals and counts for role, user, action, and blocked reason, plus the last event timestamp; it does not display raw audit rows or prompts.

The page hides the navigation from non-admin users and redirects non-admin UI sessions back to chat. This is only a UI convenience: the FastAPI endpoint independently resolves the current database role and enforces admin access, and the frontend displays a 403 if the server denies access. The browser never receives the bearer token.

## Question URL logging note

The backend contract passes the question as a URL query parameter. Query strings can be recorded by reverse proxies, web server access logs, monitoring tools, and other infrastructure. Avoid entering highly sensitive information until logging/retention policies are understood; this frontend does not alter the backend contract.

## Current scope

Step 1 provides setup, login, and cookie session routes. Step 2 adds authenticated chat streaming and the chat UI. Step 3 adds the admin-only aggregate audit summary page and protected proxy.
