"""Task 9.4 & 9.5 - DEM provenance property + coverage/fallback gate tests.

Contains:

* **Property 10** (single Hypothesis test, >= 100 iterations): the Primary_DEM
  (FABDEM) is used unless an *approved* fallback is recorded - a provenance
  invariant over every area/estimate record (9.4).
* **Example / smoke tests** (9.5): the fallback-approval gate halts an uncovered
  area until approval is recorded, produces a ``comparability == "reduced"``
  record afterwards, and the FABDEM version/attribution is recorded; plus a
  sanity check that the persisted ``areas.json`` provenance all satisfies the
  invariant, and that datum reconciliation (9.1) round-trips.
"""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from coastal_estimation import dem as dem_rules
from coastal_estimation.dem import (
    DatumReconciliation,
    fallback_provenance,
    primary_provenance,
    provenance_is_valid,
    provisional_datum_reconciliation,
    reconcile_elevation,
    resolve_provenance,
)
from coastal_estimation.models import DemProvenance
from coastal_estimation.registry import load_areas


# ---------------------------------------------------------------------------
# A strategy that builds arbitrary DemProvenance records, spanning both valid
# provenance shapes AND many invalid ones (wrong source, missing approval,
# primary-marked-reduced, unknown dem_used, ...), so Property 10 is exercised
# against the full space rather than just the happy path.
# ---------------------------------------------------------------------------
_SOURCES = st.sampled_from(
    [dem_rules.FABDEM_SOURCE, dem_rules.GLO30_SOURCE, "SRTM", "CoastalDEM", ""]
)
_APPROVALS = st.one_of(
    st.none(),
    st.just(""),
    st.just("   "),
    st.text(min_size=1, max_size=40),
)


@st.composite
def provenance_records(draw) -> DemProvenance:
    return DemProvenance(
        primary_dem_covers=draw(st.booleans()),
        dem_used=draw(st.sampled_from(["primary", "fallback", "other"])),
        dem_source=draw(_SOURCES),
        dem_resolution_m=draw(st.floats(min_value=1.0, max_value=90.0)),
        dem_vertical_rmse_m=draw(st.floats(min_value=0.0, max_value=10.0)),
        comparability=draw(st.sampled_from(["comparable", "reduced"])),
        fallback_approved_by=draw(_APPROVALS),
    )


def _matches_primary(p: DemProvenance) -> bool:
    return (
        p.dem_used == "primary"
        and p.dem_source == dem_rules.FABDEM_SOURCE
        and p.comparability == "comparable"
        and p.fallback_approved_by is None
    )


def _matches_approved_fallback(p: DemProvenance) -> bool:
    return (
        p.dem_used == "fallback"
        and p.dem_source == dem_rules.GLO30_SOURCE
        and p.comparability == "reduced"
        and bool(p.fallback_approved_by)
        and str(p.fallback_approved_by).strip() != ""
    )


# ---------------------------------------------------------------------------
# Property 10
# ---------------------------------------------------------------------------
# Feature: coastal-sealevel-map, Property 10: Primary_DEM (FABDEM) is used
# unless an approved fallback is recorded -- every provenance record satisfies
# EXACTLY ONE of the primary (FABDEM, comparable, no approval) or
# approved-fallback (GLO-30, reduced, non-null approval) shapes; no fallback
# without approval and no "primary" marked "reduced".
# Validates: Requirements 12.1, 12.4, 12.5
@given(prov=provenance_records())
def test_property_10_primary_unless_approved_fallback(prov):
    is_primary = _matches_primary(prov)
    is_fallback = _matches_approved_fallback(prov)

    # The validator agrees with "matches exactly one accepted shape".
    assert provenance_is_valid(prov) == (is_primary or is_fallback)

    # The two accepted shapes are mutually exclusive (exactly one, never both).
    assert not (is_primary and is_fallback)

    # A fallback record is only valid when an approval is recorded (Req 12.3),
    # and a "primary" record is never marked "reduced".
    if prov.dem_used == "fallback" and not (
        prov.fallback_approved_by and str(prov.fallback_approved_by).strip()
    ):
        assert not provenance_is_valid(prov)
    if prov.dem_used == "primary" and prov.comparability == "reduced":
        assert not provenance_is_valid(prov)


