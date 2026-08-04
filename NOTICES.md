# Data Source Notices and Attribution

This project computes coastal inundation estimates over a Digital Elevation Model (DEM). The elevation data sources below require attribution; please retain this file in redistributions.

## Primary_DEM - FABDEM

- **Dataset:** FABDEM (Forest And Buildings removed Copernicus DEM)
- **Version:** v1.2
- **Resolution:** ~30 m (1 arc-second)
- **Vertical accuracy recorded:** ~1.5 m RMSE
- **Licence:** CC BY-NC-SA 4.0 (free for academic / non-commercial use; attribution required)
- **Source host:** University of Bristol data repository (https://data.bris.ac.uk/data/dataset/25wfy0f9ukoge2gs7a5mqpq2j7)

**Attribution:**

> FABDEM (Forest And Buildings removed Copernicus DEM) v1.2, Hawker, L., Uhe, P., Paulo, L., Sosa, J., Savage, J., Sampson, C., Neal, J. (2022). A 30 m global map of elevation with forests and buildings removed. Environmental Research Letters, 17, 024016. Distributed by the University of Bristol under the CC BY-NC-SA 4.0 licence (academic/non-commercial; attribution required).

## DEM_Fallback - Copernicus GLO-30

- **Dataset:** Copernicus DEM GLO-30 (global 30 m surface model)
- **Use:** documented fallback, used ONLY where FABDEM does not cover an area and an explicit approval is recorded (reduced comparability).
- **Access:** AWS Open Data registry bucket `copernicus-dem-30m` (no authentication).
- **Attribution:** Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2010-2014, provided under COPERNICUS by the European Union and ESA; all rights reserved.

## This build

- Areas using FABDEM (primary): **20**
- Areas using GLO-30 (approved fallback): **0**

Per-area DEM provenance is recorded in `data/areas.json` (`dem_provenance`) and a machine-readable acquisition report is written to `estimation/dem_cache/dem_acquisition_report.json`.

### Vertical datum note (MHHW from EOT20)

DEM elevations (EGM2008 geoid) and the Year_Water_Level (MHHW tidal datum) are reconciled to a common vertical datum before comparison (see `coastal_estimation.dem.reconcile_elevation`). The per-area geoid->MHHW offset is now a **real** value: MHHW-above-MSL computed from the open **EOT20** ocean-tide model (SEANOE doi:10.17882/79489, CC-BY-4.0) via pyTMD, plus a mean-dynamic-topography (MDT) term that defaults to 0 m under the documented assumption MSL == geoid. See the dedicated section below and `docs/tidal-datum-source.md`.


## Projected sea level — IPCC AR6 regional relative sea-level projections

The projected sea-level component of the `Year_Water_Level` for the projection
years (2030, 2040, 2050) uses **real IPCC AR6 regional _relative_ sea-level
projections** (median / 50th percentile), not placeholder values.

- **Dataset:** IPCC AR6 Sea Level Projections (Garner, G. G., et al., 2021), version 20210809.
- **DOI:** [10.5281/zenodo.5914709](https://doi.org/10.5281/zenodo.5914709) (CC-BY-4.0).
- **Accessed via (open, no login):** NASA Sea Level Change portal — IPCC AR6 Sea Level Projection Tool
  (`https://sealevel.nasa.gov/ipcc-ar6-sea-level-projection-tool`), point endpoint
  `https://sealevel.nasa.gov/projection-passthru`.
- **Variable used:** `process=total`, `confidence=medium`, quantile `0.5` (median),
  which is the AR6 total **regional relative** sea-level change. This value
  **already incorporates vertical land motion** (the AR6 background term), so it
  is used directly as the RSLR component — no separate VLM is added on top.
- **Baseline:** relative to the AR6 **1995–2014** period. **Units:** meters.
- **Scenario mapping:** low → SSP1-2.6 (`ssp126`), intermediate → SSP2-4.5 (`ssp245`),
  high → SSP5-8.5 (`ssp585`).
- **Sampling:** the tool serves a 1° grid; each area is sampled from the nearest
  whole-degree ocean cell to its center, with the sampled cell and its distance
  (km) recorded per value in `data/projections.json`.
- Regenerate with: `python -m coastal_estimation.projections` (or `coastal-projections`).
  Raw responses are cached under `estimation/cache/ar6/` (gitignored).

**Required acknowledgement (per the dataset licence):** cite IPCC AR6 WG1
Chapter 9, the FACTS model-description paper (Kopp et al., 2023,
doi:10.5194/gmd-16-7461-2023), and the dataset version above; and acknowledge
the projection authors and the NASA Sea Level Change Team for developing and
hosting the IPCC AR6 Sea Level Projection Tool.

### KNOWN LIMITATION — local anthropogenic subsidence

AR6 regional projections capture broad-scale background land motion but can
**underestimate strong, highly-localized anthropogenic subsidence** — most
notably groundwater-extraction subsidence in **Metro Manila**, measured locally
at several cm/yr, well above the AR6 background term. For such areas the relative
rise reported here may be **conservative (too low)**. The real AR6 values are
recorded unmodified; this caveat is also noted in code comments in
`coastal_estimation.projections` and in `docs/projections-data-source.md`.

> Note: this file is regenerated by `coastal_estimation.dem_acquire` (DEM
> provenance refresh). The authoritative, durable record of the projections data
> source and its limitation lives in `docs/projections-data-source.md`.



## Tidal datum (MHHW) — EOT20 ocean-tide model

The **MHHW (Mean Higher High Water)** tidal-datum baseline of the
`Year_Water_Level` uses **real per-area values** computed from an open,
no-sign-up global ocean-tide model, replacing the earlier provisional 0.0-m
placeholder.

- **Model:** **EOT20** — global Empirical Ocean Tide model (17 constituents,
  0.125° grid), Hart-Davis et al. (2021).
- **Version:** EOT20 (2021 release).
- **DOI / archive:** [10.17882/79489](https://doi.org/10.17882/79489), hosted
  openly on **SEANOE** (direct download, **no registration**).
- **Licence:** **CC-BY-4.0**.
- **Predictor:** **pyTMD** (open source) turns the EOT20 harmonic constituents
  into a tide-height time series.
- **Method:** MHHW = **mean of the daily higher-high waters**, from an **hourly**
  prediction over a full **19-year lunar nodal cycle (2005–2023)** at the
  **nearest valid EOT20 ocean node** to each area center (node + distance
  recorded per area).
- **Datum units:** EOT20's zero is **mean sea level (MSL)**, so `mhhw_above_msl_m`
  is meters above MSL.

**Reference (please cite):**

> Hart-Davis, M. G., Piccioni, G., Dettmering, D., Schwatke, C., Passaro, M.,
> Seitz, F. (2021). EOT20: a global ocean tide model from multi-mission
> satellite altimetry. Earth System Science Data, 13, 3869–3884.
> doi:10.5194/essd-13-3869-2021. Data: SEANOE, doi:10.17882/79489 (CC-BY-4.0).

### Datum assumption and known limitation (MSL vs geoid)

FABDEM is referenced to the EGM2008 geoid; the water level to MHHW. The offset
we need is `MHHW_above_geoid = MHHW_above_MSL + MDT` (MDT = mean dynamic
topography = MSL above the geoid). Computing MDT rigorously is out of scope, so
we **assume MSL == geoid (MDT ≈ 0 m)**. The true MDT around the Philippines is
on the order of a **few tens of centimetres**, so the *absolute* geoid↔MHHW tie
carries an error of that order. This is a **documented limitation**; the MDT term
is injectable (CLI `--mdt`, default 0) so a better value can be supplied without
code changes. Details and per-area values live in
`data/tidal_datums.json` and `docs/tidal-datum-source.md`.

### Per-area MHHW-above-MSL (this build; MDT assumption 0.0 m)

| Area | MHHW above MSL (cm) | Sample node (lat, lon) | Dist (km) |
|---|---|---|---|
| Davao City | 71.9 | 7.0, 125.625 | 8.0 |
| Digos City | 72.2 | 6.75, 125.5 | 16.6 |
| Panabo City | 72.4 | 7.25, 125.75 | 10.2 |
| Tagum City | 72.4 | 7.25, 125.75 | 23.2 |
| Island Garden City of Samal | 71.9 | 7.0, 125.625 | 14.6 |
| Mati City | 68.7 | 6.875, 126.25 | 9.0 |
| Malita | 72.5 | 6.5, 125.625 | 10.1 |
| Manila | 52.5 | 14.625, 120.875 | 10.4 |
| San Fernando City, La Union | 37.5 | 16.625, 120.25 | 7.5 |
| Currimao | 32.8 | 18.125, 120.5 | 11.7 |
| Legazpi City | 64.8 | 13.375, 123.75 | 26.2 |
| Puerto Princesa City | 66.8 | 9.625, 118.75 | 12.8 |
| Cebu City | 76.0 | 10.25, 123.875 | 8.3 |
| Tacloban City | 48.9 | 11.25, 125.125 | 13.7 |
| Iloilo City | 78.3 | 10.75, 122.625 | 8.2 |
| Dumaguete City | 68.1 | 9.25, 123.375 | 9.8 |
| Zamboanga City | 71.7 | 6.875, 122.125 | 7.1 |
| General Santos City | 83.5 | 6.0, 125.25 | 15.1 |
| Surigao City | 59.9 | 9.875, 125.5 | 9.5 |
| Jolo | 46.7 | 6.125, 121.0 | 8.3 |

Regenerate with `python -m coastal_estimation.tidal_datum` (or
`coastal-tidal-datums`). The ~2 GB EOT20 grids are cached under
`estimation/tide_cache/` (gitignored); only the computed
`data/tidal_datums.json` is committed.

> Note: `NOTICES.md` is regenerated by `coastal_estimation.dem_acquire` (DEM
> provenance refresh), which now emits a matching MHHW/EOT20 vertical-datum
> note. The authoritative, durable record of the tidal-datum source, method, and
> the MSL≈geoid assumption lives in `docs/tidal-datum-source.md`.



## Inundation estimates build (`data/estimates.json`, `data/series.json`)

The static `data/estimates.json` (300 records: 20 areas × 5 years × 3
scenarios) and `data/series.json` (per-area five-year land-area series) are
precomputed offline by `coastal_estimation.build` (`coastal-build`) from the
cached FABDEM clips and the real sea-level inputs above (EOT20 MHHW + IPCC AR6
RSLR). Two modeling choices are documented in full in
`docs/estimates-build.md`:

- **Observed years (2021, 2026)** use a sea-level component of **0.0 m** — the
  observed-year maps represent **present-day MHHW inundation** and are
  scenario-independent (`scenario_id: null`). The measured 2021→2026 change is
  reported separately in `data/observations.json`, not as an inundation
  difference, because it is provisional/short-window and, like the near-term
  projections, sits at or below the FABDEM ~1.5 m vertical accuracy.
- **Uncertainty is DEM-dominated.** The FABDEM ~1.5 m RMSE far exceeds the
  decimetre-scale sea-level rise, so the resolvable output is the **difference
  from the present-day baseline**, not the absolute km² (which includes open sea
  within each map window by design). The AR6 confidence-interval term is 0 while
  the NASA passthru endpoint exposes only the median (`height_50`).

Regenerate with `python -m coastal_estimation.build` (fully offline from the
cached clips).
