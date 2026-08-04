"""UHSLC ERDDAP fetcher (+ PSMSL cross-reference) with on-disk caching.

Task 10.1. This module is the "data acquisition" half of the observed
sea-level pipeline. It talks to two free, open sea-level services and turns
their raw responses into the two numbers the pure :func:`observed_change`
function (Task 7) needs: the relative sea level at the start and end of the
Reference_Period (2021 and 2026).

Why this exists
---------------
The tide gauges we care about are published by the **University of Hawaii Sea
Level Center (UHSLC)** through an open ERDDAP web service. ERDDAP lets us ask
for a single station's daily "relative sea level" (in millimeters) over a date
range as a plain CSV file, with no API key. We fetch each station **once**,
cache the raw CSV to disk, and reuse it (the same Davao gauge, for example,
serves seven Davao-region areas as a regional proxy).

We use the **fast-delivery daily** dataset (``global_daily_fast``) because it is
the only UHSLC product that reaches recent years (through mid-2026); the
research-quality dataset stops earlier. Fast-delivery data has had a level-1
quality check, which is adequate for a recent-trend summary.

Turning daily values into a yearly level
----------------------------------------
The raw daily value is *relative* sea level referenced to the gauge's own datum
and it still contains the full seasonal cycle (sea level in the Philippines is
typically higher late in the year). If we naively compared, say, July-2021 to
May-2026 we would be measuring the seasons, not the trend. Two gauges also may
not cover the same calendar months in each year.

To compare fairly we compute a **deseasonalized annual mean**:

1. Average the daily values within each calendar month -> a monthly mean.
2. Build a "climatology": the average value for each calendar month across all
   the years we downloaded (2021-2026).
3. Subtract the climatology from each monthly mean to get a monthly *anomaly*
   (how far that month sat above/below its normal seasonal level).
4. A year's level = the average anomaly over the months available in that year,
   added back onto the overall climatology mean so the number stays in the
   original millimeter datum and is human-readable.

Because step 3 removes the seasonal shape, the 2021 and 2026 levels are
comparable even when the two years cover different months.

Everything here degrades gracefully: network/HTTP problems raise a clear
:class:`ObservedFetchError`, and stations without enough data yield ``None``
levels (which the pipeline records as ``status: "unavailable"``).
"""

from __future__ import annotations

import datetime as _dt
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import requests

# ---------------------------------------------------------------------------
# Service endpoints and cache location
# ---------------------------------------------------------------------------
# UHSLC fast-delivery *daily* tide-gauge data, served as CSV by ERDDAP.
UHSLC_ERDDAP_CSV = (
    "https://uhslc.soest.hawaii.edu/erddap/tabledap/global_daily_fast.csv"
)

# PSMSL's full station catalogue (semicolon-delimited text), used only as a
# light "does a long-record gauge exist near here?" sanity check (Req 8.4).
PSMSL_FILELIST_URL = "https://psmsl.org/data/obtaining/rlr.annual.data/filelist.txt"

# The fixed Reference_Period endpoints (Req 8.1).
REFERENCE_START_YEAR = 2021
REFERENCE_END_YEAR = 2026

# The cache directory lives under estimation/cache/ (already gitignored). Raw
# API responses are written here so the build is reproducible offline.
# observed_fetch.py is at <repo>/estimation/src/coastal_estimation/observed_fetch.py
_REPO_ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = _REPO_ROOT / "estimation" / "cache"
UHSLC_CACHE_DIR = CACHE_DIR / "uhslc"
PSMSL_CACHE_DIR = CACHE_DIR / "psmsl"

# How many daily observations a calendar month needs before we trust its mean.
_MIN_DAYS_PER_MONTH = 15
# How many monthly anomalies an endpoint year needs before we trust its level.
_MIN_MONTHS_PER_YEAR = 3
# Network timeout (seconds) for a single request.
_HTTP_TIMEOUT_S = 60
# A polite identifier so the data providers can see who is calling.
_USER_AGENT = "coastal-sealevel-map/0.1 (research; UHSLC+PSMSL fetch)"


class ObservedFetchError(RuntimeError):
    """Raised when a station's data cannot be retrieved or parsed."""


# ---------------------------------------------------------------------------
# Result records
# ---------------------------------------------------------------------------
@dataclass
class StationLevels:
    """Deseasonalized endpoint levels for one station.

    ``level_start_mm`` / ``level_end_mm`` are the 2021 and 2026 relative sea
    levels (mm) ready to hand to :func:`observed_change`. They are ``None`` when
    the station lacks enough data at that endpoint.
    """

    uhslc_id: int
    station_name: str
    level_start_mm: Optional[float]
    level_end_mm: Optional[float]
    n_days_total: int
    months_start: list[int] = field(default_factory=list)
    months_end: list[int] = field(default_factory=list)
    note: str = ""

    @property
    def has_both_endpoints(self) -> bool:
        return self.level_start_mm is not None and self.level_end_mm is not None


@dataclass
class PsmslMatch:
    """A nearby PSMSL station found during the cross-reference sanity check."""

    psmsl_id: int
    name: str
    lat: float
    lon: float
    distance_km: float


