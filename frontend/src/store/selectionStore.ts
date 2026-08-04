/**
 * SelectionStore — the single source of truth for the user's active selection.
 *
 * The whole UI (selectors, map, and every panel) reads from and writes to this
 * one store, so there is exactly one place that knows the currently-active
 * Coastal_Area, Analysis_Year, and SLR_Scenario. This directly implements the
 * "single active area / single active year" semantics (Req 3.3, 4.3-4.4) and
 * is where we manage the request lifecycle used to discard stale estimate
 * responses when the user changes selection quickly (Req 5.6).
 *
 * Design notes for future readers:
 *  - The store is deliberately framework-agnostic (a plain class with
 *    subscribe/getState). That keeps it trivially unit-/property-testable
 *    without React. A thin React hook (`useSelection`) adapts it to components
 *    via `useSyncExternalStore`.
 *  - Every state mutation bumps a monotonically-increasing `generation`
 *    counter. Async work (fetching an estimate) captures the generation at the
 *    moment it starts; when it resolves it checks `isStale(captured)` and drops
 *    the result if the selection has moved on. This is the "cancel stale
 *    requests" mechanism.
 *  - `activeScenario` always has a value (defaults to "intermediate") because a
 *    scenario is never an "outstanding" selection in the guidance (Req 10 only
 *    tracks area + year). Area and year start unselected (null).
 */
import type { AnalysisYearValue, ScenarioId } from "../models";
import { ANALYSIS_YEARS } from "../models";

export interface SelectionState {
  /** Active Coastal_Area id (from areas.json), or null when none chosen. */
  activeArea: string | null;
  /** Active Analysis_Year (one of the five), or null when none chosen. */
  activeYear: AnalysisYearValue | null;
  /** Active SLR_Scenario. Always set; defaults to "intermediate". */
  activeScenario: ScenarioId;
}

export const DEFAULT_SCENARIO: ScenarioId = "intermediate";

/** A change listener; receives no args and re-reads via getState(). */
type Listener = () => void;

function isValidYear(year: number): year is AnalysisYearValue {
  return (ANALYSIS_YEARS as readonly number[]).includes(year);
}

export class SelectionStore {
  private state: SelectionState;
  private listeners = new Set<Listener>();
  /**
   * Monotonic counter bumped on every mutation. Used to tag in-flight requests
   * so responses that belong to a superseded selection can be discarded.
   */
  private generation = 0;

  constructor(initial: Partial<SelectionState> = {}) {
    this.state = {
      activeArea: initial.activeArea ?? null,
      activeYear: initial.activeYear ?? null,
      activeScenario: initial.activeScenario ?? DEFAULT_SCENARIO,
    };
  }

  /** Current immutable snapshot. Reference changes only when state changes. */
  getState = (): SelectionState => this.state;

  /** The current request generation (increments on every real change). */
  getGeneration = (): number => this.generation;

  /**
   * True if `capturedGeneration` is older than the current generation, i.e. the
   * selection changed since the async work started and its result is stale.
   */
  isStale = (capturedGeneration: number): boolean =>
    capturedGeneration !== this.generation;

  /** Subscribe to changes; returns an unsubscribe function. */
  subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  /**
   * Select a Coastal_Area. Enforces single-active semantics: setting an area
   * simply replaces whatever was active before (Req 4.3-4.4). A no-op when the
   * same area is re-selected, so we don't needlessly invalidate requests.
   */
  setArea(areaId: string | null): void {
    if (this.state.activeArea === areaId) return;
    this.state = { ...this.state, activeArea: areaId };
    this.bump();
  }

  /** Select an Analysis_Year (single-active). Ignores unsupported years. */
  setYear(year: AnalysisYearValue | null): void {
    if (year !== null && !isValidYear(year)) return;
    if (this.state.activeYear === year) return;
    this.state = { ...this.state, activeYear: year };
    this.bump();
  }

  /** Select the active SLR_Scenario used for estimates and the map. */
  setScenario(scenario: ScenarioId): void {
    if (this.state.activeScenario === scenario) return;
    this.state = { ...this.state, activeScenario: scenario };
    this.bump();
  }

  /** Increment the generation and notify subscribers. */
  private bump(): void {
    this.generation += 1;
    for (const listener of this.listeners) listener();
  }
}

/**
 * Create a debouncer that coalesces rapid calls: only the last scheduled action
 * within `delayMs` runs. Used so a burst of selection changes triggers a single
 * estimate fetch instead of one per keystroke/click (Req 5.6, 9.2).
 *
 * Returns a `run` function plus a `cancel` to clear a pending call (e.g. on
 * unmount). Uses window timers so fake timers in tests can control it.
 */
export function createDebouncer(delayMs: number) {
  let handle: ReturnType<typeof setTimeout> | undefined;
  const cancel = () => {
    if (handle !== undefined) {
      clearTimeout(handle);
      handle = undefined;
    }
  };
  const run = (action: () => void) => {
    cancel();
    handle = setTimeout(() => {
      handle = undefined;
      action();
    }, delayMs);
  };
  return { run, cancel };
}
