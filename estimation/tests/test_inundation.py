"""Task 5.2-5.7 - property and example tests for the inundation core.

Contains Properties 1, 3, 4, 6, 7 (each a single Hypothesis test, >= 100
iterations) plus example unit tests on small hand-built DEMs with known answers.
"""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra import numpy as hnp

from coastal_estimation.inundation import (
    bathtub_area,
    estimate_inundation,
    round1,
)

CONNECTIVITY = ("connected", "bathtub")


@st.composite
def scenarios(draw):
    """Generate a random (dem, region_mask, ocean_seed_mask, cell_area) case.

    Small grids keep connected-components fast while still exercising edge
    cases: flat regions, all-below, all-above, isolated pits, and coastal vs.
    inland seeds. Some DEM cells may be NaN (nodata).
    """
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
    # Inject NaN (nodata) into a random subset of cells so we exercise the
    # nodata path. (Hypothesis forbids allow_nan together with min/max bounds,
    # so we add NaNs via a separate boolean mask.)
    nan_mask = draw(hnp.arrays(dtype=bool, shape=shape))
    dem = np.where(nan_mask, np.nan, dem)

    region_mask = draw(hnp.arrays(dtype=bool, shape=shape))
    ocean_seed_mask = draw(hnp.arrays(dtype=bool, shape=shape))
    cell_area_km2 = draw(st.floats(min_value=0.0001, max_value=5.0))
    return dem, region_mask, ocean_seed_mask, cell_area_km2


# ---------------------------------------------------------------------------
# Property 1
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 1: Inundated area is monotonic in
# water level -- for w1 <= w2, area(w1) <= area(w2) for the same connectivity
# rule.
# Validates: Requirements 6.1, 6.4
@given(
    case=scenarios(),
    w1=st.floats(min_value=-12.0, max_value=12.0),
    delta=st.floats(min_value=0.0, max_value=24.0),
    connectivity=st.sampled_from(CONNECTIVITY),
)
def test_property_1_monotonic_in_water_level(case, w1, delta, connectivity):
    dem, region, ocean, cell = case
    w2 = w1 + delta  # w2 >= w1
    a1 = estimate_inundation(dem, region, ocean, w1, cell, connectivity)
    a2 = estimate_inundation(dem, region, ocean, w2, cell, connectivity)
    assert a1 <= a2 + 1e-9


# ---------------------------------------------------------------------------
# Property 3
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 3: Hydrologically-connected area never
# exceeds bathtub area -- connected area <= bathtub area for identical inputs.
# Validates: Requirements 6.3, 7.3
@given(case=scenarios(), water_level=st.floats(min_value=-12.0, max_value=12.0))
def test_property_3_connected_le_bathtub(case, water_level):
    dem, region, ocean, cell = case
    connected = estimate_inundation(dem, region, ocean, water_level, cell, "connected")
    bathtub = bathtub_area(dem, region, water_level, cell)
    assert connected <= bathtub + 1e-9


# ---------------------------------------------------------------------------
# Property 4
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 4: Area is non-negative and bounded by
# the region's total area -- 0.0 <= area <= total_region_area.
# Validates: Requirements 5.2, 6.4
@given(
    case=scenarios(),
    water_level=st.floats(min_value=-12.0, max_value=12.0),
    connectivity=st.sampled_from(CONNECTIVITY),
)
def test_property_4_non_negative_and_bounded(case, water_level, connectivity):
    dem, region, ocean, cell = case
    area = estimate_inundation(dem, region, ocean, water_level, cell, connectivity)
    total_region_area = int(np.count_nonzero(region)) * cell
    assert area >= 0.0
    # Compare at the one-decimal display granularity: since the raw inundated
    # area never exceeds the raw region area and rounding is monotone, the
    # rounded area cannot exceed the rounded region-area bound.
    assert area <= round1(total_region_area) + 1e-9


# ---------------------------------------------------------------------------
# Property 6
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 6: Determinism / reproducibility --
# identical inputs yield identical outputs; the recorded inputs reproduce the
# value.
# Validates: Requirements 6.7
@given(
    case=scenarios(),
    water_level=st.floats(min_value=-12.0, max_value=12.0),
    connectivity=st.sampled_from(CONNECTIVITY),
)
def test_property_6_determinism(case, water_level, connectivity):
    dem, region, ocean, cell = case
    first = estimate_inundation(dem, region, ocean, water_level, cell, connectivity)
    # Record the inputs (as the reproducibility record would) and re-run.
    recorded = {
        "dem": dem.copy(),
        "region_mask": region.copy(),
        "ocean_seed_mask": ocean.copy(),
        "water_level": water_level,
        "cell_area_km2": cell,
        "connectivity": connectivity,
    }
    reproduced = estimate_inundation(
        recorded["dem"],
        recorded["region_mask"],
        recorded["ocean_seed_mask"],
        recorded["water_level"],
        recorded["cell_area_km2"],
        recorded["connectivity"],
    )
    assert first == reproduced