# ---------------------------------------------------------------------------
# Low-level HTTP + cache helpers
# ---------------------------------------------------------------------------
def _ensure_dir(path: Path) -> None:
    """Create a directory (and parents) if it does not already exist."""
    path.mkdir(parents=True, exist_ok=True)


def _http_get_text(url: str, *, session: Optional[requests.Session] = None) -> str:
    """GET a URL and return its text body, with clear error messages.

    Any network problem or non-200 status is turned into an
    :class:`ObservedFetchError` so callers get a readable message instead of a
    raw traceback.
    """
    getter = session or requests
    try:
        resp = getter.get(
            url, timeout=_HTTP_TIMEOUT_S, headers={"User-Agent": _USER_AGENT}
        )
    except requests.RequestException as exc:  # DNS, connection, timeout, ...
        raise ObservedFetchError(f"Network error requesting {url}: {exc}") from exc
    if resp.status_code != 200:
        raise ObservedFetchError(
            f"Unexpected HTTP {resp.status_code} from {url}: "
            f"{resp.text[:200]!r}"
        )
    return resp.text


def _erddap_url(uhslc_id: int, start_year: int, end_year: int) -> str:
    """Build the ERDDAP CSV query URL for one station over a year range.

    We ask only for the two columns we need (``time`` and ``sea_level``) and
    constrain the station id and time range. The comparison operators are
    percent-encoded (``%3E=`` for ``>=``, ``%3C=`` for ``<=``) as ERDDAP expects.
    """
    start = f"{start_year}-01-01T00:00:00Z"
    # Include the whole end year (ERDDAP simply returns what exists).
    end = f"{end_year}-12-31T23:59:59Z"
    query = (
        f"time,sea_level"
        f"&uhslc_id={uhslc_id}"
        f"&time%3E={start}"
        f"&time%3C={end}"
    )
    return f"{UHSLC_ERDDAP_CSV}?{query}"


def fetch_station_csv(
    uhslc_id: int,
    *,
    start_year: int = REFERENCE_START_YEAR,
    end_year: int = REFERENCE_END_YEAR,
    use_cache: bool = True,
    session: Optional[requests.Session] = None,
) -> str:
    """Fetch (or load from cache) the raw daily CSV for one UHSLC station.

    The raw CSV is written to ``estimation/cache/uhslc/`` so repeated builds and
    the several areas that share a gauge do not re-download it.
    """
    _ensure_dir(UHSLC_CACHE_DIR)
    cache_path = UHSLC_CACHE_DIR / f"daily_fast_{uhslc_id}_{start_year}_{end_year}.csv"

    if use_cache and cache_path.exists():
        return cache_path.read_text(encoding="utf-8")

    url = _erddap_url(uhslc_id, start_year, end_year)
    text = _http_get_text(url, session=session)
    # Persist the raw response exactly as received (reproducibility).
    cache_path.write_text(text, encoding="utf-8")
    return text


# ---------------------------------------------------------------------------
# Parsing + deseasonalized level computation
# ---------------------------------------------------------------------------
def parse_daily_csv(text: str) -> list[tuple[_dt.date, float]]:
    """Parse an ERDDAP daily CSV into a list of ``(date, sea_level_mm)``.

    The first two lines are ERDDAP headers (column names, then units). Missing
    values arrive as ``NaN`` (or the fill value ``-32767``) and are dropped.
    """
    records: list[tuple[_dt.date, float]] = []
    lines = text.strip().splitlines()
    for line in lines[2:]:  # skip the two header rows
        parts = line.split(",")
        if len(parts) < 2:
            continue
        time_str, value_str = parts[0].strip(), parts[1].strip()
        if not value_str or value_str.upper() == "NAN":
            continue
        try:
            value = float(value_str)
        except ValueError:
            continue
        if value == -32767:  # ERDDAP integer fill value
            continue
        try:
            date = _dt.date.fromisoformat(time_str[:10])
        except ValueError:
            continue
        records.append((date, value))
    return records


def _monthly_means(
    records: list[tuple[_dt.date, float]]
) -> dict[tuple[int, int], float]:
    """Average daily values within each ``(year, month)`` that has enough days."""
    buckets: dict[tuple[int, int], list[float]] = {}
    for date, value in records:
        buckets.setdefault((date.year, date.month), []).append(value)
    monthly: dict[tuple[int, int], float] = {}
    for key, values in buckets.items():
        if len(values) >= _MIN_DAYS_PER_MONTH:
            monthly[key] = sum(values) / len(values)
    return monthly


