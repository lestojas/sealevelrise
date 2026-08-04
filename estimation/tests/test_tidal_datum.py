"""Tests for the real MHHW tidal-datum module (:mod:`coastal_estimation.tidal_datum`).

Layout:

* **Pure MHHW-from-series unit tests** — feed synthetic tides of known shape and
  assert ``MHHW == mean of the daily higher-high waters``. These are fully
  offline (no pyTMD, no network).
* **A property test** for the MHHW estimator (translation invariance, positive
  scaling, boundedness) over synthetic M2+K1 tides. Runs >= 100 iterations.
* **Loader + datum-wiring tests** — round-trip ``tidal_datums.json`` through the
  loader, and check the real offset flows into ``dem.real_datum_reconciliation``
  / ``reconcile_elevation`` and yields the MHHW baseline for the water-level
  model. Offline (uses a small in-memory / temp-file fixture).
* **A network/integration test** (auto-skipped when pyTMD or the EOT20 grids are
  unavailable) that computes MHHW at one real area and asserts a plausible
  positive value for the Philippines.
"""

import json

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from coastal_estimation import tidal_datum as td
from coastal_estimation.dem import reconcile_elevation, real_datum_reconciliation
from coastal_estimation.registry import load_areas
from coastal_estimation.water_level import compute_year_water_level


# ---------------------------------------------------------------------------
# Helpers to synthesize tides with a KNOWN answer
# ---------------------------------------------------------------------------
def _series_from_peaks(daily_peaks, samples_per_day=48):
    """Build a finely-sampled series whose per-day maxima are ``daily_peaks``.

    Each day is a single cosine bump peaking at mid-day at the given height, so
    the daily higher-high water is exactly that height. Returns
    ``(heights, hours)``.
    """
    hours = []
    heights = []
    for d, peak in enumerate(daily_peaks):
        for s in range(samples_per_day):
            frac = s / samples_per_day  # 0..1 within the day
            t = d * 24.0 + frac * 24.0
            # cosine bump: max = peak at frac=0.5, min = -peak at the edges
            val = peak * np.cos(2 * np.pi * (frac - 0.5))
            hours.append(t)
            heights.append(val)
    return np.array(heights), np.array(hours)


def _mixed_tide(hours, m2_amp, k1_amp, k1_phase=0.0, mean=0.0):
    """A mixed semidiurnal tide: M2 (12.42 h) + K1 (23.93 h) + a mean offset."""
    m2 = m2_amp * np.cos(2 * np.pi * hours / 12.4206)
    k1 = k1_amp * np.cos(2 * np.pi * hours / 23.9345 + k1_phase)
    return mean + m2 + k1


# ---------------------------------------------------------------------------
# Pure MHHW-from-series unit tests
# ---------------------------------------------------------------------------
def test_mhhw_diurnal_single_daily_high_equals_that_high():
    # One clean high per day -> the daily higher-high IS that high, so MHHW is
    # the mean of the per-day peaks.
    peaks = [1.0, 1.2, 0.8, 1.1, 0.9]
    heights, hours = _series_from_peaks(peaks)
    mhhw = td.mean_higher_high_water(heights, hours)
    assert mhhw == pytest.approx(np.mean(peaks), abs=1e-6)


def test_mhhw_is_mean_of_daily_higher_highs_mixed():
    # Construct a mixed tide with two highs per day of DIFFERENT heights, so the
    # "higher high" is well-defined. We compute the expected answer with an
    # independent brute-force reference and assert the function agrees.
    hours = np.arange(0, 24 * 20, 0.25)  # 20 days at 15-min resolution
    heights = _mixed_tide(hours, m2_amp=0.6, k1_amp=0.35, k1_phase=0.7, mean=0.1)

    # Independent reference: local maxima -> group by calendar day -> daily max.
    h = heights
    peak = np.nonzero((h[1:-1] >= h[:-2]) & (h[1:-1] > h[2:]))[0] + 1
    day = np.floor(hours[peak] / 24.0).astype(int)
    ref = {}
    for dd, v in zip(day, h[peak]):
        ref[dd] = max(v, ref.get(dd, -np.inf))
    expected = float(np.mean(list(ref.values())))

    assert td.mean_higher_high_water(heights, hours) == pytest.approx(expected, abs=1e-9)


def test_mhhw_picks_higher_of_two_daily_highs():
    # A single day with two explicit highs: 0.5 then 0.9. The higher-high is 0.9.
    hours = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8], dtype=float)
    # rises to 0.5 (idx2), dips, rises to 0.9 (idx6), falls
    heights = np.array([0.0, 0.3, 0.5, 0.2, 0.1, 0.4, 0.9, 0.3, 0.0])
    assert td.mean_higher_high_water(heights, hours) == pytest.approx(0.9)


