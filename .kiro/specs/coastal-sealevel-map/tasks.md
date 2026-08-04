# Implementation Plan: Coastal Sea Level Map

## Overview

This plan builds the Coastal Sea Level Map in strict dependency order, front-loading the **research core** — the FABDEM-based, hydrologically-connected inundation `Estimation_Method` and its property-based tests — because it is the primary, independently-testable deliverable. It then layers the DEM provenance/coverage gate, the observed-sea-level pipeline, the offline batch build that emits the static JSON, and finally the fully-static React frontend, ending with end-to-end wiring, validation, and documentation.

Implementation languages follow the design: **Python 3.11+** (NumPy, rasterio, SciPy, pyproj) for the estimation core and batch build, tested with **pytest + Hypothesis**; **React + TypeScript + Vite** (Recharts) for the frontend, tested with **Vitest + fast-check**. Delivery is fully static (precomputed `estimates.json`, `observations.json`, `areas.json`); no request-time server.

Conventions:
- Sub-tasks marked with `*` are optional (tests / enhancements) and may be skipped for a faster MVP; core implementation sub-tasks are never optional.
- Each property test is a **single** Hypothesis test running **≥100 iterations**, tagged `# Feature: coastal-sealevel-map, Property N: <text>`.
- Every task cites the requirement number(s) it satisfies and, where relevant, the design correctness property (Property 1–10).

## Tasks

- [x] 1. Project scaffolding and tooling
  - [x] 1.1 Create the repository structure
    - Create a top-level layout: `estimation/` (Python package + offline build), `frontend/` (React app), and a shared `data/` output directory for the precomputed JSON that the frontend consumes.
    - Add a root README stub and a `.gitignore` covering Python, Node, and large DEM downloads.
    - _Requirements: 6.7 (reproducible layout foundation)_
  - [x] 1.2 Set up the Python estimation package and tooling
    - Initialize the `estimation` package with dependencies NumPy, rasterio, SciPy, pyproj, and configure `pytest` + `Hypothesis` (min 100 iterations profile).
    - Add a package entry point / module structure for the pure estimation functions and the offline build.
    - _Requirements: 6.1, 6.7_
  - [x] 1.3 Set up the React + TypeScript + Vite frontend and tooling
    - Scaffold a lightweight Vite + React + TypeScript app; add Recharts (charts), and configure Vitest + Testing Library + fast-check.
    - Configure the build to emit a fully-static bundle that fetches JSON from `data/`.
    - _Requirements: 1.1 (static delivery foundation)_

- [x] 2. Core data models (Python dataclasses + TypeScript interfaces)
  - [x] 2.1 Implement Python dataclasses mirroring the design
    - Define `CoastalArea` (incl. `dem_provenance`), `SLR_Scenario` (incl. `scenario_info`), `AnalysisYear`, `YearWaterLevel`, `InundationEstimate` (incl. `inputs`), `LandAreaSeries`, and `ObservedSeaLevelChange`, with JSON (de)serialization.
    - _Requirements: 5.2, 6.7, 8.2, 11.1, 12.5_
  - [x]* 2.2 Write unit tests for Python model serialization round-trips
    - Verify each dataclass serializes to JSON and parses back to an equivalent object, including nested `inputs`/`dem_provenance`/`scenario_info`.
    - _Requirements: 6.7_
  - [x] 2.3 Implement TypeScript interfaces mirroring the models
    - Define matching `CoastalArea`, `SLR_Scenario`, `AnalysisYear`, `YearWaterLevel`, `InundationEstimate`, `LandAreaSeries`, `ObservedSeaLevelChange` interfaces and the `status` discriminator union (`ok | no_data | missing_input | invalid`).
    - _Requirements: 5.2, 5.8, 5.9, 5.10, 8.2, 11.1, 12.5_
  - [x]* 2.4 Write unit tests / type guards for TypeScript model parsing
    - Verify runtime parse/guard functions accept valid records and reject malformed ones for each `status`.
    - _Requirements: 5.8, 5.9, 5.10_

