/**
 * Task 14.2 — integration tests for the Climate Central map wrapper.
 *
 * Verifies (1-3 representative examples):
 *  - the configured embed URL contains the expected parameters and the correct
 *    scenario mapping, and is centred on the area extent (Req 2.1, 2.4, 2.5, 4.5);
 *  - the 10s load-timeout -> "unavailable" -> retry (capped at 3) flow
 *    (Req 1.4-1.5).
 */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ClimateCentralMap } from "./ClimateCentralMap";
import {
  buildClimateCentralUrl,
  buildParams,
} from "../config/climateCentral";
import { areaDavao } from "../test/fixtures";

describe("Climate Central URL configuration", () => {
  it("includes CoastalDEM, Water Level layer, surge off, median percentile", () => {
    const params = buildParams({
      center: areaDavao.center,
      extent: areaDavao.extent,
      year: 2040,
      scenario: "intermediate",
      waterLevelM: 0.83,
    });
    expect(params["elevation-model"]).toBe("coastaldem");
    expect(params.layer).toBe("water-level");
    expect(params.surge).toBe("off");
    expect(params.percentile).toBe("50");
    expect(params["forecast-year"]).toBe("2040");
    expect(params["water-level"]).toBe("0.830");
    // centred on the area
    expect(params.ll).toBe("7.0700,125.6100");
  });

  it("maps each scenario to its pollution/pathway", () => {
    const mk = (scenario: "low" | "intermediate" | "high") =>
      buildParams({
        center: areaDavao.center,
        extent: areaDavao.extent,
        year: 2050,
        scenario,
      });
    expect(mk("low").pathway).toBe("ssp126");
    expect(mk("intermediate").pathway).toBe("ssp245");
    expect(mk("high").pathway).toBe("ssp585");
    expect(mk("high").pollution).toBe("extreme");
  });

  it("builds a coastal.climatecentral.org URL string with the params", () => {
    const url = buildClimateCentralUrl({
      center: areaDavao.center,
      extent: areaDavao.extent,
      year: 2030,
      scenario: "low",
    });
    expect(url).toContain("https://coastal.climatecentral.org/map?");
    expect(url).toContain("elevation-model=coastaldem");
    expect(url).toContain("layer=water-level");
  });
});

describe("Climate Central map load timeout + retry", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows unavailable after the timeout, allows retry, and caps at 3", () => {
    render(
      <ClimateCentralMap
        area={areaDavao}
        year={2040}
        scenario="intermediate"
        loadTimeoutMs={1000}
        maxRetries={3}
      />
    );
    // Initially loading.
    expect(screen.getByText(/Loading map/i)).toBeInTheDocument();

    // Trip the load timeout -> unavailable + retry control.
    act(() => vi.advanceTimersByTime(1000));
    expect(screen.getByRole("alert")).toHaveTextContent(/unavailable/i);
    expect(screen.getByRole("button", { name: /Retry \(3 left\)/ })).toBeInTheDocument();

    // Retry 3 times; each returns to loading then times out again.
    for (let left = 3; left >= 1; left--) {
      fireEvent.click(screen.getByRole("button", { name: new RegExp(`Retry \\(${left} left\\)`) }));
      act(() => vi.advanceTimersByTime(1000));
    }
    // After 3 retries the retry control is gone (cap reached).
    expect(screen.queryByRole("button", { name: /Retry/ })).not.toBeInTheDocument();
    expect(screen.getByText(/Retry limit reached/i)).toBeInTheDocument();
  });
});