# ---------------------------------------------------------------------------
# Property 7
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 7: One-decimal rounding -- the
# displayed/recorded value is `a` rounded to one decimal; |displayed - a| <=
# 0.05.
# Validates: Requirements 5.11
@given(a=st.floats(min_value=0.0, max_value=1_000_000.0))
def test_property_7_one_decimal_rounding(a):
    displayed = round1(a)
    # Rounded to exactly one decimal place: 10*value is (numerically) an integer.
    scaled = displayed * 10.0
    assert abs(scaled - round(scaled)) < 1e-6
    # And the rounding error never exceeds half a tenth.
    assert abs(displayed - a) <= 0.05 + 1e-9


# ---------------------------------------------------------------------------
# Example unit tests (Task 5.7) - hand-built DEMs with known answers
# ---------------------------------------------------------------------------
def test_isolated_pit_excluded_by_connectivity():
    # 5x5 grid. Column 0 is open sea (low). An isolated pit sits at (2,3),
    # fully surrounded (including diagonals) by high ground, so it has no path
    # to the sea even under 8-connectivity.
    dem = np.array(
        [
            [-1.0, 5.0, 5.0, 5.0, 5.0],
            [-1.0, 5.0, 5.0, 5.0, 5.0],
            [-1.0, 5.0, 5.0, -2.0, 5.0],  # (2,3) is a deep isolated pit
            [-1.0, 5.0, 5.0, 5.0, 5.0],
            [-1.0, 5.0, 5.0, 5.0, 5.0],
        ]
    )
    region = np.ones((5, 5), dtype=bool)
    ocean = np.zeros((5, 5), dtype=bool)
    ocean[:, 0] = True  # left column is the sea
    wl = 0.0
    cell = 1.0  # 1 km^2 per cell

    # Bathtub counts all below-0 cells: the 5 sea cells + the isolated pit = 6.
    assert bathtub_area(dem, region, wl, cell) == pytest.approx(6.0)
    # Connected excludes the isolated pit: only the 5 connected sea cells = 5.
    connected = estimate_inundation(dem, region, ocean, wl, cell, "connected")
    assert connected == pytest.approx(5.0)


def test_connected_channel_reaches_inland_cell():
    # A below-water channel from the sea reaches an inland cell -> it counts.
    dem = np.array(
        [
            [-1.0, -1.0, 5.0],
            [5.0, -1.0, 5.0],
            [5.0, -1.0, -1.0],
        ]
    )
    region = np.ones((3, 3), dtype=bool)
    ocean = np.zeros((3, 3), dtype=bool)
    ocean[0, 0] = True
    wl = 0.0
    cell = 2.0  # 2 km^2 per cell
    # Below-water cells: (0,0),(0,1),(1,1),(2,1),(2,2) = 5 cells, all connected.
    connected = estimate_inundation(dem, region, ocean, wl, cell, "connected")
    assert connected == pytest.approx(10.0)  # 5 * 2 km^2


def test_region_mask_limits_counted_cells():
    dem = np.full((2, 2), -1.0)  # everything below water
    region = np.array([[True, True], [False, False]])  # only top row in region
    ocean = np.array([[True, False], [False, False]])
    cell = 1.0
    # Only the 2 in-region below-water cells count (connected to the sea seed).
    assert estimate_inundation(dem, region, ocean, 0.0, cell, "connected") == pytest.approx(2.0)


def test_all_above_water_yields_zero():
    dem = np.full((3, 3), 10.0)
    region = np.ones((3, 3), dtype=bool)
    ocean = np.ones((3, 3), dtype=bool)
    assert estimate_inundation(dem, region, ocean, 0.0, 1.0, "connected") == 0.0
    assert bathtub_area(dem, region, 0.0, 1.0) == 0.0


def test_nan_cells_are_not_counted():
    dem = np.array([[np.nan, -1.0], [-1.0, -1.0]])
    region = np.ones((2, 2), dtype=bool)
    ocean = np.zeros((2, 2), dtype=bool)
    ocean[0, 1] = True
    # The NaN cell is excluded; the 3 real below-water cells count.
    assert estimate_inundation(dem, region, ocean, 0.0, 1.0, "connected") == pytest.approx(3.0)


def test_rounding_boundaries_match_design_examples():
    # 12.34 -> 12.3 and 12.35 -> 12.4 (half-up), per the design.
    assert round1(12.34) == 12.3
    assert round1(12.35) == 12.4
    assert round1(0.05) == 0.1
    assert round1(0.04) == 0.0