- [x] 3. Static data registries (areas + scenarios)
  - [x] 3.1 Author the coastal-area registry (`areas.json`)
    - Encode the 20 `CoastalArea` records: names/provinces, `group` (7 Davao Region, 13 Nationwide), `associated_station`, `source_type`, `center`, bounding-box `extent`, and placeholder `dem_provenance` fields (filled at build time by Task 9).
    - _Requirements: 4.1, 4.2, 8.4, 8.5, 12.2, 12.5_
  - [x] 3.2 Author the scenarios data (3 IPCC AR6 scenarios)
    - Encode `SLR_Scenario` records for low (SSP1-2.6), intermediate (SSP2-4.5), high (SSP5-8.5), each with `cc_pollution_setting` mapping and the factual `scenario_info` (storyline, warming-by-2100 value+range, global SLR-by-2100 value+range, AR6 source).
    - _Requirements: 7.1, 11.1, 11.3, 11.4_
  - [x]* 3.3 Write validation tests for the registries
    - Assert exactly 20 areas with correct grouping, exactly 3 scenarios, and that scenario global-SLR-by-2100 is ordered low ≤ intermediate ≤ high (0.44 ≤ 0.56 ≤ 0.77 m).
    - _Requirements: 4.1, 4.2, 11.4_

- [x] 4. Year_Water_Level model
  - [x] 4.1 Implement `compute_year_water_level`
    - Compute `WL = MHHW_baseline + sea_level_component`, where the component is observed tide-gauge sea level for Observed_Years (2021, 2026) or projected `RSLR = global_SLR(year, scenario, median) + VLM(area)` for Projection_Years (2030, 2040, 2050); reconcile all terms to a common Vertical_Datum; return a `YearWaterLevel`.
    - _Requirements: 2.3, 2.5, 6.2, 6.5_
  - [x]* 4.2 Write property test — Property 2 (Year_Water_Level ordering)
    - **Property 2: Year_Water_Level ordering across projection years and scenarios** — WL non-decreasing across 2030 ≤ 2040 ≤ 2050 (fixed scenario) and low ≤ intermediate ≤ high (fixed year).
    - **Validates: Requirements 5.3, 7.1, 7.2, 6.2, 11.4**
  - [x]* 4.3 Write property test — Property 5 (composition & datum consistency)
    - **Property 5: Year_Water_Level composition and datum consistency** — WL equals MHHW + component in one datum, and the WL used to configure the map equals the WL used by the internal estimation for the same selection.
    - **Validates: Requirements 6.2, 6.5, 2.3, 2.8**
  - [x]* 4.4 Write example unit tests for WL composition
    - Verify the observed vs projected branch for each of the five years and each scenario against known inputs.
    - _Requirements: 2.3, 6.2_

- [x] 5. Inundation estimation core (connected flood-fill + bathtub baseline)
  - [x] 5.1 Implement `estimate_inundation` and `bathtub_area`
    - Compute candidate cells (`dem < WL` within `region_mask`); for `connected`, seed from `ocean_seed_mask` and keep only components connected to the sea via `scipy.ndimage.label` + `binary_dilation`; for `bathtub`, count all below-WL cells; sum cell ground areas to km² and round to one decimal.
    - _Requirements: 6.1, 6.3, 6.4, 5.11, 7.3_
  - [x]* 5.2 Write property test — Property 1 (monotonic in water level)
    - **Property 1: Inundated area is monotonic in water level** — for `w1 ≤ w2`, area(w1) ≤ area(w2) for the same connectivity rule.
    - **Validates: Requirements 6.1, 6.4**
  - [x]* 5.3 Write property test — Property 3 (connected ≤ bathtub)
    - **Property 3: Hydrologically-connected area never exceeds bathtub area** — connected area ≤ bathtub area for identical inputs.
    - **Validates: Requirements 6.3, 7.3**
  - [x]* 5.4 Write property test — Property 4 (non-negative and bounded)
    - **Property 4: Area is non-negative and bounded by the region's total area** — `0.0 ≤ area ≤ total_region_area`.
    - **Validates: Requirements 5.2, 6.4**
  - [x]* 5.5 Write property test — Property 6 (determinism / reproducibility)
    - **Property 6: Determinism / reproducibility** — identical inputs yield identical outputs; the recorded `inputs` record reproduces the value.
    - **Validates: Requirements 6.7**
  - [x]* 5.6 Write property test — Property 7 (one-decimal rounding)
    - **Property 7: One-decimal rounding** — displayed/recorded value is `a` rounded to one decimal; `|displayed - a| ≤ 0.05`.
    - **Validates: Requirements 5.11**
  - [x]* 5.7 Write example unit tests for the estimation method
    - Small hand-built DEMs with known answers (e.g., a 3×3 grid with one isolated pit) verifying connected vs bathtub counts and rounding boundaries (12.34→12.3, 12.35→12.4).
    - _Requirements: 6.3, 6.4, 5.11_

