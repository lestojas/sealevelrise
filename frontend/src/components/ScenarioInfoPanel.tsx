/**
 * ScenarioInfoPanel (Task 15.4, Req 11.1-11.4).
 *
 * Displays factual IPCC AR6 information for the active SLR_Scenario: the
 * emissions storyline, the approximate global warming by 2100 (value + likely
 * range, vs 1850-1900), the approximate global mean sea level rise by 2100
 * (value + likely range, vs 1995-2014), and the AR6 attribution. Updates when
 * the active scenario changes. Data from scenarios.json.
 */
import type { SlrScenario } from "../models";

export interface ScenarioInfoPanelProps {
  scenario: SlrScenario | null;
}

export function ScenarioInfoPanel({ scenario }: ScenarioInfoPanelProps) {
  if (!scenario) {
    return (
      <section className="panel" aria-labelledby="scenario-heading">
        <h2 id="scenario-heading">Scenario information</h2>
        <p className="muted">No scenario selected.</p>
      </section>
    );
  }

  const info = scenario.scenario_info;
  const w = info.warming_2100;
  const s = info.slr_2100_m;

  return (
    <section className="panel" aria-labelledby="scenario-heading">
      <h2 id="scenario-heading">Scenario: {scenario.label}</h2>
      <p className="scenario-storyline">{info.storyline}</p>
      <dl className="stat-grid">
        <div>
          <dt>Warming by 2100 (vs 1850–1900)</dt>
          <dd>
            ~{w.value_c.toFixed(1)} °C
            <span className="muted">
              {" "}
              (likely {w.likely_range_c.low}–{w.likely_range_c.high} °C)
            </span>
          </dd>
        </div>
        <div>
          <dt>Global mean SLR by 2100 (vs 1995–2014)</dt>
          <dd>
            ~{s.value_m.toFixed(2)} m
            <span className="muted">
              {" "}
              (likely {s.likely_range_m.low}–{s.likely_range_m.high} m)
            </span>
          </dd>
        </div>
      </dl>
      <p className="source-line">
        Source: {info.source} · Pathway {scenario.ipcc_basis}
      </p>
    </section>
  );
}
