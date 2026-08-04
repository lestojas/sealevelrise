# Design Document

## Overview

The Coastal Sea Level Map is a research-oriented web application that helps users visualize and quantify sea level rise impacts along the Philippine coastline. It combines two things:

1. **A supporting visualization** — the Climate Central Coastal Risk Screening Tool *Water Level* map layer, embedded and configured to a single documented parameter set.
2. **The primary research contribution** — a transparent, reproducible **Estimation_Method** that computes hydrologically-connected inundated land area (in km²) over a documented DEM, driven by the same water level that drives the map, and reported with an uncertainty range.

The user selects a **Coastal_Area** (one of 20 fixed Philippine cities/provinces, including all 7 Davao Region coastal cities), an **Analysis_Year** (2021, 2026, 2030, 2040, 2050), and an **SLR_Scenario**. For that selection the system shows the configured Climate Central map, the per-year inundation estimate with its uncertainty range, a land-area series across all five years (table + chart), and the recent observed sea level change (2021–2026) for the area's associated tide gauge.

The central design principle is **consistency through a single water level**: for a given `(Coastal_Area, Analysis_Year, SLR_Scenario)`, the system computes exactly one `Year_Water_Level` value. That same value is used to (a) configure the Climate Central Water Level layer and (b) drive the internal DEM inundation computation, so the visualization and the quantitative estimate can never diverge.

### Design Goals

- **Reproducibility first.** Every estimate records its inputs (DEM source, resolution, datum, tidal datum, scenario, connectivity rule, observed/projected flag) so results are defensible and repeatable.
- **Separation of the research core from the UI.** The estimation method is a set of pure functions over rasters and scalars, independently testable (property-based testing), independent of the web layer.
- **Pragmatic, lightweight stack** appropriate for a research project on a fresh repository — no heavyweight infrastructure, minimal moving parts, offline-precomputable.

### Research Context Summary

Key findings from the requirements and the referenced sources that inform this design:

- **Climate Central Coastal Risk Screening Tool** (coastal.climatecentral.org) exposes an embeddable Water Level map with configurable elevation dataset (CoastalDEM), water-level composition, projection percentile, and emissions scenario. It is used here purely as a visualization layer, not as the source of the quantitative estimate. CoastalDEM remains **only** the Embedded_Map's visualization dataset (Req 2.1); the FABDEM-based numeric estimate — not the map — is the authoritative, reproducible result.
- **FABDEM** (Forest And Buildings removed Copernicus DEM) is adopted as the **single computational Primary_DEM used consistently across all 20 areas** (Req 12.1). It is a ~30 m **bare-earth** DEM derived from the Copernicus GLO-30 surface model with building and vegetation heights removed, and it is **free for academic/non-commercial use and openly downloadable** (no paid license). Two considerations drive this choice: (1) **access/cost** — FABDEM is freely downloadable, whereas raw CoastalDEM requires a license request, so a FABDEM-based pipeline is fully reproducible by other researchers; and (2) **accuracy** — FABDEM's bare-earth correction (buildings and vegetation removed) improves inundation accuracy relative to a raw surface model, which would otherwise treat rooftops and tree canopy as ground. Using FABDEM uniformly preserves *cross-area comparability* of estimates; mixing DEM sources/resolutions between areas would undermine that comparability.
- **Map (CoastalDEM) and computation (FABDEM) intentionally use different elevation sources.** The Embedded_Map is an approximate visualization on CoastalDEM, while the numeric Inundation_Estimate is computed on FABDEM. Consistency between the two is maintained through the shared `Year_Water_Level` that drives both (Req 2.3, 6.2), **not** through a shared DEM. Minor visual-vs-numeric differences between the on-screen map extent and the computed estimate are therefore expected and are documented (Req 12 note).
- **Philippine IfSAR/LiDAR** (e.g., the DREAM/Phil-LiDAR national program) provides high-resolution (often ~5 m or finer) coverage for many populated coastal areas. In this design it is **not** used as the primary basis for the cross-area comparison; instead it is offered only as a *separate, clearly-labeled higher-accuracy comparison/sensitivity layer* for individual areas (Req 12.6), and never replaces the Primary_DEM in the comparison.
- A named **DEM_Fallback** — **Copernicus GLO-30** (the surface model from which FABDEM is derived) — is used for a specific area *only* where FABDEM does not adequately cover it, and only after explicit researcher approval; such areas are marked as reduced-comparability (Req 12.3–12.5). Because GLO-30 is a *surface* model (buildings/vegetation not removed) it is less accurate for bare-earth inundation than FABDEM, reinforcing that it is a fallback of last resort.
- **Sea level rise scenario information** shown to users is factual and cited to the **IPCC Sixth Assessment Report (AR6)**: the three scenarios are the SSP pathways SSP1-2.6 (low), SSP2-4.5 (intermediate), and SSP5-8.5 (high), each with a documented emissions storyline, approximate global warming by 2100, and approximate global mean sea level rise by 2100 (Req 11).
- **UHSLC** (University of Hawaii Sea Level Center) publishes tide-gauge records via an **open ERDDAP API**, cross-referenced with **PSMSL** for long-term consistency. Tide gauges measure *relative* sea level (already including local land subsidence), which is the accuracy-relevant quantity for coastal inundation.
- **Hydrologically-connected inundation** (seeded flood-fill from ocean cells) is the accepted refinement over the naive "bathtub" model, which over-counts by including disconnected low-lying depressions.

## Architecture

### Recommended Technology Stack

Chosen to be approachable and low-overhead for a research project:

| Concern | Recommendation | Rationale |
|---|---|---|
| Frontend framework | **React + TypeScript + Vite** | Fast dev loop, typed data models, large ecosystem, static-hostable build. |
| Map embedding | **Climate Central iframe embed** (Water Level tool URL with query parameters) wrapped in a React component | No API key or tile hosting needed; matches "embed and configure" requirement; attribution preserved. |
| Charts | **Recharts** (or Chart.js) | Simple declarative charts for the Land_Area_Series. |
| Computational DEM (Primary_DEM) | **FABDEM** (~30 m bare-earth; free for academic/non-commercial, openly downloadable) with **Copernicus GLO-30** as the approved DEM_Fallback | FABDEM is free and downloadable (unlike raw CoastalDEM, which needs a license request), keeping the whole pipeline reproducible; its bare-earth correction (buildings/vegetation removed) improves inundation accuracy over a surface model. GLO-30 (the surface model FABDEM derives from) is the documented fallback only where FABDEM coverage is inadequate. CoastalDEM is used **only** by the Embedded_Map for visualization, not for computation. |
| Estimation core | **Python 3.11+** with **NumPy**, **rasterio**, **SciPy** (`scipy.ndimage.label`), **pyproj** | Standard, well-tested geospatial + array stack; connected-components built in; pure functions are easy to property-test. |
| Estimate delivery | **Precomputed static JSON**, served as static files (no server at request time) | Research data is small and finite (20 areas × 5 years × 3 scenarios); precomputing is cheap, fast, and fully reproducible. This is the **definitive v1 delivery model**. A live recompute service is explicitly out of scope for v1 (see *Design Decisions* and *Out of Scope*). |
| Observed sea level | Python fetcher against **UHSLC ERDDAP** (+ PSMSL cross-ref), cached to JSON | Open API, no auth; caching keeps the app fast and offline-capable. |
| Property testing | **Hypothesis** (Python), **fast-check** (TypeScript UI logic) | Mature PBT libraries; do not hand-roll. |
| Unit/integration testing | **pytest** (Python), **Vitest + Testing Library** (frontend) | Standard. |

