# AI Invoice Investigator web client

Use Node.js 24 and run `npm ci` in this directory. The client uses React, TypeScript, Vite, and a shared stylesheet for the forest-green workbench. It reaches the Version 1 (V1) application programming interface (API) through a same-origin proxy.

- `npm run dev` starts the client on port 5173 and proxies `/api` to `http://127.0.0.1:8001`. Set `API_TARGET` on the Vite server to use a different local API.
- `npm run api:types` generates TypeScript types from the V1 OpenAPI schema on port 8001. Commit the generated file with relevant API changes.
- `npm run format:check`, `npm run lint`, `npm test`, and `npm run build` exercise the frontend checks.
- Run `npx playwright install chromium` and `npm run test:e2e` to verify workflows against controlled HTTP responses. Use `BROWSER_CHANNEL=msedge` to run with an installed Microsoft Edge browser.

## Verify the seeded V1 stack in a browser

From `backend/`, run the browser fixture with `TEST_DATABASE_URL` set to a disposable PostgreSQL instance. The fixture creates a temporary schema, seeds procurement, uses the 11 local Portable Document Format (PDF) files, and supplies controlled extraction and Gemini responses. FastAPI, validation, investigation retrieval, job processing, review policy, sessions, and audit events run normally.

```sh
uv run python -m tests.integration.browser_v1
```

In another terminal, from `frontend/`, run:

```sh
V1_BROWSER_CHECK=1 API_TARGET=http://127.0.0.1:8017 npm run test:e2e
```

Set `V1_SCREENSHOT_DIR=../docs/screenshots/v1` to regenerate the [verification screenshots](../docs/screenshots/v1). The browser fixture checks the frontend and backend integration with controlled external responses. Live Supabase Storage and Gemini verification is a separate exercise that uses the server configuration in the [runbook](../docs/V1_DATABASE_RUNBOOK.md).
