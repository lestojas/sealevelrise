"""Tasks 4.2-4.4 - property and example tests for the Year_Water_Level model.

Contains:
* Property 2 (Year_Water_Level ordering across projection years and scenarios),
* Property 5 (Year_Water_Level composition and datum consistency),
* example unit tests for the observed vs projected branch across the five years.

Each property test is a single Hypothesis test running >= 100 iterations.
"""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from coastal_estimation.models import PROJECTION_YEARS
from coastal_estimation.water_level import (
    compute_year_water_level,
    map_water_level_offset_m,
    provisional_global_slr_m,
    provisional_observed_sea_level_m,
    provisional_vlm_m,
)

SCENARIOS = ("low", "intermediate", "high")


# ---------------------------------------------------------------------------
# Property 2
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 2: Year_Water_Level ordering across
# projection years and scenarios -- WL is non-decreasing across 2030 <= 2040 <=
# 2050 (fixed scenario) and low <= intermediate <= high (fixed year).
# Validates: Requirements 5.3, 7.1, 7.2, 6.2, 11.4
@given(
    mhhw=st.floats(min_value=-2.0, max_value=5.0),
    vlm_rate=st.floats(min_value=0.0, max_value=0.02),
)
def test_property_2_year_water_level_ordering(mhhw: float, vlm_rate: float) -> None:
    def wl(year: int, scenario: str) -> float:
        return compute_year_water_level(
            "area",
            year,
            scenario,
            mhhw,
            global_slr_m=provisional_global_slr_m(year, scenario),
            vlm_m=provisional_vlm_m("area", year, rate_m_per_yr=vlm_rate),
        ).water_level_m

    # (a) Non-decreasing across projection years, for each fixed scenario.
    for scenario in SCENARIOS:
        levels = [wl(year, scenario) for year in PROJECTION_YEARS]
        for earlier, later in zip(levels, levels[1:]):
            assert earlier <= later + 1e-9

    # (b) Non-decreasing with scenario severity, for each fixed projection year.
    for year in PROJECTION_YEARS:
        low = wl(year, "low")
        inter = wl(year, "intermediate")
        high = wl(year, "high")
        assert low <= inter + 1e-9
        assert inter <= high + 1e-9


# ---------------------------------------------------------------------------
# Property 5
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 5: Year_Water_Level composition and
# datum consistency -- WL equals MHHW + component in one datum, and the WL used
# to configure the map equals the WL used by the internal estimation for the
# same selection.
# Validates: Requirements 6.2, 6.5, 2.3, 2.8
@given(
    mhhw=st.floats(min_value=-2.0, max_value=5.0),
    component_a=st.floats(min_value=-1.0, max_value=1.0),
    component_b=st.floats(min_value=0.0, max_value=1.0),
    year=st.sampled_from((2021, 2026, 2030, 2040, 2050)),
)
def test_property_5_composition_and_datum_consistency(
    mhhw: float, component_a: float, component_b: float, year: int
) -> None:
    if year in (2021, 2026):
        wl = compute_year_water_level(
            "area", year, None, mhhw, observed_sea_level_m=component_a
        )
        expected_component = component_a
    else:
        # projected: component = global_slr + vlm
        wl = compute_year_water_level(
            "area", year, "intermediate", mhhw,
            global_slr_m=component_a, vlm_m=component_b,
        )
        expected_component = component_a + component_b

    # WL == MHHW + component, all in the same (single) datum.
    assert wl.water_level_m == pytest.approx(mhhw + expected_component)
    assert wl.sea_level_component_m == pytest.approx(expected_component)
    assert wl.vertical_datum == "MHHW"

    # The map-facing offset is derived from the SAME WL, so the value that
    # configures the map equals the value the estimation uses. Reconstructing
    # the absolute level from the map offset recovers the identical WL.
    offset = map_water_level_offset_m(wl)
    assert wl.mhhw_baseline_m + offset == pytest.approx(wl.water_level_m)

    # Determinism: recomputing the same selection yields an identical value.
    if year in (2021, 2026):
        again = compute_year_water_level(
            "area", year, None, mhhw, observed_sea_level_m=component_a
        )
    else:
        again = compute_year_water_level(
            "area", year, "intermediate", mhhw,
            global_slr_m=component_a, vlm_m=component_b,
        )
    assert again.water_level_m == wl.water_level_m


# ---------------------------------------------------------------------------
# Example unit tests (Task 4.4)
# ---------------------------------------------------------------------------
def test_observed_year_uses_observed_component_and_null_scenario():
    wl = compute_year_water_level(
        "davao-city", 2021, "high", mhhw_baseline_m=0.5, observed_sea_level_m=0.02
    )
    assert wl.water_level_m == pytest.approx(0.52)
    assert wl.sea_level_component_m == pytest.approx(0.02)
    # Scenario is irrelevant for observed years and must be recorded as None.
    assert wl.scenario_id is None


def test_projection_year_uses_rslr_component():
    wl = compute_year_water_level(
        "manila", 2050, "intermediate", mhhw_baseline_m=0.6,
        global_slr_m=0.20, vlm_m=0.15,
    )
    # RSLR = 0.20 + 0.15 = 0.35; WL = 0.6 + 0.35 = 0.95
    assert wl.sea_level_component_m == pytest.approx(0.35)
    assert wl.water_level_m == pytest.approx(0.95)
    assert wl.scenario_id == "intermediate"


def test_all_five_years_each_scenario_branch_with_provisional_inputs():
    mhhw = 0.5
    for year in (2021, 2026):
        wl = compute_year_water_level(
            "cebu-city", year, None, mhhw,
            observed_sea_level_m=provisional_observed_sea_level_m("cebu-city", year),
        )
        assert wl.scenario_id is None
        assert math.isfinite(wl.water_level_m)
    for scenario in SCENARIOS:
        for year in PROJECTION_YEARS:
            wl = compute_year_water_level(
                "cebu-city", year, scenario, mhhw,
                global_slr_m=provisional_global_slr_m(year, scenario),
                vlm_m=provisional_vlm_m("cebu-city", year),
            )
            assert wl.scenario_id == scenario
            assert wl.water_level_m >= mhhw  # provisional components are >= 0


def test_missing_observed_input_raises():
    with pytest.raises(ValueError):
        compute_year_water_level("area", 2021, None, 0.5)


def test_missing_projection_input_raises():
    with pytest.raises(ValueError):
        compute_year_water_level("area", 2030, "low", 0.5, global_slr_m=0.1)
