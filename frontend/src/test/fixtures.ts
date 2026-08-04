/**
 * Small, hand-built fixtures for component/behaviour tests. Kept minimal and
 * representative (not the full 20-area registry — that is validated by the
 * Python registry tests).
 */
import type {
  CoastalArea,
  InundationEstimate,
  LandAreaSeries,
  ObservedSeaLevelChange,
  SlrScenario,
} from "../models";

export const areaDavao: CoastalArea = {
  id: "davao-city",
  name: "Davao City",
  province: "Davao del Sur",
  group: "Davao Region",
  associated_station: "Davao",
  source_type: "local",
  center: { lat: 7.07, lon: 125.61 },
  extent: { min_lat: 6.87, min_lon: 125.41, max_lat: 7.27, max_lon: 125.81 },
  dem_provenance: {
    primary_dem_covers: true,
    dem_used: "primary",
    dem_source: "FABDEM",
    dem_resolution_m: 30,
    dem_vertical_rmse_m: 1.5,
    comparability: "comparable",
    fallback_approved_by: null,
  },
};

export const areaManila: CoastalArea = {
  ...areaDavao,
  id: "manila",
  name: "Manila",
  province: "Metro Manila",
  group: "Nationwide",
  associated_station: "Manila",
  center: { lat: 14.58, lon: 120.96 },
  extent: { min_lat: 14.38, min_lon: 120.76, max_lat: 14.78, max_lon: 121.16 },
};

export const areas: CoastalArea[] = [areaDavao, areaManila];

export const scenarioIntermediate: SlrScenario = {
  id: "intermediate",
  label: "Intermediate (SSP2-4.5)",
  ipcc_basis: "SSP2-4.5",
  cc_pollution_setting: "Moderate",
  scenario_info: {
    storyline:
      "CO2 emissions remain near current levels until mid-century, then decline.",
    warming_2100: { value_c: 2.7, likely_range_c: { low: 2.1, high: 3.5 } },
    slr_2100_m: { value_m: 0.56, likely_range_m: { low: 0.44, high: 0.76 } },
    source: "IPCC Sixth Assessment Report (AR6)",
  },
};

export const scenarioLow: SlrScenario = {
  ...scenarioIntermediate,
  id: "low",
  label: "Low (SSP1-2.6)",
  ipcc_basis: "SSP1-2.6",
};
export const scenarioHigh: SlrScenario = {
  ...scenarioIntermediate,
  id: "high",
  label: "High (SSP5-8.5)",
  ipcc_basis: "SSP5-8.5",
};
export const scenarios: SlrScenario[] = [
  scenarioLow,
  scenarioIntermediate,
  scenarioHigh,
];

export function makeEstimate(
  overrides: Partial<InundationEstimate> = {}
): InundationEstimate {
  return {
    area_id: "davao-city",
    year: 2040,
    scenario_id: "intermediate",
    status: "ok",
    value_km2: 861.2,
    uncertainty: { low_km2: 855.0, high_km2: 867.0 },
    method: "connected",
    bathtub_km2: 900.0,
    missing_input: null,
    newly_inundated_km2: 8.5,
    newly_inundated_uncertainty: { low_km2: 6.0, high_km2: 11.0 },
    baseline_km2: 852.7,
    inputs: {
      dem_used: "primary",
      dem_source: "FABDEM",
      dem_resolution_m: 30,
      dem_vertical_rmse_m: 1.5,
      comparability: "comparable",
      vertical_datum: "MHHW",
      tidal_datum: "MHHW",
      slr_scenario: "intermediate",
      connectivity_rule: "connected",
      year_kind: "projected",
      water_level_m: 0.83,
    },
    ...overrides,
  };
}

export const seriesDavaoIntermediate: LandAreaSeries = {
  area_id: "davao-city",
  scenario_id: "intermediate",
  baseline_km2: 852.7,
  points: [
    { year: 2021, kind: "observed", value_km2: 852.7, uncertainty: { low_km2: 0, high_km2: 856 }, newly_inundated_km2: 0, newly_inundated_uncertainty: { low_km2: 0, high_km2: 0 } },
    { year: 2026, kind: "observed", value_km2: 852.7, uncertainty: { low_km2: 0, high_km2: 856 }, newly_inundated_km2: 0, newly_inundated_uncertainty: { low_km2: 0, high_km2: 0 } },
    { year: 2030, kind: "projected", value_km2: 855.1, uncertainty: { low_km2: 852, high_km2: 858 }, newly_inundated_km2: 2.4, newly_inundated_uncertainty: { low_km2: 1, high_km2: 4 } },
    { year: 2040, kind: "projected", value_km2: 861.2, uncertainty: { low_km2: 855, high_km2: 867 }, newly_inundated_km2: 8.5, newly_inundated_uncertainty: { low_km2: 6, high_km2: 11 } },
    { year: 2050, kind: "projected", value_km2: 870.0, uncertainty: { low_km2: 862, high_km2: 878 }, newly_inundated_km2: 17.3, newly_inundated_uncertainty: { low_km2: 12, high_km2: 22 } },
  ],
};

export const observedDavao: ObservedSeaLevelChange = {
  area_id: "davao-city",
  reference_period: { start_year: 2021, end_year: 2026 },
  change_mm: -34.8,
  rate_mm_per_yr: -7.0,
  source_type: "local",
  observation_source: "UHSLC Davao (#372)",
  reduced_accuracy: false,
  status: "ok",
};

export const observedUnavailable: ObservedSeaLevelChange = {
  ...observedDavao,
  area_id: "jolo",
  observation_source: "No 2021-2026 fast-delivery data.",
  status: "unavailable",
};