def test_high_water_indices_ignores_endpoints_and_plateaus():
    # Endpoints are never peaks; a flat top is counted once (at its right edge).
    h = np.array([1.0, 2.0, 2.0, 1.0, 3.0])  # plateau at idx1-2, endpoint 3.0
    idx = td._high_water_indices(h)
    assert list(idx) == [2]  # right edge of the plateau; final 3.0 is an endpoint


def test_mhhw_raises_on_shape_mismatch():
    with pytest.raises(ValueError):
        td.mean_higher_high_water(np.array([1.0, 2.0, 1.0]), np.array([0.0, 1.0]))


def test_mhhw_raises_on_empty():
    with pytest.raises(ValueError):
        td.mean_higher_high_water(np.array([]), np.array([]))


def test_mhhw_raises_when_no_peaks():
    # A strictly monotone series has no interior high-water peak.
    hours = np.arange(0, 10, 1.0)
    heights = np.arange(0, 10, 1.0)
    with pytest.raises(ValueError):
        td.mean_higher_high_water(heights, hours)


# ---------------------------------------------------------------------------
# Property test for the MHHW estimator
# ---------------------------------------------------------------------------
# Property: MHHW (mean of daily higher-high waters) over a mixed M2+K1 tide is
# (a) translation-invariant: MHHW(h + c) == MHHW(h) + c;
# (b) positively homogeneous: MHHW(a*h) == a*MHHW(h) for a > 0 (peaks scale
#     about zero); and (c) bounded by the series max. These invariants hold for
# any real tidal-height series and guard the estimator against regressions.
# Validates: Requirements 6.2, 6.5
_HOURS_30D = np.arange(0, 24 * 30, 1.0)  # 30 days, hourly (fixed time base)


@settings(max_examples=100, deadline=None)
@given(
    m2_amp=st.floats(min_value=0.2, max_value=1.5),
    k1_amp=st.floats(min_value=0.05, max_value=1.0),
    k1_phase=st.floats(min_value=0.0, max_value=2 * np.pi),
    shift=st.floats(min_value=-3.0, max_value=3.0),
    scale=st.floats(min_value=0.1, max_value=5.0),
)
def test_property_mhhw_translation_scaling_bounded(m2_amp, k1_amp, k1_phase, shift, scale):
    base = _mixed_tide(_HOURS_30D, m2_amp=m2_amp, k1_amp=k1_amp, k1_phase=k1_phase, mean=0.0)
    mhhw = td.mean_higher_high_water(base, _HOURS_30D)

    # (a) translation invariance
    shifted = td.mean_higher_high_water(base + shift, _HOURS_30D)
    assert shifted == pytest.approx(mhhw + shift, abs=1e-6)

    # (b) positive scaling (peaks scale about zero-mean series)
    scaled = td.mean_higher_high_water(scale * base, _HOURS_30D)
    assert scaled == pytest.approx(scale * mhhw, abs=1e-6)

    # (c) bounded above by the series maximum, and >= its mean high level
    assert mhhw <= float(np.max(base)) + 1e-9


# ---------------------------------------------------------------------------
# Loader + datum-wiring tests (offline)
# ---------------------------------------------------------------------------
@pytest.fixture()
def sample_datums(tmp_path):
    """Write a tiny tidal_datums.json and return (dir, dict)."""
    payload = {
        "_meta": {"model": "EOT20", "mdt_assumption_m": 0.0},
        "manila": {
            "mhhw_above_msl_m": 0.52,
            "geoid_to_mhhw_offset_m": 0.52,
            "mdt_assumption_m": 0.0,
            "model": "EOT20",
            "sample_point": {"lat": 14.625, "lon": 120.875},
            "distance_km": 8.0,
        },
        "no-data-area": {
            "mhhw_above_msl_m": None,
            "geoid_to_mhhw_offset_m": None,
            "mdt_assumption_m": 0.0,
        },
    }
    path = tmp_path / "tidal_datums.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path, payload


def test_load_tidal_datums_round_trip(sample_datums):
    directory, payload = sample_datums
    loaded = td.load_tidal_datums(directory)
    assert loaded["manila"]["mhhw_above_msl_m"] == 0.52
    assert loaded["_meta"]["model"] == "EOT20"


def test_load_tidal_datums_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        td.load_tidal_datums(tmp_path)


