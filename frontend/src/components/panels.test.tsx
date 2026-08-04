/**
 * Task 15.8 — Testing-Library tests for the panels and lifecycle behaviours.
 *
 * Covers:
 *  - ScenarioInfoPanel rendering (storyline / warming / SLR / AR6 attribution)
 *    (Req 11.1-11.4);
 *  - SelectionGuidance text transitions (Req 10.1-10.4);
 *  - EstimatePanel status-driven messages + the newly-inundated headline
 *    (Req 5.2, 5.9, 6.8, 9.x);
 *  - ObservedChangePanel ok / unavailable / reduced-accuracy (Req 8.x);
 *  - useEstimate loading indicator + resolution (Req 9.1, 9.3).
 */
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ScenarioInfoPanel } from "./ScenarioInfoPanel";
import { SelectionGuidance } from "./SelectionGuidance";
import { EstimatePanel } from "./EstimatePanel";
import { ObservedChangePanel } from "./ObservedChangePanel";
import { SelectionProvider } from "../store/useSelection";
import { SelectionStore } from "../store/selectionStore";
import { useEstimate } from "../store/useEstimate";
import {
  makeEstimate,
  observedDavao,
  observedUnavailable,
  scenarioIntermediate,
} from "../test/fixtures";

describe("ScenarioInfoPanel (Req 11)", () => {
  it("renders storyline, warming, SLR, and AR6 attribution", () => {
    render(<ScenarioInfoPanel scenario={scenarioIntermediate} />);
    expect(screen.getByText(/near current levels/i)).toBeInTheDocument();
    expect(screen.getByText(/2\.7 °C/)).toBeInTheDocument();
    expect(screen.getByText(/2\.1–3\.5 °C/)).toBeInTheDocument();
    expect(screen.getByText(/0\.56 m/)).toBeInTheDocument();
    expect(screen.getByText(/0\.44–0\.76 m/)).toBeInTheDocument();
    expect(screen.getByText(/IPCC Sixth Assessment Report/i)).toBeInTheDocument();
  });
});

describe("SelectionGuidance transitions (Req 10)", () => {
  function renderGuidance(store: SelectionStore) {
    return render(
      <SelectionProvider store={store}>
        <SelectionGuidance />
      </SelectionProvider>
    );
  }

  it("names both outstanding when nothing is selected", () => {
    renderGuidance(new SelectionStore());
    expect(screen.getByRole("status")).toHaveTextContent(
      /coastal area and an analysis year/i
    );
  });

  it("names only the year when just the area is selected", () => {
    renderGuidance(new SelectionStore({ activeArea: "davao-city" }));
    const text = screen.getByRole("status").textContent ?? "";
    expect(text).toMatch(/analysis year/i);
    expect(text).not.toMatch(/coastal area/i);
  });

  it("clears all guidance when both are selected", () => {
    const { container } = renderGuidance(
      new SelectionStore({ activeArea: "davao-city", activeYear: 2040 })
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe("EstimatePanel status messages (Req 5.9, 6.8, 5.2)", () => {
  const noop = () => {};

  it("headlines the newly-inundated value for an ok estimate", () => {
    render(<EstimatePanel phase={{ kind: "ok", estimate: makeEstimate() }} onRetry={noop} />);
    expect(screen.getByText(/Newly-inundated land vs\. today/i)).toBeInTheDocument();
    expect(screen.getByText("8.5 km\u00b2")).toBeInTheDocument(); // headline delta
    expect(screen.getByText(/Present-day inundation baseline/i)).toHaveTextContent(
      /852\.7 km/
    );
    // absolute value is shown secondarily
    expect(screen.getByText("861.2 km\u00b2")).toBeInTheDocument();
  });

  it("shows a no-data message", () => {
    render(<EstimatePanel phase={{ kind: "no_data" }} onRetry={noop} />);
    expect(screen.getByRole("status")).toHaveTextContent(/no estimate exists/i);
  });

  it("names the missing input", () => {
    render(
      <EstimatePanel
        phase={{ kind: "missing_input", input: "projected_rslr" }}
        onRetry={noop}
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent(/projected_rslr/);
  });

  it("suppresses an invalid value", () => {
    render(<EstimatePanel phase={{ kind: "invalid" }} onRetry={noop} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/currently unavailable/i);
  });

  it("shows a loading indicator", () => {
    render(<EstimatePanel phase={{ kind: "loading" }} onRetry={noop} />);
    expect(screen.getByRole("status")).toHaveTextContent(/loading estimate/i);
  });
});

describe("ObservedChangePanel (Req 8)", () => {
  it("shows change, rate, period and source for an ok record", () => {
    render(<ObservedChangePanel observed={observedDavao} areaSelected />);
    expect(screen.getByText(/-34\.8 mm/)).toBeInTheDocument();
    expect(screen.getByText(/-7\.0 mm\/yr/)).toBeInTheDocument();
    expect(screen.getByText(/2021–2026/)).toBeInTheDocument();
    expect(screen.getByText(/UHSLC Davao/)).toBeInTheDocument();
  });

  it("reports unavailable and names the missing source", () => {
    render(<ObservedChangePanel observed={observedUnavailable} areaSelected />);
    expect(screen.getByText(/cannot be reported/i)).toBeInTheDocument();
    expect(screen.getByText(/Missing source/i)).toBeInTheDocument();
  });

  it("flags reduced accuracy for a proxy/fallback source", () => {
    render(
      <ObservedChangePanel
        observed={{ ...observedDavao, source_type: "regional_proxy", reduced_accuracy: true }}
        areaSelected
      />
    );
    expect(screen.getByText(/reduced accuracy/i)).toBeInTheDocument();
  });
});

describe("useEstimate lifecycle (Req 9.1, 9.3, 5.9)", () => {
  it("is loading immediately, then resolves to ok", async () => {
    let resolveFn: (v: ReturnType<typeof makeEstimate> | null) => void = () => {};
    const resolver = () =>
      new Promise<ReturnType<typeof makeEstimate> | null>((res) => {
        resolveFn = res;
      });
    const { result } = renderHook(() =>
      useEstimate({
        areaId: "davao-city",
        year: 2040,
        scenario: "intermediate",
        resolver,
      })
    );
    // Loading shown right away (well within 200ms).
    expect(result.current.phase.kind).toBe("loading");
    await act(async () => {
      resolveFn(makeEstimate());
    });
    await waitFor(() => expect(result.current.phase.kind).toBe("ok"));
  });

  it("maps a null resolution to no_data", async () => {
    const resolver = () => Promise.resolve(null);
    const { result } = renderHook(() =>
      useEstimate({
        areaId: "davao-city",
        year: 2040,
        scenario: "intermediate",
        resolver,
      })
    );
    await waitFor(() => expect(result.current.phase.kind).toBe("no_data"));
  });

  it("is idle until both area and year are selected", () => {
    const resolver = () => Promise.resolve(makeEstimate());
    const { result } = renderHook(() =>
      useEstimate({ areaId: null, year: null, scenario: "intermediate", resolver })
    );
    expect(result.current.phase.kind).toBe("idle");
  });
});
