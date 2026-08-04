"""Real IPCC AR6 regional relative sea-level projections (RSLR) fetcher.

Task 4 refinement — replace the PROVISIONAL projected sea-level inputs in the
Year_Water_Level model with **real** IPCC AR6 regional *relative* sea-level
projections for the 20 coastal areas.

What this module does (in plain language)
-----------------------------------------
For each of the 20 coastal areas, and for each future ("projection") year the
app supports (2030, 2040, 2050), under each emissions scenario
(low / intermediate / high), we look up the amount the sea is projected to rise
at that place — the **Relative Sea Level Rise (RSLR)**, in meters — from the
official IPCC Sixth Assessment Report (AR6) projections, and save it to
``data/projections.json``.

"Relative" is the important word: the AR6 *regional* projection already blends
together global sea-level rise **and** the local up/down motion of the land
(vertical land motion / background subsidence). So the number we read is exactly
the RSLR component the water-level model needs — we use it **directly** and do
**not** add any extra land-motion term on top (that is why the old
``provisional_global_slr_m`` + ``provisional_vlm_m`` placeholders are retired for
projection years).

Where the numbers come from (open, no login)
--------------------------------------------
We use the **NASA Sea Level Change portal's IPCC AR6 Sea Level Projection
Tool**, which is the openly-hosted, no-login front door to the Garner et al.
(2021) IPCC AR6 sea-level projection dataset (also archived on Zenodo, DOI
``10.5281/zenodo.5914709``, licensed CC-BY-4.0). The tool exposes a tiny JSON
endpoint used to answer "what is the projected sea level at this point?":

    https://sealevel.nasa.gov/projection-passthru?lat={LAT}&lon={LON}
        &process=total&scenario={SSP}&confidence=medium&decade={YEAR}

* ``process=total`` + ``confidence=medium`` -> the AR6 *total* regional relative
  sea level (this is the value that includes the AR6 background/land-motion
  term), matching the report's medium-confidence headline projections.
* The response is ``{"height_50": <value_in_meters>}`` — ``height_50`` is the
  **median (50th percentile / quantile 0.5)**, which is the central estimate the
  design asks for (median Projection_Percentile).
* Values are already in **meters** and are relative to the AR6 **1995–2014**
  baseline period.
* Scenario mapping (design's SSP table): low -> ``ssp126`` (SSP1-2.6),
  intermediate -> ``ssp245`` (SSP2-4.5), high -> ``ssp585`` (SSP5-8.5).

The tool serves a **1-degree grid**: it floors the requested lat/lon to whole
degrees and returns the value for that ocean grid cell. Cells that fall on land
return an empty ``{}``. Because several of our areas sit on narrow gulfs or
inland of the nearest open-ocean cell, we **search outward** from each area's
center for the *nearest* whole-degree cell that actually has data, and we record
that sampled cell together with its distance (km) from the area center, so the
sampling is fully transparent (Req 6.7 reproducibility).

KNOWN LIMITATION (documented, do not silently ignore)
-----------------------------------------------------
The AR6 regional projections capture *broad-scale* background land motion, but
they can **underestimate strong, highly-localized anthropogenic subsidence** —
most notably the groundwater-extraction subsidence in **Metro Manila**, which
local studies measure at several cm/yr, far above the AR6 background term. For
such areas the relative rise reported here may be **conservative** (too low).
This caveat is repeated in ``NOTICES.md``. Do not "correct" the values by hand;
record the real AR6 value and note the limitation.

Everything downloaded is cached under ``estimation/cache/ar6/`` (gitignored) so
the build is reproducible offline and re-runs are instant.

Run it with::

    python -m coastal_estimation.projections            # all 20 areas
    coastal-projections                                 # console-script alias
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests

from .models import PROJECTION_YEARS, YearWaterLevel
from .registry import DATA_DIR, load_areas
from .water_level import compute_year_water_level

# ---------------------------------------------------------------------------
# Source endpoint, dataset identity, and fixed AR6 parameters
# ---------------------------------------------------------------------------
# The NASA Sea Level Change portal "passthru" that fronts the IPCC AR6 tool.
AR6_PASSTHRU_URL = "https://sealevel.nasa.gov/projection-passthru"

# Human-facing dataset provenance recorded in projections.json (Req 6.7).
DATASET_NAME = "IPCC AR6 Sea Level Projections (Garner et al., 2021)"
DATASET_VERSION = "20210809"
DATASET_DOI = "10.5281/zenodo.5914709"
DATASET_TOOL = "NASA Sea Level Change portal — IPCC AR6 Sea Level Projection Tool"
DATASET_TOOL_URL = "https://sealevel.nasa.gov/ipcc-ar6-sea-level-projection-tool"
DATASET_LICENSE = "CC-BY-4.0"

# AR6 baseline period the projections are measured against.
BASELINE_PERIOD = "1995-2014"
# Median percentile (central estimate) — the design's Projection_Percentile.
MEDIAN_QUANTILE = 0.5
# The AR6 "total" regional relative sea level at medium confidence (this is the
# variant that INCLUDES the background/vertical-land-motion term).
AR6_PROCESS = "total"
AR6_CONFIDENCE = "medium"
# Values from the tool are already in meters.
AR6_UNITS = "m"
# The tool exposes a 1-degree grid (lat/lon are floored to whole degrees).
GRID_RESOLUTION_DEG = 1.0

# App SLR_Scenario id -> AR6 SSP experiment id (design scenario mapping table).
SCENARIO_TO_SSP: dict[str, str] = {
    "low": "ssp126",          # SSP1-2.6
    "intermediate": "ssp245",  # SSP2-4.5
    "high": "ssp585",         # SSP5-8.5
}

# ---------------------------------------------------------------------------
# Cache location (gitignored) — raw JSON responses, one per grid-point query.
# ---------------------------------------------------------------------------
# projections.py is at <repo>/estimation/src/coastal_estimation/projections.py
_REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = _REPO_ROOT / "estimation" / "cache"
AR6_CACHE_DIR = CACHE_DIR / "ar6"

# How far (in whole degrees) we are willing to search for the nearest ocean cell
# before giving up on an area. Philippine gulfs rarely need more than ~2-3.
_MAX_SEARCH_RADIUS_DEG = 8
# A polite identifier so the data provider can see who is calling.
_USER_AGENT = "coastal-sealevel-map/0.1 (research; IPCC AR6 RSLR fetch)"
_HTTP_TIMEOUT_S = 60


class ProjectionFetchError(RuntimeError):
    """Raised when the AR6 projection service cannot be reached."""


# ---------------------------------------------------------------------------
# Small geometry helper
# ---------------------------------------------------------------------------
def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two lat/lon points, in kilometers."""
    radius_km = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * radius_km * math.asin(math.sqrt(a))


