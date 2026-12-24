# Frontend

A Next.js App Router frontend for the role-aware RAG API. All browser authentication requests go through Next.js route handlers; the FastAPI service is not called directly by browser JavaScript.

## Local setup

1. Install Node.js 20 or later.
2. From the repository root, enter the frontend directory:
   `cd frontend`
3. Install dependencies:
   `npm install`
4. Copy `.env.example` to `.env.local` and set `RAG_API_BASE_URL` to the FastAPI server origin.
5. Start the frontend:
   `npm run dev`

The FastAPI service should be available at `http://127.0.0.1:8000` unless configured otherwise.

## Login/session contract

The login route forwards credentials to `POST /api/v1/auth/login`. On success, it stores the returned bearer token, username, and role in an HttpOnly, SameSite=Lax cookie. The browser receives only username and role; client-side JavaScript cannot read the token cookie. Logout clears the cookie. The session endpoint reports the stored login identity for UI use; it does not introduce a new FastAPI endpoint or independently validate token expiry.

Set `AUTH_COOKIE_SECURE=true` when serving the frontend over HTTPS. The cookie currently has a one-hour max age; align this with the API's JWT expiry before deployment.

## Current scope

Step 1 provides frontend scaffolding, login, cookie-based session display API, logout, and frontend CI. Chat streaming and protected API proxying are added in the next step.
