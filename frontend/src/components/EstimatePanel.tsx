/**
 * EstimatePanel (Task 15.1, Req 5.1-5.2, 5.11, 6.7-6.8, 9.1-9.5).
 *
 * Presents the inundation estimate for the active selection. The HEADLINE is
 * the newly-inundated land vs. today (`newly_inundated_km2`) — the metric that
 * answers "how much *new* land goes under water compared to the present day" —
 * shown with its present-day baseline for context. The absolute inundated area
 * (`value_km2`) is shown secondarily. All km² values are rounded to one decimal
 * (Req 5.11). The panel also renders the uncertainty range, an optional bathtub
 * comparison (Req 7.3), the reproducibility inputs (Req 6.7), a loading
 * indicator, and status-driven messages for no_data / missing_input / invalid /
 * unavailable / timeout / error (with a retry control).
 *
 * This component is purely presentational: it takes the lifecycle `phase` from
 * the useEstimate hook, so it is trivial to test each status in isolation.
 */
import type { InundationEstimate } from "../models";
import type { EstimatePhase } from "../store/useEstimate";
import { km2, round1 } from "../format";

export interface EstimatePanelProps {
  phase: EstimatePhase;
  onRetry: () => void;
  /** Human-readable context for the headline (e.g. "Davao City, 2040"). */
  contextLabel?: string;
}

export function EstimatePanel({ phase, onRetry, contextLabel }: EstimatePanelProps) {
  return (
    <section className="panel" aria-labelledby="estimate-heading">
      <h2 id="estimate-heading">Inundation estimate</h2>
      {contextLabel && <p className="panel__context">{contextLabel}</p>}
      <div className="estimate-body">{renderPhase(phase, onRetry)}</div>
    </section>
  );
}

function renderPhase(phase: EstimatePhase, onRetry: () => void) {
  switch (phase.kind) {
    case "idle":
      return (
        <p className="muted">
          Select a coastal area and an analysis year to see an estimate.
        </p>
      );
    case "loading":
      return (
        <p className="loading" role="status" aria-live="polite">
          <span className="spinner" aria-hidden="true" /> Loading estimate…
        </p>
      );
    case "no_data":
      return (
        <p role="status">
          No estimate exists for the selected combination.
        </p>
      );
    case "missing_input":
      return (
        <p role="alert">
          An estimate cannot be produced: the required input{" "}
          <strong>{phase.input}</strong> is missing.
        </p>
      );
    case "invalid":
      return <p role="alert">The estimate is currently unavailable.</p>;
    case "unavailable":
      return (
        <p role="alert">
          The estimate is currently unavailable. Your selection has been kept.
        </p>
      );
    case "timeout":
      return (
        <div role="alert">
          <p>The estimate request timed out.</p>
          <button type="button" className="btn" onClick={onRetry}>
            Retry
          </button>
        </div>
      );
    case "error":
      return (
        <div role="alert">
          <p>Could not retrieve the estimate ({phase.message}).</p>
          <button type="button" className="btn" onClick={onRetry}>
            Retry
          </button>
        </div>
      );
    case "ok":
      return <OkEstimate estimate={phase.estimate} />;
  }
}

function OkEstimate({ estimate }: { estimate: InundationEstimate }) {
  const { inputs } = estimate;
  const newly = estimate.newly_inundated_km2;
  const baseline = estimate.baseline_km2;
  const newlyUnc = estimate.newly_inundated_uncertainty;
  const isProjected = inputs.year_kind === "projected";

  return (
    <div>
      {/* HEADLINE: newly-inundated land vs. today. */}
      <div className="headline">
        <div className="headline__label">Newly-inundated land vs. today</div>
        <div className="headline__value">
          {newly !== undefined && newly !== null ? km2(newly) : "—"}
        </div>
        {newlyUnc && (
          <div className="headline__range">
            range {round1(newlyUnc.low_km2).toFixed(1)}–
            {round1(newlyUnc.high_km2).toFixed(1)} km²
          </div>
        )}
        {baseline !== undefined && baseline !== null && (
          <div className="headline__baseline">
            Present-day inundation baseline (“today”): {km2(baseline)}
          </div>
        )}
        {!isProjected && (
          <div className="muted">
            This is an observed year — it defines the present-day baseline, so
            the newly-inundated figure is 0.
          </div>
        )}
      </div>

      {/* Secondary: absolute inundated area + its uncertainty. */}
      <dl className="stat-grid">
        <div>
          <dt>Total inundated area (absolute)</dt>
          <dd>{km2(estimate.value_km2)}</dd>
        </div>
        <div>
          <dt>Uncertainty range</dt>
          <dd>
            {round1(estimate.uncertainty.low_km2).toFixed(1)}–
            {round1(estimate.uncertainty.high_km2).toFixed(1)} km²
          </dd>
        </div>
        {estimate.bathtub_km2 !== null && estimate.bathtub_km2 !== undefined && (
          <div>
            <dt>Bathtub baseline (for comparison)</dt>
            <dd>
              {km2(estimate.bathtub_km2)}
              <span className="muted"> (no connectivity)</span>
            </dd>
          </div>
        )}
      </dl>

      {/* Reproducibility inputs (Req 6.7). */}
      <details className="reproducibility">
        <summary>How this was computed (reproducibility inputs)</summary>
        <ul>
          <li>
            DEM: {inputs.dem_source} (~{inputs.dem_resolution_m} m, RMSE{" "}
            {inputs.dem_vertical_rmse_m} m, {inputs.comparability})
          </li>
          <li>Vertical datum: {inputs.vertical_datum}</li>
          <li>Tidal datum: {inputs.tidal_datum}</li>
          <li>Connectivity rule: {inputs.connectivity_rule}</li>
          <li>
            Scenario: {inputs.slr_scenario ?? "n/a (observed year)"} · Year kind:{" "}
            {inputs.year_kind}
          </li>
          <li>Year water level: {inputs.water_level_m} m</li>
        </ul>
        {inputs.comparability === "reduced" && (
          <p className="warn">
            This area uses a fallback DEM — reduced comparability with other
            areas.
          </p>
        )}
      </details>
    </div>
  );
}
