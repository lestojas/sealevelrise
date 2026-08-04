"""Offline batch build — precompute the static JSON for the frontend (Task 11).

This is the offline orchestrator that turns the cached FABDEM elevation clips
and the real sea-level inputs into the finite result set the fully-static
frontend consumes:

* ``data/estimates.json`` — one :class:`~coastal_estimation.models.InundationEstimate`
  for **every** area (20) × analysis year (2021, 2026, 2030, 2040, 2050) ×
  scenario (low, intermediate, high) = **300 records**, keyed
  ``area_id -> scenario_id -> year -> InundationEstimate`` (the frontend
  estimate contract from the design), each carrying its full reproducibility
  ``inputs`` record.
* ``data/series.json`` — the per-area :class:`~coastal_estimation.models.LandAreaSeries`
  (five points, observed-vs-projected flagged), keyed
  ``area_id -> scenario_id -> LandAreaSeries`` so the frontend chart/table can
  render the five-year series for the active area + scenario directly.

Why this is a *pure, offline* build
------------------------------------
The heavy pure functions already exist and are property-tested
(:func:`~coastal_estimation.inundation.estimate_inundation`,
:func:`~coastal_estimation.uncertainty.compute_uncertainty`,
:func:`~coastal_estimation.water_level.compute_year_water_level`,
:func:`~coastal_estimation.dem.reconcile_elevation`). This module is only the
"glue" that feeds them real rasters and real numbers. Because the FABDEM clips
are cached under ``estimation/dem_cache/clips/`` and the sea-level inputs are
cached in ``data/`` (``tidal_datums.json``, ``projections.json``), the core
build runs **fully offline**. Only the *optional* AR6 confidence-interval fetch
would touch the network, and it is off by default (see ``fetch_projection_ci``).

The three key modeling steps — datum reconciliation, the ocean-seed rule, and
the observed-vs-projected water level — are documented inline where they happen
and, at length, in ``docs/estimates-build.md``.

Run it with::

    python -m coastal_estimation.build         # writes data/estimates.json + series.json
    coastal-build                               # console-script alias
    coastal-build --dry-run                     # compute + report, don't write
"""

from __future__ import annotations

import argparse
import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import rasterio

from . import dem as dem_rules
from .inundation import estimate_inundation, round1
from .models import (
    ANALYSIS_YEARS,
    OBSERVED_YEARS,
    PROJECTION_YEARS,
    EstimateInputs,
    InundationEstimate,
    LandAreaSeries,
    SeriesPoint,
    Uncertainty,
    year_kind,
)
from .projections import load_projections, real_rslr_m
from .registry import DATA_DIR, load_areas, load_scenarios
from .tidal_datum import load_tidal_datums, mhhw_baseline_m
from .uncertainty import compute_uncertainty
from .water_level import compute_year_water_level

logger = logging.getLogger(__name__)

# The three scenario ids, in low -> high severity order (matches scenarios.json).
SCENARIO_IDS = ("low", "intermediate", "high")

# The hydrologically-connected rule is the primary research method; the bathtub
# figure is kept alongside every record purely for comparison (Req 7.3).
PRIMARY_CONNECTIVITY = "connected"

# Where the per-area FABDEM clips produced by Task 9 live.
_REPO_ROOT = Path(__file__).resolve().parents[3]
CLIP_CACHE = _REPO_ROOT / "estimation" / "dem_cache" / "clips"

# Mean Earth radius conversion: meters per degree of latitude (WGS84 mean).
# One degree of latitude is ~111.32 km everywhere; one degree of longitude
# shrinks by cos(latitude). This is the standard small-area planar
# approximation used to turn a geographic (EPSG:4326) pixel into a ground area.
_METERS_PER_DEG_LAT = 111_320.0

# =====================================================================
# OBSERVED-YEAR MODELING CHOICE (documented; see docs/estimates-build.md)
# ---------------------------------------------------------------------
# For the observed years (2021, 2026) we deliberately set the sea-level
# component to 0.0 m, i.e. the observed-year maps represent PRESENT-DAY mean
# higher-high-water (MHHW) inundation. Rationale:
#   (a) the 2021-2026 tide-gauge anomalies are provisional / short-window and
#       artifact-prone (see the large, physically implausible swings in
#       data/observations.json), and
#   (b) five years of real rise (~a few cm) — and even the 2030 signal — sit at
#       or below the FABDEM vertical accuracy (~1.5 m RMSE), so they cannot be
#       resolved as a *land-area difference* on a 30 m grid.
# The measured 2021->2026 change is therefore reported SEPARATELY (already in
# data/observations.json), NOT as an inundation difference. Observed-year
# records are scenario-independent (identical value across scenarios) and their
# scenario_id is null.
# =====================================================================
OBSERVED_SEA_LEVEL_COMPONENT_M = 0.0


