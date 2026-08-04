"""Task 3.3 - validation tests for the static data registries.

Assert the registries have the exact expected shape:
* exactly 20 coastal areas, split 7 (Davao Region) + 13 (Nationwide);
* every area parses into a CoastalArea (via the loader) with a sane extent;
* exactly 3 scenarios, and their global-SLR-by-2100 values are ordered
  low <= intermediate <= high (0.44 <= 0.56 <= 0.77 m).

_Requirements: 4.1, 4.2, 11.4_
"""

from coastal_estimation.registry import load_areas, load_scenarios

# The authoritative 20 area names from Requirement 4.
EXPECTED_DAVAO = {
    "Davao City",
    "Digos City",
    "Panabo City",
    "Tagum City",
    "Island Garden City of Samal",
    "Mati City",
    "Malita",
}
EXPECTED_NATIONWIDE = {
    "Manila",
    "San Fernando City",
    "Currimao",
    "Legazpi City",
    "Puerto Princesa City",
    "Cebu City",
    "Tacloban City",
    "Iloilo City",
    "Dumaguete City",
    "Zamboanga City",
    "General Santos City",
    "Surigao City",
    "Jolo",
}


def test_exactly_twenty_areas():
    areas = load_areas()
    assert len(areas) == 20


def test_area_grouping_seven_davao_thirteen_nationwide():
    areas = load_areas()
    davao = [a for a in areas if a.group == "Davao Region"]
    nationwide = [a for a in areas if a.group == "Nationwide"]
    assert len(davao) == 7
    assert len(nationwide) == 13
    assert {a.name for a in davao} == EXPECTED_DAVAO
    assert {a.name for a in nationwide} == EXPECTED_NATIONWIDE


def test_area_ids_are_unique():
    areas = load_areas()
    ids = [a.id for a in areas]
    assert len(ids) == len(set(ids))


def test_area_extents_are_well_formed():
    # Each bounding box must have min < max on both axes and contain its center.
    for a in load_areas():
        e = a.extent
        assert e.min_lat < e.max_lat
        assert e.min_lon < e.max_lon
        assert e.min_lat <= a.center.lat <= e.max_lat
        assert e.min_lon <= a.center.lon <= e.max_lon


def test_area_source_types_are_valid():
    valid = {"local", "regional_proxy", "satellite_fallback"}
    for a in load_areas():
        assert a.source_type in valid
        assert a.associated_station  # non-empty


def test_exactly_three_scenarios():
    scenarios = load_scenarios()
    assert len(scenarios) == 3
    assert {s.id for s in scenarios} == {"low", "intermediate", "high"}


def test_scenario_slr_2100_ordered_low_le_intermediate_le_high():
    by_id = {s.id: s for s in load_scenarios()}
    low = by_id["low"].scenario_info.slr_2100_m.value_m
    intermediate = by_id["intermediate"].scenario_info.slr_2100_m.value_m
    high = by_id["high"].scenario_info.slr_2100_m.value_m
    assert low <= intermediate <= high
    # The exact documented AR6 central values.
    assert (low, intermediate, high) == (0.44, 0.56, 0.77)


def test_scenario_info_attributes_ar6():
    for s in load_scenarios():
        assert "AR6" in s.scenario_info.source
        # likely ranges should bracket the central value on both metrics
        w = s.scenario_info.warming_2100
        assert w.likely_range_c.low <= w.value_c <= w.likely_range_c.high
        slr = s.scenario_info.slr_2100_m
        assert slr.likely_range_m.low <= slr.value_m <= slr.likely_range_m.high
