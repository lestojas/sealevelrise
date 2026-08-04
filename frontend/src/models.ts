/**
 * TypeScript interfaces mirroring the Python data models.
 *
 * These types describe the shape of the precomputed static JSON the frontend
 * fetches (`areas.json`, `estimates.json`, `observations.json`, plus the
 * scenario registry). They are kept intentionally close to the Python
 * dataclasses in `estimation/src/coastal_estimation/models.py` so the two ends
 * of the pipeline stay in sync.
 *
 * Alongside the interfaces, this file exports small runtime "type guards"
 * (functions returning `x is SomeType`). Because JSON arrives untyped at
 * runtime, the guards let the UI validate a record before trusting it and, in
 * particular, discriminate an `InundationEstimate` on its `status` field.
 */

// ---------------------------------------------------------------------------
// Union / literal types (mirror the Python Literal aliases)
// ---------------------------------------------------------------------------
export type Group = "Davao Region" | "Nationwide";
export type SourceType = "local" | "regional_proxy" | "satellite_fallback";
export type ScenarioId = "low" | "intermediate" | "high";
export type DemUsed = "primary" | "fallback";
export type Comparability = "comparable" | "reduced";
export type YearKind = "observed" | "projected";
export type Connectivity = "connected" | "bathtub";

/** The estimate status discriminator (Req 5.8-5.10, 6.8). */
export type EstimateStatus = "ok" | "no_data" | "missing_input" | "invalid";
export type ObservedStatus = "ok" | "unavailable";

export const OBSERVED_YEARS = [2021, 2026] as const;
export const PROJECTION_YEARS = [2030, 2040, 2050] as const;
export const ANALYSIS_YEARS = [2021, 2026, 2030, 2040, 2050] as const;
export type AnalysisYearValue = (typeof ANALYSIS_YEARS)[number];

// ---------------------------------------------------------------------------
// CoastalArea
// ---------------------------------------------------------------------------
export interface LatLon {
  lat: number;
  lon: number;
}

export interface Extent {
  min_lat: number;
  min_lon: number;
  max_lat: number;
  max_lon: number;
}

export interface DemProvenance {
  primary_dem_covers: boolean;
  dem_used: DemUsed;
  dem_source: string;
  dem_resolution_m: number;
  dem_vertical_rmse_m: number;
  comparability: Comparability;
  fallback_approved_by: string | null;
}

export interface CoastalArea {
  id: string;
  name: string;
  province: string;
  group: Group;
  associated_station: string;
  source_type: SourceType;
  center: LatLon;
  extent: Extent;
  dem_provenance: DemProvenance;
}

// ---------------------------------------------------------------------------
// SLR_Scenario
// ---------------------------------------------------------------------------
export interface Range {
  low: number;
  high: number;
}

export interface Warming2100 {
  value_c: number;
  likely_range_c: Range;
}

export interface Slr2100 {
  value_m: number;
  likely_range_m: Range;
}

export interface ScenarioInfo {
  storyline: string;
  warming_2100: Warming2100;
  slr_2100_m: Slr2100;
  source: string;
}

export interface SlrScenario {
  id: ScenarioId;
  label: string;
  ipcc_basis: string;
  cc_pollution_setting: string;
  scenario_info: ScenarioInfo;
}

// ---------------------------------------------------------------------------
// AnalysisYear / YearWaterLevel
// ---------------------------------------------------------------------------
export interface AnalysisYear {
  year: number;
  kind: YearKind;
}

export interface YearWaterLevel {
  area_id: string;
  year: number;
  scenario_id: string | null;
  mhhw_baseline_m: number;
  sea_level_component_m: number;
  water_level_m: number;
  vertical_datum: string;
}

// ---------------------------------------------------------------------------
// InundationEstimate
// ---------------------------------------------------------------------------
export interface Uncertainty {
  low_km2: number;
  high_km2: number;
}

export interface EstimateInputs {
  dem_used: DemUsed;
  dem_source: string;
  dem_resolution_m: number;
  dem_vertical_rmse_m: number;
  comparability: Comparability;
  vertical_datum: string;
  tidal_datum: string;
  slr_scenario: string | null;
  connectivity_rule: Connectivity;
  year_kind: YearKind;
  water_level_m: number;
}