class MissingInputError(Exception):
    """Raised when a required build input for an area is unavailable.

    ``input_name`` names the missing input (e.g. ``"FABDEM DEM clip"`` or
    ``"MHHW tidal datum"``) so the build can emit a ``status == "missing_input"``
    record naming it (Req 6.8) instead of fabricating a value.
    """

    def __init__(self, input_name: str, message: str = ""):
        self.input_name = input_name
        super().__init__(message or input_name)


# ---------------------------------------------------------------------------
# Per-area prepared grid (built once, reused across every year/scenario)
# ---------------------------------------------------------------------------
@dataclass
class AreaGrid:
    """Everything the estimation core needs for one area, prepared once.

    All arrays share the same shape. ``reconciled_dem`` is expressed in the
    MHHW datum (0 == the MHHW line), so a cell floods when its value is below
    the sea-level component (see :func:`compute_estimate`).
    """

    area_id: str
    reconciled_dem: np.ndarray      # elevations in meters ABOVE MHHW
    region_mask: np.ndarray         # True for valid (finite) DEM cells
    ocean_seed_mask: np.ndarray     # True for open-sea seed cells
    cell_area_km2: float            # ground area of one pixel (km^2)
    mhhw_baseline_m: float          # height of MHHW above the DEM's geoid datum
    n_valid_cells: int
    n_ocean_seeds: int
    clip_path: str


def cell_area_km2(cellsize_lon_deg: float, cellsize_lat_deg: float, lat_deg: float) -> float:
    """Ground area (km^2) of one geographic pixel at a given latitude.

    The clips are in EPSG:4326 (degrees), so a pixel's north-south side is a
    fixed ``cellsize_lat_deg * 111320`` meters, while its east-west side shrinks
    with latitude as ``cellsize_lon_deg * 111320 * cos(latitude)``. We evaluate
    ``cos`` at the clip's center latitude; because each area extent spans only
    ~0.4 deg, ``cos(lat)`` varies by <0.2% across the clip, so a single
    center-latitude pixel area is an accurate, well-documented approximation for
    the flat scalar the estimation core multiplies the flooded-cell count by.
    """
    cell_h_m = cellsize_lat_deg * _METERS_PER_DEG_LAT
    cell_w_m = cellsize_lon_deg * _METERS_PER_DEG_LAT * math.cos(math.radians(lat_deg))
    return (cell_h_m * cell_w_m) / 1_000_000.0


def _clip_path_for(area_id: str, clips_dir: Path) -> Path:
    return clips_dir / f"{area_id}_fabdem.tif"


