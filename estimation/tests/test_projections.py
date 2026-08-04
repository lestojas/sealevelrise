"""Tests for the real IPCC AR6 regional relative sea-level projections module.

This file mixes two kinds of test:

* **Offline tests** exercise the pure parsing / sampling / provider logic with
  hand-built synthetic data (a fake grid). They always run and need no network.
* **Network tests** (marked ``@pytest.mark.network``) hit the live NASA Sea
  Level Change portal AR6 projection endpoint, sample real values, and check
  they are sane, ordered across years and scenarios at the median, and in a
  plausible range. They auto-skip when the machine is offline but MUST pass when
  it has internet.

The external behaviour is example-based (not property-based) on purpose: it
depends on a third-party service.
"""

from __future__ import annotations

import json

import pytest

from coastal_estimation import projections as proj
from coastal_estimation.models import PROJECTION_YEARS
from coastal_estimation.water_level import compute_year_water_level

SCENARIOS = ("low", "intermediate", "high")


# ---------------------------------------------------------------------------
# Network availability probe (used to skip the live tests when offline)
# ---------------------------------------------------------------------------
def _has_network() -> bool:
    """Return True if the live AR6 projection endpoint is reachable quickly."""
    import requests

    try:
        resp = requests.get(
            proj._query_url(14, 120, "ssp245", 2050),
            timeout=10,
            headers={"User-Agent": "coastal-sealevel-map/test"},
        )
        return resp.status_code == 200
    except Exception:
        return False


_NETWORK = _has_network()
requires_network = pytest.mark.skipif(
    not _NETWORK, reason="no network access to the NASA AR6 projection endpoint"
)


# ---------------------------------------------------------------------------
# Offline: response parsing
# ---------------------------------------------------------------------------
def test_parse_height_50_reads_median_meters():
    assert proj.parse_height_50('{"height_50": 0.43}') == pytest.approx(0.43)


def test_parse_height_50_empty_cell_is_none():
    # A land-masked cell replies with an empty object.
    assert proj.parse_height_50("{}") is None


def test_parse_height_50_malformed_is_none():
    assert proj.parse_height_50("not json") is None
    assert proj.parse_height_50("[1, 2, 3]") is None
    assert proj.parse_height_50('{"height_50": "oops"}') is None


def test_query_url_contains_fixed_ar6_parameters():
    url = proj._query_url(14, 120, "ssp245", 2050)
    assert "lat=14" in url
    assert "lon=120" in url
    assert "process=total" in url
    assert "scenario=ssp245" in url
    assert "confidence=medium" in url
    assert "decade=2050" in url


# ---------------------------------------------------------------------------
# Offline: geometry + nearest-cell search over a synthetic grid
# ---------------------------------------------------------------------------
def test_haversine_km_known_distance():
    # One degree of latitude is ~111 km.
    assert proj.haversine_km(0.0, 0.0, 1.0, 0.0) == pytest.approx(111.19, abs=1.0)


def test_candidate_cells_sorted_nearest_first():
    cells = proj.candidate_cells(7.07, 125.61, max_radius_deg=3)
    dists = [c[2] for c in cells]
    assert dists == sorted(dists)  # nearest-first ordering
    # The floored cell (7, 125) is one of the closest candidates.
    assert (7, 125) in [(c[0], c[1]) for c in cells[:4]]


def test_find_nearest_valid_cell_skips_land_and_picks_nearest(monkeypatch):
    # Synthetic ocean: only these two whole-degree cells have data.
    ocean = {(6, 126): 0.22, (9, 130): 0.30}

    def fake_fetch(lat, lon, ssp, decade, *, use_cache=True, session=None):
        return ocean.get((lat, lon))

    monkeypatch.setattr(proj, "fetch_grid_point", fake_fetch)

    # Davao center: nearest ocean cell in the synthetic grid is (6, 126).
    cell = proj.find_nearest_valid_cell(7.07, 125.61, use_cache=False)
    assert cell is not None
    assert (cell.lat, cell.lon) == (6, 126)
    assert cell.distance_km == pytest.approx(
        proj.haversine_km(7.07, 125.61, 6, 126), rel=1e-6
    )


def test_find_nearest_valid_cell_returns_none_when_all_land(monkeypatch):
    monkeypatch.setattr(
        proj, "fetch_grid_point", lambda *a, **k: None
    )
    assert proj.find_nearest_valid_cell(7.07, 125.61, use_cache=False) is None