export interface InundationEstimate {
  area_id: string;
  year: number;
  scenario_id: string | null;
  status: EstimateStatus;
  value_km2: number;
  uncertainty: Uncertainty;
  method: Connectivity;
  bathtub_km2: number | null;
  missing_input: string | null;
  /**
   * HEADLINE METRIC: newly-inundated land relative to the present-day baseline
   * (`value_km2 - baseline_km2`). 0 for the observed years (they ARE the
   * baseline). Optional/nullable so records written before this refinement
   * still parse.
   */
  newly_inundated_km2?: number | null;
  /**
   * Low/high bounds on the newly-inundated delta, driven by the PROJECTION
   * confidence interval only (the DEM error is common-mode and cancels in the
   * difference). Collapses to the point value when `projection_ci` is 0.
   */
  newly_inundated_uncertainty?: Uncertainty | null;
  /** The present-day connected inundation used as the baseline ("today"). */
  baseline_km2?: number | null;
  inputs: EstimateInputs;
}

// ---------------------------------------------------------------------------
// LandAreaSeries
// ---------------------------------------------------------------------------
export interface SeriesPoint {
  year: number;
  kind: YearKind;
  value_km2: number;
  uncertainty: Uncertainty;
  /** Headline delta vs the present-day baseline (0 for observed years). */
  newly_inundated_km2?: number | null;
  /** Delta uncertainty, from the projection CI only. */
  newly_inundated_uncertainty?: Uncertainty | null;
}

export interface LandAreaSeries {
  area_id: string;
  scenario_id: string;
  points: SeriesPoint[];
  /** The present-day connected inundation baseline ("today") for the series. */
  baseline_km2?: number | null;
}

// ---------------------------------------------------------------------------
// ObservedSeaLevelChange
// ---------------------------------------------------------------------------
export interface ReferencePeriod {
  start_year: number;
  end_year: number;
}

export interface ObservedSeaLevelChange {
  area_id: string;
  reference_period: ReferencePeriod;
  change_mm: number;
  rate_mm_per_yr: number;
  source_type: SourceType;
  observation_source: string;
  reduced_accuracy: boolean;
  status: ObservedStatus;
}

// ---------------------------------------------------------------------------
// Runtime type guards
//
// JSON is `unknown` at runtime, so these small helpers verify a value has the
// expected shape before the UI uses it. They intentionally check the fields
// the UI relies on (and the discriminators) rather than exhaustively.
// ---------------------------------------------------------------------------

function isObject(x: unknown): x is Record<string, unknown> {
  return typeof x === "object" && x !== null;
}

function isNum(x: unknown): x is number {
  return typeof x === "number" && Number.isFinite(x);
}

function isStr(x: unknown): x is string {
  return typeof x === "string";
}

/** Optional numeric field: absent (`undefined`), `null`, or a finite number. */
function isOptionalNumber(x: unknown): x is number | null | undefined {
  return x === undefined || x === null || isNum(x);
}

/** Optional uncertainty field: absent (`undefined`), `null`, or an Uncertainty. */
function isOptionalUncertainty(x: unknown): x is Uncertainty | null | undefined {
  return x === undefined || x === null || isUncertainty(x);
}

const ESTIMATE_STATUSES: readonly EstimateStatus[] = [
  "ok",
  "no_data",
  "missing_input",
  "invalid",
];

export function isEstimateStatus(x: unknown): x is EstimateStatus {
  return isStr(x) && (ESTIMATE_STATUSES as readonly string[]).includes(x);
}

export function isUncertainty(x: unknown): x is Uncertainty {
  return isObject(x) && isNum(x.low_km2) && isNum(x.high_km2);
}

export function isLatLon(x: unknown): x is LatLon {
  return isObject(x) && isNum(x.lat) && isNum(x.lon);
}

export function isExtent(x: unknown): x is Extent {
  return (
    isObject(x) &&
    isNum(x.min_lat) &&
    isNum(x.min_lon) &&
    isNum(x.max_lat) &&
    isNum(x.max_lon)
  );
}

export function isDemProvenance(x: unknown): x is DemProvenance {
  return (
    isObject(x) &&
    typeof x.primary_dem_covers === "boolean" &&
    (x.dem_used === "primary" || x.dem_used === "fallback") &&
    isStr(x.dem_source) &&
    isNum(x.dem_resolution_m) &&
    isNum(x.dem_vertical_rmse_m) &&
    (x.comparability === "comparable" || x.comparability === "reduced") &&
    (x.fallback_approved_by === null || isStr(x.fallback_approved_by))
  );
}

