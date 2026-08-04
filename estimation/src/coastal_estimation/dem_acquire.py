"""FABDEM acquisition, coverage check, fallback gate + provenance refresh (IO).

This is the *side-effecting* half of Task 9 (tasks 9.2 and 9.3). It:

1. **Downloads FABDEM** (the free, bare-earth Primary_DEM) for each of the 20
   coastal areas, clipping to the area extent and caching the underlying
   1-degree tiles so each unique tile is fetched only once and reused across
   areas (9.2).
2. **Checks coverage** per area against the FABDEM v1-2 tile index and records
   ``primary_dem_covers`` (9.2, Req 12.2).
3. **Applies the fallback-approval gate** (9.3, Req 12.3): where FABDEM does not
   cover an area, it uses the pre-approved **Copernicus GLO-30** fallback
   (downloaded free, no auth, from the AWS open-data bucket), marks the area
   ``comparability == "reduced"``, and records the approval note.
4. **Writes full DEM provenance** back into ``data/areas.json`` (Req 12.5) and
   records the **FABDEM version + attribution** in a repo-level ``NOTICES.md``
   (FABDEM's licence requires attribution).

The pure rules it relies on (datum reconciliation, provenance shapes, the gate,
the Property 10 invariant) live in :mod:`coastal_estimation.dem`.

Everything downloaded lands under ``estimation/dem_cache/`` which is gitignored.

Run it with::

    python -m coastal_estimation.dem_acquire            # all 20 areas
    python -m coastal_estimation.dem_acquire --coverage-only   # no clip download
    coastal-acquire-dem                                 # console-script alias
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
import rasterio
import rasterio.merge
import requests
from shapely.geometry import box

from . import dem as dem_rules
from .models import CoastalArea, DemProvenance
from .registry import DATA_DIR, load_areas

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Endpoints and cache locations (all downloads are gitignored)
# ---------------------------------------------------------------------------
# FABDEM v1-2 dataset host at the University of Bristol data repository.
FABDEM_BASE_URL = "https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn"
FABDEM_TILE_INDEX_URL = f"{FABDEM_BASE_URL}/FABDEM_v1-2_tiles.geojson"

# Copernicus GLO-30 open-data bucket on AWS (no authentication required).
GLO30_BUCKET_URL = "https://copernicus-dem-30m.s3.amazonaws.com"

# dem_acquire.py is at <repo>/estimation/src/coastal_estimation/dem_acquire.py
_REPO_ROOT = Path(__file__).resolve().parents[3]
DEM_CACHE_DIR = _REPO_ROOT / "estimation" / "dem_cache"
FABDEM_TILE_CACHE = DEM_CACHE_DIR / "fabdem"        # extracted 1-degree tiles
GLO30_TILE_CACHE = DEM_CACHE_DIR / "glo30"          # GLO-30 tiles (fallback)
CLIP_CACHE = DEM_CACHE_DIR / "clips"                # per-area clipped rasters
INDEX_CACHE = DEM_CACHE_DIR / "FABDEM_v1-2_tiles.geojson"
REPORT_PATH = DEM_CACHE_DIR / "dem_acquisition_report.json"
NOTICES_PATH = _REPO_ROOT / "NOTICES.md"

# The pre-approved fallback approval note (the project owner has pre-approved
# GLO-30 as the documented fallback for coverage gaps - see the task brief).
AUTO_FALLBACK_APPROVAL = (
    "auto-approved GLO-30 fallback: FABDEM tile unavailable for this area "
    "(project owner pre-approved Copernicus GLO-30 as the documented fallback "
    "for coverage gaps)"
)

_HTTP_TIMEOUT_S = 120
_USER_AGENT = "coastal-sealevel-map/0.1 (research; FABDEM+GLO-30 acquisition)"


class DemAcquireError(RuntimeError):
    """Raised when a DEM tile index or fallback tile cannot be retrieved."""


# ---------------------------------------------------------------------------
# Result records (for reporting)
# ---------------------------------------------------------------------------
@dataclass
class AreaDemResult:
    """Everything the build learned about one area's DEM."""

    area_id: str
    coverage_fraction: float
    primary_dem_covers: bool
    dem_used: str                       # "primary" | "fallback"
    provenance: DemProvenance
    fabdem_tiles: list[str] = field(default_factory=list)
    clip_path: Optional[str] = None
    valid_data_fraction: Optional[float] = None
    note: str = ""

    def to_report(self) -> dict:
        return {
            "area_id": self.area_id,
            "coverage_fraction": round(self.coverage_fraction, 4),
            "primary_dem_covers": self.primary_dem_covers,
            "dem_used": self.dem_used,
            "dem_source": self.provenance.dem_source,
            "comparability": self.provenance.comparability,
            "fallback_approved_by": self.provenance.fallback_approved_by,
            "fabdem_tiles": self.fabdem_tiles,
            "clip_path": self.clip_path,
            "valid_data_fraction": (
                None if self.valid_data_fraction is None
                else round(self.valid_data_fraction, 4)
            ),
            "note": self.note,
        }