# ---------------------------------------------------------------------------
# Offline: sample_area over a synthetic grid (monotone) -> payload shape
# ---------------------------------------------------------------------------
class _Center:
    def __init__(self, lat, lon):
        self.lat = lat
        self.lon = lon


class _Area:
    def __init__(self, area_id, lat, lon):
        self.id = area_id
        self.center = _Center(lat, lon)


def _monotone_grid_fetch(lat, lon, ssp, decade, *, use_cache=True, session=None):
    """A synthetic, strictly-monotone AR6-like grid at a single ocean cell."""
    if (lat, lon) != (6, 126):
        return None
    ssp_bump = {"ssp126": 0.00, "ssp245": 0.02, "ssp585": 0.05}[ssp]
    year_bump = {2030: 0.10, 2040: 0.15, 2050: 0.22}[decade]
    return year_bump + ssp_bump


def test_sample_area_builds_ordered_leaf_records(monkeypatch):
    monkeypatch.setattr(proj, "fetch_grid_point", _monotone_grid_fetch)
    area = _Area("davao-city", 7.07, 125.61)

    result = proj.sample_area(area, use_cache=False)

    assert result.sampled_cell is not None
    assert (result.sampled_cell.lat, result.sampled_cell.lon) == (6, 126)
    assert result.monotonic_ok is True
    assert set(result.scenarios) == set(SCENARIOS)

    # Leaf provenance fields are present (Req 6.7).
    leaf = result.scenarios["intermediate"]["2050"]
    assert leaf["rslr_m"] == pytest.approx(0.24)
    assert leaf["quantile"] == proj.MEDIAN_QUANTILE
    assert leaf["baseline"] == proj.BASELINE_PERIOD
    assert leaf["source_location"] == {"lat": 6, "lon": 126}
    assert "distance_km" in leaf

    # Ordering across years (fixed scenario) and scenarios (fixed year).
    for scen in SCENARIOS:
        vals = [result.scenarios[scen][str(y)]["rslr_m"] for y in PROJECTION_YEARS]
        assert vals == sorted(vals)
    for y in PROJECTION_YEARS:
        seq = [result.scenarios[s][str(y)]["rslr_m"] for s in SCENARIOS]
        assert seq == sorted(seq)


def test_check_monotonic_flags_a_scenario_inversion():
    scenarios = {
        "low": {"2030": {"rslr_m": 0.218}, "2040": {"rslr_m": 0.31}, "2050": {"rslr_m": 0.42}},
        "intermediate": {"2030": {"rslr_m": 0.216}, "2040": {"rslr_m": 0.32}, "2050": {"rslr_m": 0.43}},
        "high": {"2030": {"rslr_m": 0.224}, "2040": {"rslr_m": 0.33}, "2050": {"rslr_m": 0.46}},
    }
    ok, note = proj._check_monotonic(scenarios)
    assert ok is False
    assert "2030" in note


# ---------------------------------------------------------------------------
# Offline: real-data provider reading a synthetic projections.json
# ---------------------------------------------------------------------------
def _write_synthetic_projections(tmp_path):
    payload = {
        "_meta": {"units": "m", "quantile": 0.5, "baseline": "1995-2014"},
        "testville": {
            "low": {
                "2030": {"rslr_m": 0.10}, "2040": {"rslr_m": 0.15}, "2050": {"rslr_m": 0.20},
            },
            "intermediate": {
                "2030": {"rslr_m": 0.12}, "2040": {"rslr_m": 0.18}, "2050": {"rslr_m": 0.24},
            },
            "high": {
                "2030": {"rslr_m": 0.14}, "2040": {"rslr_m": 0.21}, "2050": {"rslr_m": 0.30},
            },
        },
    }
    (tmp_path / "projections.json").write_text(json.dumps(payload), encoding="utf-8")
    return payload


def test_real_rslr_m_lookup_and_missing(tmp_path):
    _write_synthetic_projections(tmp_path)
    p = proj.load_projections(data_dir=tmp_path)
    assert proj.real_rslr_m(p, "testville", "high", 2050) == pytest.approx(0.30)
    # Missing area / scenario / year all return None (never fabricated).
    assert proj.real_rslr_m(p, "nowhere", "high", 2050) is None
    assert proj.real_rslr_m(p, "testville", "bogus", 2050) is None
    assert proj.real_rslr_m(p, "testville", "high", 2035) is None


