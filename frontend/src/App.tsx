/**
 * AppShell (Task 15.7, Req 1.1, 3.5, 4.5, 5.1, 5.3, 8.2, 11.2).
 *
 * The top-level layout that wires everything together:
 *   - loads the precomputed static JSON once (areas, scenarios, estimates,
 *     series, observations) with a loading + error/retry state;
 *   - provides the single SelectionStore via SelectionProvider;
 *   - mounts the selectors, the Climate Central map, and all panels, connected
 *     to the store, so the full selection -> map + estimate + series + observed
 *     + scenario flow works end-to-end with no orphaned components.
 *
 * A header explains the site and a collapsible note documents the method and
 * limitations (bare-earth FABDEM, newly-inundated-vs-today metric, DEM-
 * resolution caveat) and the data sources / attribution.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import "./styles.css";
import {
  loadAreas,
  loadEstimates,
  loadObservations,
  loadScenarios,
  loadSeries,
  selectEstimate,
  type EstimatesFile,
  type ObservationsFile,
  type SeriesFile,
} from "./data";
import type { CoastalArea, ScenarioId, SlrScenario } from "./models";
import { SelectionProvider, useSelection } from "./store/useSelection";
import { useEstimate, type EstimateResolver } from "./store/useEstimate";
import { AreaSelector } from "./components/AreaSelector";
import { YearSelector } from "./components/YearSelector";
import { SlrSelector } from "./components/SlrSelector";
import { SelectionGuidance } from "./components/SelectionGuidance";
import { ClimateCentralMap } from "./components/ClimateCentralMap";
import { EstimatePanel } from "./components/EstimatePanel";
import { LandAreaSeries } from "./components/LandAreaSeries";
import { ObservedChangePanel } from "./components/ObservedChangePanel";
import { ScenarioInfoPanel } from "./components/ScenarioInfoPanel";

interface AppData {
  areas: CoastalArea[];
  scenarios: SlrScenario[];
  estimates: EstimatesFile;
  series: SeriesFile;
  observations: ObservationsFile;
}

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; data: AppData };

export function App() {
  return (
    <SelectionProvider>
      <AppContent />
    </SelectionProvider>
  );
}

function AppContent() {
  const [load, setLoad] = useState<LoadState>({ kind: "loading" });
  const [retryNonce, setRetryNonce] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setLoad({ kind: "loading" });
    Promise.all([
      loadAreas(),
      loadScenarios(),
      loadEstimates(),
      loadSeries(),
      loadObservations(),
    ])
      .then(([areas, scenarios, estimates, series, observations]) => {
        if (cancelled) return;
        setLoad({
          kind: "ready",
          data: { areas, scenarios, estimates, series, observations },
        });
      })
      .catch((err) => {
        if (cancelled) return;
        setLoad({ kind: "error", message: String(err?.message ?? err) });
      });
    return () => {
      cancelled = true;
    };
  }, [retryNonce]);

  return (
    <div className="app">
      <SiteHeader />
      <main className="app__main">
        {load.kind === "loading" && (
          <p className="loading" role="status">
            <span className="spinner" aria-hidden="true" /> Loading data…
          </p>
        )}
        {load.kind === "error" && (
          <div role="alert" className="panel">
            <p>Could not load the site data ({load.message}).</p>
            <button
              type="button"
              className="btn"
              onClick={() => setRetryNonce((n) => n + 1)}
            >
              Retry
            </button>
          </div>
        )}
        {load.kind === "ready" && <Dashboard data={load.data} />}
      </main>
      <SiteFooter />
    </div>
  );
}

function Dashboard({ data }: { data: AppData }) {
  const { state } = useSelection();
  const { areas, scenarios, estimates, series, observations } = data;

  // Derive the active domain objects from the selection ids.
  const activeArea = useMemo(
    () => areas.find((a) => a.id === state.activeArea) ?? null,
    [areas, state.activeArea]
  );
  const activeScenario: SlrScenario | null = useMemo(
    () => scenarios.find((s) => s.id === state.activeScenario) ?? null,
    [scenarios, state.activeScenario]
  );

  // Resolver over the in-memory estimates file. Modelled async so the estimate
  // lifecycle (loading/timeout/stale-discard) is exercised uniformly.
  const resolver: EstimateResolver = useCallback(
    (areaId, scenario, year) =>
      Promise.resolve(selectEstimate(estimates, areaId, scenario, year)),
    [estimates]
  );

  const { phase, retry } = useEstimate({
    areaId: state.activeArea,
    year: state.activeYear,
    scenario: state.activeScenario,
    resolver,
  });

  // Water level to configure the map (from the resolved estimate, when ok).
  const waterLevelM =
    phase.kind === "ok" ? phase.estimate.inputs.water_level_m : null;

  // The series + observation for the active area/scenario.
  const activeSeries =
    activeArea && series[activeArea.id]
      ? series[activeArea.id][state.activeScenario] ?? null
      : null;
  const activeObserved = activeArea
    ? observations[activeArea.id] ?? null
    : null;

  const contextLabel =
    activeArea && state.activeYear !== null
      ? `${activeArea.name} · ${state.activeYear}`
      : undefined;

  return (
    <>
      {/* Controls */}
      <section className="controls">
        <AreaSelector areas={areas} />
        <YearSelector />
        <SlrSelector scenarios={scenarios} />
      </section>
      <SelectionGuidance />

      {/* Map + primary estimate */}
      <div className="layout-two">
        <ClimateCentralMap
          area={activeArea}
          year={state.activeYear}
          scenario={state.activeScenario as ScenarioId}
          waterLevelM={waterLevelM}
        />
        <EstimatePanel phase={phase} onRetry={retry} contextLabel={contextLabel} />
      </div>

      {/* Series + supporting panels */}
      <LandAreaSeries series={activeSeries} activeYear={state.activeYear} />
      <div className="layout-two">
        <ObservedChangePanel
          observed={activeObserved}
          areaSelected={!!activeArea}
        />
        <ScenarioInfoPanel scenario={activeScenario} />
      </div>
    </>
  );
}

