/**
 * End-to-end wiring test (Task 15.7): mount the real <App/> against the ACTUAL
 * precomputed JSON in ../data (read from disk via a fetch mock), then drive the
 * full flow — select an area, a scenario, and a year — and assert the map,
 * estimate headline, series, observed-change, and scenario panels all populate.
 *
 * This proves the static selection -> map + estimate + series + observed +
 * scenario flow works together with no orphaned components, using real data.
 */
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const dataDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
  "..",
  "data"
);

beforeEach(() => {
  // Mock fetch to read the real files from the shared data directory.
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string) => {
      const rel = String(input).replace(/^data\//, "");
      const file = path.join(dataDir, rel);
      const text = readFileSync(file, "utf8");
      return {
        ok: true,
        status: 200,
        json: async () => JSON.parse(text),
      } as Response;
    })
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("App end-to-end with real data", () => {
  it("drives the full selection flow and populates every panel", async () => {
    const user = userEvent.setup();
    render(<App />);

    // Header always renders.
    expect(
      screen.getByRole("heading", { name: /coastal sea level map/i })
    ).toBeInTheDocument();

    // Wait for data load: the area selector appears.
    const areaSelect = await screen.findByRole("combobox");

    // Guidance initially names both outstanding selections.
    expect(screen.getByText(/Please select a coastal area/i)).toBeInTheDocument();

    // Select an area (Davao City) and a projected year (2050).
    await user.selectOptions(areaSelect, "davao-city");
    await user.click(screen.getByRole("button", { name: /2050/ }));

    // Estimate headline appears (newly-inundated vs today), scoped to the
    // estimate panel to avoid matching the series/footer copy.
    const estimateSection = screen
      .getByRole("heading", { name: /Inundation estimate/i })
      .closest("section")!;
    await waitFor(() =>
      expect(
        within(estimateSection).getByText(/Newly-inundated land vs\. today/i)
      ).toBeInTheDocument()
    );
    // km² values are shown (headline delta, baseline, absolute, range).
    expect(
      within(estimateSection).getAllByText(/km²/).length
    ).toBeGreaterThan(0);

    // Scenario panel shows the default (intermediate) scenario facts.
    const scenarioSection = screen
      .getByRole("heading", { name: /Scenario:/i })
      .closest("section")!;
    expect(
      within(scenarioSection).getByText(/IPCC Sixth Assessment Report/i)
    ).toBeInTheDocument();

    // Series table renders all five years.
    const seriesSection = screen
      .getByRole("heading", { name: /Land area across years/i })
      .closest("section")!;
    for (const y of [2021, 2026, 2030, 2040, 2050]) {
      expect(within(seriesSection).getByText(String(y))).toBeInTheDocument();
    }

    // Observed-change panel populated (Davao has an "ok" record).
    const observedSection = screen
      .getByRole("heading", { name: /Recent observed change/i })
      .closest("section")!;
    expect(within(observedSection).getByText(/2021–2026/)).toBeInTheDocument();

    // Map iframe configured with CoastalDEM + water-level layer.
    const iframe = document.querySelector("iframe.map-frame") as HTMLIFrameElement;
    expect(iframe).not.toBeNull();
    expect(iframe.src).toContain("elevation-model=coastaldem");
    expect(iframe.src).toContain("layer=water-level");

    // Guidance cleared once both area + year are selected.
    await waitFor(() =>
      expect(
        screen.queryByText(/Please select/i)
      ).not.toBeInTheDocument()
    );
  });
});