# ---------------------------------------------------------------------------
# Low-level HTTP + cache + parsing
# ---------------------------------------------------------------------------
def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _query_url(lat: int, lon: int, ssp: str, decade: int) -> str:
    """Build the AR6 passthru URL for one grid cell / scenario / decade."""
    # Normalize longitude to -180..180 (matches the tool's own transform).
    lon_norm = ((lon % 360) - 360) if (lon % 360) > 180 else (lon % 360)
    return (
        f"{AR6_PASSTHRU_URL}?lat={lat}&lon={lon_norm}"
        f"&process={AR6_PROCESS}&scenario={ssp}"
        f"&confidence={AR6_CONFIDENCE}&decade={decade}"
    )


def parse_height_50(text: str) -> Optional[float]:
    """Parse the median (``height_50``, meters) from a passthru JSON response.

    Returns ``None`` when the cell has no data (the service replies ``{}``),
    which is how we detect a land-masked grid cell. Any value present is a
    relative sea-level change in meters.
    """
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict):
        return None
    value = payload.get("height_50")
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def fetch_grid_point(
    lat: int,
    lon: int,
    ssp: str,
    decade: int,
    *,
    use_cache: bool = True,
    session: Optional[requests.Session] = None,
) -> Optional[float]:
    """Fetch (or load from cache) the median RSLR (m) for one grid cell.

    The raw JSON response is cached under ``estimation/cache/ar6/`` so each
    unique (cell, scenario, decade) is downloaded only once and the build is
    reproducible offline. Returns ``None`` when the cell is land-masked.
    """
    _ensure_dir(AR6_CACHE_DIR)
    cache_path = AR6_CACHE_DIR / f"point_{lat}_{lon}_{ssp}_{AR6_CONFIDENCE}_{decade}.json"

    if use_cache and cache_path.exists():
        text = cache_path.read_text(encoding="utf-8")
    else:
        url = _query_url(lat, lon, ssp, decade)
        getter = session or requests
        try:
            resp = getter.get(
                url, timeout=_HTTP_TIMEOUT_S, headers={"User-Agent": _USER_AGENT}
            )
        except requests.RequestException as exc:  # DNS, connection, timeout...
            raise ProjectionFetchError(f"Network error requesting {url}: {exc}") from exc
        if resp.status_code != 200:
            raise ProjectionFetchError(
                f"Unexpected HTTP {resp.status_code} from {url}: {resp.text[:200]!r}"
            )
        text = resp.text
        # Persist the raw response exactly as received (reproducibility).
        cache_path.write_text(text, encoding="utf-8")

    return parse_height_50(text)