# ---------------------------------------------------------------------------
# FABDEM tile index + coverage check (9.2 / Req 12.2)
# ---------------------------------------------------------------------------
def _ensure_dirs() -> None:
    for d in (DEM_CACHE_DIR, FABDEM_TILE_CACHE, GLO30_TILE_CACHE, CLIP_CACHE):
        d.mkdir(parents=True, exist_ok=True)


def load_fabdem_tile_index(*, use_cache: bool = True):
    """Load the FABDEM v1-2 tile index as a GeoDataFrame (cached to disk).

    The index is a GeoJSON of ~19,000 one-degree tile footprints. We cache it so
    the coverage check does not re-download it on every run. ``geopandas`` is a
    dependency of the ``fabdem`` package, so it is available here.
    """
    from geopandas import GeoDataFrame  # local import: pulled in via `fabdem`

    _ensure_dirs()
    if use_cache and INDEX_CACHE.exists():
        text = INDEX_CACHE.read_text(encoding="utf-8")
    else:
        try:
            resp = requests.get(
                FABDEM_TILE_INDEX_URL,
                timeout=_HTTP_TIMEOUT_S,
                headers={"User-Agent": _USER_AGENT},
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise DemAcquireError(
                f"Could not download the FABDEM tile index: {exc}"
            ) from exc
        text = resp.text
        INDEX_CACHE.write_text(text, encoding="utf-8")

    features = json.loads(text)["features"]
    return GeoDataFrame.from_features(features, crs=4326)


def _extent_box(area: CoastalArea):
    """Shapely box for an area extent (min_lon, min_lat, max_lon, max_lat)."""
    e = area.extent
    return box(e.min_lon, e.min_lat, e.max_lon, e.max_lat)


def fabdem_coverage(area: CoastalArea, tile_index) -> tuple[float, list[str]]:
    """Return (coverage_fraction, intersecting_tile_names) for an area.

    Coverage is the fraction of the area's extent box that falls within the
    union of available FABDEM tile footprints. Because FABDEM tiles are solid
    one-degree squares (ocean cells carry a valid 0 m elevation), a tile that
    exists fully covers its square, so this geometric fraction is the coverage.
    """
    rect = _extent_box(area)
    mask = tile_index.geometry.intersects(rect)
    intersecting = tile_index[mask]
    if len(intersecting) == 0:
        return 0.0, []
    # Union the intersecting tile geometries and measure the covered fraction.
    try:
        union = intersecting.geometry.union_all()  # geopandas >= 1.0
    except AttributeError:  # pragma: no cover - older geopandas
        union = intersecting.geometry.unary_union
    fraction = rect.intersection(union).area / rect.area
    # The index stores each tile's file name (e.g. "N07E125_FABDEM_V1-2.tif").
    names = sorted(str(n) for n in intersecting["file_name"].tolist())
    return float(fraction), names


# ---------------------------------------------------------------------------
# FABDEM clip download (9.2)
# ---------------------------------------------------------------------------
def acquire_fabdem_clip(area: CoastalArea) -> tuple[Path, float]:
    """Download+merge+clip FABDEM for one area; return (clip_path, valid_frac).

    Uses the ``fabdem`` package, which fetches only the intersecting one-degree
    tiles (byte-range extraction from the remote zips), caches them under
    ``FABDEM_TILE_CACHE`` for reuse across areas, and writes a raster clipped to
    the exact extent. ``valid_frac`` is the fraction of finite (non-nodata)
    cells in the clip - a secondary sanity number for the report.
    """
    import fabdem  # local import so importing this module never requires it

    _ensure_dirs()
    e = area.extent
    bounds = (e.min_lon, e.min_lat, e.max_lon, e.max_lat)  # (W, S, E, N)
    clip_path = CLIP_CACHE / f"{area.id}_fabdem.tif"

    fabdem.download(
        bounds,
        clip_path,
        show_progress=False,
        cache=str(FABDEM_TILE_CACHE),
    )
    valid_frac = _valid_data_fraction(clip_path)
    return clip_path, valid_frac


def _valid_data_fraction(raster_path: Path) -> float:
    """Fraction of a raster's cells that hold valid (finite, non-nodata) data."""
    with rasterio.open(raster_path) as ds:
        arr = ds.read(1, masked=True)
    total = arr.size
    if total == 0:
        return 0.0
    # Masked (nodata) and non-finite cells do not count as valid.
    valid = np.count_nonzero(np.isfinite(arr.filled(np.nan)))
    return valid / total


# ---------------------------------------------------------------------------
# Copernicus GLO-30 fallback download (9.3) - only used on coverage gaps
# ---------------------------------------------------------------------------
def _glo30_tile_name(lat_deg: int, lon_deg: int) -> str:
    """Build the Copernicus GLO-30 tile base name for a 1-degree SW corner."""
    ns = "N" if lat_deg >= 0 else "S"
    ew = "E" if lon_deg >= 0 else "W"
    return (
        f"Copernicus_DSM_COG_10_{ns}{abs(lat_deg):02d}_00_"
        f"{ew}{abs(lon_deg):03d}_00_DEM"
    )


def acquire_glo30_clip(area: CoastalArea) -> tuple[Path, float]:
    """Download+merge+clip Copernicus GLO-30 for one area (fallback path).

    Fetches each intersecting one-degree GLO-30 tile from the AWS open-data
    bucket (no auth), caches it, merges, and clips to the extent. Only invoked
    when FABDEM does not cover the area and a fallback approval is recorded.
    """
    _ensure_dirs()
    e = area.extent
    # The 1-degree tiles whose SW corner integer lat/lon intersect the extent.
    lat0, lat1 = int(np.floor(e.min_lat)), int(np.floor(e.max_lat))
    lon0, lon1 = int(np.floor(e.min_lon)), int(np.floor(e.max_lon))

    tile_paths: list[Path] = []
    for lat in range(lat0, lat1 + 1):
        for lon in range(lon0, lon1 + 1):
            name = _glo30_tile_name(lat, lon)
            local = GLO30_TILE_CACHE / f"{name}.tif"
            if not local.exists():
                url = f"{GLO30_BUCKET_URL}/{name}/{name}.tif"
                try:
                    resp = requests.get(
                        url, timeout=_HTTP_TIMEOUT_S,
                        headers={"User-Agent": _USER_AGENT},
                    )
                except requests.RequestException as exc:
                    raise DemAcquireError(f"GLO-30 download failed for {url}: {exc}") from exc
                if resp.status_code == 404:
                    # No tile here (likely all-ocean) - skip it.
                    continue
                if resp.status_code != 200:
                    raise DemAcquireError(
                        f"GLO-30 HTTP {resp.status_code} for {url}"
                    )
                local.write_bytes(resp.content)
            tile_paths.append(local)

    if not tile_paths:
        raise DemAcquireError(
            f"No Copernicus GLO-30 tiles found for area '{area.id}'."
        )

    clip_path = CLIP_CACHE / f"{area.id}_glo30.tif"
    _merge_and_clip(tile_paths, (e.min_lon, e.min_lat, e.max_lon, e.max_lat), clip_path)
    return clip_path, _valid_data_fraction(clip_path)


def _merge_and_clip(tile_paths: list[Path], bounds: tuple, out_path: Path) -> None:
    """Merge rasters and clip to (W, S, E, N), writing a GeoTIFF."""
    srcs = [rasterio.open(p) for p in tile_paths]
    try:
        mosaic, transform = rasterio.merge.merge(srcs, bounds=bounds)
        meta = srcs[0].meta.copy()
        meta.update(
            {
                "height": mosaic.shape[1],
                "width": mosaic.shape[2],
                "transform": transform,
                "count": mosaic.shape[0],
            }
        )
        with rasterio.open(out_path, "w", **meta) as dst:
            dst.write(mosaic)
    finally:
        for s in srcs:
            s.close()


# ---------------------------------------------------------------------------
# Per-area processing (coverage -> gate -> provenance)
# ---------------------------------------------------------------------------
def process_area(
    area: CoastalArea,
    tile_index,
    *,
    download_clips: bool = True,
    auto_approve_fallback: bool = True,
) -> AreaDemResult:
    """Resolve one area's DEM: coverage check, fallback gate, and provenance.

    Parameters
    ----------
    download_clips:
        When ``True`` (default) the clipped raster is downloaded and the
        valid-data fraction recorded. ``--coverage-only`` sets this ``False``.
    auto_approve_fallback:
        When ``True`` (default), a coverage gap auto-records the pre-approved
        GLO-30 fallback (the project owner pre-approved it). When ``False`` the
        gate raises for an uncovered area (estimate halted, Req 12.3).
    """
    coverage_fraction, tiles = fabdem_coverage(area, tile_index)
    covers = coverage_fraction >= dem_rules.COVERAGE_THRESHOLD

    if covers:
        # --- Primary path: FABDEM covers the area -----------------------
        provenance = dem_rules.primary_provenance()
        clip_path: Optional[str] = None
        valid_frac: Optional[float] = None
        if download_clips:
            path, valid_frac = acquire_fabdem_clip(area)
            clip_path = str(path)
        return AreaDemResult(
            area_id=area.id,
            coverage_fraction=coverage_fraction,
            primary_dem_covers=True,
            dem_used="primary",
            provenance=provenance,
            fabdem_tiles=tiles,
            clip_path=clip_path,
            valid_data_fraction=valid_frac,
            note="FABDEM covers the full extent.",
        )

    # --- Fallback path: FABDEM does NOT cover the area ------------------
    if not auto_approve_fallback:
        # The gate halts the estimate until an explicit approval is provided.
        provenance = dem_rules.resolve_provenance(False, fallback_approved_by=None)
        # (resolve_provenance raises above; this line is unreachable but kept
        #  for clarity of intent.)
    approval = AUTO_FALLBACK_APPROVAL
    provenance = dem_rules.resolve_provenance(False, fallback_approved_by=approval)
    clip_path = None
    valid_frac = None
    if download_clips:
        try:
            path, valid_frac = acquire_glo30_clip(area)
            clip_path = str(path)
        except DemAcquireError as exc:
            logger.warning("GLO-30 fallback download failed for %s: %s", area.id, exc)
    return AreaDemResult(
        area_id=area.id,
        coverage_fraction=coverage_fraction,
        primary_dem_covers=False,
        dem_used="fallback",
        provenance=provenance,
        fabdem_tiles=tiles,
        clip_path=clip_path,
        valid_data_fraction=valid_frac,
        note=f"FABDEM coverage {coverage_fraction:.3f} < threshold; used GLO-30 fallback.",
    )


# ---------------------------------------------------------------------------
# Orchestrator: refresh provenance for all 20 areas + write NOTICES (9.3)
# ---------------------------------------------------------------------------
def refresh_provenance(
    *,
    download_clips: bool = True,
    auto_approve_fallback: bool = True,
    verbose: bool = True,
) -> dict[str, AreaDemResult]:
    """Process every area, rewrite ``areas.json`` provenance, write NOTICES.

    Returns a mapping ``area_id -> AreaDemResult`` (in ``areas.json`` order).
    """
    areas = load_areas()
    tile_index = load_fabdem_tile_index()

    results: dict[str, AreaDemResult] = {}
    for area in areas:
        if verbose:
            print(f"  processing {area.id} ...", flush=True)
        result = process_area(
            area,
            tile_index,
            download_clips=download_clips,
            auto_approve_fallback=auto_approve_fallback,
        )
        results[area.id] = result
        if verbose:
            extra = (
                f" valid={result.valid_data_fraction:.3f}"
                if result.valid_data_fraction is not None else ""
            )
            print(
                f"    -> {result.dem_used:8s} cover={result.coverage_fraction:.3f}"
                f" tiles={len(result.fabdem_tiles)}{extra}",
                flush=True,
            )

    _write_provenance_into_areas(results)
    write_notices(results)
    _write_report(results)
    return results


def _write_provenance_into_areas(results: dict[str, AreaDemResult]) -> None:
    """Rewrite ONLY each area's ``dem_provenance`` block in ``data/areas.json``.

    We do a targeted textual replacement of each ``"dem_provenance": { ... }``
    object (in file order) rather than a full JSON round-trip, so the rest of
    the hand-authored file - including compact ``center``/``extent`` lines and
    number formatting - is preserved byte-for-byte. The diff then shows exactly
    what provenance changed (nothing, when every area is already correct).
    """
    import re

    areas_path = DATA_DIR / "areas.json"
    text = areas_path.read_text(encoding="utf-8")
    records = json.loads(text)  # only to recover area order + ids

    ordered = [results.get(record["id"]) for record in records]
    prov_iter = iter(ordered)

    def _indent_block(block: str) -> str:
        # json.dumps(indent=2) puts keys at 2 spaces and closes at 0; the file
        # nests provenance one level deeper (keys at 6 spaces, close at 4), so
        # add 4 spaces to every line after the opening brace.
        lines = block.split("\n")
        return "\n".join([lines[0]] + ["    " + ln for ln in lines[1:]])

    def _replace(_match: "re.Match[str]") -> str:
        result = next(prov_iter)
        if result is None:
            return _match.group(0)  # leave unknown areas untouched
        block = json.dumps(result.provenance.to_dict(), indent=2)
        return '"dem_provenance": ' + _indent_block(block)

    # Match each provenance object: from the key up to its closing brace, which
    # is the first line indented by exactly 4 spaces (keys sit at 6 spaces).
    pattern = re.compile(r'"dem_provenance":\s*\{.*?\n    \}', re.DOTALL)
    new_text = pattern.sub(_replace, text)
    areas_path.write_text(new_text, encoding="utf-8")


def write_notices(results: dict[str, AreaDemResult]) -> Path:
    """Write repo-level ``NOTICES.md`` with FABDEM/GLO-30 attribution (Req 12.5)."""
    n_primary = sum(1 for r in results.values() if r.dem_used == "primary")
    n_fallback = sum(1 for r in results.values() if r.dem_used == "fallback")

    lines: list[str] = []
    lines.append("# Data Source Notices and Attribution")
    lines.append("")
    lines.append(
        "This project computes coastal inundation estimates over a Digital "
        "Elevation Model (DEM). The elevation data sources below require "
        "attribution; please retain this file in redistributions."
    )
    lines.append("")
    lines.append("## Primary_DEM - FABDEM")
    lines.append("")
    lines.append(f"- **Dataset:** FABDEM (Forest And Buildings removed Copernicus DEM)")
    lines.append(f"- **Version:** v{dem_rules.FABDEM_VERSION}")
    lines.append(f"- **Resolution:** ~{dem_rules.FABDEM_RESOLUTION_M:.0f} m (1 arc-second)")
    lines.append(f"- **Vertical accuracy recorded:** ~{dem_rules.FABDEM_VERTICAL_RMSE_M} m RMSE")
    lines.append("- **Licence:** CC BY-NC-SA 4.0 (free for academic / non-commercial use; attribution required)")
    lines.append("- **Source host:** University of Bristol data repository "
                 "(https://data.bris.ac.uk/data/dataset/25wfy0f9ukoge2gs7a5mqpq2j7)")
    lines.append("")
    lines.append("**Attribution:**")
    lines.append("")
    lines.append(f"> {dem_rules.FABDEM_ATTRIBUTION}")
    lines.append("")
    lines.append("## DEM_Fallback - Copernicus GLO-30")
    lines.append("")
    lines.append("- **Dataset:** Copernicus DEM GLO-30 (global 30 m surface model)")
    lines.append("- **Use:** documented fallback, used ONLY where FABDEM does not "
                 "cover an area and an explicit approval is recorded (reduced comparability).")
    lines.append("- **Access:** AWS Open Data registry bucket `copernicus-dem-30m` (no authentication).")
    lines.append("- **Attribution:** Produced using Copernicus WorldDEM-30 "
                 "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
                 "2010-2014, provided under COPERNICUS by the European Union "
                 "and ESA; all rights reserved.")
    lines.append("")
    lines.append("## This build")
    lines.append("")
    lines.append(f"- Areas using FABDEM (primary): **{n_primary}**")
    lines.append(f"- Areas using GLO-30 (approved fallback): **{n_fallback}**")
    lines.append("")
    lines.append("Per-area DEM provenance is recorded in `data/areas.json` "
                 "(`dem_provenance`) and a machine-readable acquisition report "
                 "is written to `estimation/dem_cache/dem_acquisition_report.json`.")
    lines.append("")
    lines.append("### Vertical datum note (MHHW from EOT20)")
    lines.append("")
    lines.append(
        "DEM elevations (EGM2008 geoid) and the Year_Water_Level (MHHW tidal "
        "datum) are reconciled to a common vertical datum before comparison "
        "(see `coastal_estimation.dem.reconcile_elevation`). The per-area "
        "geoid->MHHW offset is now a **real** value: MHHW-above-MSL computed "
        "from the open **EOT20** ocean-tide model (SEANOE doi:10.17882/79489, "
        "CC-BY-4.0) via pyTMD, plus a mean-dynamic-topography (MDT) term that "
        "defaults to 0 m under the documented assumption MSL == geoid (true MDT "
        "near the Philippines is a few tens of cm — a documented limitation). "
        "Values, method, and the assumption are recorded in "
        "`data/tidal_datums.json` and `docs/tidal-datum-source.md`; the "
        "provisional 0.0 m placeholder is retained only as a labelled fallback."
    )
    lines.append("")

    NOTICES_PATH.write_text("\n".join(lines), encoding="utf-8")
    return NOTICES_PATH


def _write_report(results: dict[str, AreaDemResult]) -> Path:
    """Write a machine-readable acquisition report to the (gitignored) cache."""
    _ensure_dirs()
    payload = {
        "coverage_threshold": dem_rules.COVERAGE_THRESHOLD,
        "fabdem_version": dem_rules.FABDEM_VERSION,
        "areas": [r.to_report() for r in results.values()],
    }
    REPORT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return REPORT_PATH


def _cache_size_mb() -> float:
    """Total size of the DEM cache directory in MB (for reporting)."""
    if not DEM_CACHE_DIR.exists():
        return 0.0
    total = sum(p.stat().st_size for p in DEM_CACHE_DIR.rglob("*") if p.is_file())
    return total / (1024 * 1024)


def _print_summary(results: dict[str, AreaDemResult]) -> None:
    """Print a human-readable summary table (for the operator)."""
    primary = [r for r in results.values() if r.dem_used == "primary"]
    fallback = [r for r in results.values() if r.dem_used == "fallback"]
    failed = [r for r in results.values()
              if r.clip_path is None and r.valid_data_fraction is None]
    unique_tiles = sorted({t for r in results.values() for t in r.fabdem_tiles})

    print("\n=== DEM acquisition summary ===")
    print(f"Primary (FABDEM): {len(primary)} / {len(results)} areas")
    print(f"Fallback (GLO-30): {len(fallback)} areas")
    if fallback:
        for r in fallback:
            print(f"  - {r.area_id:32s} cover={r.coverage_fraction:.3f}")
    print(f"Unique FABDEM 1-degree tiles referenced: {len(unique_tiles)}")
    print(f"Downloaded clips with no data / failed: {len(failed)}")
    print(f"DEM cache size: {_cache_size_mb():.1f} MB")


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point: (re)acquire DEMs and refresh provenance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--coverage-only",
        action="store_true",
        help="Only run the tile-index coverage check; do not download clips.",
    )
    parser.add_argument(
        "--no-fallback-approval",
        action="store_true",
        help="Do NOT auto-approve the GLO-30 fallback; halt uncovered areas.",
    )
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level))

    print("Acquiring FABDEM + checking coverage for all 20 areas ...")
    results = refresh_provenance(
        download_clips=not args.coverage_only,
        auto_approve_fallback=not args.no_fallback_approval,
        verbose=True,
    )
    _print_summary(results)
    print(f"\nUpdated {DATA_DIR / 'areas.json'} and wrote {NOTICES_PATH}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