- [x] 6. Uncertainty range
  - [x] 6.1 Implement `compute_uncertainty`
    - Compute `delta = dem_rmse + projection_ci` (CI = 0 for observed years) and return `(low, high)` by re-running `estimate_inundation` at `WL - delta` and `WL + delta`.
    - _Requirements: 6.6_
  - [x]* 6.2 Write property test — Property 8 (uncertainty brackets estimate)
    - **Property 8: Uncertainty range brackets the point estimate** — `0.0 ≤ low ≤ point_estimate ≤ high` for non-negative `dem_rmse` and `projection_ci`.
    - **Validates: Requirements 6.6**

- [x] 7. Observed sea level change function
  - [x] 7.1 Implement `observed_change`
    - Compute `change_mm = level(2026) - level(2021)` and `rate_mm_per_yr = change_mm / 5`; build an `ObservedSeaLevelChange` with `reference_period` {2021, 2026} and `source_type`/`reduced_accuracy` fields.
    - _Requirements: 8.1, 8.2, 8.6_
  - [x]* 7.2 Write property test — Property 9 (change & rate consistency)
    - **Property 9: Observed change and rate consistency** — `change_mm == level(2026) - level(2021)` and `rate_mm_per_yr == change_mm / 5`.
    - **Validates: Requirements 8.2, 8.6**
  - [x]* 7.3 Write example unit tests for observed change
    - Verify known 2021/2026 levels, proxy/fallback flagging (`reduced_accuracy`), and the `unavailable` status path.
    - _Requirements: 8.5, 8.7, 8.8_

- [x] 8. Checkpoint — research core complete
  - Ensure all property and unit tests for the estimation core (Properties 1–9, WL model, uncertainty, observed change) pass; ask the user if questions arise.

- [x] 9. FABDEM acquisition, coverage check, and DEM provenance gate
  - [x] 9.1 Implement vertical-datum reconciliation utility
    - Apply the per-area geoid/ellipsoid ↔ MHHW offset (via pyproj / tidal-datum model) so DEM elevations and `Year_Water_Level` share a common Vertical_Datum; record the offset and datum name.
    - _Requirements: 6.5_
  - [x] 9.2 Implement FABDEM acquisition and build-time coverage check
    - Download FABDEM tiles (free academic/non-commercial) for each area extent, clip to extent, and determine + record `primary_dem_covers` per area in `areas.json`.
    - _Requirements: 12.1, 12.2_
  - [x] 9.3 Implement the fallback-approval gate, provenance recording, and FABDEM attribution
    - Where FABDEM coverage is inadequate, flag the area and halt its estimate until an explicit `DEM_Fallback` (Copernicus GLO-30) approval is recorded; write full provenance (`dem_used`, `dem_source`, `dem_resolution_m`, `dem_vertical_rmse_m`, `comparability`, `fallback_approved_by`) and record the FABDEM version + attribution.
    - _Requirements: 12.3, 12.4, 12.5_
  - [x]* 9.4 Write property test — Property 10 (Primary_DEM unless approved fallback)
    - **Property 10: Primary_DEM (FABDEM) is used unless an approved fallback is recorded** — every area/estimate record satisfies exactly one of the primary (FABDEM, comparable) or approved-fallback (Copernicus GLO-30, reduced, non-null approval) provenance shapes.
    - **Validates: Requirements 12.1, 12.4, 12.5**
  - [x]* 9.5 Write example/smoke tests for coverage and fallback gate
    - Verify an area failing coverage produces no estimate until fallback approval is recorded, the result is marked `comparability == "reduced"`, and the FABDEM attribution/version is recorded.
    - _Requirements: 12.2, 12.3_

