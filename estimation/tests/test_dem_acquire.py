"""Task 9.5 - smoke tests for the FABDEM coverage check + fallback gate (no IO).

These exercise :mod:`coastal_estimation.dem_acquire` against a *synthetic*
tile index so no network access is required. They verify:

* a fully-tiled extent reports coverage ~1.0 and resolves to the FABDEM primary
  provenance, and
* an extent whose tiles are missing reports low coverage and, under the
  pre-approved fallback, resolves to a reduced-comparability GLO-30 record - and
  halts (raises) when fallback approval is disabled (Req 12.2, 12.3).

``geopandas`` / ``shapely`` are only needed here (they ship with the ``fabdem``
extra), so the module is skipped when they are unavailable.
"""

import pytest

pytest.importorskip("geopandas")
pytest.importorskip("shapely")

from geopandas import GeoDataFrame  # noqa: E402
from shapely.geometry import box  # noqa: E402

from coastal_estimation import dem_acquire  # noqa: E402
from coastal_estimation.dem import COVERAGE_THRESHOLD, provenance_is_valid  # noqa: E402
from coastal_estimation.models import CoastalArea, Extent, LatLon  # noqa: E402


def _tile_index(one_degree_corners):
    """Build a synthetic FABDEM tile index GeoDataFrame from SW corners.

    Each corner ``(lat, lon)`` becomes a 1x1 degree square tile, matching how
    the real index is shaped (with a ``file_name`` column).
    """
    geoms = [box(lon, lat, lon + 1, lat + 1) for (lat, lon) in one_degree_corners]
    names = [
        f"N{lat:02d}E{lon:03d}_FABDEM_V1-2.tif" for (lat, lon) in one_degree_corners
    ]
    return GeoDataFrame({"file_name": names}, geometry=geoms, crs=4326)


def _area(extent: Extent, area_id: str = "test-area") -> CoastalArea:
    return CoastalArea(
        id=area_id,
        name="Test",
        province="Test",
        group="Nationwide",
        associated_station="Test",
        source_type="local",
        center=LatLon(lat=(extent.min_lat + extent.max_lat) / 2,
                      lon=(extent.min_lon + extent.max_lon) / 2),
        extent=extent,
        dem_provenance=dem_acquire.dem_rules.primary_provenance(),
    )


def test_covered_extent_reports_full_coverage_and_primary():
    # Extent fully inside a single available tile (N07E125).
    index = _tile_index([(7, 125)])
    area = _area(Extent(min_lat=7.1, min_lon=125.1, max_lat=7.4, max_lon=125.4))

    fraction, tiles = dem_acquire.fabdem_coverage(area, index)
    assert fraction == pytest.approx(1.0)
    assert tiles == ["N07E125_FABDEM_V1-2.tif"]

    result = dem_acquire.process_area(area, index, download_clips=False)
    assert result.primary_dem_covers is True
    assert result.dem_used == "primary"
    assert result.provenance.dem_source == "FABDEM"
    assert provenance_is_valid(result.provenance)


def test_uncovered_extent_uses_reduced_fallback_when_approved():
    # No tiles exist for this extent -> coverage 0.0.
    empty_index = _tile_index([(50, 10)])  # a tile far away
    area = _area(Extent(min_lat=7.1, min_lon=125.1, max_lat=7.4, max_lon=125.4))

    fraction, tiles = dem_acquire.fabdem_coverage(area, empty_index)
    assert fraction == 0.0
    assert fraction < COVERAGE_THRESHOLD
    assert tiles == []

    # With the pre-approved fallback (and clips disabled so no GLO-30 download),
    # the gate resolves to a reduced-comparability GLO-30 record.
    result = dem_acquire.process_area(
        area, empty_index, download_clips=False, auto_approve_fallback=True
    )
    assert result.primary_dem_covers is False
    assert result.dem_used == "fallback"
    assert result.provenance.dem_source == "Copernicus GLO-30"
    assert result.provenance.comparability == "reduced"
    assert result.provenance.fallback_approved_by  # non-empty approval recorded
    assert provenance_is_valid(result.provenance)


def test_uncovered_extent_halts_without_fallback_approval():
    # Req 12.3: with fallback approval disabled, an uncovered area halts (raises)
    # rather than silently producing an estimate.
    empty_index = _tile_index([(50, 10)])
    area = _area(Extent(min_lat=7.1, min_lon=125.1, max_lat=7.4, max_lon=125.4))
    with pytest.raises(ValueError):
        dem_acquire.process_area(
            area, empty_index, download_clips=False, auto_approve_fallback=False
        )


def test_partial_coverage_below_threshold_triggers_fallback():
    # Extent spans two 1-degree cells but only one tile exists -> ~50% coverage.
    index = _tile_index([(7, 125)])  # only the eastern half is tiled
    area = _area(Extent(min_lat=7.2, min_lon=124.5, max_lat=7.8, max_lon=125.5))
    fraction, _ = dem_acquire.fabdem_coverage(area, index)
    assert 0.0 < fraction < 1.0
    assert fraction < COVERAGE_THRESHOLD
    result = dem_acquire.process_area(area, index, download_clips=False)
    assert result.dem_used == "fallback"
    assert result.provenance.comparability == "reduced"
