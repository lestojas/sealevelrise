# estimation — Python research core + offline build

This package contains the **research core** of the project: pure functions that
turn a digital elevation model (DEM) and a water level into a reproducible
inundated-area estimate, plus the **offline batch build** that precomputes the
static JSON the frontend reads.

Nothing here runs at request time. The build is run once (offline) to regenerate
`../data/*.json`.

## Install

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

This installs the runtime dependencies (NumPy, rasterio, SciPy, pyproj) and the
dev tools (pytest, Hypothesis).

## Run the tests

```bash
pytest
```

Property-based tests use Hypothesis and run at least 100 examples each (see
`tests/conftest.py`).

## Package layout (`src/coastal_estimation/`)

| Module | Purpose | Introduced by task |
|--------|---------|--------------------|
| `models.py` | Dataclasses mirroring the design (CoastalArea, InundationEstimate, ...). | Task 2 |
| `water_level.py` | `compute_year_water_level` — the single shared water level. | Task 4 |
| `inundation.py` | `estimate_inundation` + `bathtub_area` — the core flood-fill. | Task 5 |
| `uncertainty.py` | `compute_uncertainty` — low/high bounds. | Task 6 |
| `observed.py` | `observed_change` — recent observed sea level change. | Task 7 |
| `dem.py` | DEM acquisition, coverage check, datum reconciliation, provenance gate. | Task 9 |
| `build.py` | Offline batch build orchestrator; writes `../data/*.json`. | Task 11 |

The modules are currently lightweight stubs; each is filled in by its task.