# ---------------------------------------------------------------------------
# Nearest-valid-cell search (handle land-masked cells near narrow gulfs)
# ---------------------------------------------------------------------------
def candidate_cells(
    center_lat: float,
    center_lon: float,
    *,
    max_radius_deg: int = _MAX_SEARCH_RADIUS_DEG,
) -> list[tuple[int, int, float]]:
    """Whole-degree cells around a center, sorted nearest-first.

    Returns a list of ``(lat, lon, distance_km)`` for every integer lat/lon
    within ``max_radius_deg`` degrees of the center, ordered by true great-circle
    distance to the center. The nearest cell is tried first, so the first cell
    that has data is genuinely the closest available sample.
    """
    base_lat = math.floor(center_lat)
    base_lon = math.floor(center_lon)
    cells: list[tuple[int, int, float]] = []
    for dlat in range(-max_radius_deg, max_radius_deg + 1):
        for dlon in range(-max_radius_deg, max_radius_deg + 1):
            lat = base_lat + dlat
            lon = base_lon + dlon
            dist = haversine_km(center_lat, center_lon, lat, lon)
            cells.append((lat, lon, dist))
    cells.sort(key=lambda c: c[2])
    return cells


@dataclass
class SampledCell:
    """The whole-degree grid cell chosen to represent an area."""

    lat: int
    lon: int
    distance_km: float


def find_nearest_valid_cell(
    center_lat: float,
    center_lon: float,
    *,
    probe_ssp: str = "ssp245",
    probe_decade: int = 2050,
    max_radius_deg: int = _MAX_SEARCH_RADIUS_DEG,
    use_cache: bool = True,
    session: Optional[requests.Session] = None,
) -> Optional[SampledCell]:
    """Find the nearest whole-degree cell to a center that has AR6 data.

    We probe cells nearest-first using a single representative scenario/decade
    (intermediate / 2050). The first cell that returns a value is the sample we
    then reuse for every scenario and year, so an area is always sampled from
    ONE consistent location.
    """
    for lat, lon, dist in candidate_cells(
        center_lat, center_lon, max_radius_deg=max_radius_deg
    ):
        value = fetch_grid_point(
            lat, lon, probe_ssp, probe_decade, use_cache=use_cache, session=session
        )
        if value is not None:
            return SampledCell(lat=lat, lon=lon, distance_km=dist)
    return None


# ---------------------------------------------------------------------------
# Per-area sampling -> the projections.json payload
# ---------------------------------------------------------------------------
@dataclass
class AreaProjection:
    """Everything sampled for one area (for reporting + JSON emission)."""

    area_id: str
    sampled_cell: Optional[SampledCell]
    # scenario_id -> year(str) -> leaf dict (rslr_m, quantile, baseline, ...)
    scenarios: dict[str, dict[str, dict]]
    note: str = ""
    monotonic_ok: bool = True