The estimation core is the research deliverable, so it lives in Python where the geospatial tooling and property-testing story are strongest. The Python core runs **offline as a batch build step**; it is not a request-time dependency. The finite result set means the **deployment is fully static**: precomputed `estimates.json`, `observations.json`, and `areas.json` are served as plain static files alongside the built frontend, with **no server or API required at request time** (Req: static delivery per Introduction). A live recompute service is explicitly **out of scope for v1** and recorded only as a possible future enhancement.

### Component / Architecture Diagram

```mermaid
graph TB
    subgraph Browser["Web Frontend (React + TypeScript)"]
        UI[App Shell / Layout]
        AS[Area_Selector]
        YS[Year_Selector]
        SS[SLR_Selector]
        MAP[ClimateCentralMap<br/>iframe embed wrapper]
        EST[EstimatePanel<br/>value + uncertainty]
        SERIES[LandAreaSeries<br/>table + chart]
        OBS[ObservedChangePanel]
        GUIDE[SelectionGuidance]
        SINFO[ScenarioInfoPanel<br/>IPCC AR6 scenario facts]
        STORE[Selection State Store]
    end

    subgraph Data["Precomputed Static Files (no server at request time)"]
        EJSON[estimates.json<br/>InundationEstimate per area/year/scenario]
        OJSON[observations.json<br/>ObservedSeaLevelChange per area]
        AREAJSON[areas.json<br/>Coastal_Area registry + extents + stations + DEM provenance]
    end

    subgraph Core["Estimation Core (Python, offline batch build only)"]
        COVER[Primary_DEM coverage check<br/>+ fallback-approval gate]
        WL[Year_Water_Level model]
        PIPE[Inundation Estimation Pipeline]
        UNC[Uncertainty calculator]
        OBSFETCH[Observed SLR fetcher]
    end

    subgraph External["External Sources"]
        CC[Climate Central<br/>Coastal Risk Screening Tool<br/>CoastalDEM = map visualization only]
        DEM[(Primary_DEM = FABDEM<br/>bare-earth, free/downloadable<br/>+ approved DEM_Fallback = Copernicus GLO-30 where flagged)]
        UHSLC[(UHSLC ERDDAP API)]
        PSMSL[(PSMSL)]
    end

    STORE --> AS & YS & SS
    STORE --> MAP
    STORE --> EST & SERIES & OBS & GUIDE & SINFO
    MAP -->|configured URL params| CC

    EST -->|fetch| EJSON
    SERIES -->|fetch| EJSON
    OBS -->|fetch| OJSON
    AS -->|read| AREAJSON

    COVER --> PIPE
    WL --> PIPE --> UNC --> EJSON
    OBSFETCH --> OJSON
    COVER -->|reads| DEM
    PIPE -->|reads| DEM
    OBSFETCH -->|reads| UHSLC
    OBSFETCH -->|cross-ref| PSMSL
    WL --> EJSON
```

### Request / Selection Flow

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Frontend
    participant D as Estimate Data (static JSON)
    participant CC as Climate Central Map

    U->>UI: Select Coastal_Area
    UI->>UI: Record active area (≤1s), update guidance
    UI->>CC: Center/zoom to area extent (≤3s)
    UI->>D: Fetch Land_Area_Series + ObservedSeaLevelChange
    U->>UI: Select Analysis_Year
    UI->>UI: Record active year, show loading indicator (≤200ms)
    UI->>CC: Set Water Level layer to Year_Water_Level (≤3s)
    UI->>D: Request InundationEstimate(area, year, scenario)
    D-->>UI: Estimate + Uncertainty_Range (or timeout/no-data/error)
    UI->>U: Display value (1 decimal) + range; hide loading (≤200ms)
    U->>UI: Change SLR_Scenario
    UI->>CC: Update emissions scenario (≤3s)
    UI->>D: Recompute estimate + series for projection years (≤3s)
```

## Components and Interfaces

### Frontend Components

- **AppShell** — Layout, mounts selectors, map, panels, and guidance. Holds no domain logic.
- **SelectionStore** — Single source of truth for `{ activeArea, activeYear, activeScenario }`. Enforces "single active area" and "single active year" semantics (Req 3.3, 4.3–4.4). Emits change events that debounce/cancel stale estimate requests (Req 5.6).
- **Area_Selector** — Renders the 20 areas grouped into "Davao Region" (7) and "Nationwide" (13) (Req 4.1–4.2). Values sourced from `areas.json`.
- **Year_Selector** — Exactly five values; visually distinguishes Observed_Years (2021, 2026) from Projection_Years (2030, 2040, 2050) (Req 3.1–3.2).
- **SLR_Selector** — At least the scenarios `{low, intermediate, high}` (Req 7.1).
- **ScenarioInfoPanel** — Displays the factual, IPCC AR6-cited Scenario_Information for the active SLR_Scenario: emissions storyline, approximate global warming by 2100, and approximate global mean sea level rise by 2100, together with the AR6 attribution (Req 11). Updates when the active SLR_Scenario changes (Req 11.2). Reads scenario facts from the `SLR_Scenario` records in `areas.json` (or a dedicated `scenarios.json`). See *Sea Level Rise Scenario Information* below.
- **ClimateCentralMap** — Wraps the embedded iframe; builds the configured URL from the active selection; handles load timeout, retry (≤3 attempts/session), and attribution (Req 1, 2).
- **EstimatePanel** — Shows the point estimate rounded to one decimal (Req 5.11), its Uncertainty_Range, loading indicator (Req 9), and the reproducibility inputs (Req 6.7). Optionally shows the bathtub baseline for comparison (Req 7.3).
- **LandAreaSeries** — Table + chart across all five years for the active area/scenario, observed vs. projected visually distinguished (Req 5.3–5.5).
- **ObservedChangePanel** — Shows Observed_Sea_Level_Change (mm), rate (mm/yr), Reference_Period, Observation_Source, and a proxy/fallback + reduced-accuracy flag when applicable (Req 8). Presented distinctly from projections (Req 8.9).
- **SelectionGuidance** — Names outstanding selections (Req 10).

### Estimate Data Interface

The frontend depends on a small, stable interface backed entirely by **precomputed static files** — there is no request-time server (Decision: fully static delivery).

```
GET estimates.json  ->  { [areaId]: { [scenarioId]: { [year]: InundationEstimate } } }
GET observations.json -> { [areaId]: ObservedSeaLevelChange }
GET areas.json      ->  CoastalArea[]        # includes DEM provenance and SLR_Scenario facts
```

`InundationEstimate` responses include a `status` discriminator so the UI can implement Req 5.8–5.10 and Req 6.8 cleanly: `ok | no_data | missing_input | invalid`. Because the files are static, the "loading" and "timeout/error" semantics (Req 9) apply to the static fetch itself.

> **Out of scope (v1):** a live recompute service (e.g., a FastAPI `GET /api/estimate` / `GET /api/observed`) is intentionally excluded from v1. The data model above is designed so such a service could be layered in later without changing the frontend contract, but it is not part of this design.

### Estimation Core Interface (Python)

Pure, side-effect-free functions (the property-tested surface):

```
compute_year_water_level(area, year, scenario, tidal_datum_mhhw,
                         observed_sl, projected_rslr) -> YearWaterLevel
