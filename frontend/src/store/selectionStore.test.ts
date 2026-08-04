/**
 * Task 13.5 — property-style + example tests for the SelectionStore.
 *
 * Verifies:
 *  - single-active semantics for area and year (the last selection wins), and
 *  - stale-response discarding: under rapid selection changes, only a response
 *    tagged with the current generation is applied (Req 4.3, 4.4, 5.6).
 */
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { SelectionStore } from "./selectionStore";
import type { AnalysisYearValue } from "../models";

describe("SelectionStore single-active semantics", () => {
  it("area: the last selected value always wins (Req 4.3-4.4)", () => {
    fc.assert(
      fc.property(
        fc.array(fc.constantFrom("a", "b", "c", "d", null), { minLength: 1 }),
        (events) => {
          const store = new SelectionStore();
          for (const v of events) store.setArea(v);
          expect(store.getState().activeArea).toBe(events[events.length - 1]);
        }
      )
    );
  });

  it("year: the last selected value always wins", () => {
    const years: AnalysisYearValue[] = [2021, 2026, 2030, 2040, 2050];
    fc.assert(
      fc.property(
        fc.array(fc.constantFrom(...years), { minLength: 1 }),
        (events) => {
          const store = new SelectionStore();
          for (const y of events) store.setYear(y);
          expect(store.getState().activeYear).toBe(events[events.length - 1]);
        }
      )
    );
  });

  it("ignores unsupported years", () => {
    const store = new SelectionStore();
    // @ts-expect-error deliberately passing an invalid year
    store.setYear(1999);
    expect(store.getState().activeYear).toBeNull();
  });

  it("generation only advances on a real change (no-op re-selection)", () => {
    const store = new SelectionStore();
    store.setArea("a");
    const g1 = store.getGeneration();
    store.setArea("a"); // no-op
    expect(store.getGeneration()).toBe(g1);
    store.setArea("b");
    expect(store.getGeneration()).toBe(g1 + 1);
  });
});

describe("SelectionStore stale-response discarding (Req 5.6)", () => {
  it("only the response for the current generation is applied", () => {
    fc.assert(
      fc.property(
        fc.array(fc.constantFrom("a", "b", "c", "d"), { minLength: 1 }),
        fc.array(fc.nat(), { minLength: 0 }),
        (events, shuffleSeed) => {
          const store = new SelectionStore();
          const pending: { gen: number; value: string }[] = [];
          // Each selection change spawns a "request" tagged with the generation
          // at the moment it started.
          for (const v of events) {
            store.setArea(v);
            pending.push({ gen: store.getGeneration(), value: v });
          }
          // Resolve the pending responses in an arbitrary order.
          const order = [...pending.keys()].sort(
            (i, j) =>
              ((shuffleSeed[i] ?? i) % 7) - ((shuffleSeed[j] ?? j) % 7)
          );
          let applied: string | null = null;
          for (const idx of order) {
            const p = pending[idx];
            if (!store.isStale(p.gen)) applied = p.value; // discard stale
          }
          // Whatever was applied must match the current active selection.
          expect(applied).toBe(store.getState().activeArea);
        }
      )
    );
  });
});