- [ ] 10. Observed sea level pipeline (UHSLC + PSMSL)
  - [x] 10.1 Implement the UHSLC ERDDAP fetcher with caching
    - Fetch 2021–2026 relative sea level for each area's associated station via the UHSLC ERDDAP API and cache raw responses to disk for offline reproducibility.
    - _Requirements: 8.2, 8.4_
  - [x] 10.2 Implement PSMSL cross-reference, flagging, and `observations.json` emission
    - Cross-reference UHSLC against PSMSL for consistency, apply regional-proxy/satellite-fallback flags with `reduced_accuracy`, compute `ObservedSeaLevelChange` via `observed_change`, set `unavailable` when data is missing, and write `observations.json`.
    - _Requirements: 8.4, 8.5, 8.7, 8.8_
  - [x]* 10.3 Write integration tests for the observed pipeline
    - Fetch and parse 1–2 representative stations; sanity-check the PSMSL cross-reference. External-service behavior, so example-based (not property) tests.
    - _Requirements: 8.4_

- [x] 11. Offline batch build (precompute static JSON)
  - [x] 11.1 Implement the batch build orchestrator
    - For all 20 areas × 5 years × 3 scenarios, resolve DEM (with coverage/fallback gate), compute `Year_Water_Level`, `estimate_inundation` (connected + bathtub baseline), and `compute_uncertainty`; emit `estimates.json` with `status`, value, uncertainty, `bathtub_km2`, and the full reproducibility `inputs` record, plus finalized `areas.json` and `observations.json`.
    - Implemented in `estimation/src/coastal_estimation/build.py` (`build()` entry point + `coastal-build` CLI). Reads the cached FABDEM clips, reconciles each DEM to the real EOT20 MHHW datum, seeds hydrologic connectivity from below-MHHW border cells, and computes the connected + bathtub estimates and DEM-RMSE-based uncertainty for every area/year/scenario. Projection years use the real IPCC AR6 median RSLR; observed years use a documented present-day (0 m) MHHW baseline and are scenario-independent (`scenario_id: null`). Emits `data/estimates.json` (300 records, keyed `area_id → scenario_id → year`) and `data/series.json` (per-area five-year `LandAreaSeries`). Missing inputs yield `status == "missing_input"` naming the input, never a fabricated value.
    - _Requirements: 5.2, 5.8, 5.9, 5.10, 6.6, 6.7, 6.8, 7.3, 12.5_
  - [x]* 11.2 Write a build smoke test
    - Verify the build produces 300 estimate records with valid `status` values and that `low ≤ value ≤ high` holds for every record.
    - `estimation/tests/test_build.py`: asserts 300 records with valid status (all `ok` with cached inputs), `low ≤ value ≤ high` for every record, connected ≤ bathtub, monotonic non-decreasing land area across projection years within each scenario, scenario-independent observed years, and a five-point series per area/scenario. Runs fully offline from the cached clips (skips if clips are absent).
    - _Requirements: 5.2, 6.6_

- [ ] 12. Checkpoint — data pipeline complete
  - Ensure the offline build runs end-to-end and produces valid `estimates.json`, `observations.json`, and `areas.json`; ask the user if questions arise.

