# Deployment

## Free live demo: API on Render, website on Vercel

**1. API on Render**

1. Render > **New** > **Blueprint**, and choose this repository. Render reads `render.yaml`.
2. Enter your `GROQ_API_KEY`. The other values are set for you.
3. Wait for the build (about 10 minutes the first time) and copy the address, for example `https://knowledge-desk-api.onrender.com`.
4. Open `<address>/health/ready`. You should see `"status":"ready"`.

**2. Website on Vercel**

1. Vercel > **Add New** > **Project**, and choose this repository.
2. Set **Root Directory** to `frontend`.
3. Add two environment variables:

| Name | Value |
|---|---|
| `RAG_API_BASE_URL` | the Render address, without `/` at the end |
| `NEXT_PUBLIC_DEMO_MODE` | `true` |

4. Deploy, open the website and choose a demo account.

**Good to know**

- The free Render server sleeps after 15 minutes without visitors. The first sign-in then takes about a minute.
- Its disk is temporary: users and the audit log start new after each restart. That is fine for a demo.
- Uploads are deleted after one hour, because everybody can sign in. Delete a bad one earlier with the Admin account.
- Everybody can use the demo accounts, so never put real documents into a public demo.
- If Render reports too little memory, set `USE_RERANKER=false`. More about memory and failures: [docs/OPERATIONS.md](docs/OPERATIONS.md).

## Docker on your own computer or server

Create a `.env` file:

```
APP_ENV=production
GROQ_API_KEY=...
JWT_SECRET_KEY=...            # python -c "import secrets; print(secrets.token_urlsafe(48))"
AUTH_COOKIE_SECURE=false      # true when the website runs with HTTPS
```

```bash
docker compose up --build --detach
docker compose exec api python -m app.auth.bootstrap_admin   # creates an account: admin, employee or department owner
```

Open http://localhost:3000. Only the website is reachable from outside; the API stays inside the Docker network. On a public server, put a web server with HTTPS in front (for example Caddy) and set `AUTH_COOKIE_SECURE=true`.

For a quick look with the demo accounts, use `APP_ENV=development` instead.

## Change the documents

Put the files (`.md`, `.csv`, `.pdf`, `.docx`) into `resources/data/<role>/` and rebuild with `docker compose up --build --detach`. Without Docker: `python -m app.ingestion.ingest`.

## Before real company use

- Connect the company login with MFA. Today `bootstrap_admin` creates each account by hand.
- Uploads are saved in the database (`DATABASE_URL`). Back it up.
- Use PostgreSQL (`DATABASE_URL`) and shared storage for limits if you run more than one API process.
- Questions and passages go to Groq, and to LangSmith if tracing is on. Check your data protection rules first.