estimate_inundation(dem, region_mask, ocean_seed_mask,
                    water_level, cell_area_km2, connectivity="connected"
                    ) -> float           # km^2
compute_uncertainty(dem_rmse, projection_ci, water_level, dem, ...) -> (low, high)
bathtub_area(dem, region_mask, water_level, cell_area_km2) -> float
observed_change(series_2021, series_2026) -> ObservedSeaLevelChange
```

## Data Flow (Estimation Pipeline)

This pipeline runs **offline at build time** (once per area/year/scenario) to produce the static JSON.

```mermaid
graph LR
    A[Select area, year, scenario] --> COV{Primary_DEM = FABDEM<br/>covers area?}
    COV -->|Yes| B[Use Primary_DEM = FABDEM<br/>bare-earth, no building/tree removal step needed]
    COV -->|No| FLAG[Flag area:<br/>reduced comparability]
    FLAG --> APPR{Approved DEM_Fallback<br/>= Copernicus GLO-30?}
    APPR -->|No| STOP[Do NOT produce estimate<br/>require researcher approval]
    APPR -->|Yes| BF[Use DEM_Fallback = Copernicus GLO-30<br/>surface model]
    B --> B2[Resolve DEM tile<br/>for area extent]
    BF --> B2
    B2 --> H[Reproject DEM to<br/>common Vertical_Datum]
    A --> C[Resolve MHHW tidal datum<br/>for area]
    A --> D{Observed_Year?}
    D -->|Yes 2021/2026| E[Observed tide-gauge<br/>sea level]
    D -->|No 2030/2040/2050| F[Projected RSLR<br/>= global SLR + VLM<br/>under scenario]
    C --> G[Year_Water_Level<br/>= MHHW + sea-level component]
    E --> G
    F --> G
    H --> I[below = DEM < Year_Water_Level<br/>within region_mask]
    G --> I
    I --> J[Flood-fill / connected components<br/>seeded from ocean cells]
    J --> K[Sum inundated cell areas -> km2]
    G --> L[Uncertainty: DEM RMSE + projection CI<br/>-> low/high bounds]
    B2 --> L
    K --> M[InundationEstimate<br/>value + range + inputs]
    G --> N[Configure Climate Central<br/>Water Level layer = same WL]
```

## Analysis-Year Model & Year_Water_Level

The `Year_Water_Level` (WL) is the linchpin that keeps the map visualization and the internal estimate consistent. It is defined identically for every Analysis_Year:

```
Year_Water_Level(area, year, scenario)
    = MHHW_baseline(area)              # tidal datum baseline, meters
    + sea_level_component(area, year, scenario)
```

Where the `sea_level_component` depends on whether the year is observed or projected:

- **Observed_Years (2021, 2026):**
  `sea_level_component = observed_tide_gauge_sea_level(area, year)`
  Derived from the area's associated UHSLC gauge, referenced to the same datum as MHHW. Storm surge is excluded — only the mean tidal/relative level is used.

- **Projection_Years (2030, 2040, 2050):**
  `sea_level_component = Relative_Sea_Level_Rise(area, year, scenario)`
  `RSLR = global_SLR(year, scenario, median percentile) + Vertical_Land_Motion(area, year)`
  VLM captures local subsidence/uplift (e.g., Manila's known high subsidence), converting global projections into *relative* sea level. The median (central estimate) percentile is used (Req 2.5).

All components are expressed in a **common Vertical_Datum** (Req 6.5) before summation. MHHW establishes the *baseline permanent water surface* (average high tide), so the WL represents permanent/tidal inundation, not an episodic storm event (Req 2.4).

### One water level, two consumers

```mermaid
graph TD
    WL[Year_Water_Level<br/>single scalar in meters]
    WL --> CC[Climate Central Water Level layer<br/>on CoastalDEM visualization<br/>water level slider set to WL - MHHW offset]
    WL --> EST[Internal Estimation_Method<br/>on FABDEM bare-earth DEM<br/>DEM cells with elevation < WL]
    CC --> V[Map visualization<br/>CoastalDEM]
    EST --> Q[Authoritative km2 estimate<br/>FABDEM]