def load_area_grid(
    area,
    tidal_datums: dict,
    *,
    clips_dir: Path = CLIP_CACHE,
    reacquire_missing: bool = True,
) -> AreaGrid:
    """Prepare one area's reconciled DEM + masks + pixel area.

    Steps (each documented inline):

    1. Locate the cached FABDEM clip; re-acquire it if missing (needs network +
       the optional ``fabdem`` extra).
    2. Read the elevation grid and compute the per-pixel ground area in km^2,
       correctly accounting for latitude.
    3. Reconcile the DEM onto the MHHW datum using the real per-area EOT20 MHHW
       offset, so elevations become "meters above MHHW".
    4. Build the region mask (valid cells) and the ocean-seed mask (border cells
       at/below MHHW).

    Raises
    ------
    MissingInputError
        If the DEM clip is unavailable (and cannot be re-acquired) or the area
        has no real MHHW tidal datum.
    """
    # --- 1. Resolve the DEM clip (re-acquire if the cache is missing) --------
    clip_path = _clip_path_for(area.id, clips_dir)
    if not clip_path.exists():
        if not reacquire_missing:
            raise MissingInputError(
                "FABDEM DEM clip",
                f"clip not found at {clip_path} and re-acquire disabled",
            )
        logger.warning("Clip missing for %s; re-acquiring via dem_acquire ...", area.id)
        try:
            # Imported lazily so the offline build never needs the DEM-download
            # extras (fabdem/geopandas) when the clips are already cached.
            from . import dem_acquire

            acquired_path, _valid = dem_acquire.acquire_fabdem_clip(area)
            clip_path = Path(acquired_path)
        except Exception as exc:  # network / dependency / coverage failure
            raise MissingInputError(
                "FABDEM DEM clip",
                f"could not re-acquire FABDEM clip for {area.id}: {exc}",
            ) from exc

    # --- 2. Read the raster and compute the per-pixel ground area ------------
    with rasterio.open(clip_path) as ds:
        # masked=True turns any nodata into a masked cell; fill with NaN so the
        # region mask (finite cells) excludes it automatically.
        band = ds.read(1, masked=True)
        dem = np.asarray(band.filled(np.nan), dtype=float)
        transform = ds.transform
        bounds = ds.bounds
    cellsize_lon_deg = abs(transform.a)
    cellsize_lat_deg = abs(transform.e)
    center_lat = (bounds.top + bounds.bottom) / 2.0
    px_area_km2 = cell_area_km2(cellsize_lon_deg, cellsize_lat_deg, center_lat)

    # --- 3. Reconcile the DEM onto the MHHW datum (Req 6.5) ------------------
    # real_datum_reconciliation reads the real EOT20 MHHW-above-geoid offset
    # from tidal_datums.json; it raises ValueError if the area has no datum.
    try:
        reconciliation = dem_rules.real_datum_reconciliation(area.id, tidal_datums)
    except ValueError as exc:
        raise MissingInputError("MHHW tidal datum", str(exc)) from exc
    reconciled = dem_rules.reconcile_elevation(dem, reconciliation)
    baseline = mhhw_baseline_m(tidal_datums, area.id)
    if baseline is None:  # pragma: no cover - guarded by the reconciliation above
        raise MissingInputError("MHHW tidal datum", f"no MHHW baseline for {area.id}")

    # --- 4. Build the region + ocean-seed masks ------------------------------
    # region_mask: every valid (finite) DEM cell in the clip.
    region_mask = np.isfinite(reconciled)

    # ocean_seed_mask: cells on the raster BORDER whose reconciled elevation is
    # at/below MHHW (<= 0). FABDEM ocean cells sit near 0 m (sea ~= geoid), so
    # after reconciling to MHHW the open sea is <= 0; taking the below-MHHW
    # cells on the clip's edge marks where the sea enters the frame. These seed
    # the hydrologic-connectivity flood-fill so only cells reachable from the
    # open sea are counted (disconnected inland pits are excluded).
    border = np.zeros(reconciled.shape, dtype=bool)
    border[0, :] = True
    border[-1, :] = True
    border[:, 0] = True
    border[:, -1] = True
    with np.errstate(invalid="ignore"):
        at_or_below_mhhw = np.less_equal(reconciled, 0.0)
    ocean_seed_mask = border & region_mask & at_or_below_mhhw

    return AreaGrid(
        area_id=area.id,
        reconciled_dem=reconciled,
        region_mask=region_mask,
        ocean_seed_mask=ocean_seed_mask,
        cell_area_km2=px_area_km2,
        mhhw_baseline_m=float(baseline),
        n_valid_cells=int(np.count_nonzero(region_mask)),
        n_ocean_seeds=int(np.count_nonzero(ocean_seed_mask)),
        clip_path=str(clip_path),
    )


# =====================================================================
# HEADLINE METRIC — "newly-inundated land relative to the present-day baseline"
# ---------------------------------------------------------------------
# The research question is "how much land does the rising sea NEWLY cover?".
# The absolute connected figure counts the open sea inside the map window, so
# on its own it is large and confusing. The number that actually answers the
# question is the INCREASE over the present-day baseline:
#
#     newly_inundated_km2 = connected_inundation(year)
#                           - connected_inundation(present_baseline)
#
# where the present baseline is the present-day MHHW inundation for the area
# (the observed-year value, sea_level_component = 0.0). For the observed years
# (2021, 2026) the delta is 0.0 by definition — they ARE the baseline.
#
# Because both terms are already rounded to one decimal and share the same DEM,
# their difference is essentially exact. We still round the difference to one
# decimal and clamp away tiny negative rounding noise, but we deliberately do
# NOT hide a genuinely negative value: if one ever arises we keep it and log a
# warning so it is visible rather than silently zeroed.
# =====================================================================

# Anything within +/- this many km^2 of zero is treated as rounding noise and
# snapped to exactly 0.0. round1() rounds to one decimal, so its worst-case
# rounding error is 0.05 km^2; we use that as the noise band.
_DELTA_NOISE_KM2 = 0.05


