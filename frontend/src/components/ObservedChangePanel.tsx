/**
 * ObservedChangePanel (Task 15.3, Req 8.2-8.3, 8.6-8.7, 8.9).
 *
 * Reports the recent OBSERVED sea level change (millimetres) and rate (mm/yr)
 * for the selected area over the Reference_Period (2021-2026), along with the
 * observation source. When the value comes from a regional-proxy gauge or a
 * satellite fallback, a reduced-accuracy flag is shown (Req 8.7). When no
 * observational data covers the period the panel reports it is unavailable and
 * names the missing source (Req 8.8).
 *
 * It is styled distinctly ("measured history" framing) so observed change is
 * never conflated with the future projections (Req 8.9). Data from
 * observations.json.
 */
import type { ObservedSeaLevelChange } from "../models";
import { mm, mmPerYear } from "../format";

export interface ObservedChangePanelProps {
  observed: ObservedSeaLevelChange | null;
  areaSelected: boolean;
}

export function ObservedChangePanel({
  observed,
  areaSelected,
}: ObservedChangePanelProps) {
  return (
    <section className="panel panel--observed" aria-labelledby="observed-heading">
      <h2 id="observed-heading">Recent observed change (measured)</h2>

      {!areaSelected && (
        <p className="muted">Select a coastal area to see measured history.</p>
      )}

      {areaSelected && !observed && (
        <p role="status">No observation record for this area.</p>
      )}

      {areaSelected && observed && observed.status === "unavailable" && (
        <div role="status">
          <p>Recent observed sea level change cannot be reported for this area.</p>
          <p className="muted">Missing source: {observed.observation_source}</p>
        </div>
      )}

      {areaSelected && observed && observed.status === "ok" && (
        <div>
          <dl className="stat-grid">
            <div>
              <dt>Observed change</dt>
              <dd>{mm(observed.change_mm)}</dd>
            </div>
            <div>
              <dt>Rate</dt>
              <dd>{mmPerYear(observed.rate_mm_per_yr)}</dd>
            </div>
            <div>
              <dt>Reference period</dt>
              <dd>
                {observed.reference_period.start_year}–
                {observed.reference_period.end_year}
              </dd>
            </div>
          </dl>
          <p className="source-line">
            Source: {observed.observation_source}
          </p>
          {observed.reduced_accuracy && (
            <p className="warn">
              This value comes from a{" "}
              {observed.source_type === "satellite_fallback"
                ? "satellite-altimetry fallback"
                : "regional-proxy gauge"}{" "}
              — reduced accuracy for this specific area.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