- [x] 13. Frontend selection state and selectors
  - [x] 13.1 Implement `SelectionStore`
    - Single source of truth for `{ activeArea, activeYear, activeScenario }`; enforce single-active-area/year semantics and emit change events that debounce/cancel stale estimate requests.
    - Implemented in `frontend/src/store/selectionStore.ts` (framework-agnostic class + `createDebouncer`) with React bindings in `useSelection.ts`. Single-active semantics for area/year (scalar replace, no-op on re-select); a monotonic `generation` tags in-flight requests so stale responses are discarded via `isStale()`. Scenario defaults to `intermediate`.
    - _Requirements: 3.3, 4.3, 4.4, 5.6, 10.5_
  - [x] 13.2 Implement `Area_Selector`
    - Render the 20 areas grouped into "Davao Region" and "Nationwide" from `areas.json`; record the single active area on selection.
    - Implemented in `frontend/src/components/AreaSelector.tsx` — accessible native `<select>` with `<optgroup>` grouping sourced from the loaded `areas.json`.
    - _Requirements: 4.1, 4.2, 4.3, 4.4_
  - [x] 13.3 Implement `Year_Selector`
    - Offer exactly {2021, 2026, 2030, 2040, 2050}; visually distinguish Observed_Years from Projection_Years; indicate the active year and require selection before showing an estimate.
    - Implemented in `frontend/src/components/YearSelector.tsx` — five toggle buttons with observed (green) vs projected (blue) styling, `aria-pressed` active state, and a legend.
    - _Requirements: 3.1, 3.2, 3.3, 3.4_
  - [x] 13.4 Implement `SLR_Selector`
    - Offer the three scenarios and set the active scenario used for estimates and the map.
    - Implemented in `frontend/src/components/SlrSelector.tsx` — accessible radio group from `scenarios.json`.
    - _Requirements: 7.1_
  - [x]* 13.5 Write fast-check/Vitest tests for the store and selectors
    - Property-style tests for single-active semantics and stale-response discarding under rapid selection changes.
    - `frontend/src/store/selectionStore.test.ts` (fast-check: last-selection-wins for area/year; only current-generation responses applied) + `frontend/src/components/selectors.test.tsx` (grouping, five years observed/projected, three scenarios, single-active on click).
    - _Requirements: 4.3, 4.4, 5.6_

- [x] 14. Frontend Climate Central map wrapper
  - [x] 14.1 Implement `ClimateCentralMap` iframe wrapper
    - Build the configured embed URL (CoastalDEM, Water Level layer, storm surge excluded, median percentile, scenario mapping, WL set to `Year_Water_Level`); center/zoom to the area extent; render persistent attribution; handle 10 s load timeout, unavailable message, retry (≤3/session), and year/scenario update failure (retain previous state).
    - Implemented in `frontend/src/components/ClimateCentralMap.tsx` with a centralized, clearly-commented best-effort URL config in `frontend/src/config/climateCentral.ts` (documented as adjustable; falls back to a coastal.climatecentral.org map centered on the area). Load timeout + retry cap are injectable props (default 10 s / 3 retries); persistent attribution rendered in the map chrome.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 3.5, 3.6, 4.5, 4.6_
  - [x]* 14.2 Write integration tests for the map wrapper
    - Verify the configured URL contains the expected parameters and scenario mapping, centering to an area extent, and the load-timeout → unavailable → retry (≤3) flow. 1–3 representative examples.
    - `frontend/src/components/ClimateCentralMap.test.tsx` asserts params (coastaldem, water-level, surge off, percentile 50, ssp mapping, centering `ll`) and the timeout → unavailable → retry-capped-at-3 flow with fake timers.
    - _Requirements: 1.4, 1.5, 2.1, 2.4, 2.5, 2.6_

