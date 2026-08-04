/**
 * Helpers for loading the precomputed static JSON from the shared data
 * directory. The files are served under the `data/` path (see vite.config.ts):
 *  - in dev, a small middleware serves them from ../data;
 *  - in the build, they are copied into dist/data.
 *
 * The actual typed models and richer loaders are added in later tasks; this is
 * the minimal foundation showing the static-fetch pattern.
 */

// Relative URL base keeps this working when the site is hosted under a subpath
// (e.g. GitHub Pages).
const DATA_BASE = "data";

export async function loadJson<T>(fileName: string): Promise<T> {
  const response = await fetch(`${DATA_BASE}/${fileName}`);
  if (!response.ok) {
    throw new Error(`Failed to load ${fileName}: ${response.status}`);
  }
  return (await response.json()) as T;
}

export const loadAreas = () => loadJson<unknown>("areas.json");
export const loadEstimates = () => loadJson<unknown>("estimates.json");
export const loadObservations = () => loadJson<unknown>("observations.json");
