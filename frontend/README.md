# Website

The Next.js website of Knowledge Desk. How to start it: see the [main README](../README.md).

- The browser talks only to this website. Its server routes (`app/api`) call the API and add the token.
- The token is in an HttpOnly cookie, so browser code cannot read it. `lib/session.js` is the only file that touches it.
- Questions are sent as POST. In a web address they would be saved in server logs.
- The chat is kept in `sessionStorage`, only for this browser tab, and removed at sign-out.
- `tests/source-example.json` is checked by the website tests and the API tests, so both sides agree on the format.

| Command | What it does |
|---|---|
| `npm run dev` | Start for development |
| `npm test` | Tests |
| `npm run lint` | Code check |
| `npm run build` | Production build |