- [x] 15. Frontend panels and integration
  - [x] 15.1 Implement `EstimatePanel`
    - Fetch the `InundationEstimate` for the active selection; show the value rounded to one decimal, its `Uncertainty_Range`, and the reproducibility inputs (DEM source/resolution, datums, scenario, connectivity rule, observed/projected flag); handle loading and the `no_data`/`missing_input`/`invalid` statuses.
    - Implemented in `frontend/src/components/EstimatePanel.tsx`. HEADLINES `newly_inundated_km2` ("newly-inundated land vs. today") with its `baseline_km2` context; shows the absolute `value_km2` secondarily, the uncertainty range, an optional bathtub comparison, a collapsible reproducibility-inputs block, and status/loading messages.
    - _Requirements: 5.1, 5.2, 5.11, 6.7, 6.8, 9.1, 9.3_
  - [x] 15.2 Implement `LandAreaSeries`
    - Render a table + Recharts chart of the estimate across all five years for the active area/scenario, visually distinguishing observed from projected points; update on area/scenario change.
    - Implemented in `frontend/src/components/LandAreaSeries.tsx` from `series.json` — a Recharts ComposedChart charting `newly_inundated_km2` as the primary series (absolute on a secondary axis) with observed/projected point colouring, plus a matching table.
    - _Requirements: 5.3, 5.4, 5.5_
  - [x] 15.3 Implement `ObservedChangePanel`
    - Display `Observed_Sea_Level_Change` (mm), rate (mm/yr), Reference_Period, Observation_Source, and a proxy/fallback reduced-accuracy flag; present distinctly from projections; handle the `unavailable` status.
    - Implemented in `frontend/src/components/ObservedChangePanel.tsx` from `observations.json`; styled distinctly ("measured history") and handles the `unavailable` status by naming the missing source.
    - _Requirements: 8.2, 8.3, 8.6, 8.7, 8.9_
  - [x] 15.4 Implement `ScenarioInfoPanel`
    - Display the active scenario's storyline, warming-by-2100 (value + likely range), global SLR-by-2100 (value + likely range), and the IPCC AR6 attribution; update when the active scenario changes.
    - Implemented in `frontend/src/components/ScenarioInfoPanel.tsx` from `scenarios.json`.
    - _Requirements: 11.1, 11.2, 11.3, 11.4_
  - [x] 15.5 Implement `SelectionGuidance`
    - Name outstanding Coastal_Area / Analysis_Year selections and update/clear the instructional text as selections change.
    - Implemented in `frontend/src/components/SelectionGuidance.tsx`.
    - _Requirements: 10.1, 10.2, 10.3, 10.4_
  - [x] 15.6 Implement loading/feedback and error-handling behaviors
    - Loading indicator within 200 ms, disable new requests while awaiting, remove within 200 ms of success; handle estimate 10 s unavailable, 30 s timeout cancel, request failure with retry, no-data, and invalid-value suppression; discard stale responses.
    - Implemented in the `frontend/src/store/useEstimate.ts` lifecycle hook (immediate loading, 10 s soft "unavailable", 30 s hard-cancel timeout, error+retry, status classification incl. negative/non-numeric → invalid, and monotonic-sequence stale-response discard).
    - _Requirements: 5.6, 5.7, 5.8, 5.9, 5.10, 9.1, 9.2, 9.3, 9.4, 9.5_
  - [x] 15.7 Wire the AppShell to the static JSON data
    - Mount selectors, map, and all panels; connect them to `SelectionStore` and to fetches of `estimates.json`/`observations.json`/`areas.json`, so the full selection → map + estimate + series + observed + scenario flow works end-to-end with no orphaned components.
    - Implemented in `frontend/src/App.tsx` (AppShell + Dashboard) with `SelectionProvider`, one-time static loads of areas/scenarios/estimates/series/observations (loading + retry), a header explaining the site, and a collapsible "about the method / limitations" note (bare-earth FABDEM, newly-inundated-vs-today metric, DEM-resolution caveat, and Climate Central / FABDEM / EOT20 / IPCC AR6 / UHSLC attribution). End-to-end flow verified by `frontend/src/App.integration.test.tsx` against the real JSON.
    - _Requirements: 1.1, 3.5, 4.5, 5.1, 5.3, 8.2, 11.2_
  - [x]* 15.8 Write Vitest/Testing-Library tests for panels and behaviors
    - Verify ScenarioInfoPanel rendering (storyline/warming/SLR/attribution), guidance text transitions, loading-indicator timing, and status-driven messages with mocked data.
    - `frontend/src/components/panels.test.tsx` covers ScenarioInfoPanel, SelectionGuidance transitions, EstimatePanel status messages + headline, ObservedChangePanel ok/unavailable/reduced-accuracy, and the `useEstimate` loading→ok / null→no_data / idle lifecycle.
    - _Requirements: 9.1, 9.3, 10.1, 10.2, 10.4, 11.1, 11.3_