def newly_inundated_km2(
    year_connected_km2: float,
    baseline_connected_km2: float,
    *,
    area_id: str = "",
    context: str = "",
) -> float:
    """Return the newly-inundated land area (km^2) versus the present baseline.

    ``newly = round1(year_connected - baseline_connected)`` with two rules:

    * Tiny **negative rounding noise** (within +/- ``_DELTA_NOISE_KM2``) is
      snapped to exactly ``0.0`` — a rising sea cannot un-flood land, so a value
      like ``-0.0`` is just floating-point/rounding dust.
    * A **genuinely negative** delta (more negative than the noise band) is
      KEPT as-is and logged as a warning, so a real anomaly (e.g. a bad input)
      is surfaced rather than hidden behind a clamp.
    """
    delta = round1(year_connected_km2 - baseline_connected_km2)
    if delta < 0.0:
        if delta >= -_DELTA_NOISE_KM2:
            # Within one rounding step of zero -> rounding noise, snap to 0.0.
            return 0.0
        # A real negative delta: keep it, but make it visible in the logs.
        logger.warning(
            "negative newly_inundated_km2 (%.1f) for %s %s: "
            "year_connected=%.1f baseline=%.1f (kept, not clamped)",
            delta, area_id, context, year_connected_km2, baseline_connected_km2,
        )
    # Normalize a possible -0.0 to 0.0 for clean JSON output.
    return delta + 0.0


# ---------------------------------------------------------------------------
# Compute one InundationEstimate
# ---------------------------------------------------------------------------
def _inputs_record(
    area,
    grid_baseline_m: float,
    scenario_id: Optional[str],
    year: int,
    water_level_m: float,
    vertical_datum: str,
) -> EstimateInputs:
    """Build the reproducibility ``inputs`` record from the area provenance."""
    prov = area.dem_provenance
    return EstimateInputs(
        dem_used=prov.dem_used,
        dem_source=prov.dem_source,
        dem_resolution_m=prov.dem_resolution_m,
        dem_vertical_rmse_m=prov.dem_vertical_rmse_m,
        comparability=prov.comparability,
        vertical_datum=vertical_datum,
        tidal_datum="MHHW",
        slr_scenario=scenario_id,
        connectivity_rule=PRIMARY_CONNECTIVITY,
        year_kind=year_kind(year),
        water_level_m=water_level_m,
    )


