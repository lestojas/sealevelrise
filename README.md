# Sea Level Rise — Coastal Sea Level Map

A research project that visualizes and quantifies sea level rise along the
Philippine coastline. It combines an embedded Climate Central map with a
transparent, reproducible estimate of hydrologically-connected inundated land
area (in km²).

> This repository is scaffolding for the `coastal-sealevel-map` spec. Most
> modules are stubs at this stage — see `.kiro/specs/coastal-sealevel-map/`
> for the full requirements, design, and task list.

## Repository layout

```
sealevelrise/
├── estimation/    # Python: the research core + offline batch build
├── frontend/      # React + TypeScript + Vite: the static web app
├── data/          # Shared output: precomputed JSON the frontend reads
└── .kiro/         # Spec documents (requirements, design, tasks)
```

- **`estimation/`** — Pure Python functions that turn a digital elevation model
  (DEM) and a water level into an inundated-area estimate, plus the offline
  build that writes the precomputed JSON. Tested with `pytest` + `Hypothesis`.
- **`frontend/`** — A lightweight React app (built with Vite) that reads the
  precomputed JSON from `data/` and renders the map, charts, and panels. It is a
  fully static site (no server needed at request time).
- **`data/`** — The shared handoff point. The Python build writes
  `estimates.json`, `observations.json`, and `areas.json` here, and the frontend
  fetches them.

## Getting started

You need **Python 3.11+** and **Node.js 18+** installed.

### 1. Python estimation core

```bash
cd estimation
python -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -e ".[dev]"          # installs NumPy, rasterio, SciPy, pyproj, pytest, Hypothesis
pytest                            # run the tests
```

### 2. Frontend

```bash
cd frontend
npm install                       # installs React, Vite, Recharts, Vitest, fast-check, ...
npm run dev                       # start the local dev server
npm run build                     # produce the static bundle in frontend/dist
npm test                          # run the frontend tests
```

> If you are offline or `pip install` / `npm install` cannot reach the network,
> the configuration files (`pyproject.toml`, `package.json`, etc.) still fully
> describe the dependencies, so the setup is reproducible once you have a
> connection.

## Data sources & attribution

- **FABDEM** — bare-earth DEM, free for academic/non-commercial use (attribution required).
- **Copernicus GLO-30** — approved DEM fallback where FABDEM coverage is inadequate.
- **UHSLC / PSMSL** — open tide-gauge sea level records.
- **Climate Central Coastal Risk Screening Tool** — embedded map visualization.
- **IPCC AR6** — sea level rise scenario figures.

See the design document for how these fit together.
