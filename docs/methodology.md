# Coastal Sea Level Map — Methodology Report

**Project:** Coastal Sea Level Map (Philippines)
**Repository:** github.com/lestojas/sealevelrise
**Live site:** https://lestojas.github.io/sealevelrise/
**Status:** Version 1 (v1), research prototype
**Document type:** Methodology & reproducibility report

---

## 1. Introduction and objective

Sea level rise (SLR) is one of the clearest long-term consequences of a warming
climate, and low-lying coastal communities in the Philippines are among the most
exposed in the world. Many public tools let a user *look* at a sea level map, but
far fewer explain, in a transparent and reproducible way, **how a specific number
of square kilometres of inundated land is actually calculated.**

That gap is the motivation for this project. The website lets a user choose a
Philippine coastal area, an analysis year, and a sea level rise scenario, and then
shows an **estimated land area covered by the sea** for that combination — together
with the reasoning, the data sources, and an uncertainty range behind the number.

**The central research contribution is not the map; it is the estimation method.**
The embedded Climate Central map is a supporting visual only. The authoritative,
citable output is a land-area figure computed by a documented pipeline over an open
elevation model, driven by credible relative sea level projections referenced to a
tidal datum, and reported with an uncertainty range.

### Research question

> *For selected Philippine coastal areas, how much land is estimated to be
> permanently inundated at mean higher-high water under observed present-day
> conditions and under IPCC AR6 sea level rise scenarios for 2030, 2040, and 2050 —
> and how confidently can that be stated given freely available data?*

---

## 2. Study areas

