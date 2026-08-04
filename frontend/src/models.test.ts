/**
 * Task 2.4 - unit tests / type guards for TypeScript model parsing.
 *
 * Verify the runtime guard functions accept valid records and reject malformed
 * ones, including discriminating an InundationEstimate on each `status` value.
 *
 * _Requirements: 5.8, 5.9, 5.10_
 */
import { describe, expect, it } from "vitest";
import {
  isCoastalArea,
  isEstimateStatus,
  isInundationEstimate,
  isObservedSeaLevelChange,
  isSlrScenario,
  type CoastalArea,
  type EstimateStatus,
  type InundationEstimate,
  type ObservedSeaLevelChange,
  type SlrScenario,
} from "./models";

const validArea: CoastalArea = {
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

const validScenario: SlrScenario = {
  id: "low",
  label: "Low (SSP1-2.6)",
  ipcc_basis: "SSP1-2.6",
  cc_pollution_setting: "Low / moderate cuts",
  scenario_info: {
    storyline: "Strong cuts; CO2 net zero ~2075",
    warming_2100: { value_c: 1.8, likely_range_c: { low: 1.3, high: 2.4 } },
    slr_2100_m: { value_m: 0.44, likely_range_m: { low: 0.32, high: 0.62 } },
    source: "IPCC Sixth Assessment Report (AR6)",
  },
};

function makeEstimate(status: EstimateStatus): InundationEstimate {
  return {
    area_id: "davao-city",
    year: 2040,
    scenario_id: "intermediate",
    status,
    value_km2: 12.3,
    uncertainty: { low_km2: 10.1, high_km2: 14.7 },
    method: "connected",
    bathtub_km2: 15,
    missing_input: status === "missing_input" ? "projected_rslr" : null,
    inputs: {
      dem_used: "primary",
      dem_source: "FABDEM",
      dem_resolution_m: 30,
      dem_vertical_rmse_m: 1.5,
      comparability: "comparable",
      vertical_datum: "EGM2008->MHHW",
      tidal_datum: "MHHW",
      slr_scenario: "intermediate",
      connectivity_rule: "connected",
      year_kind: "projected",
      water_level_m: 0.72,
    },
  };
}

const validObserved: ObservedSeaLevelChange = {
  area_id: "davao-city",
  reference_period: { start_year: 2021, end_year: 2026 },
  change_mm: 20,
  rate_mm_per_yr: 4,
  source_type: "local",
  observation_source: "Davao",
  reduced_accuracy: false,
  status: "ok",
};

describe("isEstimateStatus", () => {
  it("accepts each known status", () => {
    for (const s of ["ok", "no_data", "missing_input", "invalid"]) {
      expect(isEstimateStatus(s)).toBe(true);
    }
  });
  it("rejects unknown/non-string statuses", () => {
    expect(isEstimateStatus("pending")).toBe(false);
    expect(isEstimateStatus(42)).toBe(false);
    expect(isEstimateStatus(null)).toBe(false);
  });
});

describe("isCoastalArea", () => {
  it("accepts a valid area", () => {
    expect(isCoastalArea(validArea)).toBe(true);
  });
  it("rejects a wrong group", () => {
    expect(isCoastalArea({ ...validArea, group: "Elsewhere" })).toBe(false);
  });
  it("rejects a missing nested extent", () => {
    const { extent, ...rest } = validArea;
    void extent;
    expect(isCoastalArea(rest)).toBe(false);
  });
  it("rejects malformed dem_provenance", () => {
    expect(
      isCoastalArea({
        ...validArea,
        dem_provenance: { ...validArea.dem_provenance, dem_used: "guess" },
      })
    ).toBe(false);
  });
  it("rejects non-objects", () => {
    expect(isCoastalArea(null)).toBe(false);
    expect(isCoastalArea("davao")).toBe(false);
  });
});

describe("isSlrScenario", () => {
  it("accepts a valid scenario", () => {
    expect(isSlrScenario(validScenario)).toBe(true);
  });
  it("rejects an unknown id", () => {
    expect(isSlrScenario({ ...validScenario, id: "extreme" })).toBe(false);
  });
  it("rejects malformed scenario_info", () => {
    expect(
      isSlrScenario({
        ...validScenario,
        scenario_info: { ...validScenario.scenario_info, warming_2100: {} },
      })
    ).toBe(false);
  });
});

describe("isInundationEstimate", () => {
  it("accepts a valid estimate for each status", () => {
    for (const s of ["ok", "no_data", "missing_input", "invalid"] as EstimateStatus[]) {
      expect(isInundationEstimate(makeEstimate(s))).toBe(true);
    }
  });
  it("rejects an unknown status discriminator", () => {
    expect(isInundationEstimate({ ...makeEstimate("ok"), status: "pending" })).toBe(false);
  });
  it("rejects a missing_input status without a named input", () => {
    const bad = { ...makeEstimate("missing_input"), missing_input: null };
    expect(isInundationEstimate(bad)).toBe(false);
  });
  it("rejects when required numeric field is non-numeric", () => {
    expect(isInundationEstimate({ ...makeEstimate("ok"), value_km2: "n/a" })).toBe(false);
  });
  it("rejects malformed nested inputs", () => {
    const bad = { ...makeEstimate("ok"), inputs: { ...makeEstimate("ok").inputs, dem_used: "?" } };
    expect(isInundationEstimate(bad)).toBe(false);
  });
});

describe("isObservedSeaLevelChange", () => {
  it("accepts a valid ok record", () => {
    expect(isObservedSeaLevelChange(validObserved)).toBe(true);
  });
  it("accepts an unavailable record", () => {
    expect(
      isObservedSeaLevelChange({ ...validObserved, status: "unavailable" })
    ).toBe(true);
  });
  it("rejects an unknown status", () => {
    expect(isObservedSeaLevelChange({ ...validObserved, status: "maybe" })).toBe(false);
  });
  it("rejects a malformed reference_period", () => {
    expect(
      isObservedSeaLevelChange({ ...validObserved, reference_period: { start_year: 2021 } })
    ).toBe(false);
  });
});