```

Because both consumers read the same WL scalar, a change to area, year, or scenario updates the map and the estimate coherently. The Climate Central layer is configured so that its displayed water surface corresponds to the same MHHW-referenced WL used internally (see *Climate Central Embedding*), guaranteeing the two never contradict each other.

> **Note — two different elevation sources, one shared water level.** The map and the computation deliberately use *different* DEMs: the Embedded_Map visualizes on **CoastalDEM** (Req 2.1, unchanged), while the numeric Inundation_Estimate is computed on **FABDEM**. Consistency between them comes from the **shared `Year_Water_Level`**, not from a shared DEM. As a result, minor differences between what the map shades and the computed km² figure are **expected and documented**; the FABDEM-based numeric estimate is the authoritative, reproducible result, and the map is a supporting approximate visualization.

## The Inundation Estimation Method (Research Core)

This is the primary research output: a documented, reproducible procedure for turning a DEM and a water level into a hydrologically-connected inundated-area estimate with an uncertainty range.

### DEM selection: a single Primary_DEM for cross-area comparability

The overriding requirement here is **comparability across the 20 areas** (Req 12). Mixing DEM sources or resolutions between areas would make per-area estimates incommensurable — differences in reported inundation could reflect differences in the elevation data rather than real differences in exposure. The design therefore adopts a single, consistent Primary_DEM.

- **Primary_DEM (used across ALL 20 areas):** **FABDEM** (Forest And Buildings removed Copernicus DEM), a ~30 m **bare-earth** DEM (Req 12.1). It is **free for academic/non-commercial use and openly downloadable** (unlike raw CoastalDEM, which requires a license request), so the whole computation is reproducible by other researchers. Because FABDEM has already had building and vegetation heights removed, it is a *bare-earth* model: **no building/tree-removal preprocessing step is needed** before inundation estimation. This is distinct from the Embedded_Map: **CoastalDEM remains only the map's visualization dataset (Req 2.1)**, whereas the FABDEM-based numeric estimate is authoritative. This supersedes the earlier "CoastalDEM as Primary_DEM" and "IfSAR/LiDAR preferred per area" framings for the primary cross-area comparison.
- **Map vs. computation use different elevation sources (by design):** the map (CoastalDEM) and the computation (FABDEM) intentionally rest on different elevation datasets. Consistency is provided by the single shared `Year_Water_Level` that drives both (Req 2.3, 6.2), not by a shared DEM. Minor visual-vs-numeric differences between the on-screen map extent and the computed km² estimate are therefore expected and are documented (Req 12 note). Req 2.1 (map elevation dataset = CoastalDEM) is unchanged.
- **Build-time DEM coverage check (Req 12.2):** during the offline build, the pipeline determines and records whether the Primary_DEM (FABDEM) adequately covers each area's extent. The result is stored per area in `areas.json`.
- **Fallback-approval gate (Req 12.3):** if FABDEM does not adequately cover an area, the build **flags** that area and **halts estimate production for it** until a researcher **explicitly approves the named `DEM_Fallback`, Copernicus GLO-30** (the surface model from which FABDEM is derived). Only after approval is recorded does the build produce that area's estimate. Because GLO-30 is a *surface* model, a fallback area is additionally subject to the surface-model caveat (buildings/vegetation not removed). Areas that use a fallback are marked as **reduced-comparability** in the outputs (Req 12.4) and their DEM provenance is recorded (Req 12.5).
- **Optional higher-accuracy comparison layer (Req 12.6):** where a higher-resolution dataset (Philippine **IfSAR / LiDAR**, ~5 m or finer) is available for an area, it MAY be offered as a **separate, clearly-labeled higher-accuracy comparison / sensitivity layer**. This layer does **not** replace the Primary_DEM in the cross-area comparison; it is presented alongside it, explicitly labeled, so the primary comparison remains uniform.
- **Provenance recording (Req 12.5, 6.7):** for every area/estimate the pipeline records `dem_used` (`"primary" | "fallback"`), the DEM source name (`"FABDEM"` or the named fallback `"Copernicus GLO-30"`), spatial resolution, vertical accuracy (RMSE), and a `comparability` flag (`"comparable" | "reduced"`).
- **DEM acquisition & license:** FABDEM tiles are **downloaded free for academic/non-commercial use** at build time (no paid license or access request), which — together with the open UHSLC/PSMSL sea-level sources — makes the **entire data pipeline free and openly downloadable**. FABDEM is distributed under an **academic/non-commercial license that requires attribution**; the build records the FABDEM version and attribution alongside the DEM provenance. The Copernicus GLO-30 fallback is likewise openly available.

### Vertical datum handling

DEM elevations are typically referenced to a geoid/ellipsoid; the WL is referenced to MHHW (a tidal datum). Before comparison (Req 6.5), both are transformed to a **common Vertical_Datum**. The pipeline applies a geoid↔tidal datum conversion (a per-area offset between the geoid/ellipsoid and MHHW, from the tidal-datum model) so `DEM_elevation` and `Year_Water_Level` are directly comparable. This offset and the datum name are recorded for reproducibility.

### Hydrologically-connected inundation vs. bathtub baseline

- **Bathtub baseline (naive):** every cell with `elevation < WL` within the region is counted, regardless of connectivity. Over-counts by including inland depressions with no path to the sea.
- **Hydrologically-connected (primary method):** a cell is counted only if `elevation < WL` **and** it is connected — through a chain of other below-WL cells — to an **ocean seed cell** (Req 6.3). Implemented with seeded flood-fill / connected-components labeling.

The connected result is always a subset of the bathtub result for identical inputs (a key correctness property).

### Algorithm (pseudocode)

```
function estimate_inundation(dem, region_mask, ocean_seed_mask, water_level,
                             cell_area_km2, connectivity="connected"):
    # dem: 2D array of elevations in the common vertical datum (meters)
    # region_mask: bool array, True inside the selected Coastal_Area
    # ocean_seed_mask: bool array, True for known open-sea cells (seeds)
    # water_level: Year_Water_Level scalar (meters)
    # cell_area_km2: ground area of one cell (km^2)

    below = (dem < water_level) AND region_mask       # candidate inundated cells

    if connectivity == "bathtub":
        inundated = below                              # naive: no connectivity test
    else:  # "connected"
        # seeds: below-water cells that are open sea (or adjacent to it)
        seeds = below AND dilate(ocean_seed_mask)
        # label connected components of `below` using 8-connectivity
        labels, n = connected_components(below, structure=8_connectivity)
        seeded_labels = { labels[c] for c in cells where seeds[c] and labels[c] > 0 }
        inundated = { c in below : labels[c] in seeded_labels }

    count = number_of_true_cells(inundated)
    area_km2 = count * cell_area_km2
    return round1(area_km2)                            # one decimal (Req 5.11)
```

`connected_components` maps to `scipy.ndimage.label`; `dilate` to `scipy.ndimage.binary_dilation`. For very large rasters the region is clipped to the area extent first for performance.

### Uncertainty range

The Uncertainty_Range (Req 6.6) combines the two dominant error sources:

```
function compute_uncertainty(dem, region_mask, ocean_seed_mask, water_level,
                             cell_area_km2, dem_rmse, projection_ci):
    # projection_ci: half-width of sea-level projection CI at this year/scenario
    #                (0 for Observed_Years)
    delta = dem_rmse + projection_ci        # combined vertical tolerance (meters)
    low  = estimate_inundation(dem, region_mask, ocean_seed_mask,
                               water_level - delta, cell_area_km2)
    high = estimate_inundation(dem, region_mask, ocean_seed_mask,
                               water_level + delta, cell_area_km2)
    return (low, high)     # low <= point_estimate <= high by monotonicity
