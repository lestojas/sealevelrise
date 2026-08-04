"""Real per-area MHHW tidal-datum baseline from the open EOT20 ocean-tide model.

Final "real-data" piece: replace the PROVISIONAL geoid->MHHW offset (a 0.0 m
placeholder in :mod:`coastal_estimation.dem`) with a **real, computed** Mean
Higher High Water (MHHW) value for each of the 20 coastal areas.

Plain-language overview (for a beginner)
----------------------------------------
The sea goes up and down with the tide. Over a day there are usually two high
tides; the *higher* of the two is that day's **higher high water**. If you
average that daily higher-high over many years you get **MHHW** — the average
"top of the normal high tide" line. That is the baseline water surface our
inundation model floods from, so we need a real number for it (not a
placeholder).

We get MHHW here by:

1. Downloading a free, no-sign-up global tide model — **EOT20** (Hart-Davis et
   al., 2021), published open-access on SEANOE (DOI ``10.17882/79489``,
   CC-BY-4.0). It gives, on a 1/8-degree ocean grid, the amplitude and phase of
   17 tidal constituents (M2, S2, K1, O1, ...). It is *not* a tide predictor by
   itself; we use the **pyTMD** package to turn those constituents into an
   actual tide-height time series.
2. For each area, picking a representative **open-water point**: the area center
   if it is ocean, otherwise the *nearest valid ocean grid node* (many city
   centers sit on land, which the tide model masks out — so we search outward,
   mirroring the nearest-valid-cell idea already used in
   :mod:`coastal_estimation.projections`).
3. Predicting the tide **hourly over a full ~19-year nodal cycle** (2005-2023)
   at that point, then computing **MHHW = the mean of the daily higher-high
   waters**. Because the EOT20 model's zero is **mean sea level (MSL)**, this
   MHHW is expressed as *meters above MSL*.

Vertical-datum wiring and the MSL vs geoid assumption (IMPORTANT)
----------------------------------------------------------------
The DEM (FABDEM) is referenced to the **EGM2008 geoid**. Our water level is
referenced to **MHHW**. To compare them (Req 6.5) we need the height of MHHW
above the geoid::

    MHHW_above_geoid = MHHW_above_MSL + MSL_above_geoid
                     = MHHW_above_MSL + MDT            (MDT = mean dynamic topography)

Computing MDT rigorously is out of scope, so we make a clearly-stated
**assumption: MSL == geoid, i.e. MDT == 0**. Around the Philippines the true MDT
is on the order of a few tens of centimetres, so this introduces an error of
that order in the absolute datum tie; it is documented as a known limitation and
an ``mdt_m`` term is left injectable (defaulting to 0) so a better value can be
supplied later without code changes. With MDT == 0::

    geoid_to_mhhw_offset_m  ==  MHHW_above_MSL  (+ mdt_m, default 0)

That single per-area number is:

* fed to :func:`coastal_estimation.dem.reconcile_elevation` as the
  ``geoid_to_mhhw_offset_m`` (replacing the provisional 0.0), and
* used as the ``mhhw_baseline_m`` for
  :func:`coastal_estimation.water_level.compute_year_water_level`.

Purity
------
The scientific *core* — :func:`mean_higher_high_water` — is a pure function over
a plain array, so it is fully unit-testable offline with a synthetic tide. The
model download / prediction lives in the ``compute_*`` / ``build_*`` functions,
and the values are persisted to ``data/tidal_datums.json`` and read back by the
pure :func:`load_tidal_datums` loader. pyTMD is imported lazily inside the
prediction functions so importing this module (or the loader) never requires
pyTMD or the network.

Run it with::

    python -m coastal_estimation.tidal_datum        # all 20 areas
    coastal-tidal-datums                             # console-script alias
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

from .registry import DATA_DIR, load_areas

# ---------------------------------------------------------------------------
# Model identity / provenance (recorded in tidal_datums.json + NOTICES.md)
# ---------------------------------------------------------------------------
MODEL_NAME = "EOT20"
MODEL_LONG_NAME = "EOT20 — Empirical Ocean Tide model (multi-mission satellite altimetry)"
MODEL_VERSION = "EOT20 (2021 release)"
MODEL_DOI = "10.17882/79489"
MODEL_DOI_URL = f"https://doi.org/{MODEL_DOI}"
MODEL_LICENSE = "CC-BY-4.0"
MODEL_HOST = "SEANOE (SEA scieNtific Open data Edition)"
MODEL_REFERENCE = (
    "Hart-Davis, M. G., Piccioni, G., Dettmering, D., Schwatke, C., Passaro, M., "
    "Seitz, F. (2021). EOT20: a global ocean tide model from multi-mission "
    "satellite altimetry. Earth System Science Data, 13, 3869-3884. "
    "doi:10.5194/essd-13-3869-2021. Data: SEANOE, doi:10.17882/79489 (CC-BY-4.0)."
)
# The tide predictor library.
PREDICTOR_NAME = "pyTMD"
# EOT20 constituent amplitudes/phases live on a regular 1/8-degree global grid.
GRID_RESOLUTION_DEG = 0.125
# The EOT20 tidal-height zero is mean sea level (MSL).
MODEL_ZERO_DATUM = "mean sea level (MSL)"

# The tidal-datum epoch we average over: a full ~19-year lunar nodal cycle
# (18.6 yr) so the MHHW is representative of the long-term average high tide.
PERIOD_START_YEAR = 2005
PERIOD_YEARS = 19  # 2005-01-01 .. 2023-12-31 inclusive
PERIOD_LABEL = f"{PERIOD_START_YEAR}-{PERIOD_START_YEAR + PERIOD_YEARS - 1} (19-year nodal cycle, hourly)"
PREDICTION_STEP_HOURS = 1.0

# Mean dynamic topography assumption: MSL == geoid  =>  MDT == 0 m.
DEFAULT_MDT_M = 0.0

# Plausibility band for a Philippine MHHW-above-MSL (used only for reporting /
# the integration test's sanity assertion; NOT used to alter any value).
PLAUSIBLE_MHHW_MIN_M = 0.15
PLAUSIBLE_MHHW_MAX_M = 1.6

# How far (in whole grid nodes) we will search outward from an area center for a
# valid ocean node before giving up. 0.125 deg ~ 14 km, so 60 nodes ~ 800 km,
# far more than any Philippine area needs.
_MAX_NODE_SEARCH_RADIUS = 60

# Cache directory holding the downloaded EOT20 grids (gitignored). Regenerate by
# re-downloading from the SEANOE DOI above; never commit the ~2 GB of grids.
_REPO_ROOT = Path(__file__).resolve().parents[3]
TIDE_CACHE_DIR = _REPO_ROOT / "estimation" / "tide_cache"

# pyTMD reference epoch for delta_time (seconds since this instant).
_PYTMD_EPOCH = (2000, 1, 1, 0, 0, 0)
_EPOCH_DT = datetime.datetime(*_PYTMD_EPOCH)


class TideModelUnavailable(RuntimeError):
    """Raised when pyTMD or the EOT20 grids are not available locally."""


# ---------------------------------------------------------------------------
# Small geometry helper (kept local so this module has no heavy imports)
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


# ===========================================================================
# PURE CORE: MHHW from an hourly (or finer) tide-height series
# ===========================================================================
def _high_water_indices(heights_m: np.ndarray) -> np.ndarray:
    """Indices of the high-water peaks (local maxima) in a height series.

    A sample ``i`` is a high water when it is at least as high as its left
    neighbour and strictly higher than its right neighbour. The ``>=`` / ``>``
    pairing means a flat-topped peak is counted exactly once (at its right
    edge), so we never double-count a plateau. The first and last samples are
    never treated as peaks (they have no neighbour on one side).
    """
    h = np.asarray(heights_m, dtype=float)
    if h.size < 3:
        return np.empty(0, dtype=int)
    left = h[1:-1] >= h[:-2]
    right = h[1:-1] > h[2:]
    return np.nonzero(left & right)[0] + 1


def mean_higher_high_water(
    heights_m,
    times_hours,
) -> float:
    """Compute **MHHW = mean of the daily higher-high waters** (a pure function).

    Parameters
    ----------
    heights_m:
        1-D sequence of tide heights (meters) sampled through time, relative to
        the model's zero (mean sea level for EOT20). NaNs are ignored.
    times_hours:
        1-D sequence, same length as ``heights_m``, giving each sample's time in
        **hours from an arbitrary but fixed origin**. Days are grouped as
        ``floor(time_hours / 24)`` (successive 24-hour civil days from the
        origin).

    Method
    ------
    1. Find every **high water** (local maximum) in the series.
    2. Assign each high water to a day via ``floor(time_hours / 24)``.
    3. For each day, the **higher high water** is the largest high-water peak in
       that day.
    4. **MHHW** is the mean of those daily higher-high waters over all days that
       contain at least one high water.

    Returns
    -------
    float
        MHHW in the same units/datum as ``heights_m`` (meters above MSL for
        EOT20).

    Raises
    ------
    ValueError
        If the inputs have mismatched lengths or contain no detectable high
        water (so we never fabricate a datum from an empty series).
    """
    h = np.asarray(heights_m, dtype=float)
    t = np.asarray(times_hours, dtype=float)
    if h.shape != t.shape:
        raise ValueError(
            f"heights_m and times_hours must have the same shape; "
            f"got {h.shape} and {t.shape}"
        )
    if h.size == 0:
        raise ValueError("empty height series: cannot compute MHHW")

    peak_idx = _high_water_indices(h)
    # Drop any peak whose height is NaN (masked/no-data sample).
    peak_idx = peak_idx[np.isfinite(h[peak_idx])]
    if peak_idx.size == 0:
        raise ValueError("no high-water peaks detected: cannot compute MHHW")

    day = np.floor(t[peak_idx] / 24.0).astype(np.int64)
    peak_h = h[peak_idx]

    # For each day, keep the maximum peak (the higher high water). We do this
    # with a group-by-max over the (sorted) day labels.
    order = np.argsort(day, kind="stable")
    day_sorted = day[order]
    peak_sorted = peak_h[order]
    # Boundaries where the day label changes.
    boundaries = np.nonzero(np.diff(day_sorted))[0] + 1
    groups = np.split(peak_sorted, boundaries)
    daily_higher_high = np.array([g.max() for g in groups], dtype=float)

    return float(daily_higher_high.mean())


# ===========================================================================
# MODEL INTERACTION (pyTMD + EOT20 grids) — imported lazily, not offline-safe
# ===========================================================================
@dataclass
class TideGrid:
    """The EOT20 grid coordinates + an ocean-validity mask (for node search).

    ``lon`` is stored in the model's native 0..360 convention; ``valid[iy, ix]``
    is ``True`` where the model has real ocean data at node (``lat[iy]``,
    ``lon[ix]``).
    """

    lat: np.ndarray
    lon: np.ndarray  # 0..360
    valid: np.ndarray  # boolean, shape (len(lat), len(lon))


def _require_pytmd():
    """Import pyTMD lazily, raising a clear error if it (or the grids) is absent."""
    try:
        import pyTMD.compute  # noqa: F401
        import pyTMD.io  # noqa: F401
    except Exception as exc:  # pragma: no cover - environment dependent
        raise TideModelUnavailable(
            "pyTMD is not installed. Install the tidal-datum extra: "
            "`pip install pyTMD h5py netCDF4 dask`."
        ) from exc
    return __import__("pyTMD", fromlist=["compute", "io"])


def load_tide_grid(cache_dir: Optional[Path] = None) -> TideGrid:
    """Open the EOT20 grids and build an ocean-validity mask (needs pyTMD)."""
    directory = Path(cache_dir or TIDE_CACHE_DIR)
    if not directory.exists():
        raise TideModelUnavailable(
            f"EOT20 tide-model cache not found at {directory}. Download the "
            f"grids from {MODEL_DOI_URL} into that directory (ocean_tides/*.nc)."
        )
    pyTMD = _require_pytmd()
    from pyTMD.io.model import model as TideModel

    m = TideModel(str(directory)).from_database(MODEL_NAME)
    ds = m.open_dataset(group="z")
    lat = np.asarray(ds["y"].values, dtype=float)
    lon = np.asarray(ds["x"].values, dtype=float)
    # A node is valid ocean where a major constituent has a finite, non-zero
    # complex value. M2 is present everywhere the model has ocean data.
    m2 = np.asarray(ds["m2"].values)
    valid = np.isfinite(m2.real) & np.isfinite(m2.imag) & ~((m2.real == 0) & (m2.imag == 0))
    return TideGrid(lat=lat, lon=lon, valid=valid)


@dataclass
class SamplePoint:
    """The open-water grid node chosen to represent an area."""

    lat: float
    lon: float  # normalized to -180..180 for reporting
    distance_km: float


def _to_180(lon: float) -> float:
    """Normalize a 0..360 longitude to the -180..180 convention for reporting."""
    return lon - 360.0 if lon > 180.0 else lon


def nearest_valid_node(
    center_lat: float,
    center_lon: float,
    grid: TideGrid,
    *,
    max_radius: int = _MAX_NODE_SEARCH_RADIUS,
) -> Optional[SamplePoint]:
    """Find the nearest EOT20 ocean node to an area center.

    Many area centers sit on land (masked out by the tide model). We start at
    the grid node closest to the center and search outward in growing square
    "rings"; within the first ring that contains any valid ocean node we pick
    the one with the smallest great-circle distance to the center. Returns
    ``None`` if no valid node is found within ``max_radius`` nodes.
    """
    # Center longitude in the model's 0..360 convention.
    center_lon360 = center_lon % 360.0
    iy0 = int(np.argmin(np.abs(grid.lat - center_lat)))
    ix0 = int(np.argmin(np.abs(grid.lon - center_lon360)))
    nlat, nlon = grid.valid.shape

    for r in range(0, max_radius + 1):
        best: Optional[SamplePoint] = None
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                # Only the outer border of the r-by-r square is new this ring.
                if max(abs(dy), abs(dx)) != r:
                    continue
                jy, jx = iy0 + dy, ix0 + dx
                if not (0 <= jy < nlat and 0 <= jx < nlon):
                    continue
                if not grid.valid[jy, jx]:
                    continue
                node_lat = float(grid.lat[jy])
                node_lon = float(grid.lon[jx])
                dist = haversine_km(center_lat, center_lon, node_lat, _to_180(node_lon))
                if best is None or dist < best.distance_km:
                    best = SamplePoint(lat=node_lat, lon=node_lon, distance_km=dist)
        if best is not None:
            return best
    return None


def _delta_time_and_hours(
    start_year: int, years: int, step_hours: float
) -> tuple[np.ndarray, np.ndarray]:
    """Build (delta_time_seconds_since_epoch, hours_from_start) arrays."""
    base_seconds = (datetime.datetime(start_year, 1, 1) - _EPOCH_DT).total_seconds()
    # 365.25 days/yr keeps the window an integer number of nodal years long.
    hours = np.arange(0.0, 24.0 * 365.25 * years, step_hours)
    delta_time = base_seconds + hours * 3600.0
    return delta_time, hours


def predict_hourly_tide(
    node_lat: float,
    node_lon: float,
    *,
    cache_dir: Optional[Path] = None,
    start_year: int = PERIOD_START_YEAR,
    years: int = PERIOD_YEARS,
    step_hours: float = PREDICTION_STEP_HOURS,
) -> tuple[np.ndarray, np.ndarray]:
    """Predict the EOT20 tide (meters above MSL) at one ocean node.

    Returns ``(heights_m, hours_from_start)``. ``node_lon`` may be in either the
    0..360 or -180..180 convention. Uses ``method='nearest'`` so the prediction
    uses exactly the harmonic constants of the chosen valid node (no bilinear
    blending with masked neighbours). Requires pyTMD + the EOT20 grids.
    """
    pyTMD = _require_pytmd()
    directory = str(Path(cache_dir or TIDE_CACHE_DIR))
    delta_time, hours = _delta_time_and_hours(start_year, years, step_hours)
    x = np.array([float(node_lon)])
    y = np.array([float(node_lat)])
    tide = pyTMD.compute.tide_elevations(
        x,
        y,
        delta_time,
        directory=directory,
        model=MODEL_NAME,
        epoch=_PYTMD_EPOCH,
        type="time series",
        method="nearest",
        extrapolate=False,
    )
    heights = np.ravel(np.asarray(getattr(tide, "values", tide), dtype=float))
    return heights, hours


# ===========================================================================
# Per-area computation -> tidal_datums.json
# ===========================================================================
@dataclass
class AreaTidalDatum:
    """Everything computed for one area (for reporting + JSON emission)."""

    area_id: str
    mhhw_above_msl_m: Optional[float]
    sample_point: Optional[SamplePoint]
    n_days: int = 0
    note: str = ""


def compute_area_datum(
    area,
    grid: TideGrid,
    *,
    cache_dir: Optional[Path] = None,
    prediction_cache: Optional[dict] = None,
    start_year: int = PERIOD_START_YEAR,
    years: int = PERIOD_YEARS,
) -> AreaTidalDatum:
    """Compute the real MHHW-above-MSL for one area.

    Picks the nearest valid ocean node to the area center, predicts the hourly
    tide over the period, and computes MHHW. ``prediction_cache`` (a dict keyed
    by rounded node coordinate) lets nearby proxy areas that map to the *same*
    node reuse an already-computed series instead of recomputing it.
    """
    point = nearest_valid_node(area.center.lat, area.center.lon, grid)
    if point is None:
        return AreaTidalDatum(
            area_id=area.id,
            mhhw_above_msl_m=None,
            sample_point=None,
            note=(
                "No valid EOT20 ocean node found within "
                f"{_MAX_NODE_SEARCH_RADIUS} grid nodes of the area center."
            ),
        )

    key = (round(point.lat, 4), round(point.lon, 4))
    if prediction_cache is not None and key in prediction_cache:
        heights, hours = prediction_cache[key]
    else:
        heights, hours = predict_hourly_tide(
            point.lat, point.lon, cache_dir=cache_dir, start_year=start_year, years=years
        )
        if prediction_cache is not None:
            prediction_cache[key] = (heights, hours)

    finite = np.isfinite(heights)
    if not finite.any():
        return AreaTidalDatum(
            area_id=area.id,
            mhhw_above_msl_m=None,
            sample_point=point,
            note="Tide prediction returned all no-data at the sampled node.",
        )

    mhhw = mean_higher_high_water(heights, hours)
    # Count the number of days that contributed a higher-high (for provenance).
    peak_idx = _high_water_indices(heights)
    peak_idx = peak_idx[np.isfinite(heights[peak_idx])]
    n_days = int(np.unique(np.floor(hours[peak_idx] / 24.0)).size)

    note = ""
    if not (PLAUSIBLE_MHHW_MIN_M <= mhhw <= PLAUSIBLE_MHHW_MAX_M):
        note = (
            f"MHHW {mhhw:.3f} m is outside the typical Philippine band "
            f"[{PLAUSIBLE_MHHW_MIN_M}, {PLAUSIBLE_MHHW_MAX_M}] m; kept as computed."
        )
    return AreaTidalDatum(
        area_id=area.id,
        mhhw_above_msl_m=round(mhhw, 4),
        sample_point=point,
        n_days=n_days,
        note=note,
    )


def build_tidal_datums(
    *,
    cache_dir: Optional[Path] = None,
    mdt_m: float = DEFAULT_MDT_M,
    verbose: bool = False,
) -> dict[str, AreaTidalDatum]:
    """Compute the real MHHW for every area; return ``area_id -> AreaTidalDatum``."""
    grid = load_tide_grid(cache_dir)
    areas = load_areas()
    prediction_cache: dict = {}
    results: dict[str, AreaTidalDatum] = {}
    for area in areas:
        if verbose:
            print(f"  computing {area.id} ...", flush=True)
        datum = compute_area_datum(
            area, grid, cache_dir=cache_dir, prediction_cache=prediction_cache
        )
        results[area.id] = datum
        if verbose:
            if datum.mhhw_above_msl_m is None:
                print(f"    -> NO DATA ({datum.note})", flush=True)
            else:
                p = datum.sample_point
                print(
                    f"    -> MHHW={datum.mhhw_above_msl_m * 100:.1f} cm  "
                    f"node=({p.lat:.3f},{_to_180(p.lon):.3f}) "
                    f"dist={p.distance_km:.0f} km",
                    flush=True,
                )
    return results


# ---------------------------------------------------------------------------
# JSON emission
# ---------------------------------------------------------------------------
def _meta(mdt_m: float) -> dict:
    """The top-level provenance block written into tidal_datums.json."""
    return {
        "model": MODEL_NAME,
        "model_long_name": MODEL_LONG_NAME,
        "model_version": MODEL_VERSION,
        "doi": MODEL_DOI,
        "doi_url": MODEL_DOI_URL,
        "license": MODEL_LICENSE,
        "host": MODEL_HOST,
        "reference": MODEL_REFERENCE,
        "predictor": PREDICTOR_NAME,
        "grid_resolution_deg": GRID_RESOLUTION_DEG,
        "model_zero_datum": MODEL_ZERO_DATUM,
        "period": PERIOD_LABEL,
        "prediction_step_hours": PREDICTION_STEP_HOURS,
        "method": (
            "MHHW = mean of the daily higher-high waters, computed from an "
            "hourly EOT20 tide-height prediction at the nearest valid ocean "
            "node to each area center."
        ),
        "value_meaning": (
            "mhhw_above_msl_m is MHHW expressed in meters above the EOT20 zero "
            "(mean sea level, MSL). geoid_to_mhhw_offset_m = mhhw_above_msl_m + "
            "mdt_assumption_m is the height of MHHW above the EGM2008 geoid used "
            "to reconcile FABDEM elevations to the water-level (MHHW) datum."
        ),
        "mdt_assumption_m": mdt_m,
        "mdt_assumption_note": (
            "Mean dynamic topography (MSL above the geoid) is approximated as "
            f"{mdt_m} m (assumption: MSL == geoid). The true MDT near the "
            "Philippines is on the order of a few tens of cm, so the absolute "
            "geoid<->MHHW tie carries an error of that order. Injectable via "
            "--mdt to supply a better value without code changes."
        ),
    }


def to_json_payload(
    results: dict[str, AreaTidalDatum], *, mdt_m: float = DEFAULT_MDT_M
) -> dict:
    """Assemble the tidal_datums.json structure (``_meta`` + per-area records).

    Per-area record::

        "<area_id>": {
          "mhhw_above_msl_m": <float>,
          "geoid_to_mhhw_offset_m": <mhhw_above_msl_m + mdt_assumption_m>,
          "mdt_assumption_m": <float>,
          "model": "EOT20", "model_version": ..., "doi": ..., "period": ...,
          "sample_point": {"lat": .., "lon": ..}, "distance_km": ..,
          "n_days": <int>, "note": <str>
        }
    """
    payload: dict = {"_meta": _meta(mdt_m)}
    for area_id, r in results.items():
        if r.mhhw_above_msl_m is None or r.sample_point is None:
            payload[area_id] = {
                "mhhw_above_msl_m": None,
                "geoid_to_mhhw_offset_m": None,
                "mdt_assumption_m": mdt_m,
                "model": MODEL_NAME,
                "model_version": MODEL_VERSION,
                "doi": MODEL_DOI,
                "period": PERIOD_LABEL,
                "sample_point": None,
                "distance_km": None,
                "n_days": r.n_days,
                "note": r.note or "No datum computed for this area.",
            }
            continue
        p = r.sample_point
        payload[area_id] = {
            "mhhw_above_msl_m": r.mhhw_above_msl_m,
            "geoid_to_mhhw_offset_m": round(r.mhhw_above_msl_m + mdt_m, 4),
            "mdt_assumption_m": mdt_m,
            "model": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "doi": MODEL_DOI,
            "period": PERIOD_LABEL,
            "sample_point": {"lat": round(p.lat, 4), "lon": round(_to_180(p.lon), 4)},
            "distance_km": round(p.distance_km, 1),
            "n_days": r.n_days,
            "note": r.note,
        }
    return payload


def write_tidal_datums(
    results: dict[str, AreaTidalDatum],
    *,
    out_path: Optional[Path] = None,
    mdt_m: float = DEFAULT_MDT_M,
) -> Path:
    """Write ``data/tidal_datums.json`` from the computed results."""
    path = out_path or (DATA_DIR / "tidal_datums.json")
    payload = to_json_payload(results, mdt_m=mdt_m)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


# ===========================================================================
# PURE LOADER + WIRING HELPERS (no pyTMD / no network)
# ===========================================================================
def load_tidal_datums(data_dir: Optional[Path] = None) -> dict:
    """Load ``tidal_datums.json`` into a plain dict (``_meta`` retained).

    Pure/offline: only reads the JSON file the build produced.
    """
    directory = data_dir or DATA_DIR
    path = directory / "tidal_datums.json"
    if not path.exists():
        raise FileNotFoundError(
            f"tidal_datums.json not found at {path}. Run "
            "`python -m coastal_estimation.tidal_datum` to generate it."
        )
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def mhhw_above_msl_m(datums: dict, area_id: str) -> Optional[float]:
    """Return the real MHHW-above-MSL (m) for an area, or ``None`` if missing."""
    rec = datums.get(area_id)
    if not isinstance(rec, dict):
        return None
    value = rec.get("mhhw_above_msl_m")
    return None if value is None else float(value)


def geoid_to_mhhw_offset_m(
    datums: dict, area_id: str, *, mdt_m: Optional[float] = None
) -> Optional[float]:
    """Return the per-area geoid->MHHW offset (m): MHHW-above-MSL + MDT.

    This is the single number fed to
    :func:`coastal_estimation.dem.reconcile_elevation` (replacing the
    provisional 0.0) and used as the MHHW baseline for the water-level model.
    If ``mdt_m`` is given it overrides the stored assumption (default 0.0);
    otherwise the value recorded in the file (or 0.0) is used. Returns ``None``
    when the area has no computed datum.
    """
    base = mhhw_above_msl_m(datums, area_id)
    if base is None:
        return None
    if mdt_m is None:
        rec = datums.get(area_id, {})
        mdt_m = float(rec.get("mdt_assumption_m", DEFAULT_MDT_M))
    return round(base + float(mdt_m), 4)


# Alias: for the water-level model, the MHHW baseline (height of MHHW in the
# common/geoid datum) is exactly the geoid->MHHW offset.
def mhhw_baseline_m(
    datums: dict, area_id: str, *, mdt_m: Optional[float] = None
) -> Optional[float]:
    """Return the MHHW baseline (m) for ``compute_year_water_level``.

    Identical to :func:`geoid_to_mhhw_offset_m`: the MHHW baseline expressed in
    the common (geoid) datum is the height of MHHW above the geoid.
    """
    return geoid_to_mhhw_offset_m(datums, area_id, mdt_m=mdt_m)


# ---------------------------------------------------------------------------
# Reporting + CLI
# ---------------------------------------------------------------------------
def _print_summary(results: dict[str, AreaTidalDatum]) -> None:
    have = [r for r in results.values() if r.mhhw_above_msl_m is not None]
    missing = [r for r in results.values() if r.mhhw_above_msl_m is None]
    print("\n=== EOT20 MHHW tidal-datum summary ===")
    print(f"Areas with a real MHHW: {len(have)} / {len(results)}")
    if missing:
        print(f"Areas with NO datum ({len(missing)}):")
        for r in missing:
            print(f"  - {r.area_id}: {r.note}")
    for area_id in ("manila", "davao-city", "cebu-city"):
        r = results.get(area_id)
        if r is None or r.mhhw_above_msl_m is None:
            continue
        p = r.sample_point
        print(
            f"  {area_id:16s} MHHW-above-MSL = {r.mhhw_above_msl_m * 100:6.1f} cm  "
            f"(node {p.lat:.3f},{_to_180(p.lon):.3f}; {p.distance_km:.0f} km)"
        )


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point: compute all areas and write ``data/tidal_datums.json``."""
    parser = argparse.ArgumentParser(description="Compute real MHHW tidal datums (EOT20).")
    parser.add_argument(
        "--mdt",
        type=float,
        default=DEFAULT_MDT_M,
        help="Mean dynamic topography (MSL above geoid) in meters (default 0.0).",
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="Output path (default: data/tidal_datums.json)."
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=None, help="EOT20 grid cache dir override."
    )
    args = parser.parse_args(argv)

    print(f"Computing real MHHW from {MODEL_NAME} over {PERIOD_LABEL} ...")
    results = build_tidal_datums(cache_dir=args.cache_dir, mdt_m=args.mdt, verbose=True)
    out = write_tidal_datums(results, out_path=args.out, mdt_m=args.mdt)
    _print_summary(results)
    print(f"\nWrote {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    # provenance constants
    "MODEL_NAME",
    "MODEL_VERSION",
    "MODEL_DOI",
    "MODEL_LICENSE",
    "MODEL_REFERENCE",
    "GRID_RESOLUTION_DEG",
    "PERIOD_LABEL",
    "DEFAULT_MDT_M",
    "TIDE_CACHE_DIR",
    "TideModelUnavailable",
    # pure core
    "mean_higher_high_water",
    "haversine_km",
    # model interaction
    "TideGrid",
    "SamplePoint",
    "load_tide_grid",
    "nearest_valid_node",
    "predict_hourly_tide",
    "AreaTidalDatum",
    "compute_area_datum",
    "build_tidal_datums",
    # json
    "to_json_payload",
    "write_tidal_datums",
    # pure loader + wiring
    "load_tidal_datums",
    "mhhw_above_msl_m",
    "geoid_to_mhhw_offset_m",
    "mhhw_baseline_m",
]