export function isCoastalArea(x: unknown): x is CoastalArea {
  return (
    isObject(x) &&
    isStr(x.id) &&
    isStr(x.name) &&
    isStr(x.province) &&
    (x.group === "Davao Region" || x.group === "Nationwide") &&
    isStr(x.associated_station) &&
    isStr(x.source_type) &&
    isLatLon(x.center) &&
    isExtent(x.extent) &&
    isDemProvenance(x.dem_provenance)
  );
}

export function isScenarioInfo(x: unknown): x is ScenarioInfo {
  if (!isObject(x)) return false;
  const w = x.warming_2100;
  const s = x.slr_2100_m;
  return (
    isStr(x.storyline) &&
    isStr(x.source) &&
    isObject(w) &&
    isNum(w.value_c) &&
    isObject(w.likely_range_c) &&
    isNum((w.likely_range_c as Record<string, unknown>).low) &&
    isNum((w.likely_range_c as Record<string, unknown>).high) &&
    isObject(s) &&
    isNum(s.value_m) &&
    isObject(s.likely_range_m) &&
    isNum((s.likely_range_m as Record<string, unknown>).low) &&
    isNum((s.likely_range_m as Record<string, unknown>).high)
  );
}

export function isSlrScenario(x: unknown): x is SlrScenario {
  return (
    isObject(x) &&
    (x.id === "low" || x.id === "intermediate" || x.id === "high") &&
    isStr(x.label) &&
    isStr(x.ipcc_basis) &&
    isStr(x.cc_pollution_setting) &&
    isScenarioInfo(x.scenario_info)
  );
}

function isEstimateInputs(x: unknown): x is EstimateInputs {
  return (
    isObject(x) &&
    (x.dem_used === "primary" || x.dem_used === "fallback") &&
    isStr(x.dem_source) &&
    isNum(x.dem_resolution_m) &&
    isNum(x.dem_vertical_rmse_m) &&
    (x.comparability === "comparable" || x.comparability === "reduced") &&
    isStr(x.vertical_datum) &&
    isStr(x.tidal_datum) &&
    (x.slr_scenario === null || isStr(x.slr_scenario)) &&
    (x.connectivity_rule === "connected" || x.connectivity_rule === "bathtub") &&
    (x.year_kind === "observed" || x.year_kind === "projected") &&
    isNum(x.water_level_m)
  );
}

/**
 * Validate an `InundationEstimate`. The `status` field is the discriminator:
 * a valid record always carries a known status, and when the status is
 * `missing_input` the `missing_input` field names the missing input.
 */
export function isInundationEstimate(x: unknown): x is InundationEstimate {
  if (!isObject(x)) return false;
  if (!isEstimateStatus(x.status)) return false;
  const baseOk =
    isStr(x.area_id) &&
    isNum(x.year) &&
    (x.scenario_id === null || isStr(x.scenario_id)) &&
    isNum(x.value_km2) &&
    isUncertainty(x.uncertainty) &&
    (x.method === "connected" || x.method === "bathtub") &&
    (x.bathtub_km2 === null || isNum(x.bathtub_km2)) &&
    (x.missing_input === null || isStr(x.missing_input)) &&
    isEstimateInputs(x.inputs);
  if (!baseOk) return false;
  // Optional headline-delta fields: validate only when present (they are
  // absent/null on older records and on missing_input records).
  if (!isOptionalNumber(x.newly_inundated_km2)) return false;
  if (!isOptionalUncertainty(x.newly_inundated_uncertainty)) return false;
  if (!isOptionalNumber(x.baseline_km2)) return false;
  // Status-specific rule: a `missing_input` record must name the input.
  if (x.status === "missing_input" && !isStr(x.missing_input)) return false;
  return true;
}

export function isObservedSeaLevelChange(
  x: unknown
): x is ObservedSeaLevelChange {
  if (!isObject(x)) return false;
  const rp = x.reference_period;
  return (
    isStr(x.area_id) &&
    isObject(rp) &&
    isNum(rp.start_year) &&
    isNum(rp.end_year) &&
    isNum(x.change_mm) &&
    isNum(x.rate_mm_per_yr) &&
    isStr(x.source_type) &&
    isStr(x.observation_source) &&
    typeof x.reduced_accuracy === "boolean" &&
    (x.status === "ok" || x.status === "unavailable")
  );
}