```

Perturbing the water level down/up by the combined vertical tolerance and re-running the (monotonic) area function yields low/high bounds that bracket the point estimate. `dem_rmse` comes from the DEM's published vertical accuracy; `projection_ci` from the sea-level projection confidence interval (zero for observed years).

## Climate Central Embedding & Configuration

The Water Level map layer is embedded via the Coastal Risk Screening Tool's iframe embed, configured through URL query parameters derived from the active selection.

| Config item | Value | Requirement |
|---|---|---|
| Elevation dataset | **CoastalDEM** | 2.1 |
| Map layer | **Water Level** layer (all Analysis_Years) | 2.2 |
| Water level value | `Year_Water_Level` (MHHW baseline + observed/projected sea-level component) | 2.3 |
| Storm surge | **Excluded** | 2.4 |
| Projection percentile | **Median (central estimate)** | 2.5 |
| Pollution/emissions scenario | Mapped from active `SLR_Scenario` | 2.6, 2.7 |
| Projection model | Single, consistently applied across all area/year combos | 2.8 |

### Scenario mapping

`SLR_Scenario` values map to Climate Central pollution/emissions settings and to the projection scenario used internally. The IPCC AR6 factual figures shown to users are documented in *Sea Level Rise Scenario Information* below.

| App SLR_Scenario | IPCC AR6 basis | Climate Central pollution setting |
|---|---|---|
| Low | SSP1-2.6 | Low / moderate cuts |
| Intermediate | SSP2-4.5 | Moderate |
| High | SSP5-8.5 | Unchecked / extreme |

## Sea Level Rise Scenario Information

To help users understand what each scenario represents (Req 11), the UI displays **factual, IPCC AR6-cited Scenario_Information** for each `SLR_Scenario` via the **ScenarioInfoPanel**. When an SLR_Scenario is active, the panel shows that scenario's emissions storyline, its approximate global warming by 2100, and its approximate global mean sea level rise by 2100 (Req 11.1, 11.2). All figures are attributed to the **IPCC Sixth Assessment Report (AR6)** (Req 11.3), with global warming stated relative to **1850–1900** and global mean sea level rise relative to **1995–2014**.

| SLR_Scenario (SSP) | Emissions storyline | Warming by 2100 vs 1850–1900 | Global mean SLR by 2100 vs 1995–2014 |
|---|---|---|---|
| **Low — SSP1-2.6** | Strong emissions cuts; CO₂ reaches net zero around 2075; warming kept *likely* below 2°C. | ~**1.8°C** (likely range 1.3–2.4°C) | ~**0.44 m** (likely range 0.32–0.62 m) |
| **Intermediate — SSP2-4.5** | CO₂ emissions remain near current levels until mid-century, then decline but do **not** reach net zero by 2100. | ~**2.7°C** (likely range 2.1–3.5°C) | ~**0.56 m** (likely range 0.44–0.76 m) |
| **High — SSP5-8.5** | Fossil-fuel-intensive development; CO₂ emissions roughly **double** by around 2050. | ~**4.4°C** (likely range 3.3–5.7°C) | ~**0.77 m** (likely range 0.63–1.01 m), with low-likelihood higher outcomes |

*Source: IPCC Sixth Assessment Report (AR6). Warming figures are relative to the 1850–1900 baseline; global mean sea level rise figures are relative to the 1995–2014 baseline.*

These values are stored as data on each `SLR_Scenario` record (see *Data Models*) so the ScenarioInfoPanel renders them directly and they remain part of the reproducible, versioned dataset. Note the projected global SLR increases from low → intermediate → high (0.44 m ≤ 0.56 m ≤ 0.77 m), consistent with the `Year_Water_Level` scenario ordering used by the estimation core (Property 2).

### Centering, attribution, and failure handling

- **Centering/zoom:** on area selection, the map is centered and zoomed to the area's geographic extent (`areas.json`) within 3 seconds (Req 4.5). If it cannot, the active selection is retained and a visible "map could not be updated" message is shown (Req 4.6).
- **Attribution:** Climate Central attribution text is rendered persistently in the map chrome, visible without pan/zoom (Req 1.6).
- **Load timeout & retry:** the wrapper starts a 10 s load timer (Req 1.1, 1.4). On timeout it shows an "unavailable" message + retry control. Retry reloads the iframe, capped at **3 attempts per session** (Req 1.5). Year/scenario updates that fail to apply keep the previous map state and show an update-failed error (Req 3.6).

## Recent Observed Sea Level Change & Data Sourcing

For each area the system reports the Observed_Sea_Level_Change over the Reference_Period (2021→2026) and its rate (mm/yr), sourced from the area's associated tide gauge.

### Sourcing procedure

1. **Primary:** fetch monthly/annual relative sea level for the associated **UHSLC** station via the ERDDAP API for 2021–2026.
2. **Cross-reference:** validate long-term consistency against **PSMSL** for the same station.
3. **Compute:** `change_mm = level(2026) - level(2021)`; `rate_mm_per_yr = change_mm / 5`.
4. **Regional proxy:** where an area lacks a local long-record gauge, use the nearest regional gauge (e.g., Davao Gulf cities use the **Davao** gauge) and flag it as a proxy with reduced accuracy (Req 8.5, 8.7).
5. **Satellite-altimetry fallback:** where no suitable regional gauge exists, use a satellite-altimetry product, flagged as lower-accuracy near the coast (Req 8.5, 8.7).
6. **Missing data:** if no observational data covers the Reference_Period, report that it cannot be provided and name the missing source (Req 8.8).

### Coastal Area → tide-gauge station mapping

Station assignments and extents below are the design's working mapping; exact UHSLC/PSMSL station identifiers and long-record availability MUST be verified against the live catalogs during implementation, and the `source_type` flag updated accordingly.

| # | Coastal_Area (Province) | Group | Nearest station / source | Source type | Approx. center (lat, lon) | Approx. extent (deg) |
|---|---|---|---|---|---|---|
| 1 | Davao City (Davao del Sur) | Davao | Davao | Local gauge | 7.07, 125.61 | ±0.20 |
| 2 | Digos City (Davao del Sur) | Davao | Davao | Regional proxy | 6.75, 125.35 | ±0.15 |
| 3 | Panabo City (Davao del Norte) | Davao | Davao | Regional proxy | 7.31, 125.68 | ±0.12 |
| 4 | Tagum City (Davao del Norte) | Davao | Davao | Regional proxy | 7.45, 125.81 | ±0.12 |
| 5 | Island Garden City of Samal (Davao del Norte) | Davao | Davao | Regional proxy | 7.08, 125.73 | ±0.20 |
| 6 | Mati City (Davao Oriental) | Davao | Davao | Regional proxy | 6.95, 126.22 | ±0.20 |
| 7 | Malita (Davao Occidental) | Davao | Davao | Regional proxy | 6.41, 125.61 | ±0.18 |
| 8 | Manila (Metro Manila) | Nationwide | Manila | Local gauge | 14.58, 120.96 | ±0.20 |
| 9 | San Fernando City (La Union) | Nationwide | San Fernando, La Union | Local gauge | 16.62, 120.32 | ±0.15 |
| 10 | Currimao (Ilocos Norte) | Nationwide | Currimao | Local gauge | 18.02, 120.49 | ±0.12 |
| 11 | Legazpi City (Albay) | Nationwide | Legaspi | Local gauge | 13.14, 123.74 | ±0.15 |
| 12 | Puerto Princesa City (Palawan) | Nationwide | Satellite altimetry | Fallback (flagged) | 9.74, 118.74 | ±0.25 |
| 13 | Cebu City (Cebu) | Nationwide | Cebu | Local gauge | 10.32, 123.90 | ±0.20 |
| 14 | Tacloban City (Leyte) | Nationwide | Legaspi / satellite | Regional proxy / fallback | 11.24, 125.00 | ±0.20 |
| 15 | Iloilo City (Iloilo) | Nationwide | Iloilo | Local gauge | 10.70, 122.57 | ±0.18 |
| 16 | Dumaguete City (Negros Oriental) | Nationwide | Cebu | Regional proxy | 9.31, 123.31 | ±0.15 |
| 17 | Zamboanga City (Zamboanga del Sur) | Nationwide | Zamboanga | Local gauge | 6.92, 122.08 | ±0.22 |
| 18 | General Santos City (South Cotabato) | Nationwide | Davao / satellite | Regional proxy / fallback | 6.11, 125.17 | ±0.20 |
| 19 | Surigao City (Surigao del Norte) | Nationwide | Satellite altimetry | Fallback (flagged) | 9.79, 125.49 | ±0.18 |
| 20 | Jolo (Sulu) | Nationwide | Jolo | Local gauge | 6.05, 121.00 | ±0.15 |

Extents are half-widths in degrees around the center used to build the map bounding box; refine with authoritative municipal/provincial boundaries during implementation.

## Data Models

Defined language-agnostically; realized as TypeScript interfaces (frontend) and Python dataclasses (core), serialized to JSON.

```
CoastalArea:
    id: string                      # stable slug, e.g. "davao-city"
    name: string                    # "Davao City"
    province: string                # "Davao del Sur"
    group: "Davao Region" | "Nationwide"
    associated_station: string      # "Davao"
    source_type: "local" | "regional_proxy" | "satellite_fallback"
    center: { lat: float, lon: float }
    extent: { min_lat, min_lon, max_lat, max_lon }   # bounding box for map centering
    dem_provenance:                 # DEM used for this area (Req 12.2–12.5)
        primary_dem_covers: bool           # result of build-time FABDEM coverage check (Req 12.2)
        dem_used: "primary" | "fallback"   # Primary_DEM (FABDEM) unless an approved fallback is recorded
        dem_source: string                 # default "FABDEM" (bare-earth, no building/tree removal step needed);
                                           #   named DEM_Fallback is "Copernicus GLO-30" (a surface model)
        dem_resolution_m: float            # ~30 for FABDEM and Copernicus GLO-30
        dem_vertical_rmse_m: float         # published vertical accuracy (RMSE)
        comparability: "comparable" | "reduced"   # "reduced" iff a fallback was used (Req 12.4)
        fallback_approved_by: string | null       # researcher approval record; null when primary (Req 12.3)

