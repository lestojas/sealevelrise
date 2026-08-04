/**
 * Loaders for the precomputed static JSON in the shared data directory.
 *
 * The whole site is fully static: there is no server at request time. The
 * Python batch build writes these files into ../data, and vite serves them
 * under the relative `data/` URL (dev middleware) and copies them into
 * `dist/data` at build time (see vite.config.ts). Fetching from a *relative*
 * path keeps the site working when hosted under a subpath (e.g. GitHub Pages).
 *
 * Each loader returns typed, runtime-validated data using the guards in
 * models.ts, so a malformed record is caught here rather than deep in the UI.
 */
import {
  isCoastalArea,
  isInundationEstimate,
  isObservedSeaLevelChange,
  isSlrScenario,
  type CoastalArea,
  type InundationEstimate,
  type LandAreaSeries,
  type ObservedSeaLevelChange,
  type ScenarioId,
  type SlrScenario,
} from "./models";

// Relative base so the static bundle works from any host path.
const DATA_BASE = "data";

/** Shape of estimates.json: area -> scenario -> year -> estimate. */
export type EstimatesFile = Record<
  string,
  Record<string, Record<string, InundationEstimate>>
>;

/** Shape of series.json: area -> scenario -> LandAreaSeries. */
export type SeriesFile = Record<string, Record<string, LandAreaSeries>>;

/** Shape of observations.json: area -> ObservedSeaLevelChange. */
export type ObservationsFile = Record<string, ObservedSeaLevelChange>;

/**
 * Fetch and JSON-parse a file from the shared data directory.
 *
 * `signal` lets callers abort a slow/superseded request (Req 5.6, 9.4). A
 * failed HTTP status throws so callers can show the retrieval-failed message.
 */
export async function loadJson<T>(
  fileName: string,
  signal?: AbortSignal
): Promise<T> {
  const response = await fetch(`${DATA_BASE}/${fileName}`, { signal });
  if (!response.ok) {
    throw new Error(`Failed to load ${fileName}: ${response.status}`);
  }
  return (await response.json()) as T;
}

/** Load and validate the 20-area registry. Throws if any record is malformed. */
export async function loadAreas(signal?: AbortSignal): Promise<CoastalArea[]> {
  const raw = await loadJson<unknown>("areas.json", signal);
  if (!Array.isArray(raw) || !raw.every(isCoastalArea)) {
    throw new Error("areas.json is malformed");
  }
  return raw;
}

/** Load and validate the three IPCC AR6 scenarios. */
export async function loadScenarios(
  signal?: AbortSignal
): Promise<SlrScenario[]> {
  const raw = await loadJson<unknown>("scenarios.json", signal);
  if (!Array.isArray(raw) || !raw.every(isSlrScenario)) {
    throw new Error("scenarios.json is malformed");
  }
  return raw;
}

/** Load the full estimates map (area -> scenario -> year -> estimate). */
export async function loadEstimates(
  signal?: AbortSignal
): Promise<EstimatesFile> {
  return loadJson<EstimatesFile>("estimates.json", signal);
}

/** Load the full land-area series map (area -> scenario -> series). */
export async function loadSeries(signal?: AbortSignal): Promise<SeriesFile> {
  return loadJson<SeriesFile>("series.json", signal);
}

/** Load the observed-sea-level-change map (area -> record). */
export async function loadObservations(
  signal?: AbortSignal
): Promise<ObservationsFile> {
  const raw = await loadJson<Record<string, unknown>>(
    "observations.json",
    signal
  );
  const out: ObservationsFile = {};
  for (const [areaId, record] of Object.entries(raw)) {
    if (isObservedSeaLevelChange(record)) out[areaId] = record;
  }
  return out;
}

/**
 * Look up a single estimate from the loaded file. Observed years (2021, 2026)
 * are stored under every scenario key (with scenario_id null), so passing the
 * active scenario is always safe. Returns the validated estimate, or null when
 * the combination is absent (so the UI can show the no-data message, Req 5.9).
 */
export function selectEstimate(
  estimates: EstimatesFile,
  areaId: string,
  scenario: ScenarioId,
  year: number
): InundationEstimate | null {
  const record = estimates?.[areaId]?.[scenario]?.[String(year)];
  if (record && isInundationEstimate(record)) return record;
  return null;
}
