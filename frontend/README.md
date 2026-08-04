# frontend — React + TypeScript + Vite

The static web app. It reads the precomputed JSON from the shared `../data`
directory and renders the map, charts, and panels. There is no server at
request time — `npm run build` produces a fully static bundle in `dist/`.

## Install & run

```bash
npm install
npm run dev       # local dev server (serves ../data/*.json under /data)
npm run build     # static bundle -> dist/ (also copies ../data/*.json to dist/data)
npm run preview   # preview the production build
npm test          # run the Vitest test suite
```

## Tooling

- **Vite + React + TypeScript** — fast dev server and typed components.
- **Recharts** — charts for the land-area series.
- **Vitest + Testing Library** — component/unit tests (jsdom environment).
- **fast-check** — property-based tests for UI logic.

## How the data is wired

`src/data.ts` fetches JSON from the relative `data/` path. During development,
a small plugin in `vite.config.ts` serves those files from `../data`; during
the build, the same plugin copies them into `dist/data` so the deployed site is
self-contained (works on static hosts like GitHub Pages).

The `data/*.json` files are produced by the Python offline build (see
`../estimation`) in a later task; until then the app renders a placeholder.
