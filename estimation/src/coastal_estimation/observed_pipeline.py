"""Observed sea-level pipeline: resolve every area and emit ``observations.json``.

Task 10.2. This module ties together the pieces built earlier:

* the real tide-gauge fetch + deseasonalized levels from
  :mod:`coastal_estimation.observed_fetch` (Task 10.1), and
* the pure :func:`coastal_estimation.observed.observed_change` (Task 7),

and produces the static ``data/observations.json`` the frontend reads: one
:class:`ObservedSeaLevelChange` record per coastal area, keyed by area id.

How each of the 20 areas gets its number
-----------------------------------------
Following the design's "Coastal Area -> tide-gauge station" mapping, each area
resolves to exactly one observation source:

* **Local gauge** - the area has its own UHSLC gauge with 2021-2026 data
  (Davao, Manila, Legaspi, Currimao). Full accuracy.
* **Regional proxy** - the area has no usable local gauge, so it borrows the
  nearest one and is flagged ``reduced_accuracy``. The seven Davao-region
  cities share the Davao gauge (a documented regional proxy); Tacloban uses
  Legaspi; General Santos uses Davao.
* **Unavailable** - no UHSLC gauge covers 2021-2026 for the area (its classic
  gauge is research-quality only, or it has no gauge at all), and the
  satellite-altimetry fallback is out of scope for v1. These areas are recorded
  with ``status: "unavailable"`` and a reason, rather than inventing numbers.

For each resolved gauge we also run a **PSMSL cross-reference** (Req 8.4): if a
long-record PSMSL station sits near the UHSLC gauge, that confirms the site is a
recognized tide-gauge location. This is a sanity check only; it never changes
the computed value.

We fetch each distinct gauge **once** and reuse it for every area that depends
on it, so the seven Davao-region areas cost a single Davao download.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .models import ObservedSeaLevelChange, SourceType
from .observed import observed_change
from .observed_fetch import (
    ObservedFetchError,
    PsmslMatch,
    StationLevels,
    fetch_psmsl_catalog,
    fetch_station_levels,
    psmsl_crossref,
)
from .registry import DATA_DIR, load_areas


# ---------------------------------------------------------------------------
# Station catalogue: UHSLC gauges confirmed to carry 2021-2026 data.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Station:
    """A UHSLC tide-gauge station used by the pipeline."""

    uhslc_id: int
    lat: float
    lon: float  # degrees_east (0..360), as published by UHSLC


# Only these Philippine stations have usable fast-delivery data over 2021-2026
# (verified against the live UHSLC ERDDAP catalogue). Cebu (#379), Jolo (#373)
# and Puerto Princesa (#380) exist only as older research-quality records;
# Zamboanga, Iloilo and San Fernando (La Union) are not in UHSLC at all.
STATIONS: dict[str, Station] = {
    "Manila": Station(370, 14.58214, 120.9715),
    "Davao": Station(372, 7.1537, 125.6629),
    "Legaspi": Station(371, 13.14475, 123.7566),
    "Currimao": Station(654, 17.9883, 120.4883),
}


# ---------------------------------------------------------------------------
# Per-area resolution plan (mirrors the design's area -> station mapping table).
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AreaPlan:
    """How one area resolves its observed sea-level source."""

    source_type: SourceType
    station_name: Optional[str] = None  # key into STATIONS; None => unavailable
    unavailable_reason: Optional[str] = None


AREA_PLANS: dict[str, AreaPlan] = {
    # --- Davao Region: all use the Davao gauge (#372) --------------------
    "davao-city": AreaPlan("local", "Davao"),
    "digos-city": AreaPlan("regional_proxy", "Davao"),
    "panabo-city": AreaPlan("regional_proxy", "Davao"),
    "tagum-city": AreaPlan("regional_proxy", "Davao"),
    "island-garden-city-of-samal": AreaPlan("regional_proxy", "Davao"),
    "mati-city": AreaPlan("regional_proxy", "Davao"),
    "malita": AreaPlan("regional_proxy", "Davao"),
    # --- Nationwide: local gauges with recent data -----------------------
    "manila": AreaPlan("local", "Manila"),
    "currimao": AreaPlan("local", "Currimao"),
    "legazpi-city": AreaPlan("local", "Legaspi"),
    # --- Nationwide: regional proxies to a nearby gauge ------------------
    "tacloban-city": AreaPlan("regional_proxy", "Legaspi"),
    "general-santos-city": AreaPlan("regional_proxy", "Davao"),
    # --- Nationwide: no usable 2021-2026 gauge -> unavailable ------------
    "san-fernando-city-la-union": AreaPlan(
        "local",
        None,
        "No UHSLC tide gauge exists for San Fernando (La Union) with "
        "2021-2026 data.",
    ),
    "puerto-princesa-city": AreaPlan(
        "satellite_fallback",
        None,
        "Satellite-altimetry fallback is out of scope for v1; UHSLC Puerto "
        "Princesa (#380) is research-quality only with no 2021-2026 data.",
    ),
    "cebu-city": AreaPlan(
        "local",
        None,
        "UHSLC Cebu (#379) is research-quality only; no 2021-2026 "
        "fast-delivery data is available.",
    ),
    "iloilo-city": AreaPlan(
        "local",
        None,
        "No UHSLC tide gauge exists for Iloilo with 2021-2026 data.",
    ),
    "dumaguete-city": AreaPlan(
        "regional_proxy",
        None,
        "The nearest proxy gauge, Cebu (#379), has no 2021-2026 data.",
    ),
    "zamboanga-city": AreaPlan(
        "local",
        None,
        "No UHSLC tide gauge exists for Zamboanga with 2021-2026 data.",
    ),
    "surigao-city": AreaPlan(
        "satellite_fallback",
        None,
        "Satellite-altimetry fallback is out of scope for v1; no nearby UHSLC "
        "gauge has 2021-2026 data.",
    ),
    "jolo": AreaPlan(
        "local",
        None,
        "UHSLC Jolo (#373) is research-quality only; no 2021-2026 "
        "fast-delivery data is available.",
    ),
}


# ---------------------------------------------------------------------------
# Result summary (for human-readable reporting)
# ---------------------------------------------------------------------------
@dataclass
class AreaResult:
    """The computed record plus a short human-readable resolution string."""

    record: ObservedSeaLevelChange
    resolution: str  # "local" | "regional_proxy" | "unavailable" | ...
    station_name: Optional[str]
    change_mm: Optional[float]
    rate_mm_per_yr: Optional[float]


def _describe_source(
    plan: AreaPlan,
    station: Optional[Station],
    psmsl: Optional[PsmslMatch],
) -> str:
    """Build the human-readable ``observation_source`` string for a record."""
    if station is None or plan.station_name is None:
        return plan.unavailable_reason or "No observational data available."
    kind = "regional proxy" if plan.source_type == "regional_proxy" else "local gauge"
    parts = [
        f"UHSLC {plan.station_name} (#{station.uhslc_id}), fast-delivery daily "
        f"[{kind}]"
    ]
    if psmsl is not None:
        parts.append(
            f"cross-referenced PSMSL {psmsl.name} (#{psmsl.psmsl_id}, "
            f"{psmsl.distance_km:.1f} km)"
        )
    else:
        parts.append("no nearby PSMSL station found")
    return "; ".join(parts)


def build_observations(
    *,
    use_cache: bool = True,
    verbose: bool = False,
) -> dict[str, AreaResult]:
    """Resolve all 20 areas and compute their observed sea-level change.

    Returns an ordered mapping ``area_id -> AreaResult`` following the order of
    ``areas.json``. Network failures for a station are caught and turned into
    ``unavailable`` records for the areas that depend on it, so a partial
    outage never aborts the whole build.
    """
    areas = load_areas()

    # Fetch the PSMSL catalogue once (best effort: a failure just disables the
    # cross-reference note, it does not stop the build).
    try:
        psmsl_catalog = fetch_psmsl_catalog(use_cache=use_cache)
    except ObservedFetchError as exc:
        if verbose:
            print(f"  ! PSMSL catalogue unavailable ({exc}); skipping cross-ref")
        psmsl_catalog = []

    # Caches so each distinct gauge is fetched / matched only once.
    levels_cache: dict[int, object] = {}  # uhslc_id -> StationLevels | ObservedFetchError
    psmsl_cache: dict[int, Optional[PsmslMatch]] = {}

    def get_levels(station: Station):
        if station.uhslc_id not in levels_cache:
            try:
                levels_cache[station.uhslc_id] = fetch_station_levels(
                    station.uhslc_id,
                    _station_name_for_id(station.uhslc_id),
                    use_cache=use_cache,
                )
            except ObservedFetchError as exc:
                levels_cache[station.uhslc_id] = exc
        return levels_cache[station.uhslc_id]

    def get_psmsl(station: Station) -> Optional[PsmslMatch]:
        if station.uhslc_id not in psmsl_cache:
            psmsl_cache[station.uhslc_id] = (
                psmsl_crossref(station.lat, station.lon, psmsl_catalog)
                if psmsl_catalog
                else None
            )
        return psmsl_cache[station.uhslc_id]

    results: dict[str, AreaResult] = {}
    for area in areas:
        plan = AREA_PLANS[area.id]

        # Sanity check: the plan's source_type should agree with areas.json.
        if plan.source_type != area.source_type and verbose:
            print(
                f"  ! {area.id}: plan source_type {plan.source_type!r} != "
                f"areas.json {area.source_type!r}"
            )

        station = STATIONS.get(plan.station_name) if plan.station_name else None

        # --- Case 1: area has no usable gauge -> unavailable -------------
        if station is None:
            source_desc = _describe_source(plan, None, None)
            record = observed_change(area.id, None, None, plan.source_type, source_desc)
            results[area.id] = AreaResult(
                record, "unavailable", None, None, None
            )
            if verbose:
                print(f"  - {area.id:32s} UNAVAILABLE ({plan.unavailable_reason})")
            continue

        # --- Case 2: area has a gauge -> fetch and compute ---------------
        levels = get_levels(station)
        psmsl = get_psmsl(station)

        if isinstance(levels, ObservedFetchError):
            reason = f"UHSLC fetch failed for {plan.station_name}: {levels}"
            record = observed_change(area.id, None, None, plan.source_type, reason)
            results[area.id] = AreaResult(record, "unavailable", plan.station_name, None, None)
            if verbose:
                print(f"  - {area.id:32s} UNAVAILABLE ({reason})")
            continue

        assert isinstance(levels, StationLevels)
        source_desc = _describe_source(plan, station, psmsl)

        if not levels.has_both_endpoints:
            reason = (
                f"UHSLC {plan.station_name} (#{station.uhslc_id}) lacks enough "
                f"2021 or 2026 data ({levels.note})"
            )
            record = observed_change(area.id, None, None, plan.source_type, reason)
            results[area.id] = AreaResult(record, "unavailable", plan.station_name, None, None)
            if verbose:
                print(f"  - {area.id:32s} UNAVAILABLE ({reason})")
            continue

        # Real data on both endpoints: compute the change with the pure fn.
        record = observed_change(
            area.id,
            levels.level_start_mm,
            levels.level_end_mm,
            plan.source_type,
            source_desc,
        )
        resolution = "local" if plan.source_type == "local" else "regional_proxy"
        results[area.id] = AreaResult(
            record,
            resolution,
            plan.station_name,
            record.change_mm,
            record.rate_mm_per_yr,
        )
        if verbose:
            print(
                f"  + {area.id:32s} {resolution:14s} "
                f"{plan.station_name:8s} change={record.change_mm:+.1f} mm "
                f"rate={record.rate_mm_per_yr:+.1f} mm/yr"
            )

    return results


def _station_name_for_id(uhslc_id: int) -> str:
    """Reverse-lookup a station's display name from its id (for messages)."""
    for name, station in STATIONS.items():
        if station.uhslc_id == uhslc_id:
            return name
    return str(uhslc_id)


