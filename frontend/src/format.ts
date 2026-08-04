/**
 * Small display-formatting helpers shared across panels.
 */

/** Round to exactly one decimal place for display (Req 5.11). */
export function round1(value: number): number {
  return Math.round(value * 10) / 10;
}

/** Format a km² value to one decimal with a unit suffix. */
export function km2(value: number): string {
  return `${round1(value).toFixed(1)} km\u00b2`;
}

/** Format a signed millimetre value (e.g. observed change). */
export function mm(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  const sign = rounded > 0 ? "+" : "";
  return `${sign}${rounded.toFixed(1)} mm`;
}

/** Format a signed rate in mm per year. */
export function mmPerYear(value: number): string {
  const rounded = Math.round(value * 10) / 10;
  const sign = rounded > 0 ? "+" : "";
  return `${sign}${rounded.toFixed(1)} mm/yr`;
}
