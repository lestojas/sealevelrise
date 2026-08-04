# Offline estimates build: `estimates.json` + `series.json`

This note documents the **offline batch build** (Task 11) that turns the cached
FABDEM elevation clips and the real sea-level inputs into the finite, static
result set the fully-static frontend consumes. It is implemented in
`estimation/src/coastal_estimation/build.py` (entry point `build()`, console
script `coastal-build`).

## What the build produces

For **every** coastal area (20) × analysis year (2021, 2026, 2030, 2040, 2050) ×
scenario (low, intermediate, high) = **300 records**, the build computes a
hydrologically-connected `InundationEstimate` (in km², one decimal), a bathtub
baseline for comparison, an uncertainty range, and — the **headline result** —
the **newly-inundated land relative to the present-day baseline** (see
[Headline metric](#headline-metric-newly-inundated-land) below). It writes two
files into the shared `data/` directory:

- **`data/estimates.json`** — keyed `area_id → scenario_id → year →
  InundationEstimate`, each with its full reproducibility `inputs` record and a
  `status` (`ok` / `no_data` / `missing_input` / `invalid`). This is the
  estimate contract the frontend fetches.
- **`data/series.json`** — keyed `area_id → scenario_id → LandAreaSeries`, the
  five-year land-area series (observed-vs-projected flagged) the chart/table
  renders for the active area + scenario.

Re-generate both with:

```
cd estimation
python -m coastal_estimation.build        # or: coastal-build
python -m coastal_estimation.build --dry-run   # compute + report, don't write
```

The core build runs **fully offline** from the cached clips
(`estimation/dem_cache/clips/<area>_fabdem.tif`) and the cached sea-level inputs
(`data/tidal_datums.json`, `data/projections.json`). Only the *optional* AR6
confidence-interval fetch would touch the network, and it is **off by default**.

## How one estimate is computed

For each area the build prepares a reconciled DEM and two masks **once**, then
reuses them across every year/scenario:

1. **Load the FABDEM clip** and compute the per-pixel ground area in km². The
   clips are geographic (EPSG:4326, ~30 m / 1 arc-second), so a pixel's
   north-south side is a fixed `cellsize_lat_deg × 111320` m while its
   east-west side shrinks with latitude as `cellsize_lon_deg × 111320 ×
   cos(lat)`. We evaluate `cos` at the clip's center latitude; because each
   extent spans only ~0.4°, `cos(lat)` varies by <0.2% across the clip, so a
   single center-latitude pixel area is an accurate, documented approximation
   for the flat scalar the estimation core multiplies the flooded-cell count by.
   If a clip is missing it is re-acquired via `dem_acquire` (needs network).
2. **Reconcile to the MHHW datum** using the real per-area EOT20 offset
   (`real_datum_reconciliation`), so elevations become **meters above MHHW**
   (reconciled `0` == the MHHW line). Missing MHHW → a `missing_input` record.
3. **Masks.** `region_mask` = every valid (finite) DEM cell in the clip.
   `ocean_seed_mask` = cells on the raster **border** whose reconciled elevation
   is at/below MHHW (`≤ 0`). FABDEM ocean cells sit near 0 m (sea ≈ geoid), so
   after reconciliation the open sea is `≤ 0`; the below-MHHW cells on the clip
   edge mark where the sea enters the frame and seed the connectivity
   flood-fill. Only cells reachable from those seeds are counted, so
   disconnected inland pits are excluded (the connected refinement over bathtub).

### Water level per year/scenario (the key modeling step)

Because the DEM is already reconciled to MHHW, the water surface to compare
against is simply the **sea-level component**: a cell floods when
`reconciled_elevation < sea_level_component`. Equivalently, the absolute
`Year_Water_Level` is `MHHW_baseline + component` and MHHW stays the datum zero.
So the build passes `water_level = sea_level_component` into the estimation core
on the reconciled DEM.

- **Projection years (2030 / 2040 / 2050):** `sea_level_component` = the **real
  IPCC AR6 median regional RSLR** for the area/scenario/year (from
  `projections.json`, relative to 1995–2014). The AR6 regional value already
  includes vertical land motion, so it is used directly.
- **Observed years (2021 / 2026):** `sea_level_component = 0.0 m` — a
  **deliberate modeling choice** (see below).

The connected value is the primary result; a **bathtub** baseline is computed
from identical inputs for comparison (`bathtub_km2`). Uncertainty perturbs the
threshold by `DEM_RMSE + projection_CI` and re-runs the monotone connected
estimate, giving `low ≤ value ≤ high`.

## Headline metric: newly-inundated land

The research question is **"how much land does the rising sea newly cover?"**
The absolute connected `value_km2` counts *all* the permanently-submerged area
inside the map window — which includes the open sea (Manila Bay, Davao Gulf, …)
— so on its own it is large and confusing. The number that actually answers the
question is the **increase over the present-day baseline**, computed per
area/scenario/year and stored as `newly_inundated_km2`:

```
newly_inundated_km2 = connected_inundation(year)
                      − connected_inundation(present_baseline)
```

where `present_baseline` is the **present-day MHHW inundation** for the area —
the observed-year value with `sea_level_component = 0.0`. The build writes this
present-day figure to `baseline_km2` (on each estimate record and, once, on each
`LandAreaSeries`) so the frontend can show **"today"** for context. The frontend
headlines the delta; the absolute `value_km2` and `bathtub_km2` are kept for
transparency.

Key rules:

- **Observed years (2021, 2026)** ARE the baseline, so `newly_inundated_km2 = 0.0`
  by definition (and their `baseline_km2` is their own connected value).
- The delta is rounded to one decimal. Tiny **negative rounding noise** (within
  ±0.05 km², one rounding step of zero) is snapped to `0.0` — a rising sea
  cannot un-flood land. A **genuinely negative** delta is *kept* (not hidden) and
  logged as a warning, so a real anomaly surfaces rather than being masked.

### Delta uncertainty (`newly_inundated_uncertainty`)

The absolute value's uncertainty is dominated by the DEM vertical error
(~1.5 m RMSE), which over a flat delta floods or drains an enormous area (see
below). But that DEM error is **common-mode** between the year and the baseline:
both are computed from the *same* DEM, so it **largely cancels in the
difference**. We therefore compute the delta's `low`/`high` by perturbing **only
the projection** by its confidence interval (the AR6 `projection_ci`) and
differencing against the fixed present-day baseline — we deliberately do **not**
apply the DEM RMSE to the delta:

```
newly_low  = connected(year, WL − projection_ci) − connected(baseline)
newly_high = connected(year, WL + projection_ci) − connected(baseline)
```

**Known limitation.** The NASA passthru endpoint used to build
`projections.json` currently returns only the AR6 **median**, so
`projection_ci = 0` and the delta uncertainty **collapses to the point value**
(`low == value == high`). This is acceptable for now: the near-term projection
spread is small, and the endpoint currently serves only the median. If it starts
returning the 17th/83rd percentiles, running `coastal-build --fetch-projection-ci`
will populate a real delta range automatically.

## Observed-year modeling choice (2021 & 2026 = present-day MHHW)

The observed-year maps represent **present-day mean-higher-high-water (MHHW)
inundation** (`sea_level_component = 0`), not a year-specific observed sea
level. They are **scenario-independent** (identical value across low /
intermediate / high) and their `scenario_id` is `null`. Rationale:

- The 2021–2026 tide-gauge anomalies are **provisional, short-window, and
  artifact-prone** — `data/observations.json` shows large, physically
  implausible swings (e.g. Manila −127 mm, Currimao −176 mm over five years)
  that reflect gauge/datum artifacts, not real mean sea level.
- Even the *real* signal is unresolvable as a land-area difference here:
  five years of rise is a few centimetres, and even the 2030 projection is a
  couple of decimetres — **at or below the FABDEM ~1.5 m vertical RMSE**, so it
  cannot be resolved as a km² change on a 30 m grid.

The measured 2021→2026 change is therefore reported **separately** (it already
lives in `data/observations.json` and drives the ObservedChangePanel), **not**
as an inundation difference between the two observed-year maps.

## Resolution vs. signal (why the projected deltas are small)

Because the DEM vertical accuracy (~1.5 m RMSE) is an order of magnitude larger
than the near-term sea-level rise (decimetres), the **point estimates are far
more certain than the uncertainty range suggests**: the range is
**DEM-dominated**. For example, Manila (intermediate, 2050) has a connected
point estimate of ~844 km² but an uncertainty range of ~1.5–1066 km², because
perturbing the water level by ±1.5 m over Manila's very flat delta floods or
drains an enormous area. The meaningful, resolvable output is therefore the
**difference between an analysis year and the present-day baseline**, not the
absolute figure.

### Absolute value includes the open sea in the map window (by design)

`region_mask` includes **all** valid cells in the extent box (per the build
spec), and the extent boxes contain open water (Manila Bay, Davao Gulf, …).
Those sea cells are below MHHW and connected to the seeds, so they are part of
the counted area. The absolute number is thus "total permanently-submerged area
within the map window", and the **present-day observed-year value is the
baseline** against which later years are compared. The headline result is the
**increase over that baseline**.

## Uncertainty and the AR6 confidence interval

`projection_ci` uses `(p83 − p17) / 2` from the AR6 17th/83rd percentiles when
available. The NASA passthru endpoint used to build `projections.json` currently
returns **only the median** (`height_50`); it does not expose the percentile
fields, so `projection_ci = 0` and the **DEM RMSE dominates** the range. The
build is written so that, should the endpoint start serving `height_17` /
`height_83`, the real CI is picked up automatically (run
`coastal-build --fetch-projection-ci`); the raw responses are cached under
`estimation/cache/ar6/`.

## Representative results (intermediate scenario)

Absolute connected inundation (km², includes the open sea in the map window):

| Area | 2021 (base) | 2026 | 2030 | 2040 | 2050 |
|---|---|---|---|---|---|
| **Manila** | 840.7 | 840.7 | 842.4 | 843.1 | 844.2 |
| **Davao City** | 852.7 | 852.7 | 852.7 | 852.7 | 852.7 |

**Headline — newly-inundated land vs the present-day baseline** (km², the answer
to the research question). `baseline_km2` is the present-day connected figure the
delta is measured against:

| Area | baseline | 2021 | 2026 | 2030 | 2040 | 2050 |
|---|---|---|---|---|---|---|
| **Manila** | 840.7 | +0.0 | +0.0 | **+1.7** | **+2.4** | **+3.5** |
| **Davao City** | 852.7 | +0.0 | +0.0 | +0.0 | +0.0 | +0.0 |

Manila's increase over the present-day baseline (intermediate) is **+1.7 km² by
2030, +2.4 km² by 2040, and +3.5 km² by 2050** (low scenario: +3.4 km²; high
scenario: +3.9 km² by 2050). Davao City is essentially flat (+0.0 across every
year/scenario) because its coastline is steep, so a couple of decimetres of rise
floods no measurable new area at 30 m — and the observed years are +0.0
everywhere by definition (they ARE the baseline).

**Connected vs. bathtub (Manila, 2050, intermediate):** connected ≈ 844.2 km²
vs. bathtub ≈ 846.0 km² — the connectivity refinement removes ~1.8 km² of
below-water cells that have no surface path to the sea.

## Provenance & reproducibility

Every record carries an `inputs` block (DEM source/resolution/RMSE,
comparability, vertical datum, tidal datum, scenario, connectivity rule,
observed/projected flag, and the absolute `water_level_m`). Combined with the
cached clips and the versioned `tidal_datums.json` / `projections.json`, a rerun
of `coastal-build` reproduces `estimates.json` byte-for-byte. Data-source
attribution (FABDEM, Copernicus GLO-30, EOT20) is recorded in `NOTICES.md`; the
IPCC AR6 projection attribution is in `data/projections.json` (`_meta`) and
`docs/projections-data-source.md`.