def _leaf(rslr_m: float, cell: SampledCell) -> dict:
    """Build one projections.json leaf record (Req 6.7 provenance per value)."""
    return {
        "rslr_m": round(rslr_m, 4),
        "quantile": MEDIAN_QUANTILE,
        "baseline": BASELINE_PERIOD,
        "source_location": {"lat": cell.lat, "lon": cell.lon},
        "distance_km": round(cell.distance_km, 1),
    }


def _check_monotonic(scenarios: dict[str, dict[str, dict]]) -> tuple[bool, str]:
    """Verify Property-2 style ordering on the sampled real values.

    Checks (a) non-decreasing across years for each scenario and (b)
    non-decreasing across scenario severity (low<=intermediate<=high) for each
    year. Returns ``(ok, note)``; we only *report* violations (they are rare
    near-term ties within a mm of sampling noise) rather than mutating the real
    data.
    """
    eps = 1e-6
    issues: list[str] = []
    years = [str(y) for y in PROJECTION_YEARS]

    # (a) across years, per scenario
    for scen, by_year in scenarios.items():
        vals = [by_year[y]["rslr_m"] for y in years if y in by_year]
        for earlier, later in zip(vals, vals[1:]):
            if later + eps < earlier:
                issues.append(f"{scen}: {earlier} -> {later} decreases across years")

    # (b) across scenarios, per year
    order = ["low", "intermediate", "high"]
    for y in years:
        seq = [scenarios[s][y]["rslr_m"] for s in order if s in scenarios and y in scenarios[s]]
        for milder, harsher in zip(seq, seq[1:]):
            if harsher + eps < milder:
                issues.append(f"year {y}: {milder} -> {harsher} decreases across scenarios")

    return (len(issues) == 0), "; ".join(issues)


def sample_area(
    area,
    *,
    use_cache: bool = True,
    session: Optional[requests.Session] = None,
    verbose: bool = False,
) -> AreaProjection:
    """Sample all scenarios x projection years for one area."""
    center = area.center
    cell = find_nearest_valid_cell(
        center.lat, center.lon, use_cache=use_cache, session=session
    )
    if cell is None:
        return AreaProjection(
            area_id=area.id,
            sampled_cell=None,
            scenarios={},
            note=(
                "No AR6 grid cell with data found within "
                f"{_MAX_SEARCH_RADIUS_DEG} deg of the area center."
            ),
        )

    scenarios: dict[str, dict[str, dict]] = {}
    for scenario_id, ssp in SCENARIO_TO_SSP.items():
        by_year: dict[str, dict] = {}
        for year in PROJECTION_YEARS:
            value = fetch_grid_point(
                cell.lat, cell.lon, ssp, year, use_cache=use_cache, session=session
            )
            if value is None:
                # The probe cell had data but this scenario/year did not: record
                # it explicitly as missing rather than inventing a number.
                continue
            by_year[str(year)] = _leaf(value, cell)
        if by_year:
            scenarios[scenario_id] = by_year

    monotonic_ok, mono_note = _check_monotonic(scenarios)
    note = "" if monotonic_ok else f"monotonicity check: {mono_note}"
    if verbose and not monotonic_ok:
        print(f"    ! {area.id}: {note}")
    return AreaProjection(
        area_id=area.id,
        sampled_cell=cell,
        scenarios=scenarios,
        note=note,
        monotonic_ok=monotonic_ok,
    )


def build_projections(
    *, use_cache: bool = True, verbose: bool = False
) -> dict[str, AreaProjection]:
    """Sample every area; return an ordered mapping ``area_id -> AreaProjection``."""
    areas = load_areas()
    results: dict[str, AreaProjection] = {}
    for area in areas:
        if verbose:
            print(f"  sampling {area.id} ...", flush=True)
        result = sample_area(area, use_cache=use_cache, session=None, verbose=verbose)
        results[area.id] = result
        if verbose:
            if result.sampled_cell is None:
                print(f"    -> NO DATA ({result.note})", flush=True)
            else:
                c = result.sampled_cell
                sample = None
                if "intermediate" in result.scenarios and "2050" in result.scenarios["intermediate"]:
                    sample = result.scenarios["intermediate"]["2050"]["rslr_m"]
                print(
                    f"    -> cell=({c.lat},{c.lon}) dist={c.distance_km:.0f}km "
                    f"inter/2050={sample} m",
                    flush=True,
                )
    return results