SLR_Scenario:
    id: "low" | "intermediate" | "high"
    label: string
    ipcc_basis: string              # "SSP1-2.6"
    cc_pollution_setting: string    # Climate Central mapping
    scenario_info:                  # factual IPCC AR6 facts shown by ScenarioInfoPanel (Req 11)
        storyline: string           # emissions narrative, e.g. "Strong cuts; CO2 net zero ~2075"
        warming_2100:               # global warming by 2100 vs 1850-1900, degrees C
            value_c: float          # e.g. 1.8
            likely_range_c: { low: float, high: float }   # e.g. {1.3, 2.4}
        slr_2100_m:                 # global mean SLR by 2100 vs 1995-2014, meters
            value_m: float          # e.g. 0.44
            likely_range_m: { low: float, high: float }    # e.g. {0.32, 0.62}
        source: string              # "IPCC Sixth Assessment Report (AR6)"

AnalysisYear:
    year: 2021 | 2026 | 2030 | 2040 | 2050
    kind: "observed" | "projected"

YearWaterLevel:
    area_id: string
    year: int
    scenario_id: string | null      # null for observed years
    mhhw_baseline_m: float
    sea_level_component_m: float     # observed OR projected RSLR
    water_level_m: float             # mhhw_baseline_m + sea_level_component_m
    vertical_datum: string           # common datum name

InundationEstimate:
    area_id: string
    year: int
    scenario_id: string | null
    status: "ok" | "no_data" | "missing_input" | "invalid"
    value_km2: float                 # rounded to 1 decimal, >= 0.0
    uncertainty: { low_km2: float, high_km2: float }   # low <= value <= high
    method: "connected" | "bathtub"
    bathtub_km2: float | null        # optional comparison baseline
    missing_input: string | null     # set when status == "missing_input"
    inputs:                          # reproducibility record (Req 6.7, 12.5)
        dem_used: "primary" | "fallback"   # Primary_DEM (FABDEM) unless an approved fallback (Req 12.1, 12.5)
        dem_source: string                 # default "FABDEM"; named DEM_Fallback is "Copernicus GLO-30"
        dem_resolution_m: float
        dem_vertical_rmse_m: float
        comparability: "comparable" | "reduced"   # "reduced" when a fallback was used (Req 12.4)
        vertical_datum: string
        tidal_datum: "MHHW"
        slr_scenario: string | null
        connectivity_rule: "connected" | "bathtub"
        year_kind: "observed" | "projected"
        water_level_m: float

LandAreaSeries:
    area_id: string
    scenario_id: string
    points: [ { year: int, kind: "observed"|"projected",
                value_km2: float, uncertainty: {low_km2,high_km2} } ]  # 5 entries

ObservedSeaLevelChange:
    area_id: string
    reference_period: { start_year: 2021, end_year: 2026 }
    change_mm: float
    rate_mm_per_yr: float            # change_mm / 5
    source_type: "local" | "regional_proxy" | "satellite_fallback"
    observation_source: string       # station name or altimetry product
    reduced_accuracy: bool           # true when proxy/fallback
    status: "ok" | "unavailable"
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Prework analysis (summary)

The estimation core is a set of pure functions over rasters and scalars — an ideal target for property-based testing. The testable acceptance criteria classify as follows:

- **6.1 / 6.4** (cells below WL, summed to km²): PROPERTY — area varies with WL and DEM; behavior is universal.
- **6.2 / 6.5 / 2.3** (WL = MHHW + component; common datum; same WL drives map and estimate): PROPERTY — composition/datum consistency.
- **6.3 / 7.3** (connectivity; connected ⊆ bathtub): PROPERTY — the defining research invariant.
- **5.2 / 6.4** (non-negative, bounded by region area): PROPERTY — invariant bound.
- **6.6** (uncertainty range from RMSE + CI): PROPERTY — range brackets point estimate.
- **6.7** (reproducibility): PROPERTY — determinism under identical inputs.
- **5.3 / 7.2** (projection years increase with time; scenario severity): PROPERTY — monotonicity follows from WL monotonicity.
- **5.11** (one-decimal rounding): PROPERTY — output formatting invariant.
- **8.2 / 8.6** (observed change and rate): PROPERTY — algebraic consistency.
- **11.4** (scenario SLR ordering low ≤ intermediate ≤ high): PROPERTY — the documented AR6 SLR figures are ordered, consistent with the `Year_Water_Level` scenario ordering (folds into Property 2). The rest of Req 11 (displaying storyline/warming/SLR text, AR6 attribution) is EXAMPLE — verified by rendering tests.
- **12.1 / 12.4 / 12.5** (Primary_DEM used unless an approved fallback is recorded; provenance/comparability consistency): PROPERTY — a dataset invariant over every area/estimate record.
- **12.2 / 12.3 / 12.6** (build-time coverage check, fallback-approval gate, optional comparison layer): EXAMPLE / SMOKE — verified by build-step and example-based tests, not PBT.
- **6.8, 5.8–5.10, UI timing/loading, attribution, centering** (2.x display, 1.x, 9.x, 10.x): EXAMPLE / INTEGRATION / SMOKE — verified by example-based and integration tests, not PBT.

**Reflection (redundancy elimination):** Year-monotonicity and scenario-monotonicity both follow from (a) monotonicity of area in WL and (b) WL being non-decreasing in projection year and scenario severity. These are therefore consolidated: one property for WL-monotonicity of area, and one property establishing WL ordering, rather than separate area-monotonicity properties per dimension. Non-negativity and the region-area upper bound are combined into one bounding property.

### Property 1: Inundated area is monotonic in water level

*For any* DEM, region mask, ocean seed mask, and two water levels `w1 <= w2`, the inundated area computed at `w1` SHALL be less than or equal to the inundated area computed at `w2` (for the same connectivity rule).

**Validates: Requirements 6.1, 6.4**

### Property 2: Year_Water_Level ordering across projection years and scenarios

*For any* fixed Coastal_Area, the `Year_Water_Level` SHALL be non-decreasing across projection years (2030 ≤ 2040 ≤ 2050) under a fixed SLR_Scenario, and non-decreasing with increasing scenario severity (low ≤ intermediate ≤ high) for a fixed projection year. Consequently (with Property 1) the inundated area for a later projection year, or a more severe scenario, never decreases. This ordering is consistent with the documented IPCC AR6 Scenario_Information, whose projected global mean SLR by 2100 is likewise ordered low ≤ intermediate ≤ high (0.44 m ≤ 0.56 m ≤ 0.77 m).

**Validates: Requirements 5.3, 7.1, 7.2, 6.2, 11.4**

### Property 3: Hydrologically-connected area never exceeds bathtub area

*For any* DEM, region mask, ocean seed mask, and water level, the hydrologically-connected inundated area SHALL be less than or equal to the naive bathtub area computed from identical inputs.

**Validates: Requirements 6.3, 7.3**

### Property 4: Area is non-negative and bounded by the region's total area

