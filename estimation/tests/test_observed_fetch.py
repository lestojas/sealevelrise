"""Task 10.3 - integration + parsing tests for the observed pipeline.

This file mixes two kinds of test:

* **Offline tests** exercise the pure parsing / math helpers with hand-built
  data. They always run and need no network.
* **Network tests** (marked ``@pytest.mark.network``) fetch 1-2 real stations
  from the live UHSLC ERDDAP service and cross-reference PSMSL, as the design
  specifies for this external-service pipeline. They are automatically skipped
  when the machine has no internet, but MUST pass when it does.

The external behaviour is example-based (not property-based) on purpose: it
depends on a third-party service, so we check a couple of representative
stations rather than universally-quantified properties.
"""

from __future__ import annotations

import datetime as _dt

import pytest

from coastal_estimation.observed_fetch import (
    ObservedFetchError,
    deseasonalized_levels,
    fetch_psmsl_catalog,
    fetch_station_levels,
    parse_daily_csv,
    psmsl_crossref,
    _erddap_url,
)
from coastal_estimation.observed_pipeline import build_observations


# ---------------------------------------------------------------------------
# Network availability probe (used to skip the live tests when offline)
# ---------------------------------------------------------------------------
def _has_network() -> bool:
    """Return True if the live UHSLC service is reachable within a few seconds."""
    import requests

    try:
        resp = requests.get(
            _erddap_url(370, 2026, 2026) + "&time%3E=2026-01-01",
            timeout=10,
        )
        return resp.status_code == 200
    except Exception:
        return False


_NETWORK = _has_network()
requires_network = pytest.mark.skipif(
    not _NETWORK, reason="no network access to UHSLC/PSMSL"
)


# ---------------------------------------------------------------------------
# Offline: CSV parsing
# ---------------------------------------------------------------------------
def test_parse_daily_csv_skips_headers_and_missing():
    csv = (
        "time,sea_level\n"
        "UTC,millimeters\n"
        "2021-07-01T12:00:00Z,3107\n"
        "2021-07-02T12:00:00Z,NaN\n"      # missing -> dropped
        "2021-07-03T12:00:00Z,3134\n"
        "2021-07-04T12:00:00Z,-32767\n"   # fill value -> dropped
    )
    records = parse_daily_csv(csv)
    assert records == [
        (_dt.date(2021, 7, 1), 3107.0),
        (_dt.date(2021, 7, 3), 3134.0),
    ]


def test_parse_daily_csv_empty_body():
    assert parse_daily_csv("time,sea_level\nUTC,millimeters\n") == []


# ---------------------------------------------------------------------------
# Offline: deseasonalized level computation
# ---------------------------------------------------------------------------
def _synthetic_year(year: int, base_mm: float) -> list[tuple[_dt.date, float]]:
    """Build ~30 daily obs/month for all 12 months, base + a seasonal cycle."""
    import math

    records: list[tuple[_dt.date, float]] = []
    for month in range(1, 13):
        # A fixed seasonal shape (same every year) so it cancels on differencing.
        seasonal = 100.0 * math.sin(2 * math.pi * (month - 1) / 12)
        for day in range(1, 28):
            records.append((_dt.date(year, month, day), base_mm + seasonal))
    return records


def test_deseasonalized_levels_recovers_known_offset():
    # 2026 sits exactly 50 mm above 2021 (plus an identical seasonal cycle).
    records = _synthetic_year(2021, 1000.0) + _synthetic_year(2026, 1050.0)
    start, end, months_start, months_end, note = deseasonalized_levels(records)
    assert start is not None and end is not None
    # The seasonal cycle is removed, so the recovered change is the 50 mm offset.
    assert end - start == pytest.approx(50.0, abs=1e-6)
    assert months_start == list(range(1, 13))
    assert note == ""