def test_offset_and_baseline_helpers(sample_datums):
    _, payload = sample_datums
    assert td.mhhw_above_msl_m(payload, "manila") == pytest.approx(0.52)
    # Default MDT (0.0) -> offset == MHHW-above-MSL
    assert td.geoid_to_mhhw_offset_m(payload, "manila") == pytest.approx(0.52)
    # Injected MDT is added on top
    assert td.geoid_to_mhhw_offset_m(payload, "manila", mdt_m=0.2) == pytest.approx(0.72)
    # The MHHW baseline for the water-level model equals the offset
    assert td.mhhw_baseline_m(payload, "manila") == pytest.approx(0.52)
    # Missing / no-data areas return None (caller surfaces "missing input")
    assert td.mhhw_above_msl_m(payload, "no-data-area") is None
    assert td.geoid_to_mhhw_offset_m(payload, "no-data-area") is None
    assert td.geoid_to_mhhw_offset_m(payload, "does-not-exist") is None


def test_real_datum_reconciliation_uses_real_offset(sample_datums):
    _, payload = sample_datums
    rec = real_datum_reconciliation("manila", payload)
    assert rec.provisional is False
    assert rec.geoid_to_mhhw_offset_m == pytest.approx(0.52)
    # A 2.0 m geoid elevation becomes 1.48 m relative to MHHW (2.0 - 0.52).
    assert reconcile_elevation(2.0, rec) == pytest.approx(1.48)


def test_real_datum_reconciliation_respects_mdt(sample_datums):
    _, payload = sample_datums
    rec = real_datum_reconciliation("manila", payload, mdt_m=0.3)
    assert rec.geoid_to_mhhw_offset_m == pytest.approx(0.82)


def test_real_datum_reconciliation_missing_area_raises(sample_datums):
    _, payload = sample_datums
    with pytest.raises(ValueError):
        real_datum_reconciliation("no-data-area", payload)
    with pytest.raises(ValueError):
        real_datum_reconciliation("does-not-exist", payload)


def test_real_mhhw_baseline_feeds_water_level(sample_datums):
    # The real MHHW baseline flows into compute_year_water_level as the
    # mhhw_baseline_m, and WL = baseline + component in the same datum.
    _, payload = sample_datums
    baseline = td.mhhw_baseline_m(payload, "manila")
    wl = compute_year_water_level(
        "manila", 2050, "intermediate", baseline, rslr_m=0.30
    )
    assert wl.mhhw_baseline_m == pytest.approx(0.52)
    assert wl.water_level_m == pytest.approx(0.82)


def test_to_json_payload_structure():
    # A synthetic AreaTidalDatum serializes into the documented leaf shape.
    point = td.SamplePoint(lat=14.625, lon=120.875, distance_km=8.2)
    datum = td.AreaTidalDatum(
        area_id="manila", mhhw_above_msl_m=0.525, sample_point=point, n_days=6800
    )
    payload = td.to_json_payload({"manila": datum}, mdt_m=0.0)
    leaf = payload["manila"]
    assert leaf["mhhw_above_msl_m"] == 0.525
    assert leaf["geoid_to_mhhw_offset_m"] == pytest.approx(0.525)
    assert leaf["sample_point"] == {"lat": 14.625, "lon": 120.875}
    assert leaf["model"] == "EOT20"
    assert payload["_meta"]["doi"] == td.MODEL_DOI


# ---------------------------------------------------------------------------
# Network / integration test (auto-skipped offline)
# ---------------------------------------------------------------------------
def _model_available() -> bool:
    """True only when pyTMD is importable AND the EOT20 grids are cached."""
    try:
        import pyTMD  # noqa: F401
    except Exception:
        return False
    m2 = td.TIDE_CACHE_DIR / "EOT20" / "ocean_tides" / "M2_ocean_eot20.nc"
    return m2.exists()


@pytest.mark.network
@pytest.mark.skipif(
    not _model_available(), reason="pyTMD and/or EOT20 grids not available offline"
)
def test_manila_real_mhhw_is_plausible():
    grid = td.load_tide_grid()
    areas = {a.id: a for a in load_areas()}
    # One year is plenty for a plausibility check and keeps the test fast.
    result = td.compute_area_datum(areas["manila"], grid, years=1)
    assert result.mhhw_above_msl_m is not None
    # Plausible MHHW-above-MSL for the Philippines (~0.2-1.5 m).
    assert 0.2 <= result.mhhw_above_msl_m <= 1.5
    # The sampled ocean node should be reasonably close to the area center.
    assert result.sample_point is not None
    assert result.sample_point.distance_km < 60.0