*For any* DEM, region mask, and water level, the inundated area SHALL satisfy `0.0 <= area <= total_region_area`, where `total_region_area` is the sum of the ground areas of all cells in the region mask.

**Validates: Requirements 5.2, 6.4**

### Property 5: Year_Water_Level composition and datum consistency

*For any* Coastal_Area and Analysis_Year, the computed `Year_Water_Level` SHALL equal `MHHW_baseline + sea_level_component` (observed component for Observed_Years, projected RSLR for Projection_Years), with all terms expressed in the same Vertical_Datum; and the single `Year_Water_Level` value used to configure the Climate Central Water Level layer SHALL equal the value used by the internal estimation for the same selection.

**Validates: Requirements 6.2, 6.5, 2.3, 2.8**

### Property 6: Determinism / reproducibility

*For any* fixed set of inputs (DEM, region mask, ocean seed mask, water level, connectivity rule, cell area), repeated evaluation of the Estimation_Method SHALL produce identical outputs, and the recorded `inputs` record SHALL be sufficient to reproduce the value.

**Validates: Requirements 6.7**

### Property 7: One-decimal rounding

*For any* raw inundated-area value `a >= 0`, the displayed/recorded value SHALL be `a` rounded to exactly one decimal place, and the absolute difference between the displayed value and `a` SHALL be at most 0.05.

**Validates: Requirements 5.11**

### Property 8: Uncertainty range brackets the point estimate

*For any* DEM, region mask, ocean seed mask, water level, non-negative `dem_rmse`, and non-negative `projection_ci`, the computed uncertainty bounds SHALL satisfy `0.0 <= low <= point_estimate <= high`.

**Validates: Requirements 6.6**

### Property 9: Observed change and rate consistency

*For any* pair of observed sea levels at 2021 and 2026, the reported `change_mm` SHALL equal `level(2026) - level(2021)` and the reported `rate_mm_per_yr` SHALL equal `change_mm / 5`.

**Validates: Requirements 8.2, 8.6**

### Property 10: Primary_DEM (FABDEM) is used unless an approved fallback is recorded

*For any* Coastal_Area or InundationEstimate record in the produced dataset, the DEM provenance SHALL satisfy exactly one of: (a) `dem_used == "primary"` with `dem_source == "FABDEM"` and `comparability == "comparable"`; or (b) `dem_used == "fallback"` with a non-null recorded fallback approval, `dem_source` equal to the approved named fallback (`"Copernicus GLO-30"`), and `comparability == "reduced"`. No record SHALL use a fallback without a recorded approval, and no `"primary"` record SHALL be marked `"reduced"`.

**Validates: Requirements 12.1, 12.4, 12.5**

## Error Handling

| Condition | Behavior | Requirement |
|---|---|---|
| Map fails to load in 10 s | Show "map unavailable" + retry control | 1.4 |
| Retry activated | Reload iframe; cap 3 attempts/session; re-show message on failure | 1.5 |
| Map fails to update on year/scenario/area change | Keep previous map state; show update-failed message; retain selection | 3.6, 4.6 |
| Estimate not returned in 10 s | Hide loading; "estimate currently unavailable"; retain selections | 5.8 |
| Estimate request exceeds 30 s | Cancel request; hide loading; timeout error; preserve selections | 9.4 |
| Estimate request fails/errors | Hide loading; retrieval-failed message; retry control re-issues same request | 9.5 |
| Estimate returns no data | Hide loading; "no estimate for this combination"; retain selections | 5.9 |
| Estimate negative/non-numeric | Suppress value; "estimate currently unavailable" | 5.10 |
| Required estimation input missing | Report cannot produce estimate; name missing input | 6.8 |
| Observational data missing over reference period | Report cannot report change; name missing source | 8.8 |
| Stale response (selection changed) | Discard response not matching current selection | 5.6 |

Loading semantics (Req 9): loading indicator appears within 200 ms of a request, new requests are disabled while awaiting, and the indicator is removed within 200 ms of a successful response.

## Performance

- **Fully static delivery:** the finite result set (20 areas × 5 years × 3 scenarios = 300 estimates) is precomputed offline and served as static JSON with **no server at request time**, so per-selection latency is a static file fetch — comfortably inside the 3 s map-update and 10 s estimate budgets.
- **Raster clipping:** the estimation pipeline clips the DEM to the area extent before processing, keeping connected-components runs fast even for high-resolution data.
- **Debounce/cancel:** rapid selection changes cancel superseded requests (Req 5.6) to avoid wasted work and race conditions.
- **Build-time cost only:** because the Primary_DEM coverage check, estimation, and uncertainty runs happen offline at build time, none of that cost is incurred at request time.

## Testing Strategy

A dual approach: property-based tests for universal correctness of the estimation core, plus example-based and integration tests for specific behaviors, edge cases, and the web/UI layer.

### Property-based tests (estimation core, Python + Hypothesis)

- Use **Hypothesis**; do **not** hand-roll generators/shrinking.
- Each property runs a **minimum of 100 iterations**.
- Generators produce small random DEM arrays (varying size, elevation distributions, NaN/nodata cells), random region and ocean-seed masks, random water levels, and random RMSE/CI values — exercising edge cases (flat regions, all-below, all-above, isolated depressions, coastal vs. inland seeds).
- Each property test is tagged referencing its design property, e.g.:
  `# Feature: coastal-sealevel-map, Property 3: hydrologically-connected area never exceeds bathtub area`
- Each of the 10 correctness properties is implemented by a **single** property-based test.
- Property 10 (DEM provenance) generates random area/estimate records and asserts the primary-vs-approved-fallback invariant — `dem_source == "FABDEM"` on the primary path, and the approved named fallback (`"Copernicus GLO-30"`) with `comparability == "reduced"` on the fallback path (Req 12.1, 12.4, 12.5).

### Example-based unit tests