- [ ] 16. Validation and documentation
  - [ ] 16.1 Validate against a `Validation_Reference` and document it
    - Cross-check connected-inundation outputs for plausibility against an independent reference (e.g., published Climate Central figures for the same water level or a known flood extent); document the comparison method and results in project docs accessible in-app or in the repo.
    - _Requirements: 7.4_
  - [ ] 16.2 Write the project README
    - Document setup for the Python core and frontend, the free data sources (FABDEM, Copernicus GLO-30, UHSLC/PSMSL), FABDEM attribution/license, the offline build steps to regenerate the static JSON, and free static hosting (e.g., GitHub Pages).
    - _Requirements: 6.7, 12.5_

- [ ] 17. Optional enhancements
  - [ ]* 17.1 Add the optional higher-accuracy DEM comparison layer
    - Where Philippine IfSAR/LiDAR (~5 m) is available for an area, offer it as a separate, clearly-labeled higher-accuracy comparison that never replaces the Primary_DEM in the cross-area comparison.
    - _Requirements: 12.6_
  - [ ]* 17.2 Add the optional bathtub-vs-connected comparison UI
    - Surface the precomputed `bathtub_km2` alongside the connected estimate in `EstimatePanel` to illustrate the methodological difference.
    - _Requirements: 7.3_

- [ ] 18. Final checkpoint — ensure all tests pass
  - Ensure all Python (pytest/Hypothesis) and frontend (Vitest/fast-check) tests pass and the static build renders end-to-end; ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional (tests and enhancements) and can be skipped for a faster MVP; core implementation tasks are never optional.
- The research core (Tasks 4–7) is prioritized early because the pure estimation functions are the primary deliverable and are independently property-testable before any UI or data-acquisition work.
- Each of the 10 correctness properties is implemented by a single Hypothesis property test (≥100 iterations), placed close to the code it validates: Properties 1, 3, 4, 6, 7 (Task 5), Properties 2, 5 (Task 4), Property 8 (Task 6), Property 9 (Task 7), Property 10 (Task 9).
- Checkpoints (Tasks 8, 12, 18) provide incremental validation at natural boundaries.
- All 12 requirements are covered: Req 1–2 (Task 14), Req 3 (Tasks 13, 14), Req 4 (Tasks 3, 13, 14), Req 5 (Tasks 5, 11, 15), Req 6 (Tasks 4, 5, 6, 9, 11), Req 7 (Tasks 3, 5, 16, 17), Req 8 (Tasks 7, 10, 15), Req 9 (Task 15), Req 10 (Tasks 13, 15), Req 11 (Tasks 3, 15), Req 12 (Tasks 3, 9, 17).

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "1.3"] },
    { "id": 2, "tasks": ["2.1", "2.3"] },
    { "id": 3, "tasks": ["2.2", "2.4", "3.1", "3.2", "5.1", "7.1", "13.1"] },
    { "id": 4, "tasks": ["3.3", "4.1", "6.1", "5.2", "5.3", "5.4", "5.5", "5.6", "5.7", "7.2", "7.3", "9.1", "10.1", "13.2", "13.3", "13.4", "13.5"] },
    { "id": 5, "tasks": ["4.2", "4.3", "4.4", "6.2", "9.2", "10.2", "10.3", "14.1", "15.1", "15.2", "15.3", "15.4", "15.5"] },
    { "id": 6, "tasks": ["9.3", "14.2", "15.6", "17.2"] },
    { "id": 7, "tasks": ["9.4", "9.5", "11.1", "15.8"] },
    { "id": 8, "tasks": ["11.2", "15.7", "16.1", "17.1"] },
    { "id": 9, "tasks": ["16.2"] }
  ]
}
```
