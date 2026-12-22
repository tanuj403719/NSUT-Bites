# NSUT Bites — frontend

React 19 + TypeScript + Vite + Tailwind v4. Design docs: `design_system.md`, `frontend_plan.md`, `frontend_architecture.md`.

## Run (development)

1. Start the backend first (from `../backend`), for example the live-mode server on port 8001.
2. In this folder:
   - `npm install` (only the first time);
   - `npm run dev`;
   - open http://localhost:5173.
   - The dev server forwards `/api` to `NSUT_API_TARGET` (default `http://localhost:8001`). To use the mock-mode backend instead, put `NSUT_API_TARGET=http://localhost:8000` in a `.env.local`.
   - Settings are described in `.env.example`. Nothing there is secret.

## Checks

- `npm run typecheck` — TypeScript
- `npm run lint` — ESLint
- `npm test` — Vitest unit tests
- `npm run build` — production build into `dist/`
- `node scripts/shot.mjs <outDir> <path> 360,390,768,1024,1440 [sessionFile]` — screenshots in the installed Google Chrome
- `APP_URL=… node scripts/e2e.mjs <outDir> <stateJson>` — end-to-end journeys. Run them against a THROWAWAY test backend only: they register fictional students and need an operator account.