def compute_estimate(
    area,
    grid: AreaGrid,
    year: int,
    scenario_id: Optional[str],
    sea_level_component_m: float,
    projection_ci_m: float,
    baseline_connected_km2: Optional[float] = None,
) -> InundationEstimate:
    """Compute one connected InundationEstimate (+ bathtub + uncertainty).

    KEY MODELING STEP (documented; see docs/estimates-build.md).
    Because ``grid.reconciled_dem`` is already expressed in the MHHW datum
    (0 == MHHW), the water surface to compare against is simply the sea-level
    component: a cell floods when ``reconciled_elevation < sea_level_component``.
    Equivalently, the absolute Year_Water_Level is ``MHHW_baseline +
    component`` and we keep MHHW as the datum zero. So we pass
    ``water_level = sea_level_component`` into the estimation core on the
    reconciled DEM.

    * Observed years (2021, 2026): ``sea_level_component_m == 0.0`` (present-day
      MHHW inundation; scenario-independent, ``scenario_id`` null).
    * Projection years (2030/2040/2050): ``sea_level_component_m`` is the real
      AR6 median regional RSLR for the area/scenario/year (already includes
      vertical land motion).

    HEADLINE DELTA (``newly_inundated_km2``).
    The absolute ``value_km2`` counts the open sea inside the map window, so the
    number that answers the research question is the increase over the
    present-day baseline (``value_km2 - baseline_connected_km2``):

    * Observed years ARE the baseline, so their delta is exactly ``0.0`` and
      ``baseline_km2`` is the observed connected value itself. ``baseline_connected_km2``
      is ignored for observed years.
    * Projection years require ``baseline_connected_km2`` (the present-day
      connected inundation for this area). The delta's low/high bounds are
      driven by the PROJECTION confidence interval ONLY, not the DEM RMSE:
      the DEM vertical error is common-mode between the year and the baseline
      (same DEM) and cancels in the difference. We therefore perturb ONLY the
      year's water level by +/- ``projection_ci_m`` and difference against the
      fixed baseline. When ``projection_ci_m == 0`` (the current AR6
      median-only case) the delta uncertainty collapses to the point value —
      a documented limitation (see docs/estimates-build.md).
    """
    # Canonical Year_Water_Level (for the reproducibility record). This is the
    # single value the design says drives both the map and the estimate.
    wl = compute_year_water_level(
        area.id,
        year,
        scenario_id,
        grid.mhhw_baseline_m,
        observed_sea_level_m=(
            sea_level_component_m if year in OBSERVED_YEARS else None
        ),
        rslr_m=(sea_level_component_m if year in PROJECTION_YEARS else None),
    )

    # On the reconciled DEM the comparison threshold is the sea-level component.
    threshold = sea_level_component_m

    connected = estimate_inundation(
        grid.reconciled_dem,
        grid.region_mask,
        grid.ocean_seed_mask,
        threshold,
        grid.cell_area_km2,
        connectivity="connected",
    )
    bathtub = estimate_inundation(
        grid.reconciled_dem,
        grid.region_mask,
        grid.ocean_seed_mask,
        threshold,
        grid.cell_area_km2,
        connectivity="bathtub",
    )
    # Uncertainty: perturb the threshold by (DEM RMSE + projection CI) and
    # re-run the monotone connected estimate, giving low <= point <= high.
    low, high = compute_uncertainty(
        grid.reconciled_dem,
        grid.region_mask,
        grid.ocean_seed_mask,
        threshold,
        grid.cell_area_km2,
        dem_rmse=area.dem_provenance.dem_vertical_rmse_m,
        projection_ci=projection_ci_m,
        connectivity="connected",
    )

    # --- Headline delta: newly-inundated land vs the present-day baseline ----
    if year in OBSERVED_YEARS:
        # The observed year IS the present-day baseline, so nothing is "newly"
        # inundated relative to it. The baseline reference is this record's own
        # connected value.
        baseline_km2 = connected
        newly = 0.0
        newly_unc = Uncertainty(low_km2=0.0, high_km2=0.0)
    else:
        # Projection year: the baseline must have been computed already.
        baseline_km2 = (
            connected if baseline_connected_km2 is None else baseline_connected_km2
        )
        newly = newly_inundated_km2(
            connected, baseline_km2, area_id=area.id, context=f"{scenario_id}/{year}"
        )
        # Delta uncertainty from the PROJECTION CI only (DEM error cancels).
        if projection_ci_m > 0.0:
            # Re-run the monotone connected estimate with ONLY the year's water
            # level perturbed by +/- the projection CI; the baseline is fixed
            # (it is a present-day observation, not a projection).
            year_low = estimate_inundation(
                grid.reconciled_dem,
                grid.region_mask,
                grid.ocean_seed_mask,
                threshold - projection_ci_m,
                grid.cell_area_km2,
                connectivity="connected",
            )
            year_high = estimate_inundation(
                grid.reconciled_dem,
                grid.region_mask,
                grid.ocean_seed_mask,
                threshold + projection_ci_m,
                grid.cell_area_km2,
                connectivity="connected",
            )
            newly_unc = Uncertainty(
                low_km2=newly_inundated_km2(
                    year_low, baseline_km2, area_id=area.id,
                    context=f"{scenario_id}/{year} low",
                ),
                high_km2=newly_inundated_km2(
                    year_high, baseline_km2, area_id=area.id,
                    context=f"{scenario_id}/{year} high",
                ),
            )
        else:
            # projection_ci == 0 (current AR6 median-only case): the delta
            # uncertainty collapses to the point value. Documented limitation.
            newly_unc = Uncertainty(low_km2=newly, high_km2=newly)

    inputs = _inputs_record(
        area,
        grid.mhhw_baseline_m,
        scenario_id,
        year,
        water_level_m=wl.water_level_m,
        vertical_datum=wl.vertical_datum,
    )
    return InundationEstimate(
        area_id=area.id,
        year=year,
        scenario_id=scenario_id,
        status="ok",
        value_km2=connected,
        uncertainty=Uncertainty(low_km2=low, high_km2=high),
        method=PRIMARY_CONNECTIVITY,
        inputs=inputs,
        bathtub_km2=bathtub,
        missing_input=None,
        newly_inundated_km2=newly,
        newly_inundated_uncertainty=newly_unc,
        baseline_km2=baseline_km2,
    )


def missing_estimate(
    area,
    year: int,
    scenario_id: Optional[str],
    missing_input_name: str,
) -> InundationEstimate:
    """Build a ``status == "missing_input"`` record naming the missing input.

    We never fabricate a value: value/uncertainty are 0.0 and ``bathtub_km2`` is
    ``None``. The provenance is still recorded so the record is self-describing.
    """
    prov = area.dem_provenance
    inputs = EstimateInputs(
        dem_used=prov.dem_used,
        dem_source=prov.dem_source,
        dem_resolution_m=prov.dem_resolution_m,
        dem_vertical_rmse_m=prov.dem_vertical_rmse_m,
        comparability=prov.comparability,
        vertical_datum="MHHW",
        tidal_datum="MHHW",
        slr_scenario=scenario_id,
        connectivity_rule=PRIMARY_CONNECTIVITY,
        year_kind=year_kind(year),
        water_level_m=0.0,
    )
    return InundationEstimate(
        area_id=area.id,
        year=year,
        scenario_id=scenario_id,
        status="missing_input",
        value_km2=0.0,
        uncertainty=Uncertainty(low_km2=0.0, high_km2=0.0),
        method=PRIMARY_CONNECTIVITY,
        inputs=inputs,
        bathtub_km2=None,
        missing_input=missing_input_name,
    )


