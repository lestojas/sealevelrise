"""DEM datum reconciliation, provenance, and the fallback-approval gate (pure).

This module holds the *pure, side-effect-free* half of Task 9:

* **9.1 - vertical-datum reconciliation** (:func:`reconcile_elevation`): a small
  function that shifts DEM elevations so they share a common vertical datum with
  the ``Year_Water_Level`` before they are compared (Req 6.5).
* **DEM provenance + the fallback-approval gate** (the ``*_provenance`` builders
  and :func:`provenance_is_valid`): the rules that decide, per area, whether the
  Primary_DEM (FABDEM) was used or an *approved* Copernicus GLO-30 fallback was
  used, and that record full provenance for reproducibility (Req 12.1-12.5).

The *IO* half of Task 9 (actually downloading FABDEM/GLO-30 tiles, checking
coverage, and rewriting ``areas.json``) lives in
:mod:`coastal_estimation.dem_acquire`, which imports the pure helpers here.
Keeping the rules pure means Property 10 and the smoke tests can exercise them
without touching the network.

Beginner's mental model of "vertical datums"
--------------------------------------------
Elevations only mean something relative to a chosen zero surface (a *datum*).

* FABDEM heights are "meters above the EGM2008 **geoid**" (roughly, above global
  mean sea level).
* Our ``Year_Water_Level`` is measured from **MHHW** (Mean Higher High Water -
  the average daily higher high-tide line), a *tidal* datum.

Those two zeroes are not the same height, so before we can ask "is this ground
cell below the water level?" we must express both in ONE datum. We do that by
subtracting a per-area offset that says how high MHHW sits above the geoid.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

import numpy as np

from .models import Comparability, DemProvenance, DemUsed

# ---------------------------------------------------------------------------
# DEM catalogue constants (single source of truth for provenance values)
# ---------------------------------------------------------------------------
# The Primary_DEM used across all 20 areas for cross-area comparability.
FABDEM_SOURCE = "FABDEM"
# FABDEM v1-2 is the release the `fabdem` downloader pulls (data.bris.ac.uk).
FABDEM_VERSION = "1.2"
FABDEM_RESOLUTION_M = 30.0
# FABDEM's published vertical accuracy is close to ~1.5 m RMSE over open,
# bare-earth terrain (Hawker et al., 2022). Kept consistent with the seeded
# placeholder provenance already in areas.json.
FABDEM_VERTICAL_RMSE_M = 1.5

# The single approved DEM_Fallback: the Copernicus GLO-30 surface model that
# FABDEM is derived from. Used ONLY where FABDEM does not cover an area, and
# only after an approval is recorded (Req 12.3).
GLO30_SOURCE = "Copernicus GLO-30"
GLO30_RESOLUTION_M = 30.0
# Copernicus GLO-30's specified absolute vertical accuracy is < 4 m (LE90);
# we record ~4.0 m RMSE. It is a *surface* model (buildings/vegetation not
# removed), so it is less accurate for bare-earth inundation than FABDEM.
GLO30_VERTICAL_RMSE_M = 4.0

# FABDEM is free for academic / non-commercial use but REQUIRES attribution.
# The build records this string alongside the provenance (Req 12.5).
FABDEM_ATTRIBUTION = (
    "FABDEM (Forest And Buildings removed Copernicus DEM) v1.2, "
    "Hawker, L., Uhe, P., Paulo, L., Sosa, J., Savage, J., Sampson, C., "
    "Neal, J. (2022). A 30 m global map of elevation with forests and "
    "buildings removed. Environmental Research Letters, 17, 024016. "
    "Distributed by the University of Bristol under the "
    "CC BY-NC-SA 4.0 licence (academic/non-commercial; attribution required)."
)

# A cell of the extent is considered "covered" when at least this fraction of
# the area extent falls within available Primary_DEM (FABDEM) tiles.
COVERAGE_THRESHOLD = 0.999


# A value that is either a plain float or a NumPy array of floats. The datum
# reconciliation works elementwise so it accepts both a single elevation and a
# whole DEM grid.
Elevation = Union[float, np.ndarray]


# ---------------------------------------------------------------------------
# 9.1 - Vertical-datum reconciliation
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class DatumReconciliation:
    """Records how DEM elevations were shifted onto the water-level datum.

    ``geoid_to_mhhw_offset_m`` is the height (meters) of the MHHW tidal surface
    above the DEM's native geoid at this area. Reconciled elevation is::

        elevation_in_mhhw_datum = elevation_in_geoid - geoid_to_mhhw_offset_m

    ``provisional`` is ``True`` while the offset is a placeholder rather than a
    value from a real tidal-datum model, so downstream code and documentation
    can clearly flag the assumption (we never fabricate an authoritative datum).
    """

    source_datum: str          # the DEM's native datum, e.g. "EGM2008 geoid"
    target_datum: str          # the water-level datum, e.g. "MHHW"
    geoid_to_mhhw_offset_m: float
    provisional: bool
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "source_datum": self.source_datum,
            "target_datum": self.target_datum,
            "geoid_to_mhhw_offset_m": self.geoid_to_mhhw_offset_m,
            "provisional": self.provisional,
            "note": self.note,
        }


def reconcile_elevation(
    elevation_m: Elevation,
    reconciliation: DatumReconciliation,
) -> Elevation:
    """Shift DEM elevation(s) onto the water-level (MHHW) datum (Req 6.5).

    This is the single place that makes ``dem`` and ``Year_Water_Level``
    directly comparable. It subtracts the per-area geoid->MHHW offset so a
    reconciled elevation of ``0`` means "exactly at the MHHW line".

    Works elementwise, so it accepts either one elevation (``float``) or a whole
    DEM array (``np.ndarray``); NaN/nodata cells stay NaN.

    Parameters
    ----------
    elevation_m:
        Elevation(s) in the DEM's native (geoid) datum, in meters.
    reconciliation:
        The :class:`DatumReconciliation` describing the offset and datum names.

    Returns
    -------
    float or np.ndarray
        Elevation(s) expressed in the water-level datum (meters), matching the
        input type.
    """
    offset = reconciliation.geoid_to_mhhw_offset_m
    if isinstance(elevation_m, np.ndarray):
        # Elementwise subtraction; NaN - offset stays NaN, so nodata is preserved.
        return elevation_m - offset
    return float(elevation_m) - offset


def real_datum_reconciliation(
    area_id: str,
    tidal_datums: dict,
    *,
    mdt_m: float | None = None,
    source_datum: str = "EGM2008 geoid (FABDEM native)",
    target_datum: str = "MHHW",
) -> DatumReconciliation:
    """Build a REAL (non-provisional) datum reconciliation from tidal_datums.json.

    This replaces the provisional 0.0-m placeholder path with the real per-area
    geoid->MHHW offset computed from the open EOT20 ocean-tide model
    (:mod:`coastal_estimation.tidal_datum`). The offset is::

        geoid_to_mhhw_offset_m = MHHW_above_MSL + MDT   (MDT defaults to 0)

    where ``MHHW_above_MSL`` is read from ``tidal_datums.json`` and ``MDT`` (mean
    dynamic topography, i.e. MSL above the geoid) is the documented assumption
    that MSL == geoid (MDT == 0), overridable via ``mdt_m``.

    Parameters
    ----------
    area_id:
        The coastal area id to look up.
    tidal_datums:
        The dict returned by
        :func:`coastal_estimation.tidal_datum.load_tidal_datums`.
    mdt_m:
        Optional mean-dynamic-topography override (meters). ``None`` uses the
        value recorded in the datums file (default 0.0).

    Returns
    -------
    DatumReconciliation
        With ``provisional=False`` and the real offset.

    Raises
    ------
    ValueError
        If no real MHHW value exists for the area (so a caller can surface a
        "missing input" status per Req 6.8 rather than fabricate a datum). To
        fall back to the clearly-labelled 0.0 placeholder instead, call
        :func:`provisional_datum_reconciliation`.
    """
    # Imported lazily to keep the pure DEM rules independent of the tidal-datum
    # loader (and so importing `dem` never requires tidal_datums.json to exist).
    from .tidal_datum import geoid_to_mhhw_offset_m as _offset

    offset = _offset(tidal_datums, area_id, mdt_m=mdt_m)
    if offset is None:
        raise ValueError(
            f"No real MHHW tidal datum for area '{area_id}' in tidal_datums.json. "
            "Run `python -m coastal_estimation.tidal_datum`, or use "
            "provisional_datum_reconciliation() for a labelled placeholder."
        )
    rec = tidal_datums.get(area_id, {})
    mdt_used = mdt_m if mdt_m is not None else float(rec.get("mdt_assumption_m", 0.0))
    return DatumReconciliation(
        source_datum=source_datum,
        target_datum=target_datum,
        geoid_to_mhhw_offset_m=float(offset),
        provisional=False,
        note=(
            f"Real geoid->MHHW offset for area '{area_id}': "
            f"MHHW-above-MSL from the EOT20 ocean-tide model "
            f"(mhhw_above_msl_m={rec.get('mhhw_above_msl_m')}) + "
            f"MDT assumption {mdt_used} m (MSL~=geoid). "
            "See data/tidal_datums.json and docs/tidal-datum-source.md."
        ),
    )


def provisional_datum_reconciliation(
    area_id: str,
    *,
    geoid_to_mhhw_offset_m: float = 0.0,
    source_datum: str = "EGM2008 geoid (FABDEM native)",
    target_datum: str = "MHHW",
) -> DatumReconciliation:
    """Build a clearly-labelled PROVISIONAL datum reconciliation for an area.

    NOTE: the real per-area offset is now available from the open EOT20
    ocean-tide model via :func:`real_datum_reconciliation` (reading
    ``data/tidal_datums.json``). This provisional helper is retained ONLY as a
    clearly-labelled fallback (e.g. for tests, or an area with no computed
    datum): the offset is an *injectable* placeholder that defaults to ``0.0``
    m, and the record is marked ``provisional=True`` with an explanatory note so
    it is never mistaken for an authoritative figure.

    Parameters
    ----------
    area_id:
        The coastal area id (kept for API symmetry / future per-area lookup).
    geoid_to_mhhw_offset_m:
        The provisional offset to apply. Callers may inject a better estimate.
    """
    return DatumReconciliation(
        source_datum=source_datum,
        target_datum=target_datum,
        geoid_to_mhhw_offset_m=float(geoid_to_mhhw_offset_m),
        provisional=True,
        note=(
            "PROVISIONAL placeholder geoid->MHHW offset for area "
            f"'{area_id}'. Not an authoritative tidal datum: prefer "
            "real_datum_reconciliation() (real EOT20 MHHW from "
            "data/tidal_datums.json) for published results."
        ),
    )


# ---------------------------------------------------------------------------
# DEM provenance builders + the fallback-approval gate (Req 12.1-12.5)
# ---------------------------------------------------------------------------
def primary_provenance() -> DemProvenance:
    """Provenance for an area covered by the Primary_DEM (FABDEM).

    Comparable to every other primary area; no fallback approval needed.
    """
    return DemProvenance(
        primary_dem_covers=True,
        dem_used="primary",
        dem_source=FABDEM_SOURCE,
        dem_resolution_m=FABDEM_RESOLUTION_M,
        dem_vertical_rmse_m=FABDEM_VERTICAL_RMSE_M,
        comparability="comparable",
        fallback_approved_by=None,
    )


def fallback_provenance(fallback_approved_by: str) -> DemProvenance:
    """Provenance for an area using the approved Copernicus GLO-30 fallback.

    Raises
    ------
    ValueError
        If ``fallback_approved_by`` is empty. The gate REQUIRES a recorded
        approval before a fallback may be used (Req 12.3), so we refuse to
        build a fallback record without one.
    """
    if not fallback_approved_by or not fallback_approved_by.strip():
        raise ValueError(
            "A non-empty fallback approval is required before the Copernicus "
            "GLO-30 fallback may be used for an area (Req 12.3)."
        )
    return DemProvenance(
        primary_dem_covers=False,
        dem_used="fallback",
        dem_source=GLO30_SOURCE,
        dem_resolution_m=GLO30_RESOLUTION_M,
        dem_vertical_rmse_m=GLO30_VERTICAL_RMSE_M,
        comparability="reduced",
        fallback_approved_by=fallback_approved_by,
    )


def resolve_provenance(
    primary_dem_covers: bool,
    *,
    fallback_approved_by: str | None = None,
) -> DemProvenance:
    """The fallback-approval GATE (Req 12.3): decide the provenance for an area.

    * If FABDEM covers the area -> use the Primary_DEM (FABDEM) provenance.
    * If FABDEM does NOT cover the area:
        * and a fallback approval is recorded -> use the GLO-30 fallback
          provenance (reduced comparability), or
        * and NO approval is recorded -> raise, so the build HALTS the estimate
          for that area until an explicit approval is provided.

    Returns
    -------
    DemProvenance

    Raises
    ------
    ValueError
        When the area is not covered and no fallback approval was recorded.
    """
    if primary_dem_covers:
        return primary_provenance()
    if fallback_approved_by:
        return fallback_provenance(fallback_approved_by)
    raise ValueError(
        "Primary_DEM (FABDEM) does not adequately cover this area and no "
        "DEM_Fallback approval is recorded. Per Req 12.3 the estimate is "
        "halted until an explicit Copernicus GLO-30 approval is provided."
    )


def provenance_is_valid(prov: DemProvenance) -> bool:
    """Property 10 invariant: exactly one valid provenance shape (Req 12.1/4/5).

    Returns ``True`` iff ``prov`` matches EXACTLY one of:

    * **primary**: ``dem_used == "primary"`` AND ``dem_source == "FABDEM"`` AND
      ``comparability == "comparable"`` AND ``fallback_approved_by is None``; or
    * **approved fallback**: ``dem_used == "fallback"`` AND
      ``dem_source == "Copernicus GLO-30"`` AND ``comparability == "reduced"``
      AND a non-empty ``fallback_approved_by``.

    Any other combination (a fallback with no approval, a "primary" marked
    "reduced", an unexpected source, ...) is invalid.
    """
    if prov.dem_used == "primary":
        return (
            prov.dem_source == FABDEM_SOURCE
            and prov.comparability == "comparable"
            and prov.fallback_approved_by is None
        )
    if prov.dem_used == "fallback":
        return (
            prov.dem_source == GLO30_SOURCE
            and prov.comparability == "reduced"
            and bool(prov.fallback_approved_by)
            and str(prov.fallback_approved_by).strip() != ""
        )
    return False


__all__ = [
    # constants
    "FABDEM_SOURCE",
    "FABDEM_VERSION",
    "FABDEM_RESOLUTION_M",
    "FABDEM_VERTICAL_RMSE_M",
    "GLO30_SOURCE",
    "GLO30_RESOLUTION_M",
    "GLO30_VERTICAL_RMSE_M",
    "FABDEM_ATTRIBUTION",
    "COVERAGE_THRESHOLD",
    # datum reconciliation (9.1)
    "DatumReconciliation",
    "reconcile_elevation",
    "real_datum_reconciliation",
    "provisional_datum_reconciliation",
    # provenance + gate
    "DemUsed",
    "Comparability",
    "primary_provenance",
    "fallback_provenance",
    "resolve_provenance",
    "provenance_is_valid",
]