def write_observations(
    results: dict[str, AreaResult],
    *,
    out_path: Optional[Path] = None,
) -> Path:
    """Write ``observations.json`` as ``{ area_id: ObservedSeaLevelChange }``."""
    path = out_path or (DATA_DIR / "observations.json")
    payload = {area_id: res.record.to_dict() for area_id, res in results.items()}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def _print_summary(results: dict[str, AreaResult]) -> None:
    """Print a compact table classifying each area (for the operator)."""
    local = [a for a, r in results.items() if r.resolution == "local"]
    proxy = [a for a, r in results.items() if r.resolution == "regional_proxy"]
    unavailable = [a for a, r in results.items() if r.resolution == "unavailable"]
    print("\n=== Observed sea-level change summary ===")
    print(f"Local gauges ({len(local)}):")
    for a in local:
        r = results[a]
        print(f"  {a:32s} {r.station_name:8s} {r.change_mm:+7.1f} mm  {r.rate_mm_per_yr:+6.2f} mm/yr")
    print(f"Regional proxies ({len(proxy)}):")
    for a in proxy:
        r = results[a]
        print(f"  {a:32s} {r.station_name:8s} {r.change_mm:+7.1f} mm  {r.rate_mm_per_yr:+6.2f} mm/yr")
    print(f"Unavailable ({len(unavailable)}):")
    for a in unavailable:
        print(f"  {a:32s} {results[a].record.observation_source}")


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point: build and write ``data/observations.json``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass the on-disk cache and re-download from the services.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output path (default: <repo>/data/observations.json).",
    )
    args = parser.parse_args(argv)

    print("Building observations.json from UHSLC (+ PSMSL cross-ref)...")
    results = build_observations(use_cache=not args.no_cache, verbose=True)
    out = write_observations(results, out_path=args.out)
    _print_summary(results)
    print(f"\nWrote {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
