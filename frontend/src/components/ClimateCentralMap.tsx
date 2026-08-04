/**
 * ClimateCentralMap (Task 14.1, Req 1, 2, 3.5-3.6, 4.5-4.6).
 *
 * Wraps the embedded Climate Central Coastal Risk Screening Tool in an <iframe>,
 * configured for the active selection via the centralized best-effort config
 * (see config/climateCentral.ts). Responsibilities:
 *   - Build + set the configured embed URL (CoastalDEM, Water Level layer,
 *     storm surge off, median percentile, scenario mapping, water level).
 *   - Center/zoom to the selected area's extent (Req 4.5).
 *   - Render persistent Climate Central attribution (Req 1.6).
 *   - Start a load timer; on timeout show a "map unavailable" message + retry
 *     control, capped at 3 attempts per session (Req 1.4-1.5).
 *   - On a year/scenario/area change the iframe reloads to the new URL; if it
 *     fails to load, the previous message is shown and the selection is kept
 *     (Req 3.6, 4.6).
 *
 * Testability: the load timeout and max retries are injectable props so tests
 * can drive the timeout/retry flow with fake timers.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { CoastalArea, ScenarioId } from "../models";
import {
  CLIMATE_CENTRAL_ATTRIBUTION,
  buildClimateCentralUrl,
} from "../config/climateCentral";

export interface ClimateCentralMapProps {
  area: CoastalArea | null;
  year: number | null;
  scenario: ScenarioId;
  /** Year_Water_Level in meters, when a matching estimate is available. */
  waterLevelM?: number | null;
  /** Load timeout before showing "unavailable" (default 10s, Req 1.4). */
  loadTimeoutMs?: number;
  /** Max retry attempts per session (default 3, Req 1.5). */
  maxRetries?: number;
}

type MapStatus = "loading" | "loaded" | "unavailable";

export function ClimateCentralMap({
  area,
  year,
  scenario,
  waterLevelM,
  loadTimeoutMs = 10_000,
  maxRetries = 3,
}: ClimateCentralMapProps) {
  const [status, setStatus] = useState<MapStatus>("loading");
  const [attempts, setAttempts] = useState(0);
  // Bumped to force the iframe to reload on retry.
  const [reloadNonce, setReloadNonce] = useState(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  // The configured embed URL. Recomputed whenever the selection changes.
  const url = useMemo(() => {
    if (!area) return null;
    return buildClimateCentralUrl({
      center: area.center,
      extent: area.extent,
      year: year ?? 2050,
      scenario,
      waterLevelM,
    });
  }, [area, year, scenario, waterLevelM]);

  // Whenever the URL (selection) or retry nonce changes, reset to loading and
  // (re)start the load timeout.
  useEffect(() => {
    if (!url) return;
    setStatus("loading");
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => {
      setStatus("unavailable");
    }, loadTimeoutMs);
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [url, reloadNonce, loadTimeoutMs]);

  const handleLoad = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    setStatus("loaded");
  };

  const handleRetry = () => {
    if (attempts >= maxRetries) return;
    setAttempts((n) => n + 1);
    setReloadNonce((n) => n + 1);
  };

  const canRetry = attempts < maxRetries;

  if (!area) {
    return (
      <div className="map-panel">
        <div className="map-placeholder" role="status">
          Select a coastal area to load the Climate Central map.
        </div>
        <MapAttribution />
      </div>
    );
  }

  return (
    <div className="map-panel">
      <div className="map-frame-wrap">
        {/* key forces a fresh iframe (and thus a real reload) on retry. */}
        <iframe
          key={`${url}#${reloadNonce}`}
          className="map-frame"
          title={`Climate Central Water Level map — ${area.name}`}
          src={url ?? undefined}
          onLoad={handleLoad}
          allowFullScreen
        />
        {status === "loading" && (
          <div className="map-overlay" role="status" aria-live="polite">
            Loading map for {area.name}…
          </div>
        )}
        {status === "unavailable" && (
          <div className="map-overlay map-overlay--error" role="alert">
            <p>The map is currently unavailable.</p>
            {canRetry ? (
              <button type="button" className="btn" onClick={handleRetry}>
                Retry ({maxRetries - attempts} left)
              </button>
            ) : (
              <p className="map-overlay__note">
                Retry limit reached for this session. The estimate below does
                not depend on the map.
              </p>
            )}
          </div>
        )}
      </div>
      <MapAttribution />
    </div>
  );
}

/** Persistent attribution, always visible without pan/zoom (Req 1.6). */
function MapAttribution() {
  return <p className="map-attribution">{CLIMATE_CENTRAL_ATTRIBUTION}</p>;
}