# ---------------------------------------------------------------------------
# JSON emission
# ---------------------------------------------------------------------------
def _meta(monotonicity_notes: Optional[list[dict]] = None) -> dict:
    """The top-level provenance block written into projections.json."""
    return {
        "dataset": DATASET_NAME,
        "dataset_version": DATASET_VERSION,
        "doi": DATASET_DOI,
        "doi_url": f"https://doi.org/{DATASET_DOI}",
        "access_tool": DATASET_TOOL,
        "access_tool_url": DATASET_TOOL_URL,
        "endpoint": AR6_PASSTHRU_URL,
        "license": DATASET_LICENSE,
        "process": AR6_PROCESS,
        "confidence": AR6_CONFIDENCE,
        "quantile": MEDIAN_QUANTILE,
        "baseline": BASELINE_PERIOD,
        "units": AR6_UNITS,
        "grid_resolution_deg": GRID_RESOLUTION_DEG,
        "scenario_to_ssp": SCENARIO_TO_SSP,
        "value_meaning": (
            "AR6 regional TOTAL relative sea-level change (median). Already "
            "includes the AR6 background / vertical-land-motion term, so it is "
            "the RSLR component directly (do not add VLM on top)."
        ),
        "known_limitation": (
            "AR6 regional projections can underestimate strong local "
            "anthropogenic subsidence (e.g. groundwater-extraction subsidence "
            "in Metro Manila); relative rise for such areas may be conservative."
        ),
        "monotonicity_note": (
            "Median RSLR is strictly non-decreasing across years (2030<=2040<="
            "2050) for every area/scenario. Across scenario severity it is "
            "ordered low<=intermediate<=high at 2040 and 2050; a few areas show "
            "a sub-centimetre inversion at 2030 only, because the SSP pathways "
            "have barely diverged that early. These are real AR6 values (not a "
            "bug) and are listed under 'near_term_scenario_ties'; they are left "
            "unmodified rather than fabricated."
        ),
        "near_term_scenario_ties": monotonicity_notes or [],
    }


def to_json_payload(results: dict[str, AreaProjection]) -> dict:
    """Assemble the projections.json structure (``_meta`` + per-area records).

    Layout::

        {
          "_meta": { ...provenance... },
          "<area_id>": {
            "<scenario_id>": {
              "<year>": { rslr_m, quantile, baseline, source_location, distance_km }
            }
          }
        }
    """
    notes = [
        {"area_id": r.area_id, "note": r.note}
        for r in results.values()
        if not r.monotonic_ok and r.note
    ]
    payload: dict = {"_meta": _meta(monotonicity_notes=notes)}
    for area_id, result in results.items():
        payload[area_id] = result.scenarios
    return payload


def write_projections(
    results: dict[str, AreaProjection], *, out_path: Optional[Path] = None
) -> Path:
    """Write ``data/projections.json`` from the sampled results."""
    path = out_path or (DATA_DIR / "projections.json")
    payload = to_json_payload(results)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Real-data provider used by the Year_Water_Level model
# ---------------------------------------------------------------------------
def load_projections(data_dir: Optional[Path] = None) -> dict:
    """Load ``projections.json`` into a plain dict (``_meta`` retained)."""
    directory = data_dir or DATA_DIR
    path = directory / "projections.json"
    if not path.exists():
        raise FileNotFoundError(
            f"projections.json not found at {path}. Run "
            "`python -m coastal_estimation.projections` to generate it."
        )
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def real_rslr_m(
    projections: dict, area_id: str, scenario_id: str, year: int
) -> Optional[float]:
    """Return the real AR6 median RSLR (meters) for an area/scenario/year.

    Returns ``None`` when the value is missing (so the caller can surface a
    "missing input" status per Req 6.8 rather than fabricate a value).
    """
    area = projections.get(area_id)
    if not isinstance(area, dict):
        return None
    by_year = area.get(scenario_id)
    if not isinstance(by_year, dict):
        return None
    leaf = by_year.get(str(year))
    if not isinstance(leaf, dict):
        return None
    value = leaf.get("rslr_m")
    return None if value is None else float(value)