def test_real_projected_water_level_uses_rslr_directly(tmp_path):
    p = _write_synthetic_projections(tmp_path)
    proj_dict = proj.load_projections(data_dir=tmp_path)
    wl = proj.real_projected_water_level(
        "testville", 2050, "intermediate", mhhw_baseline_m=0.6, projections=proj_dict
    )
    # Component == RSLR (no extra VLM added); WL == MHHW + RSLR.
    assert wl.sea_level_component_m == pytest.approx(0.24)
    assert wl.water_level_m == pytest.approx(0.84)
    assert wl.scenario_id == "intermediate"
    assert wl.vertical_datum == "MHHW"


def test_real_projected_water_level_missing_raises(tmp_path):
    _write_synthetic_projections(tmp_path)
    proj_dict = proj.load_projections(data_dir=tmp_path)
    with pytest.raises(ValueError):
        proj.real_projected_water_level(
            "nowhere", 2050, "high", mhhw_baseline_m=0.5, projections=proj_dict
        )


def test_real_provider_preserves_property2_ordering_on_synthetic_data(tmp_path):
    """Property 2 (WL ordering) still holds when driven by real-style RSLR."""
    _write_synthetic_projections(tmp_path)
    proj_dict = proj.load_projections(data_dir=tmp_path)
    mhhw = 0.5

    def wl(year, scenario):
        return proj.real_projected_water_level(
            "testville", year, scenario, mhhw_baseline_m=mhhw, projections=proj_dict
        ).water_level_m

    for scenario in SCENARIOS:
        levels = [wl(y, scenario) for y in PROJECTION_YEARS]
        assert levels == sorted(levels)
    for year in PROJECTION_YEARS:
        seq = [wl(year, s) for s in SCENARIOS]
        assert seq == sorted(seq)


def test_compute_year_water_level_prefers_rslr_over_provisional():
    # When rslr_m is supplied, the deprecated global_slr_m/vlm_m are ignored.
    wl = compute_year_water_level(
        "manila", 2050, "high", 0.6, rslr_m=0.45, global_slr_m=99.0, vlm_m=99.0
    )
    assert wl.sea_level_component_m == pytest.approx(0.45)
    assert wl.water_level_m == pytest.approx(1.05)


# ---------------------------------------------------------------------------
# Network: live sampling of one SSP + ordering + plausibility
# ---------------------------------------------------------------------------
@requires_network
@pytest.mark.network
def test_fetch_grid_point_manila_cell_is_plausible():
    # The (14, 120) ocean cell near Manila has data; median 2050 is in range.
    value = proj.fetch_grid_point(14, 120, "ssp245", 2050, use_cache=True)
    assert value is not None
    assert 0.0 <= value <= 1.0  # meters, relative to 1995-2014


@requires_network
@pytest.mark.network
def test_live_sample_one_ssp_ordered_across_years():
    """Sample one SSP (intermediate) at the Manila cell across 2030/2040/2050."""
    vals = [
        proj.fetch_grid_point(14, 120, "ssp245", year, use_cache=True)
        for year in PROJECTION_YEARS
    ]
    assert all(v is not None for v in vals)
    # Non-decreasing across years and within a plausible 0-1 m range.
    assert vals == sorted(vals)
    assert all(0.0 <= v <= 1.0 for v in vals)


@requires_network
@pytest.mark.network
def test_live_scenario_ordering_at_2050_manila_cell():
    """low <= intermediate <= high at the median for 2050 (clear divergence)."""
    low = proj.fetch_grid_point(14, 120, "ssp126", 2050, use_cache=True)
    inter = proj.fetch_grid_point(14, 120, "ssp245", 2050, use_cache=True)
    high = proj.fetch_grid_point(14, 120, "ssp585", 2050, use_cache=True)
    assert low is not None and inter is not None and high is not None
    assert low <= inter <= high


@requires_network
@pytest.mark.network
def test_live_sample_area_manila_end_to_end():
    """Sampling a real area yields ordered, in-range median RSLR for all years."""
    from coastal_estimation.registry import load_areas

    manila = next(a for a in load_areas() if a.id == "manila")
    result = proj.sample_area(manila, use_cache=True)

    assert result.sampled_cell is not None
    assert set(result.scenarios) == set(SCENARIOS)
    # Year ordering holds strictly for every scenario on the real data.
    for scen in SCENARIOS:
        vals = [result.scenarios[scen][str(y)]["rslr_m"] for y in PROJECTION_YEARS]
        assert vals == sorted(vals)
        assert all(0.0 <= v <= 1.0 for v in vals)
    # Scenario ordering holds at 2050 (near-term 2030 ties are documented).
    at_2050 = [result.scenarios[s]["2050"]["rslr_m"] for s in SCENARIOS]
    assert at_2050 == sorted(at_2050)
