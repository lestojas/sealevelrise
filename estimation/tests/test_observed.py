"""Task 7.2-7.3 - Property 9 and example tests for observed sea level change."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from coastal_estimation.observed import REFERENCE_SPAN_YEARS, observed_change

SOURCE_TYPES = ("local", "regional_proxy", "satellite_fallback")


# ---------------------------------------------------------------------------
# Property 9
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 9: Observed change and rate
# consistency -- change_mm == level(2026) - level(2021) and rate_mm_per_yr ==
# change_mm / 5.
# Validates: Requirements 8.2, 8.6
@given(
    level_2021=st.floats(min_value=-5000.0, max_value=5000.0),
    level_2026=st.floats(min_value=-5000.0, max_value=5000.0),
    source_type=st.sampled_from(SOURCE_TYPES),
)
def test_property_9_change_and_rate_consistency(level_2021, level_2026, source_type):
    result = observed_change("area", level_2021, level_2026, source_type, "src")
    assert result.status == "ok"
    assert result.change_mm == pytest.approx(level_2026 - level_2021)
    assert result.rate_mm_per_yr == pytest.approx(result.change_mm / REFERENCE_SPAN_YEARS)
    assert result.rate_mm_per_yr == pytest.approx((level_2026 - level_2021) / 5)


# ---------------------------------------------------------------------------
# Example unit tests (Task 7.3)
# ---------------------------------------------------------------------------
def test_known_levels_local_gauge():
    result = observed_change("davao-city", 100.0, 120.0, "local", "Davao")
    assert result.change_mm == pytest.approx(20.0)
    assert result.rate_mm_per_yr == pytest.approx(4.0)
    assert result.reduced_accuracy is False
    assert result.status == "ok"
    assert result.reference_period.start_year == 2021
    assert result.reference_period.end_year == 2026


def test_negative_change_is_supported():
    result = observed_change("area", 50.0, 30.0, "local", "Gauge")
    assert result.change_mm == pytest.approx(-20.0)
    assert result.rate_mm_per_yr == pytest.approx(-4.0)


def test_regional_proxy_flagged_reduced_accuracy():
    result = observed_change("digos-city", 10.0, 25.0, "regional_proxy", "Davao")
    assert result.reduced_accuracy is True
    assert result.source_type == "regional_proxy"
    assert result.status == "ok"


def test_satellite_fallback_flagged_reduced_accuracy():
    result = observed_change("surigao-city", 5.0, 12.0, "satellite_fallback", "altimetry")
    assert result.reduced_accuracy is True
    assert result.status == "ok"


def test_missing_level_yields_unavailable_status():
    for a, b in ((None, 10.0), (10.0, None), (None, None)):
        result = observed_change("area", a, b, "local", "Gauge")
        assert result.status == "unavailable"
        assert result.change_mm == 0.0
        assert result.rate_mm_per_yr == 0.0
