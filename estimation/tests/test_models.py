"""Task 2.2 - unit tests for Python model JSON serialization round-trips.

Each dataclass should serialize to a plain dict (JSON-friendly) and parse back
to an equivalent object, including the nested ``inputs`` / ``dem_provenance`` /
``scenario_info`` records. We verify equality by comparing dataclass instances
directly (dataclasses implement ``__eq__``), and also confirm the dict survives
a real ``json.dumps``/``json.loads`` cycle.

_Requirements: 6.7_
"""

import json

from coastal_estimation.models import (
    AnalysisYear,
    CoastalArea,
    DemProvenance,
    EstimateInputs,
    Extent,
    InundationEstimate,
    LandAreaSeries,
    LatLon,
    ObservedSeaLevelChange,
    Range,
    ReferencePeriod,
    ScenarioInfo,
    SeriesPoint,
    Slr2100,
    SlrScenario,
    Uncertainty,
    Warming2100,
    YearWaterLevel,
    year_kind,
)


def _roundtrip(obj):
    """Serialize -> json string -> dict -> object, and return the rebuilt obj."""
    d = obj.to_dict()
    # Must survive a real JSON encode/decode (no non-serializable values).
    reloaded = json.loads(json.dumps(d))
    return type(obj).from_dict(reloaded)


def test_coastal_area_roundtrip():
    area = CoastalArea(
        id="davao-city",
        name="Davao City",
        province="Davao del Sur",
        group="Davao Region",
        associated_station="Davao",
        source_type="local",
        center=LatLon(7.07, 125.61),
        extent=Extent(6.87, 125.41, 7.27, 125.81),
        dem_provenance=DemProvenance(
            primary_dem_covers=True,
            dem_used="primary",
            dem_source="FABDEM",
            dem_resolution_m=30.0,
            dem_vertical_rmse_m=1.5,
            comparability="comparable",
            fallback_approved_by=None,
        ),
    )
    assert _roundtrip(area) == area


def test_coastal_area_fallback_provenance_roundtrip():
    prov = DemProvenance(
        primary_dem_covers=False,
        dem_used="fallback",
        dem_source="Copernicus GLO-30",
        dem_resolution_m=30.0,
        dem_vertical_rmse_m=4.0,
        comparability="reduced",
        fallback_approved_by="researcher:jdoe",
    )
    assert DemProvenance.from_dict(prov.to_dict()) == prov


def test_slr_scenario_roundtrip():
    scenario = SlrScenario(
        id="low",
        label="Low (SSP1-2.6)",
        ipcc_basis="SSP1-2.6",
        cc_pollution_setting="Low / moderate cuts",
        scenario_info=ScenarioInfo(
            storyline="Strong cuts; CO2 net zero ~2075",
            warming_2100=Warming2100(1.8, Range(1.3, 2.4)),
            slr_2100_m=Slr2100(0.44, Range(0.32, 0.62)),
            source="IPCC Sixth Assessment Report (AR6)",
        ),
    )
    assert _roundtrip(scenario) == scenario


def test_analysis_year_roundtrip_and_for_year():
    ay = AnalysisYear.for_year(2030)
    assert ay.kind == "projected"
    assert _roundtrip(ay) == ay
    assert AnalysisYear.for_year(2021).kind == "observed"


def test_year_water_level_roundtrip():
    wl = YearWaterLevel(
        area_id="manila",
        year=2050,
        scenario_id="high",
        mhhw_baseline_m=0.6,
        sea_level_component_m=0.3,
        water_level_m=0.9,
        vertical_datum="MHHW",
    )
    assert _roundtrip(wl) == wl


def test_year_water_level_observed_null_scenario_roundtrip():
    wl = YearWaterLevel(
        area_id="manila",
        year=2021,
        scenario_id=None,
        mhhw_baseline_m=0.6,
        sea_level_component_m=0.01,
        water_level_m=0.61,
        vertical_datum="MHHW",
    )
    assert _roundtrip(wl) == wl


def test_inundation_estimate_roundtrip_with_nested_inputs():
    est = InundationEstimate(
        area_id="davao-city",
        year=2040,
        scenario_id="intermediate",
        status="ok",
        value_km2=12.3,
        uncertainty=Uncertainty(10.1, 14.7),
        method="connected",
        bathtub_km2=15.0,
        missing_input=None,
        inputs=EstimateInputs(
            dem_used="primary",
            dem_source="FABDEM",
            dem_resolution_m=30.0,
            dem_vertical_rmse_m=1.5,
            comparability="comparable",
            vertical_datum="EGM2008->MHHW",
            tidal_datum="MHHW",
            slr_scenario="intermediate",
            connectivity_rule="connected",
            year_kind="projected",
            water_level_m=0.72,
        ),
    )
    assert _roundtrip(est) == est


def test_inundation_estimate_missing_input_roundtrip():
    est = InundationEstimate(
        area_id="jolo",
        year=2030,
        scenario_id="low",
        status="missing_input",
        value_km2=0.0,
        uncertainty=Uncertainty(0.0, 0.0),
        method="connected",
        bathtub_km2=None,
        missing_input="projected_rslr",
        inputs=EstimateInputs(
            dem_used="primary",
            dem_source="FABDEM",
            dem_resolution_m=30.0,
            dem_vertical_rmse_m=1.5,
            comparability="comparable",
            vertical_datum="EGM2008->MHHW",
            tidal_datum="MHHW",
            slr_scenario="low",
            connectivity_rule="connected",
            year_kind="projected",
            water_level_m=0.0,
        ),
    )
    rebuilt = _roundtrip(est)
    assert rebuilt == est
    assert rebuilt.status == "missing_input"
    assert rebuilt.missing_input == "projected_rslr"


def test_land_area_series_roundtrip():
    series = LandAreaSeries(
        area_id="cebu-city",
        scenario_id="high",
        points=[
            SeriesPoint(year, year_kind(year), float(i), Uncertainty(float(i) - 1, float(i) + 1))
            for i, year in enumerate((2021, 2026, 2030, 2040, 2050))
        ],
    )
    rebuilt = _roundtrip(series)
    assert rebuilt == series
    assert len(rebuilt.points) == 5


def test_observed_sea_level_change_roundtrip():
    obs = ObservedSeaLevelChange(
        area_id="davao-city",
        reference_period=ReferencePeriod(2021, 2026),
        change_mm=20.0,
        rate_mm_per_yr=4.0,
        source_type="local",
        observation_source="Davao",
        reduced_accuracy=False,
        status="ok",
    )
    assert _roundtrip(obs) == obs


def test_observed_sea_level_change_unavailable_roundtrip():
    obs = ObservedSeaLevelChange(
        area_id="surigao-city",
        reference_period=ReferencePeriod(2021, 2026),
        change_mm=0.0,
        rate_mm_per_yr=0.0,
        source_type="satellite_fallback",
        observation_source="satellite altimetry",
        reduced_accuracy=True,
        status="unavailable",
    )
    assert _roundtrip(obs) == obs