# ---------------------------------------------------------------------------
# Optional real AR6 projection confidence interval (network; off by default)
# ---------------------------------------------------------------------------
def fetch_projection_ci_m(
    area,
    scenario_id: str,
    year: int,
    projections: dict,
) -> float:
    """Try to compute a REAL projection CI half-width from AR6 percentiles.

    The design prefers ``projection_ci = (p83 - p17) / 2`` using the AR6 17th /
    83rd percentiles. The NASA passthru endpoint used to build
    ``projections.json`` currently returns ONLY the median (``height_50``) — it
    does not expose ``height_17`` / ``height_83`` — so no real CI is available
    and this returns ``0.0``. When it does, the DEM vertical RMSE (~1.5 m)
    dwarfs the projection CI anyway, so the uncertainty range is DEM-dominated.

    This helper is written so that, should the endpoint start returning the
    percentile fields, the CI is picked up automatically (the raw response is
    cached by :mod:`coastal_estimation.projections`). It is only called when the
    build is run with ``fetch_projection_ci=True``.
    """
    try:
        from .projections import (
            SCENARIO_TO_SSP,
            fetch_grid_point,  # noqa: F401  (kept for future percentile fetch)
        )

        area_proj = projections.get(area.id, {})
        leaf = area_proj.get(scenario_id, {}).get(str(year))
        if not isinstance(leaf, dict):
            return 0.0
        cell = leaf.get("source_location")
        if not isinstance(cell, dict):
            return 0.0
        # The passthru does not currently serve percentiles; probe once and, if
        # both bounds are present, use them. Any absence -> 0.0 (DEM dominates).
        import requests

        from .projections import AR6_CACHE_DIR, AR6_CONFIDENCE, AR6_PROCESS, AR6_PASSTHRU_URL

        ssp = SCENARIO_TO_SSP[scenario_id]
        lat, lon = int(cell["lat"]), int(cell["lon"])
        p17 = p83 = None
        for pct, holder in (("17", "p17"), ("83", "p83")):
            url = (
                f"{AR6_PASSTHRU_URL}?lat={lat}&lon={lon}"
                f"&process={AR6_PROCESS}&scenario={ssp}"
                f"&confidence={AR6_CONFIDENCE}&decade={year}&quantile=0.{pct}"
            )
            resp = requests.get(url, timeout=30, headers={"User-Agent": "coastal-build"})
            if resp.status_code != 200:
                return 0.0
            payload = json.loads(resp.text) if resp.text.strip() else {}
            value = payload.get(f"height_{pct}")
            if value is None:
                return 0.0
            if pct == "17":
                p17 = float(value)
            else:
                p83 = float(value)
        if p17 is None or p83 is None:
            return 0.0
        return max(0.0, (p83 - p17) / 2.0)
    except Exception as exc:  # network / parse failure -> DEM RMSE dominates
        logger.warning("projection CI fetch failed (%s); using 0.0", exc)
        return 0.0


# ---------------------------------------------------------------------------
# The orchestrator
# ---------------------------------------------------------------------------
@dataclass
class BuildResult:
    """The assembled build output (returned to callers/tests)."""

    estimates: dict          # area_id -> scenario_id -> year(str) -> dict
    series: dict             # area_id -> scenario_id -> LandAreaSeries dict
    n_records: int
    n_ok: int
    n_missing: int
    area_notes: dict         # area_id -> short status/diagnostic string


