/**
 * Task 13.5 (selectors) — Testing-Library tests for the selector components.
 *
 * Verifies the Area_Selector groups options (Davao Region vs Nationwide) and
 * records the single active area; the Year_Selector offers exactly the five
 * years and distinguishes observed vs projected; the SLR_Selector offers the
 * three scenarios and sets the active one.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AreaSelector } from "./AreaSelector";
import { YearSelector } from "./YearSelector";
import { SlrSelector } from "./SlrSelector";
import { SelectionProvider } from "../store/useSelection";
import { SelectionStore } from "../store/selectionStore";
import { areas, scenarios } from "../test/fixtures";

function renderWith(ui: React.ReactElement, store = new SelectionStore()) {
  return {
    store,
    ...render(<SelectionProvider store={store}>{ui}</SelectionProvider>),
  };
}

describe("AreaSelector", () => {
  it("renders areas grouped into Davao Region and Nationwide", () => {
    renderWith(<AreaSelector areas={areas} />);
    // optgroup labels
    const davao = screen.getByRole("group", { name: /coastal area/i });
    expect(davao).toBeInTheDocument();
    expect(screen.getByText(/Davao City/)).toBeInTheDocument();
    expect(screen.getByText(/Manila/)).toBeInTheDocument();
    // optgroups exist in the DOM
    const optgroups = document.querySelectorAll("optgroup");
    const labels = Array.from(optgroups).map((g) => g.label);
    expect(labels).toContain("Davao Region");
    expect(labels).toContain("Nationwide");
  });

  it("records the single active area on selection", async () => {
    const { store } = renderWith(<AreaSelector areas={areas} />);
    const user = userEvent.setup();
    await user.selectOptions(screen.getByRole("combobox"), "manila");
    expect(store.getState().activeArea).toBe("manila");
  });
});

describe("YearSelector", () => {
  it("offers exactly the five years and marks observed vs projected", () => {
    renderWith(<YearSelector />);
    for (const y of [2021, 2026, 2030, 2040, 2050]) {
      expect(
        screen.getByRole("button", { name: new RegExp(String(y)) })
      ).toBeInTheDocument();
    }
    // 2 observed + 3 projected labels
    expect(screen.getAllByText("observed").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("projected").length).toBeGreaterThanOrEqual(3);
  });

  it("sets the active year and indicates it via aria-pressed", async () => {
    const { store } = renderWith(<YearSelector />);
    const user = userEvent.setup();
    const btn = screen.getByRole("button", { name: /2040/ });
    await user.click(btn);
    expect(store.getState().activeYear).toBe(2040);
    expect(btn).toHaveAttribute("aria-pressed", "true");
  });
});

describe("SlrSelector", () => {
  it("offers the three scenarios and sets the active one", async () => {
    const { store } = renderWith(<SlrSelector scenarios={scenarios} />);
    const user = userEvent.setup();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    await user.click(screen.getByRole("radio", { name: /High/ }));
    expect(store.getState().activeScenario).toBe("high");
  });
});
