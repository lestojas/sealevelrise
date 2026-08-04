/**
 * useEstimate — the request lifecycle for a single InundationEstimate
 * (Tasks 15.1 + 15.6; Req 5.6-5.10, 6.8, 9.1-9.5).
 *
 * Even though the whole site is static (all estimates live in one JSON file),
 * the UI still models a proper *request lifecycle* so the loading/feedback and
 * error-handling requirements are honoured and testable:
 *   - loading indicator shown as soon as a request starts (well within 200ms);
 *   - a 10s "currently unavailable" fallback (Req 5.8);
 *   - a 30s hard timeout that cancels the request (Req 9.4);
 *   - request failure surfaces an error with a retry control (Req 9.5);
 *   - `no_data` / `missing_input` / `invalid` statuses map to messages
 *     (Req 5.9, 5.10, 6.8);
 *   - responses for a superseded selection are discarded (Req 5.6) using a
 *     monotonic request sequence.
 *
 * The `resolver` is injected so the AppShell can supply a cached fetch of
 * estimates.json while tests supply a controllable async function.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { InundationEstimate, ScenarioId } from "../models";

/** A function that resolves the estimate for a selection (or null if absent). */
export type EstimateResolver = (
  areaId: string,
  scenario: ScenarioId,
  year: number,
  signal: AbortSignal
) => Promise<InundationEstimate | null>;

export type EstimatePhase =
  | { kind: "idle" } // area or year not yet selected
  | { kind: "loading" }
  | { kind: "ok"; estimate: InundationEstimate }
  | { kind: "no_data" }
  | { kind: "missing_input"; input: string }
  | { kind: "invalid" }
  | { kind: "unavailable" } // 10s elapsed with no response
  | { kind: "timeout" } // 30s hard cancel
  | { kind: "error"; message: string };

export interface UseEstimateOptions {
  areaId: string | null;
  year: number | null;
  scenario: ScenarioId;
  resolver: EstimateResolver;
  /** ms before showing "currently unavailable" (default 10s, Req 5.8). */
  unavailableMs?: number;
  /** ms before cancelling the request (default 30s, Req 9.4). */
  timeoutMs?: number;
}

export interface UseEstimateResult {
  phase: EstimatePhase;
  /** Re-issue the same request (for error/timeout retry controls, Req 9.5). */
  retry: () => void;
  /** True while a request is in flight (used to disable new requests, Req 9.2). */
  isLoading: boolean;
}

export function useEstimate({
  areaId,
  year,
  scenario,
  resolver,
  unavailableMs = 10_000,
  timeoutMs = 30_000,
}: UseEstimateOptions): UseEstimateResult {
  const [phase, setPhase] = useState<EstimatePhase>({ kind: "idle" });
  const [retryNonce, setRetryNonce] = useState(0);
  // Monotonic request id: only the latest request may apply its result.
  const requestSeq = useRef(0);

  const retry = useCallback(() => setRetryNonce((n) => n + 1), []);

  useEffect(() => {
    // Nothing to request until both an area and a year are chosen.
    if (!areaId || year === null) {
      setPhase({ kind: "idle" });
      return;
    }

    const myId = ++requestSeq.current;
    const isStale = () => myId !== requestSeq.current;
    const controller = new AbortController();

    setPhase({ kind: "loading" });

    // Soft 10s "unavailable" fallback — keeps the selection (Req 5.8).
    const unavailableTimer = setTimeout(() => {
      if (!isStale()) setPhase({ kind: "unavailable" });
    }, unavailableMs);

    // Hard 30s timeout — cancels the request (Req 9.4).
    const timeoutTimer = setTimeout(() => {
      if (!isStale()) {
        controller.abort();
        setPhase({ kind: "timeout" });
      }
    }, timeoutMs);

    resolver(areaId, scenario, year, controller.signal)
      .then((estimate) => {
        if (isStale()) return; // superseded selection: discard (Req 5.6)
        clearTimeout(unavailableTimer);
        clearTimeout(timeoutTimer);
        setPhase(classify(estimate));
      })
      .catch((err) => {
        if (isStale()) return;
        clearTimeout(unavailableTimer);
        clearTimeout(timeoutTimer);
        // An abort from our own timeout is already reported as "timeout".
        if (controller.signal.aborted) return;
        setPhase({ kind: "error", message: String(err?.message ?? err) });
      });

    return () => {
      // On cleanup (selection change / unmount), invalidate + abort.
      requestSeq.current++;
      clearTimeout(unavailableTimer);
      clearTimeout(timeoutTimer);
      controller.abort();
    };
  }, [areaId, year, scenario, resolver, retryNonce, unavailableMs, timeoutMs]);

  return { phase, retry, isLoading: phase.kind === "loading" };
}

/** Map a resolved estimate (or null) to a display phase. */
function classify(estimate: InundationEstimate | null): EstimatePhase {
  if (estimate === null) return { kind: "no_data" };
  switch (estimate.status) {
    case "no_data":
      return { kind: "no_data" };
    case "missing_input":
      return {
        kind: "missing_input",
        input: estimate.missing_input ?? "an unspecified input",
      };
    case "invalid":
      return { kind: "invalid" };
    case "ok":
    default: {
      // Guard against negative / non-numeric values (Req 5.10).
      if (
        typeof estimate.value_km2 !== "number" ||
        !Number.isFinite(estimate.value_km2) ||
        estimate.value_km2 < 0
      ) {
        return { kind: "invalid" };
      }
      return { kind: "ok", estimate };
    }
  }
}