def build(
    *,
    data_dir: Path = DATA_DIR,
    clips_dir: Path = CLIP_CACHE,
    reacquire_missing_clips: bool = True,
    fetch_projection_ci: bool = False,
    write: bool = True,
    verbose: bool = False,
) -> BuildResult:
    """Run the full offline build for all 20 areas × 5 years × 3 scenarios.

    Parameters
    ----------
    data_dir:
        Directory holding the input JSON (``areas.json``, ``tidal_datums.json``,
        ``projections.json``) and where ``estimates.json`` / ``series.json`` are
        written. Defaults to the shared repo ``data/`` directory.
    clips_dir:
        Directory of cached per-area FABDEM clips (``<id>_fabdem.tif``).
    reacquire_missing_clips:
        If a clip is missing, attempt to re-download it via ``dem_acquire``
        (needs network + the ``fabdem`` extra). If that fails the area's records
        are emitted as ``missing_input``.
    fetch_projection_ci:
        If ``True``, attempt the optional real AR6 CI fetch (network). Off by
        default so the build is fully offline; the DEM RMSE dominates anyway.
    write:
        If ``True`` (default) write the two JSON files; ``False`` for a dry run.
    verbose:
        Print per-area progress.

    Returns
    -------
    BuildResult
    """
    areas = load_areas(data_dir)
    # scenarios.json is validated elsewhere; we only need the ids and ordering.
    scenario_ids = tuple(s.id for s in load_scenarios(data_dir))
    tidal_datums = load_tidal_datums(data_dir)
    projections = load_projections(data_dir)

    estimates: dict = {}
    series: dict = {}
    area_notes: dict = {}
    n_records = n_ok = n_missing = 0

    for area in areas:
        if verbose:
            print(f"  building {area.id} ...", flush=True)

        estimates[area.id] = {s: {} for s in scenario_ids}
        series[area.id] = {}

        # Prepare the area's reconciled DEM + masks once (reused every year).
        grid: Optional[AreaGrid] = None
        missing_name: Optional[str] = None
        try:
            grid = load_area_grid(
                area,
                tidal_datums,
                clips_dir=clips_dir,
                reacquire_missing=reacquire_missing_clips,
            )
        except MissingInputError as exc:
            missing_name = exc.input_name
            area_notes[area.id] = f"missing_input: {exc.input_name}"

        # Observed-year estimates are scenario-independent: compute each once.
        observed_estimates: dict[int, InundationEstimate] = {}
        # The present-day connected inundation that every projection year's
        # "newly-inundated" delta is measured against. Both observed years use
        # sea_level_component = 0, so they share the same value; we take the
        # first observed year as the canonical baseline.
        baseline_connected_km2: Optional[float] = None
        if grid is not None:
            for year in OBSERVED_YEARS:
                observed_estimates[year] = compute_estimate(
                    area,
                    grid,
                    year,
                    scenario_id=None,  # observed years carry no scenario
                    sea_level_component_m=OBSERVED_SEA_LEVEL_COMPONENT_M,
                    projection_ci_m=0.0,  # observed years have no projection CI
                )
            baseline_connected_km2 = observed_estimates[OBSERVED_YEARS[0]].value_km2

        for scen in scenario_ids:
            for year in ANALYSIS_YEARS:
                if year in OBSERVED_YEARS:
                    if grid is None:
                        est = missing_estimate(area, year, None, missing_name or "input")
                    else:
                        # Same scenario-independent record under every scenario.
                        est = observed_estimates[year]
                else:  # projection year
                    if grid is None:
                        est = missing_estimate(area, year, scen, missing_name or "input")
                    else:
                        rslr = real_rslr_m(projections, area.id, scen, year)
                        if rslr is None:
                            est = missing_estimate(
                                area, year, scen, "AR6 RSLR projection"
                            )
                        else:
                            ci = (
                                fetch_projection_ci_m(area, scen, year, projections)
                                if fetch_projection_ci
                                else 0.0
                            )
                            est = compute_estimate(
                                area,
                                grid,
                                year,
                                scen,
                                rslr,
                                projection_ci_m=ci,
                                baseline_connected_km2=baseline_connected_km2,
                            )

                estimates[area.id][scen][str(year)] = est.to_dict()
                n_records += 1
                if est.status == "ok":
                    n_ok += 1
                else:
                    n_missing += 1

            # Assemble this scenario's five-year LandAreaSeries. Each point
            # carries both the absolute value and the headline "newly-inundated
            # relative to the present-day baseline" delta (+ its uncertainty).
            points: list[SeriesPoint] = []
            series_baseline_km2: Optional[float] = None
            for year in ANALYSIS_YEARS:
                rec = estimates[area.id][scen][str(year)]
                # The baseline is the same across every point/year; capture it
                # once for the series-level "today" reference.
                if rec.get("baseline_km2") is not None:
                    series_baseline_km2 = rec["baseline_km2"]
                newly_unc_dict = rec.get("newly_inundated_uncertainty")
                points.append(
                    SeriesPoint(
                        year=year,
                        kind=year_kind(year),
                        value_km2=rec["value_km2"],
                        uncertainty=Uncertainty.from_dict(rec["uncertainty"]),
                        newly_inundated_km2=rec.get("newly_inundated_km2"),
                        newly_inundated_uncertainty=(
                            None
                            if newly_unc_dict is None
                            else Uncertainty.from_dict(newly_unc_dict)
                        ),
                    )
                )
            series[area.id][scen] = LandAreaSeries(
                area_id=area.id,
                scenario_id=scen,
                points=points,
                baseline_km2=series_baseline_km2,
            ).to_dict()

        if grid is not None and area.id not in area_notes:
            area_notes[area.id] = (
                f"ok: valid_cells={grid.n_valid_cells} "
                f"ocean_seeds={grid.n_ocean_seeds} "
                f"cell_km2={grid.cell_area_km2:.6f} mhhw={grid.mhhw_baseline_m:.3f}m"
            )
        if verbose:
            print(f"    -> {area_notes[area.id]}", flush=True)

    result = BuildResult(
        estimates=estimates,
        series=series,
        n_records=n_records,
        n_ok=n_ok,
        n_missing=n_missing,
        area_notes=area_notes,
    )

    if write:
        _write_outputs(result, data_dir)

    return result


