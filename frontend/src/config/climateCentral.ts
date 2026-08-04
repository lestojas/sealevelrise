/**
 * Centralized, best-effort configuration for embedding the Climate Central
 * Coastal Risk Screening Tool (coastal.climatecentral.org).
 *
 * IMPORTANT — read before adjusting:
 * The exact query-parameter vocabulary of the Coastal Risk Screening Tool's
 * embed is NOT fully publicly documented. The parameter names below are a
 * deliberate, clearly-commented BEST-EFFORT so the mapping lives in one place
 * and can be corrected later without touching component code. If Climate
 * Central's real embed params differ, update the constants and `buildParams`
 * here only.
 *
 * Design intent (from design.md "Climate Central Embedding & Configuration"):
 *   - Elevation dataset ....... CoastalDEM               (Req 2.1)
 *   - Map layer ............... Water Level layer          (Req 2.2)
 *   - Water level value ....... Year_Water_Level (meters)  (Req 2.3)
 *   - Storm surge ............. EXCLUDED                    (Req 2.4)
 *   - Projection percentile ... median / central estimate  (Req 2.5)
 *   - Emissions scenario ...... mapped from active SLR_Scenario (Req 2.6-2.7)
 *
 * The map is a *supporting visualization* only. The authoritative, reproducible
 * number is the FABDEM-based estimate; the map (on CoastalDEM) stays consistent
 * with it through the shared Year_Water_Level, not through a shared DEM.
 */
import type { Extent, LatLon, ScenarioId } from "../models";

/** Base map URL. Falls back to a sensible coastal.climatecentral.org map. */
export const CLIMATE_CENTRAL_BASE = "https://coastal.climatecentral.org/map";

/** Persistent attribution text (Req 1.6). */
export const CLIMATE_CENTRAL_ATTRIBUTION =
  "Map \u00a9 Climate Central \u2014 Coastal Risk Screening Tool (coastal.climatecentral.org)";

/**
 * Best-effort mapping: app SLR_Scenario -> Climate Central pollution/emissions
 * setting and the underlying IPCC AR6 SSP pathway. (design.md scenario table.)
 */
export const SCENARIO_TO_CC: Record<
  ScenarioId,
  { pollution: string; pathway: string }
> = {
  low: { pollution: "low", pathway: "ssp126" },
  intermediate: { pollution: "moderate", pathway: "ssp245" },
  high: { pollution: "extreme", pathway: "ssp585" },
};

/**
 * Choose a zoom level that comfortably frames an area's extent. Small municipal
 * extents (~0.3-0.5 deg span) map to ~z10-11; larger ones zoom out. This is a
 * simple, documented heuristic (not a Climate Central-defined value).
 */
export function zoomForExtent(extent: Extent): number {
  const latSpan = Math.abs(extent.max_lat - extent.min_lat);
  const lonSpan = Math.abs(extent.max_lon - extent.min_lon);
  const span = Math.max(latSpan, lonSpan, 0.01);
  // ~ log2(360 / span), clamped to a friendly city-scale range.
  const z = Math.log2(360 / span);
  return Math.round(Math.min(12, Math.max(8, z)));
}

export interface MapConfig {
  center: LatLon;
  extent: Extent;
  year: number;
  scenario: ScenarioId;
  /** Year_Water_Level in meters (from the estimate inputs); optional. */
  waterLevelM?: number | null;
}

/**
 * Build the query parameters for the embed as a plain record, so it is easy to
 * assert on in tests and to serialize. Values are strings (URL params).
 */
export function buildParams(config: MapConfig): Record<string, string> {
  const cc = SCENARIO_TO_CC[config.scenario];
  const params: Record<string, string> = {
    // Center + zoom to the selected area's extent (Req 4.5).
    ll: `${config.center.lat.toFixed(4)},${config.center.lon.toFixed(4)}`,
    z: String(zoomForExtent(config.extent)),
    // Elevation dataset = CoastalDEM (Req 2.1).
    "elevation-model": "coastaldem",
    // Water Level map layer (Req 2.2).
    layer: "water-level",
    // Median / central-estimate percentile (Req 2.5).
    percentile: "50",
    // Storm surge excluded (Req 2.4).
    surge: "off",
    // Emissions/pollution scenario mapped from the active SLR_Scenario (Req 2.6).
    pollution: cc.pollution,
    pathway: cc.pathway,
    // Analysis year drives the projection horizon.
    "forecast-year": String(config.year),
  };
  // Water level value = Year_Water_Level (Req 2.3), when known.
  if (config.waterLevelM !== undefined && config.waterLevelM !== null) {
    params["water-level"] = config.waterLevelM.toFixed(3);
  }
  return params;
}

/** Build the full embed URL string from the active selection. */
export function buildClimateCentralUrl(config: MapConfig): string {
  const params = buildParams(config);
  const qs = Object.entries(params)
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v)}`)
    .join("&");
  return `${CLIMATE_CENTRAL_BASE}?${qs}`;
}
