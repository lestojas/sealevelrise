"""Task 11.2 - offline batch build smoke / integration test.

Verifies the build produces the full, self-consistent result set the frontend
consumes:

* exactly **300** estimate records (20 areas x 5 years x 3 scenarios),
* every record carries a valid ``status`` (and, with the cached inputs present,
  is ``"ok"``),
* ``low_km2 <= value_km2 <= high_km2`` for every record (uncertainty brackets
  the point estimate, Req 6.6),
* the hydrologically-connected value never exceeds the bathtub baseline
  (Req 6.3 / 7.3),
* the connected land area is monotonic non-decreasing across the projection
  years (2030 <= 2040 <= 2050) within each scenario for each area (equality
  allowed), following from the non-decreasing real AR6 RSLR and the monotone
  area function, and
* a matching five-year LandAreaSeries is assembled for every area/scenario.

The core build runs FULLY OFFLINE from the cached FABDEM clips, so the test
disables clip re-acquisition (``reacquire_missing_clips=False``) - it never
touches the network. If the cached clips are not present (a fresh checkout that
has not run Task 9's acquisition), the test skips rather than fails.
"""

from __future__ import annotations

import pytest

from coastal_estimation.build import CLIP_CACHE, SCENARIO_IDS, build
from coastal_estimation.models import (
    ANALYSIS_YEARS,
    PROJECTION_YEARS,
    InundationEstimate,
    LandAreaSeries,
)
from coastal_estimation.registry import load_areas

VALID_STATUSES = {"ok", "no_data", "missing_input", "invalid"}


def _clips_available() -> bool:
    """True when all 20 per-area FABDEM clips are cached (offline build ready)."""
    try:
        areas = load_areas()
    except Exception:  # pragma: no cover - registry missing
        return False
    return all((CLIP_CACHE / f"{a.id}_fabdem.tif").exists() for a in areas)


pytestmark = pytest.mark.skipif(
    not _clips_available(),
    reason="cached FABDEM clips not present; run Task 9 DEM acquisition first",
)


@pytest.fixture(scope="module")
def result():
    """Run the offline build once (no writes, no network) and reuse it."""
    return build(reacquire_missing_clips=False, write=False, verbose=False)


def test_produces_300_records_with_valid_status(result):
    # 20 areas x 5 years x 3 scenarios.
    assert result.n_records == 300

    seen = 0
    for area_id, by_scenario in result.estimates.items():
        assert set(by_scenario.keys()) == set(SCENARIO_IDS)
        for scenario_id, by_year in by_scenario.items():
            assert set(by_year.keys()) == {str(y) for y in ANALYSIS_YEARS}
            for year_str, rec in by_year.items():
                seen += 1
                assert rec["status"] in VALID_STATUSES
                # Round-trips through the model (shape is valid).
                InundationEstimate.from_dict(rec)
    assert seen == 300


def test_all_records_ok_with_cached_inputs(result):
    # With the cached clips + real MHHW + real AR6 RSLR all present, every
    # record should be a genuine "ok" estimate (no fabricated / missing inputs).
    assert result.n_missing == 0
    assert result.n_ok == 300


def test_uncertainty_brackets_every_estimate(result):
    # 0 <= low <= value <= high for every record (Req 6.6).
    for by_scenario in result.estimates.values():
        for by_year in by_scenario.values():
            for rec in by_year.values():
                low = rec["uncertainty"]["low_km2"]
                high = rec["uncertainty"]["high_km2"]
                value = rec["value_km2"]
                assert 0.0 <= low <= value + 1e-9
                assert value <= high + 1e-9


def test_connected_never_exceeds_bathtub(result):
    # Connected <= bathtub for identical inputs (Req 6.3 / 7.3).
    for by_scenario in result.estimates.values():
        for by_year in by_scenario.values():
            for rec in by_year.values():
                if rec.get("bathtub_km2") is None:
                    continue  # missing_input records carry no bathtub baseline
                assert rec["value_km2"] <= rec["bathtub_km2"] + 1e-9


def test_projection_years_monotonic_non_decreasing(result):
    # Within each scenario, the connected land area is non-decreasing across the
    # projection years 2030 <= 2040 <= 2050 (equality allowed).
    years = [str(y) for y in PROJECTION_YEARS]
    for area_id, by_scenario in result.estimates.items():
        for scenario_id in SCENARIO_IDS:
            by_year = by_scenario[scenario_id]
            values = [by_year[y]["value_km2"] for y in years]
            for earlier, later in zip(values, values[1:]):
                assert earlier <= later + 1e-9, (
                    f"{area_id}/{scenario_id}: {earlier} -> {later} decreased"
                )


def test_observed_years_are_scenario_independent(result):
    # Observed-year records (2021, 2026) are identical across scenarios and
    # carry a null scenario_id (present-day MHHW inundation, documented choice).
    for area_id, by_scenario in result.estimates.items():
        for year_str in ("2021", "2026"):
            values = {
                by_scenario[s][year_str]["value_km2"] for s in SCENARIO_IDS
            }
            assert len(values) == 1, f"{area_id} {year_str} varied across scenarios"
            for s in SCENARIO_IDS:
                assert by_scenario[s][year_str]["scenario_id"] is None
                assert by_scenario[s][year_str]["inputs"]["year_kind"] == "observed"


def test_series_assembled_for_every_area_and_scenario(result):
    # A five-point LandAreaSeries per area/scenario, observed-vs-projected
    # flagged, with values matching the corresponding estimate records.
    for area_id, by_scenario in result.series.items():
        assert set(by_scenario.keys()) == set(SCENARIO_IDS)
        for scenario_id, series_dict in by_scenario.items():
            series = LandAreaSeries.from_dict(series_dict)
            assert len(series.points) == len(ANALYSIS_YEARS)
            kinds = {p.year: p.kind for p in series.points}
            assert kinds[2021] == "observed" and kinds[2026] == "observed"
            assert kinds[2030] == "projected"
            # Each series point mirrors the estimate record's value.
            for p in series.points:
                rec = result.estimates[area_id][scenario_id][str(p.year)]
                assert p.value_km2 == rec["value_km2"]