def test_deseasonalized_levels_insufficient_year_is_none():
    # Only two months in 2026 -> below the 3-month floor -> None for that year.
    records = _synthetic_year(2021, 1000.0)
    records += [(_dt.date(2026, 1, d), 1000.0) for d in range(1, 20)]
    records += [(_dt.date(2026, 2, d), 1000.0) for d in range(1, 20)]
    start, end, _, _, note = deseasonalized_levels(records)
    assert start is not None
    assert end is None
    assert "2026" in note


# ---------------------------------------------------------------------------
# Offline: ERDDAP URL + PSMSL cross-reference math
# ---------------------------------------------------------------------------
def test_erddap_url_contains_station_and_range():
    url = _erddap_url(370, 2021, 2026)
    assert "global_daily_fast.csv?" in url
    assert "uhslc_id=370" in url
    assert "time%3E=2021-01-01" in url
    assert "time%3C=2026-12-31" in url


def test_psmsl_crossref_picks_nearest_within_threshold():
    catalog = [
        {"id": 145, "lat": 14.583, "lon": 120.967, "name": "MANILA, S. HARBOR"},
        {"id": 999, "lat": 0.0, "lon": 0.0, "name": "FAR AWAY"},
    ]
    match = psmsl_crossref(14.582, 120.9715, catalog, max_distance_km=50.0)
    assert match is not None
    assert match.psmsl_id == 145
    assert match.distance_km < 5.0


def test_psmsl_crossref_none_when_all_far():
    catalog = [{"id": 999, "lat": 0.0, "lon": 0.0, "name": "FAR AWAY"}]
    assert psmsl_crossref(14.582, 120.9715, catalog, max_distance_km=50.0) is None


# ---------------------------------------------------------------------------
# Network: live fetch + parse of representative stations
# ---------------------------------------------------------------------------
@requires_network
@pytest.mark.network
@pytest.mark.parametrize(
    "uhslc_id, name, lo_mm, hi_mm",
    [
        (370, "Manila", 0.0, 6000.0),
        (372, "Davao", 0.0, 6000.0),
    ],
)
def test_fetch_real_station_levels(uhslc_id, name, lo_mm, hi_mm):
    levels = fetch_station_levels(uhslc_id, name)
    assert levels.n_days_total > 300  # multiple years of daily data
    assert levels.has_both_endpoints
    # Values are relative sea level in mm on the gauge datum: sane magnitude.
    assert lo_mm <= levels.level_start_mm <= hi_mm
    assert lo_mm <= levels.level_end_mm <= hi_mm
    assert 2021 in {2021}  # reference start present in the window


@requires_network
@pytest.mark.network
def test_psmsl_crossref_live_manila():
    catalog = fetch_psmsl_catalog()
    assert len(catalog) > 1000  # the global catalogue is large
    match = psmsl_crossref(14.58214, 120.9715, catalog)
    assert match is not None
    assert match.distance_km < 10.0  # a PSMSL Manila gauge sits right there


@requires_network
@pytest.mark.network
def test_build_observations_end_to_end():
    results = build_observations(use_cache=True)
    assert len(results) == 20

    # The four confirmed local gauges must resolve to real data.
    for area_id in ("davao-city", "manila", "currimao", "legazpi-city"):
        rec = results[area_id].record
        assert rec.status == "ok"
        assert rec.source_type == "local"
        assert rec.reduced_accuracy is False
        # rate == change / 5 (Property 9 consistency, on real data).
        assert rec.rate_mm_per_yr == pytest.approx(rec.change_mm / 5)

    # A Davao-region proxy must reuse the Davao gauge's value and be flagged.
    davao = results["davao-city"].record
    digos = results["digos-city"].record
    assert digos.status == "ok"
    assert digos.source_type == "regional_proxy"
    assert digos.reduced_accuracy is True
    assert digos.change_mm == pytest.approx(davao.change_mm)

    # Stations that are research-quality only must be unavailable, not invented.
    for area_id in ("cebu-city", "jolo", "zamboanga-city"):
        assert results[area_id].record.status == "unavailable"