Twenty coastal areas were selected. The set prioritises **all seven coastal cities
of the Davao Region** (the project's home region) and adds **thirteen areas
nationwide** chosen for accessible sea level data and geographic spread.

### Davao Region (7)

| # | Area | Province | Associated tide gauge | Source type |
|---|------|----------|----------------------|-------------|
| 1 | Davao City | Davao del Sur | Davao | Local gauge |
| 2 | Digos City | Davao del Sur | Davao | Regional proxy |
| 3 | Panabo City | Davao del Norte | Davao | Regional proxy |
| 4 | Tagum City | Davao del Norte | Davao | Regional proxy |
| 5 | Island Garden City of Samal | Davao del Norte | Davao | Regional proxy |
| 6 | Mati City | Davao Oriental | Davao | Regional proxy |
| 7 | Malita | Davao Occidental | Davao | Regional proxy |

### Nationwide (13)

| # | Area | Province | Associated tide gauge | Source type |
|---|------|----------|----------------------|-------------|
| 8 | Manila | Metro Manila | Manila | Local gauge |
| 9 | San Fernando City | La Union | San Fernando | Local gauge |
| 10 | Currimao | Ilocos Norte | Currimao | Local gauge |
| 11 | Legazpi City | Albay | Legaspi | Local gauge |
| 12 | Puerto Princesa City | Palawan | Satellite altimetry | Fallback |
| 13 | Cebu City | Cebu | Cebu | Local/proxy |
| 14 | Tacloban City | Leyte | Legaspi / satellite | Proxy / fallback |
| 15 | Iloilo City | Iloilo | Iloilo | Local/proxy |
| 16 | Dumaguete City | Negros Oriental | Cebu | Regional proxy |
| 17 | Zamboanga City | Zamboanga del Sur | Zamboanga | Local/proxy |
| 18 | General Santos City | South Cotabato | Davao / satellite | Proxy / fallback |
| 19 | Surigao City | Surigao del Norte | Satellite altimetry | Fallback |
| 20 | Jolo | Sulu | Jolo | Local/proxy |

Each area records a centre coordinate and a bounding-box extent used to clip the
elevation model and to centre the map.

---

## 3. Analysis years and scenarios

### Analysis years

Five analysis years are supported: **2021, 2026, 2030, 2040, 2050**.

- **Observed years (2021, 2026)** represent recent/present conditions. Their water
  level is anchored to present-day mean higher-high water (see Section 5.2). This
  lets the site answer the question *"how has the sea already changed in the last
  five years?"* alongside the future projections.
- **Projection years (2030, 2040, 2050)** use projected relative sea level rise
  under the chosen scenario.

### Sea level rise scenarios (IPCC AR6)

Three scenarios from the IPCC Sixth Assessment Report (AR6) are offered. The
website shows the factual meaning of each so users understand what they represent.
(Warming is relative to 1850–1900; global mean SLR is relative to 1995–2014.)

| Scenario | IPCC pathway | Emissions storyline | Warming by 2100 | Global SLR by 2100 |
|----------|--------------|---------------------|-----------------|--------------------|
| **Low** | SSP1-2.6 | Strong cuts; CO2 net zero ~2075; kept likely below 2°C | ~1.8°C (1.3–2.4) | ~0.44 m (0.32–0.62) |
| **Intermediate** | SSP2-4.5 | Emissions near current levels to mid-century, then decline (not net zero by 2100) | ~2.7°C (2.1–3.5) | ~0.56 m (0.44–0.76) |
| **High** | SSP5-8.5 | Fossil-fuel-intensive; CO2 roughly doubles by ~2050 | ~4.4°C (3.3–5.7) | ~0.77 m (0.63–1.01) |

*Source: IPCC Sixth Assessment Report (AR6), Working Group I.*

---

## 4. Data sources

Every data source is **free and openly accessible**, which is a deliberate design
choice so the whole pipeline can be reproduced by other researchers without paid
licenses or logins.

| Data | Source | Purpose | Access / license |
|------|--------|---------|------------------|
| Elevation (primary) | **FABDEM** (Forest And Buildings removed Copernicus DEM), ~30 m bare-earth | The topographic basis for computing inundated cells | Free for academic/non-commercial use; attribution required |
| Elevation (fallback) | **Copernicus GLO-30** (surface model) | Documented fallback only where FABDEM coverage is inadequate | Open |
| Observed sea level | **UHSLC** tide gauges (ERDDAP API), cross-referenced with **PSMSL** | Recent observed sea level and rate for each area | Open API, no auth |
| SLR projections | **IPCC AR6** regional relative sea level projections (via NASA passthrough endpoint) | Projected relative SLR for 2030/2040/2050 by scenario | Open |
| Tidal datum | **EOT20** global tide model (via pyTMD) | Mean higher-high water (MHHW) baseline per area | Open |
| Map visualisation | **Climate Central** Coastal Risk Screening Tool | Supporting visual context only (not the authoritative number) | Embedded per their terms; attribution shown |

**Why FABDEM as the primary elevation model.** FABDEM is a *bare-earth* model
(building and tree heights already removed), which is more appropriate for
inundation than a surface model that would treat rooftops and canopy as ground. It
is also free and openly downloadable, unlike the CoastalDEM used by the Climate
Central map, which requires a license request. Using **one** elevation source
across all 20 areas preserves comparability between areas.

---

## 5. Methodology

The estimation core is a set of pure functions (no side effects) so it can be
tested rigorously and reproduced exactly. It runs **offline as a batch build**,
producing static data files that the website simply reads.

### 5.1 Vertical and tidal datums

Elevations and water levels must be measured against the same reference surface
before they can be compared. DEM elevations are referenced to a geoid/ellipsoid;
the water level is referenced to **Mean Higher-High Water (MHHW)** — the average of
the higher of the two daily high tides. The pipeline converts between these so the
DEM elevation and the water level are directly comparable. MHHW is computed from
the **EOT20** tide model as the mean of the daily higher-high waters over
2005–2023. (A documented simplifying assumption is that mean sea level is
approximately the geoid, i.e. mean dynamic topography ≈ 0.)

### 5.2 The Year Water Level model

For every area/year/scenario the pipeline computes a single scalar, the
**Year Water Level (WL)**:

```
Year_Water_Level = MHHW_baseline + sea_level_component
```

- **Observed years (2021, 2026):** the sea level component is set to the
  present-day level (0.0 relative to present MHHW). Rationale: over five years the
  real change is a few millimetres to centimetres — far below the elevation model's
  own vertical error — and raw tide-gauge differencing over such a short window is
  dominated by tidal and inter-annual artefacts. The observed *change* and *rate*
  are still reported separately (Section 8) from the tide-gauge record.
- **Projection years (2030, 2040, 2050):** the sea level component is the
  **relative sea level rise (RSLR)** = global SLR (median percentile) for that
  year/scenario **plus local vertical land motion** (subsidence/uplift). Using
  *relative* sea level captures local effects such as Manila's known subsidence.

The **same** WL scalar drives both the internal computation and the Climate Central
map configuration, so the visual and the number cannot contradict each other by
construction.

### 5.3 Inundation estimation: connected vs. bathtub

Two methods are implemented:

- **Bathtub (naive baseline):** every cell whose elevation is below WL is counted.
  This over-counts, because it includes inland low spots that have no path to the
  sea.
- **Hydrologically-connected (primary method):** a cell is counted only if it is
  below WL **and** connected — through a chain of other below-WL cells — to an
  open-sea "seed" cell. Implemented with seeded flood fill / connected-component
  labelling (`scipy.ndimage.label`).

By construction the connected result is always a subset of the bathtub result — a
property that is formally tested.

**Algorithm (simplified):**

```
below      = (dem < water_level) AND inside_region
if method == "bathtub":
    inundated = below
else:  # connected
    seeds       = below AND near(ocean_seed_cells)
    labels      = connected_components(below, 8-connectivity)
    inundated   = cells of `below` whose label touches a seed
area_km2 = count(inundated) * cell_area_km2
```

### 5.4 Headline metric: "newly-inundated land vs. today"

The raw inundated area includes water that is *already* sea today, which is
confusing for a reader. The website therefore headlines the **newly-inundated
area** — the additional land covered relative to the present-day baseline:

```
newly_inundated(year) = inundated_area(year) - inundated_area(present baseline)
```

This isolates the *change* attributable to future sea level rise.

### 5.5 Uncertainty range

Two dominant error sources are combined into a vertical tolerance and the
(monotonic) area function is re-run at WL ± tolerance:

```
tolerance = DEM_vertical_RMSE + projection_confidence_halfwidth
low  = area(WL - tolerance)
high = area(WL + tolerance)
```

For FABDEM the vertical RMSE is ~1.5 m. This produces an honest range that always
brackets the point estimate. As discussed in Section 8, this tolerance is large
relative to near-term SLR, which is itself an important finding.

### 5.6 Reproducibility record

Every estimate stores the inputs used to produce it: DEM source and resolution,
vertical RMSE, vertical datum, tidal datum, scenario, connectivity rule, whether
the year is observed or projected, and the exact water level. This makes each
number auditable and repeatable.

---

## 6. Implementation and architecture

- **Estimation core:** Python (NumPy, rasterio, SciPy, pyproj, pyTMD). Runs offline
  and writes static JSON. Exposed as command-line tools (`coastal-build`,
  `coastal-observations`, `coastal-acquire-dem`, `coastal-tidal-datums`,
  `coastal-projections`).
- **Precomputed data:** `areas.json`, `scenarios.json`, `estimates.json`,
  `series.json`, `observations.json`, `tidal_datums.json`, `projections.json`.
  The result space is finite (20 areas × 5 years × 3 scenarios), so precomputing is
  cheap and fully reproducible.
- **Frontend:** React + TypeScript + Vite, with Recharts for the land-area series
  chart. It reads the static JSON — there is **no server or API at request time**.
- **Delivery:** a fully static site deployed to **GitHub Pages** via a GitHub
  Actions workflow that builds the frontend and publishes it on every merge to the
  main branch.
- **Testing:** correctness is verified with **property-based testing**
  (Hypothesis in Python, fast-check in the frontend) plus example and integration
  tests. Ten formal correctness properties are checked — for example, *area is
  monotonic in water level*, *connected area never exceeds bathtub area*, *area is
  non-negative and bounded by the region area*, *the uncertainty range brackets the
  estimate*, and *the elevation-source provenance invariant holds for every record*.
  At the time of writing, 121 Python tests and 51 frontend tests pass.

---

## 7. Example results

Illustrative outputs from the current dataset (newly-inundated land vs. today, in
km², intermediate scenario):

| Area | 2030 | 2040 | 2050 |
|------|------|------|------|
| Manila | +1.7 | +2.4 | +3.5 |
| Panabo City | +0.3 | +0.3 | +0.3 |
| Davao City | 0.0 | 0.0 | 0.0 |
| Tagum City | 0.0 | 0.0 | 0.0 |

The water level *does* rise across years (e.g., for Davao City, low scenario, from
~0.72 m in 2021 to ~0.86 m by 2050), but for many areas this does not flip enough
30-metre cells to change the connected inundated area — which leads directly to the
limitations below.

---

## 8. Known limitations and findings

This section is deliberately candid; the limitations are themselves research
findings.

### 8.1 The SLR signal is often smaller than the data's resolution and error

The elevation model describes the land in **30-metre cells**, each accurate to
about **±1.5 metres** vertically. Near-term sea level rise between 2021 and 2050 is
only about **0.1–0.4 metres**, and the difference *between* scenarios by 2050 is a
few centimetres. Measuring a 10–40 cm change with a tool whose vertical error is
1.5 m and whose pixels are 30 m wide means the change frequently rounds to zero, and
low/intermediate/high scenarios look almost identical for many areas.

**This is a legitimate finding:** *freely available global DEMs are currently too
coarse and too uncertain to resolve near-term, municipal-scale differences between
SLR scenarios in many locations.* Where the coastline is very flat and low
(e.g., parts of Manila), a signal does emerge; where it is steeper, it does not.

### 8.2 The uncertainty range is wide because the DEM error dominates

Because the ±1.5 m vertical error is large relative to the SLR signal, the reported
uncertainty band is wide — often wider than the signal itself. This is honest, but
it limits how strong a claim can be made from the point estimate alone.

### 8.3 The embedded Climate Central map may not display

The map is embedded via a best-effort URL that is not officially documented, and
Climate Central restricts cross-site framing. As a result the map can fail to load.
A separate bugfix (documented in `.kiro/specs/climate-central-map-embed/`) proposes
switching to Climate Central's official embeddable widget, with a graceful fallback
for small municipalities the widget does not recognise by name. The map is a visual
aid only; the estimates and charts are unaffected.

### 8.4 Other documented assumptions

- Observed years are anchored to present-day MHHW rather than differenced from
  short tide-gauge windows (Section 5.2).
- Mean sea level is approximated as the geoid (mean dynamic topography ≈ 0).
- Several small municipalities rely on a regional-proxy or satellite-altimetry
  source for observed change, flagged as reduced accuracy.

### 8.5 Directions to strengthen the signal

- Use higher-resolution elevation (LiDAR where available for PH areas, or licensed
  CoastalDEM) to resolve smaller changes.
- Adopt a sub-pixel / fractional-flooding method so partial inundation of a 30 m
  cell is counted, producing smoother, non-zero differences.
- Present the water-level rise (which does differ by year/scenario) alongside the
  land-area figure, and foreground the resolution limitation as a result.

---

## 9. Current status and future work

**Completed:** full specification; estimation core with property tests; real data
acquisition for elevation, tide gauges, IPCC AR6 projections, and tidal datums; the
offline build producing all estimates; the full static website; and public
deployment to GitHub Pages.

**Planned / optional:** the Climate Central map embed bugfix; a formal validation
write-up comparing estimates against an independent reference; a LiDAR comparison
layer; and a UI toggle between the bathtub and connected methods.

---

## 10. Data and code availability

- **Source code and data:** github.com/lestojas/sealevelrise
- **Live website:** https://lestojas.github.io/sealevelrise/
- **Specification:** `.kiro/specs/coastal-sealevel-map/` (requirements, design, tasks)

All input data sources are open; all computed outputs are versioned in the
repository as JSON; and all correctness properties are encoded as automated tests.

---

## 11. References

1. IPCC, 2021. *Climate Change 2021: The Physical Science Basis* (Sixth Assessment
   Report, Working Group I). Intergovernmental Panel on Climate Change.
2. Hawker, L., Uhe, P., Paulo, L., et al., 2022. *A 30 m global map of elevation
   with forests and buildings removed (FABDEM).* Environmental Research Letters.
3. University of Hawaii Sea Level Center (UHSLC) tide-gauge data, ERDDAP service.
4. Permanent Service for Mean Sea Level (PSMSL).
5. Hart-Davis, M., et al., 2021. *EOT20: a global ocean tide model.* Earth System
   Science Data.
6. Climate Central. *Coastal Risk Screening Tool.* coastal.climatecentral.org.

*Content synthesising external sources was rephrased for compliance with licensing
restrictions.*