def _write_outputs(result: BuildResult, data_dir: Path) -> tuple[Path, Path]:
    """Write ``estimates.json`` and ``series.json`` to the data directory."""
    estimates_path = data_dir / "estimates.json"
    series_path = data_dir / "series.json"
    estimates_path.write_text(
        json.dumps(result.estimates, indent=2) + "\n", encoding="utf-8"
    )
    series_path.write_text(
        json.dumps(result.series, indent=2) + "\n", encoding="utf-8"
    )
    return estimates_path, series_path


# ---------------------------------------------------------------------------
# Reporting + CLI
# ---------------------------------------------------------------------------
def _print_summary(result: BuildResult, data_dir: Path) -> None:
    """Print a human-readable build summary + representative numbers."""
    print("\n=== Offline build summary ===")
    print(f"Records produced: {result.n_records} (expected 300)")
    print(f"  status ok:            {result.n_ok}")
    print(f"  status missing_input: {result.n_missing}")

    def _line(area_id: str) -> None:
        area = result.estimates.get(area_id)
        if not area:
            return
        inter = area.get("intermediate", {})
        parts = []
        for y in ("2021", "2026", "2030", "2040", "2050"):
            rec = inter.get(y)
            if rec:
                parts.append(f"{y}={rec['value_km2']:.1f}")
        print(f"  {area_id:14s} (intermediate): " + "  ".join(parts) + " km^2")

    def _delta_line(area_id: str) -> None:
        """Print the HEADLINE newly-inundated delta across the five years."""
        area = result.estimates.get(area_id)
        if not area:
            return
        inter = area.get("intermediate", {})
        base = None
        parts = []
        for y in ("2021", "2026", "2030", "2040", "2050"):
            rec = inter.get(y)
            if rec:
                if base is None:
                    base = rec.get("baseline_km2")
                parts.append(f"{y}=+{rec.get('newly_inundated_km2', 0.0):.1f}")
        base_str = "?" if base is None else f"{base:.1f}"
        print(
            f"  {area_id:14s} (intermediate): baseline={base_str} km^2  "
            + "  ".join(parts)
            + " km^2 newly inundated"
        )

    print("\nRepresentative connected inundation (intermediate scenario):")
    for area_id in ("manila", "davao-city"):
        _line(area_id)

    print(
        "\nHEADLINE — newly-inundated land vs present-day baseline "
        "(intermediate scenario):"
    )
    for area_id in ("manila", "davao-city"):
        _delta_line(area_id)

    # connected-vs-bathtub for one area/year to illustrate the method difference
    man = result.estimates.get("manila", {}).get("intermediate", {}).get("2050")
    if man:
        print(
            f"\nManila 2050 (intermediate): connected={man['value_km2']:.1f} km^2 "
            f"vs bathtub={man['bathtub_km2']:.1f} km^2 "
            f"(range {man['uncertainty']['low_km2']:.1f}-"
            f"{man['uncertainty']['high_km2']:.1f} km^2)"
        )


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point: run the build and write the static JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute and report but do NOT write estimates.json / series.json.",
    )
    parser.add_argument(
        "--fetch-projection-ci",
        action="store_true",
        help="Attempt the optional real AR6 confidence-interval fetch (network).",
    )
    parser.add_argument(
        "--no-reacquire",
        action="store_true",
        help="Do NOT try to re-download a missing DEM clip (emit missing_input).",
    )
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level))

    print("Running the offline batch build (20 areas x 5 years x 3 scenarios) ...")
    result = build(
        reacquire_missing_clips=not args.no_reacquire,
        fetch_projection_ci=args.fetch_projection_ci,
        write=not args.dry_run,
        verbose=True,
    )
    _print_summary(result, DATA_DIR)
    if args.dry_run:
        print("\n(dry run: no files written)")
    else:
        print(f"\nWrote {DATA_DIR / 'estimates.json'} and {DATA_DIR / 'series.json'}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "SCENARIO_IDS",
    "PRIMARY_CONNECTIVITY",
    "CLIP_CACHE",
    "OBSERVED_SEA_LEVEL_COMPONENT_M",
    "MissingInputError",
    "AreaGrid",
    "cell_area_km2",
    "newly_inundated_km2",
    "load_area_grid",
    "compute_estimate",
    "missing_estimate",
    "fetch_projection_ci_m",
    "BuildResult",
    "build",
    "main",
]
