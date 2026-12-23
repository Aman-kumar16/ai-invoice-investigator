# Invoice Investigator web client

React, TypeScript, Vite and Tailwind CSS. Use Node.js 24 and run `npm ci` in this directory.

- `npm run dev` starts the development server on port 5173. The server proxies `/api` to `http://127.0.0.1:8000`. Set `API_TARGET` on the server for another local backend address. Keep credentials outside the web client.
- `npm run api:types` regenerates the TypeScript models from a running FastAPI server on localhost port 8000. Commit the generated file alongside contract changes.
- Run `npm run format:check`, `npm run lint`, `npm test` and `npm run build` before submitting changes.
- Run `npx playwright install chromium` then `npm run test:e2e` to test the upload and details flow against mocked responses. An installed Edge browser can be used instead by setting `BROWSER_CHANNEL=msedge`.

The client waits for the initial register request to establish a browser session before enabling submissions. Refreshes run more frequently while processing is underway. The server enforces file eligibility and session ownership. The two samples share a single invoice. Their procurement evidence differs for later investigation milestones.
