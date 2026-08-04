"""Task 6.2 - Property 8 (uncertainty range brackets the point estimate).

Also includes a couple of example checks on the bracketing behaviour.
"""

import numpy as np
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra import numpy as hnp

from coastal_estimation.inundation import estimate_inundation
from coastal_estimation.uncertainty import compute_uncertainty

CONNECTIVITY = ("connected", "bathtub")


@st.composite
def scenarios(draw):
    rows = draw(st.integers(min_value=1, max_value=6))
    cols = draw(st.integers(min_value=1, max_value=6))
    shape = (rows, cols)
    dem = draw(
        hnp.arrays(
            dtype=np.float64,
            shape=shape,
            elements=st.floats(
                min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False
            ),
        )
    )
    region_mask = draw(hnp.arrays(dtype=bool, shape=shape))
    ocean_seed_mask = draw(hnp.arrays(dtype=bool, shape=shape))
    cell_area_km2 = draw(st.floats(min_value=0.0001, max_value=5.0))
    return dem, region_mask, ocean_seed_mask, cell_area_km2


# ---------------------------------------------------------------------------
# Property 8
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 8: Uncertainty range brackets the
# point estimate -- 0.0 <= low <= point_estimate <= high for non-negative
# dem_rmse and projection_ci.
# Validates: Requirements 6.6
@given(
    case=scenarios(),
    water_level=st.floats(min_value=-12.0, max_value=12.0),
    dem_rmse=st.floats(min_value=0.0, max_value=5.0),
    projection_ci=st.floats(min_value=0.0, max_value=5.0),
    connectivity=st.sampled_from(CONNECTIVITY),
)
def test_property_8_uncertainty_brackets_estimate(
    case, water_level, dem_rmse, projection_ci, connectivity
):
    dem, region, ocean, cell = case
    point = estimate_inundation(dem, region, ocean, water_level, cell, connectivity)
    low, high = compute_uncertainty(
        dem, region, ocean, water_level, cell, dem_rmse, projection_ci, connectivity
    )
    assert 0.0 <= low <= point + 1e-9
    assert point <= high + 1e-9


def test_zero_delta_collapses_to_point_estimate():
    dem = np.array([[-1.0, -1.0], [5.0, -1.0]])
    region = np.ones((2, 2), dtype=bool)
    ocean = np.zeros((2, 2), dtype=bool)
    ocean[0, 0] = True
    point = estimate_inundation(dem, region, ocean, 0.0, 1.0, "connected")
    low, high = compute_uncertainty(dem, region, ocean, 0.0, 1.0, 0.0, 0.0, "connected")
    assert low == point == high


def test_wider_delta_never_narrows_range():
    dem = np.linspace(-5, 5, 25).reshape(5, 5)
    region = np.ones((5, 5), dtype=bool)
    ocean = np.zeros((5, 5), dtype=bool)
    ocean[0, 0] = True
    low_narrow, high_narrow = compute_uncertainty(dem, region, ocean, 0.0, 1.0, 0.5, 0.0)
    low_wide, high_wide = compute_uncertainty(dem, region, ocean, 0.0, 1.0, 2.0, 1.0)
    assert low_wide <= low_narrow + 1e-9
    assert high_wide >= high_narrow - 1e-9