- Small hand-built DEMs with known answers (e.g., a 3×3 grid with one isolated pit) verifying connected vs. bathtub counts.
- Year_Water_Level composition for each of the five years and each scenario (observed vs. projected branch).
- Observed change/rate for known 2021/2026 levels, including proxy/fallback flagging.
- Status discrimination: `no_data`, `missing_input`, `invalid`, `ok`.
- Rounding boundary cases (e.g., 12.34 → 12.3, 12.35 → 12.4).
- ScenarioInfoPanel rendering: for each active SLR_Scenario the panel shows the storyline, warming-by-2100 value + range, SLR-by-2100 value + range, and the IPCC AR6 attribution (Req 11.1–11.4).
- DEM coverage / fallback gate (build step): an area whose FABDEM coverage check fails produces no estimate until the approved `DEM_Fallback` (Copernicus GLO-30) is recorded, and the resulting record is marked `comparability == "reduced"` (Req 12.2–12.4). The build step also verifies the FABDEM version/attribution is recorded (FABDEM's academic/non-commercial license requires attribution).

### Integration & smoke tests

- **Climate Central embed (INTEGRATION):** verify the configured iframe URL contains CoastalDEM, Water Level layer, storm-surge excluded, median percentile, and the correct scenario mapping; verify centering to an area's extent; verify load-timeout → unavailable message → retry (≤3). 1–3 representative examples; behavior does not vary meaningfully with input, so not property-tested.
- **UHSLC ERDDAP fetch (INTEGRATION):** 1–2 representative stations fetched and parsed; PSMSL cross-reference sanity check. External-service behavior — not property-tested.
- **Frontend logic (fast-check + Vitest):** stale-response discarding (Req 5.6), guidance text transitions (Req 10), loading indicator timing (Req 9) with mocked data.
- **Smoke:** app builds and renders with the 20-area registry loaded; selectors expose exactly the required values.

### Validation against a Validation_Reference (Req 7.4)

The connected-inundation outputs are cross-checked for plausibility against an independent reference — e.g., published Climate Central Coastal Risk figures for the same water level, a known historical flood extent, or a peer inundation study for a Philippine city. The comparison method and results are documented and made accessible in-app or in project docs (Req 7.4), and the bathtub-vs-connected comparison (Req 7.3) is surfaced to illustrate the methodological difference.

## Requirements Traceability

| Requirement | Design components satisfying it |
|---|---|
| 1. Display Embedded Coastal Risk Map | ClimateCentralMap wrapper (iframe embed, centering, attribution, load timeout/retry); Error Handling table |
| 2. Configure the Embedded Map | Climate Central Embedding & Configuration (config table, scenario mapping); Year_Water_Level model; Property 5 |
| 3. Select an Analysis Year | Year_Selector; SelectionStore; Analysis-Year model; map-update flow; Error Handling (3.6) |
| 4. Select a Philippine Coastal Area | Area_Selector; CoastalArea model + `areas.json`; area→station mapping table with extents; centering flow; Error Handling (4.6) |
| 5. Display Inundation Area Estimate | EstimatePanel; LandAreaSeries; InundationEstimate model; Properties 1, 2, 4, 7; Error Handling (5.6–5.10) |
| 6. Estimate via Defined Methodology | Estimation Method section (DEM, datum, connectivity, area sum, uncertainty, reproducibility); pseudocode; data-flow diagram; Properties 1, 3, 4, 5, 6, 8, 10; Error Handling (6.8) |
| 7. Scenario Selection & Methodological Comparison | SLR_Selector; scenario mapping; `bathtub_area` + comparison in EstimatePanel; Validation_Reference; Properties 2, 3 |
| 8. Report Recent Observed Sea Level Change | ObservedChangePanel; ObservedSeaLevelChange model; UHSLC/PSMSL sourcing procedure; area→station mapping (proxy/fallback flags); Property 9; Error Handling (8.8) |
| 9. Feedback During Data Retrieval | Loading semantics (Performance/Error Handling); SelectionStore request lifecycle; Error Handling (9.4, 9.5) |
| 10. Guide Users Toward Required Selections | SelectionGuidance component; SelectionStore state transitions |
| 11. Display Sea Level Rise Scenario Information | ScenarioInfoPanel component; *Sea Level Rise Scenario Information* section (IPCC AR6 table + attribution); `SLR_Scenario.scenario_info` data model; Property 2 (SLR ordering, 11.4); ScenarioInfoPanel rendering tests |
| 12. Ensure Consistent Elevation Data Across Areas | *DEM selection: a single Primary_DEM* section (Primary_DEM = FABDEM bare-earth; map CoastalDEM vs. computation FABDEM intentionally differ, consistency via shared Year_Water_Level; build-time coverage check; fallback-approval gate with DEM_Fallback = Copernicus GLO-30; optional higher-accuracy comparison layer); data-flow diagram (coverage/fallback gate); `CoastalArea.dem_provenance` + `InundationEstimate.inputs` provenance fields; Property 10; DEM coverage/fallback build tests |

## Design Decisions and Rationale

- **Single Year_Water_Level scalar drives both consumers** — guarantees the visualization and the quantitative estimate cannot diverge (directly supports Req 2.3/2.8 consistency and enables Property 5).
- **Estimation core in Python, precomputed to static JSON (fully static v1)** — the geospatial + property-testing tooling is strongest in Python, and the finite result space makes a **fully static, server-free** deployment the definitive choice for v1: precomputed `estimates.json` / `observations.json` / `areas.json` are served as static files with no request-time server. This maximizes reproducibility and minimizes moving parts.
- **Single Primary_DEM (FABDEM) for cross-area comparability** — using one consistent DEM across all 20 areas ensures inundation differences reflect real exposure rather than differences in elevation data. **FABDEM was chosen as the free, bare-earth Primary_DEM** for two reasons: (1) **cost/access** — it is free and openly downloadable for academic/non-commercial use, whereas raw CoastalDEM requires a license request, so a FABDEM pipeline is fully reproducible; and (2) **accuracy** — its bare-earth correction (buildings and vegetation removed) is better suited to inundation than a surface model. Combined with the open UHSLC/PSMSL sea-level sources, this makes the **entire data pipeline free and openly downloadable**. CoastalDEM is retained **only** as the Embedded_Map's visualization dataset (Req 2.1); the map (CoastalDEM) and the computation (FABDEM) intentionally use different sources, with consistency provided by the shared `Year_Water_Level`. A named `DEM_Fallback` — **Copernicus GLO-30**, the surface model FABDEM derives from — is used only where FABDEM does not cover an area, only after explicit researcher approval, and such areas are flagged reduced-comparability (Req 12). Higher-resolution LiDAR/IfSAR is kept only as a separate, clearly-labeled higher-accuracy comparison layer, not as the primary basis.
- **IPCC AR6 scenario information shown to users** — each SLR_Scenario carries factual, cited AR6 figures (storyline, warming by 2100, global SLR by 2100) stored as versioned data, so the presented information is transparent and reproducible (Req 11).
- **iframe embed for Climate Central** — avoids API keys and tile hosting, preserves attribution, and matches the "embed and configure" intent; the trade-off (less programmatic control) is acceptable because the layer is a supporting visualization.
- **Connectivity as the primary method with bathtub retained** — the connected model is the research contribution; keeping bathtub enables the required methodological comparison (Req 7.3) and yields a clean, checkable invariant (Property 3).
- **Uncertainty via monotone re-runs at WL ± (RMSE + CI)** — simple, defensible, and guaranteed to bracket the estimate (Property 8) because area is monotonic in water level (Property 1).

## Out of Scope (v1)

- **Live recompute service (FastAPI or equivalent).** v1 is fully static. A request-time recompute API is deferred as a possible future enhancement; the data model is designed so it could be added later without changing the frontend contract.

---

*Previously-open technical points, now resolved / clarified:*

1. **SLR_Scenario set — RESOLVED.** Exactly three named IPCC AR6 scenarios: SSP1-2.6 (low), SSP2-4.5 (intermediate), SSP5-8.5 (high), each with documented AR6 Scenario_Information (Req 11).
2. **Per-area DEM — CLARIFIED.** The computational Primary_DEM is **FABDEM** (free, openly downloadable, bare-earth) used across all areas; CoastalDEM remains only the Embedded_Map's visualization dataset (Req 2.1), so the whole data pipeline is now free/openly downloadable. Per-area **FABDEM coverage is verified at build time**, with **fallback approval** (DEM_Fallback = Copernicus GLO-30) required before producing an estimate for any inadequately-covered area, exactly as specified in Requirement 12.
3. **Static vs. API — RESOLVED.** Delivery is **fully static** (precomputed JSON, no server at request time); a live recompute service is out of scope for v1 (see *Out of Scope*).