def deseasonalized_levels(
    records: list[tuple[_dt.date, float]],
    *,
    start_year: int = REFERENCE_START_YEAR,
    end_year: int = REFERENCE_END_YEAR,
) -> tuple[Optional[float], Optional[float], list[int], list[int], str]:
    """Compute the deseasonalized 2021 and 2026 levels (see module docstring).

    Returns ``(level_start, level_end, months_start, months_end, note)``. A
    level is ``None`` when that endpoint year has fewer than
    ``_MIN_MONTHS_PER_YEAR`` usable months.
    """
    monthly = _monthly_means(records)
    if not monthly:
        return None, None, [], [], "no months with enough daily observations"

    # Climatology: average value for each calendar month across all years.
    per_month: dict[int, list[float]] = {}
    for (year, month), mean in monthly.items():
        per_month.setdefault(month, []).append(mean)
    climatology = {m: sum(v) / len(v) for m, v in per_month.items()}
    climatology_mean = sum(climatology.values()) / len(climatology)

    def year_level(year: int) -> tuple[Optional[float], list[int]]:
        # Average the monthly anomalies (value minus that month's climatology)
        # for the given year, then re-add the climatology mean so the result is
        # a readable millimeter level rather than a raw anomaly.
        anomalies: list[float] = []
        months: list[int] = []
        for month in range(1, 13):
            mean = monthly.get((year, month))
            if mean is None:
                continue
            anomalies.append(mean - climatology[month])
            months.append(month)
        if len(anomalies) < _MIN_MONTHS_PER_YEAR:
            return None, months
        return sum(anomalies) / len(anomalies) + climatology_mean, months

    level_start, months_start = year_level(start_year)
    level_end, months_end = year_level(end_year)

    notes: list[str] = []
    if level_start is None:
        notes.append(f"{start_year} has too few usable months")
    if level_end is None:
        notes.append(f"{end_year} has too few usable months")
    return level_start, level_end, months_start, months_end, "; ".join(notes)


def fetch_station_levels(
    uhslc_id: int,
    station_name: str,
    *,
    start_year: int = REFERENCE_START_YEAR,
    end_year: int = REFERENCE_END_YEAR,
    use_cache: bool = True,
    session: Optional[requests.Session] = None,
) -> StationLevels:
    """Fetch, parse, and reduce one station to its two endpoint levels."""
    text = fetch_station_csv(
        uhslc_id,
        start_year=start_year,
        end_year=end_year,
        use_cache=use_cache,
        session=session,
    )
    records = parse_daily_csv(text)
    level_start, level_end, months_start, months_end, note = deseasonalized_levels(
        records, start_year=start_year, end_year=end_year
    )
    return StationLevels(
        uhslc_id=uhslc_id,
        station_name=station_name,
        level_start_mm=level_start,
        level_end_mm=level_end,
        n_days_total=len(records),
        months_start=months_start,
        months_end=months_end,
        note=note,
    )


# ---------------------------------------------------------------------------
# PSMSL cross-reference (sanity check only)
# ---------------------------------------------------------------------------
def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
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


def fetch_psmsl_catalog(
    *, use_cache: bool = True, session: Optional[requests.Session] = None
) -> list[dict]:
    """Fetch (or load from cache) the PSMSL station catalogue.

    Each entry is ``{"id", "lat", "lon", "name"}``. The catalogue is a
    semicolon-delimited text file: ``id; lat; lon; name; coastline; code; flag``.
    """
    _ensure_dir(PSMSL_CACHE_DIR)
    cache_path = PSMSL_CACHE_DIR / "rlr_annual_filelist.txt"

    if use_cache and cache_path.exists():
        text = cache_path.read_text(encoding="utf-8")
    else:
        text = _http_get_text(PSMSL_FILELIST_URL, session=session)
        cache_path.write_text(text, encoding="utf-8")

    catalog: list[dict] = []
    for line in text.strip().splitlines():
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 4:
            continue
        try:
            station = {
                "id": int(parts[0]),
                "lat": float(parts[1]),
                "lon": float(parts[2]),
                "name": parts[3],
            }
        except ValueError:
            continue
        catalog.append(station)
    return catalog


def _to_pm180(lon: float) -> float:
    """Normalize a longitude from 0..360 (UHSLC) to -180..180 (PSMSL)."""
    return lon - 360.0 if lon > 180.0 else lon


def psmsl_crossref(
    lat: float,
    lon: float,
    catalog: list[dict],
    *,
    max_distance_km: float = 50.0,
) -> Optional[PsmslMatch]:
    """Return the nearest PSMSL station within ``max_distance_km``, else ``None``.

    This is a *sanity check*: finding a long-record PSMSL gauge near the UHSLC
    gauge confirms the location is a recognized tide-gauge site (Req 8.4). It
    does not alter the computed value.
    """
    target_lon = _to_pm180(lon)
    best: Optional[PsmslMatch] = None
    for station in catalog:
        dist = _haversine_km(lat, target_lon, station["lat"], station["lon"])
        if best is None or dist < best.distance_km:
            best = PsmslMatch(
                psmsl_id=station["id"],
                name=station["name"],
                lat=station["lat"],
                lon=station["lon"],
                distance_km=dist,
            )
    if best is not None and best.distance_km <= max_distance_km:
        return best
    return None


__all__ = [
    "ObservedFetchError",
    "StationLevels",
    "PsmslMatch",
    "UHSLC_ERDDAP_CSV",
    "PSMSL_FILELIST_URL",
    "CACHE_DIR",
    "fetch_station_csv",
    "parse_daily_csv",
    "deseasonalized_levels",
    "fetch_station_levels",
    "fetch_psmsl_catalog",
    "psmsl_crossref",
]