# ---------------------------------------------------------------------------
# 9.5 - example / smoke tests for the coverage + fallback gate
# ---------------------------------------------------------------------------
def test_primary_provenance_is_valid_and_comparable():
    p = primary_provenance()
    assert p.dem_used == "primary"
    assert p.dem_source == "FABDEM"
    assert p.comparability == "comparable"
    assert p.fallback_approved_by is None
    assert provenance_is_valid(p)


def test_uncovered_area_halts_without_approval():
    # Req 12.3: an uncovered area produces NO estimate/provenance until an
    # explicit fallback approval is recorded -> the gate raises.
    with pytest.raises(ValueError):
        resolve_provenance(False, fallback_approved_by=None)
    with pytest.raises(ValueError):
        resolve_provenance(False, fallback_approved_by="   ")


def test_uncovered_area_uses_reduced_fallback_after_approval():
    # Once an approval is recorded, the fallback record is produced and marked
    # reduced-comparability (Req 12.4) with the approval retained (Req 12.3/5).
    approval = "owner-approved GLO-30 fallback for coverage gap"
    p = resolve_provenance(False, fallback_approved_by=approval)
    assert p.dem_used == "fallback"
    assert p.dem_source == "Copernicus GLO-30"
    assert p.comparability == "reduced"
    assert p.fallback_approved_by == approval
    assert provenance_is_valid(p)


def test_fallback_builder_rejects_empty_approval():
    with pytest.raises(ValueError):
        fallback_provenance("")


def test_fabdem_attribution_and_version_recorded():
    # The FABDEM version + attribution must be available for the NOTICES file
    # (FABDEM's academic/non-commercial licence requires attribution).
    assert dem_rules.FABDEM_VERSION == "1.2"
    assert "FABDEM" in dem_rules.FABDEM_ATTRIBUTION
    assert "attribution required" in dem_rules.FABDEM_ATTRIBUTION.lower()


def test_persisted_areas_json_provenance_all_valid():
    # Every area actually written to areas.json satisfies the Property 10
    # invariant (guards against a bad provenance refresh).
    areas = load_areas()
    assert len(areas) == 20
    for area in areas:
        assert provenance_is_valid(area.dem_provenance), area.id


# ---------------------------------------------------------------------------
# 9.1 - datum reconciliation examples
# ---------------------------------------------------------------------------
def test_datum_reconciliation_shifts_by_offset():
    rec = provisional_datum_reconciliation("davao-city", geoid_to_mhhw_offset_m=0.8)
    assert rec.provisional is True
    # A 2.0 m geoid elevation becomes 1.2 m relative to an MHHW that sits 0.8 m
    # above the geoid.
    assert reconcile_elevation(2.0, rec) == pytest.approx(1.2)


def test_datum_reconciliation_preserves_nan_and_array_shape():
    rec = DatumReconciliation(
        source_datum="EGM2008 geoid",
        target_datum="MHHW",
        geoid_to_mhhw_offset_m=1.0,
        provisional=True,
    )
    out = reconcile_elevation(np.array([0.0, np.nan, 3.0]), rec)
    assert out.shape == (3,)
    assert out[0] == pytest.approx(-1.0)
    assert np.isnan(out[1])          # nodata stays nodata
    assert out[2] == pytest.approx(2.0)


def test_zero_offset_is_identity():
    rec = provisional_datum_reconciliation("manila")  # default offset 0.0
    assert rec.geoid_to_mhhw_offset_m == 0.0
    assert reconcile_elevation(5.5, rec) == pytest.approx(5.5)