function SiteHeader() {
  return (
    <header className="app__header">
      <h1>Coastal Sea Level Map — Philippines</h1>
      <p className="app__tagline">
        A research tool that estimates how much coastal land is newly inundated
        by rising seas, for 20 Philippine cities/provinces across five years
        (2021, 2026, 2030, 2040, 2050) and three IPCC AR6 scenarios. Pick an
        area, year, and scenario to see a Climate Central map alongside a
        transparent, reproducible inundation estimate.
      </p>
    </header>
  );
}

function SiteFooter() {
  return (
    <footer className="app__footer">
      <details className="about">
        <summary>About the method &amp; limitations</summary>
        <div className="about__body">
          <p>
            <strong>What the headline number means.</strong> The primary metric
            is <em>newly-inundated land vs. today</em> — the additional area
            that goes under water compared with the present-day baseline — not
            just the total low-lying area.
          </p>
          <p>
            <strong>How it is computed.</strong> Inundation is estimated as
            hydrologically-connected flooding (only low cells with a continuous
            path to the sea count) over <strong>FABDEM</strong>, a free,
            bare-earth ~30 m DEM (buildings and trees removed). The same
            Year_Water_Level (MHHW tidal baseline + observed or projected
            relative sea level) drives both the estimate and the embedded map.
          </p>
          <p>
            <strong>Limitations.</strong> At ~30 m DEM resolution, fine coastal
            features and defences (sea walls, narrow channels) are not resolved,
            so figures are approximate and best used for cross-area comparison
            and trend, not parcel-level planning. The Climate Central map uses a
            different elevation dataset (CoastalDEM) for visualization, so minor
            visual-vs-number differences are expected and documented.
          </p>
          <p className="source-line">
            <strong>Data &amp; attribution:</strong> Map © Climate Central
            (Coastal Risk Screening Tool). Elevation: FABDEM (Forest And
            Buildings removed Copernicus DEM, academic/non-commercial). Tidal
            datum: EOT20. Scenarios: IPCC Sixth Assessment Report (AR6). Observed
            sea level: UHSLC tide gauges (cross-referenced with PSMSL).
          </p>
        </div>
      </details>
    </footer>
  );
}