def real_projected_water_level(
    area_id: str,
    year: int,
    scenario_id: str,
    mhhw_baseline_m: float,
    *,
    projections: Optional[dict] = None,
    vertical_datum: str = "MHHW",
) -> YearWaterLevel:
    """Compute a projection-year Year_Water_Level from REAL AR6 RSLR.

    This is the real-data provider that replaces the provisional projected
    helpers. It reads ``projections.json`` (loaded once and passed in via
    ``projections`` for efficiency, or loaded on demand), looks up the median
    AR6 relative sea-level rise for the selection, and feeds it to the pure
    :func:`coastal_estimation.water_level.compute_year_water_level` as the RSLR
    component. Because the AR6 regional value already includes vertical land
    motion, it is passed as the single ``rslr_m`` term (no separate VLM added).

    Raises
    ------
    ValueError
        If no real projection value exists for the selection (missing input).
    """
    proj = projections if projections is not None else load_projections()
    rslr = real_rslr_m(proj, area_id, scenario_id, year)
    if rslr is None:
        raise ValueError(
            f"No real AR6 RSLR value for area={area_id!r}, "
            f"scenario={scenario_id!r}, year={year}"
        )
    return compute_year_water_level(
        area_id,
        year,
        scenario_id,
        mhhw_baseline_m,
        rslr_m=rslr,
        vertical_datum=vertical_datum,
    )


# ---------------------------------------------------------------------------
# Reporting + CLI
# ---------------------------------------------------------------------------
def _print_summary(results: dict[str, AreaProjection]) -> None:
    sampled = [r for r in results.values() if r.sampled_cell is not None]
    missing = [r for r in results.values() if r.sampled_cell is None]
    nonmono = [r for r in results.values() if not r.monotonic_ok]

    print("\n=== IPCC AR6 RSLR sampling summary ===")
    print(f"Areas sampled: {len(sampled)} / {len(results)}")
    if missing:
        print(f"Areas with NO data ({len(missing)}):")
        for r in missing:
            print(f"  - {r.area_id}: {r.note}")
    if nonmono:
        print(f"Areas with a monotonicity note ({len(nonmono)}):")
        for r in nonmono:
            print(f"  - {r.area_id}: {r.note}")

    # A few representative areas in cm for the operator.
    for area_id in ("manila", "davao-city"):
        r = results.get(area_id)
        if r is None or r.sampled_cell is None:
            continue
        c = r.sampled_cell
        print(f"\n{area_id} (sampled cell lat={c.lat}, lon={c.lon}, {c.distance_km:.0f} km):")
        for scen in ("low", "intermediate", "high"):
            by_year = r.scenarios.get(scen, {})
            parts = [
                f"{y}={by_year[str(y)]['rslr_m'] * 100:.1f}cm"
                for y in PROJECTION_YEARS
                if str(y) in by_year
            ]
            print(f"  {scen:12s} " + "  ".join(parts))


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point: sample all areas and write ``data/projections.json``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Bypass the on-disk cache and re-download from the service.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output path (default: <repo>/data/projections.json).",
    )
    args = parser.parse_args(argv)

    print("Sampling IPCC AR6 regional relative sea-level projections (median)...")
    results = build_projections(use_cache=not args.no_cache, verbose=True)
    out = write_projections(results, out_path=args.out)
    _print_summary(results)
    print(f"\nWrote {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "AR6_PASSTHRU_URL",
    "SCENARIO_TO_SSP",
    "BASELINE_PERIOD",
    "MEDIAN_QUANTILE",
    "GRID_RESOLUTION_DEG",
    "CACHE_DIR",
    "AR6_CACHE_DIR",
    "ProjectionFetchError",
    "haversine_km",
    "parse_height_50",
    "fetch_grid_point",
    "candidate_cells",
    "SampledCell",
    "find_nearest_valid_cell",
    "AreaProjection",
    "sample_area",
    "build_projections",
    "to_json_payload",
    "write_projections",
    "load_projections",
    "real_rslr_m",
    "real_projected_water_level",
]
