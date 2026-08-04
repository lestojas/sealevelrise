"""Observed sea level change.

Computes the recent observed change in relative sea level for a coastal area
over the fixed five-year Reference_Period (2021 -> 2026), from the two observed
tide-gauge sea levels::

    change_mm      = level(2026) - level(2021)
    rate_mm_per_yr = change_mm / 5

and packages the result as an :class:`ObservedSeaLevelChange` record. The
``source_type`` (local gauge / regional proxy / satellite fallback) and the
``reduced_accuracy`` flag describe how trustworthy the value is: a regional
proxy or satellite fallback is flagged as reduced accuracy (Req 8.5, 8.7).

The two input levels are passed in explicitly (in millimeters, same datum), so
this function is pure and testable now; the real UHSLC/PSMSL fetch that supplies
them is wired in later (Task 10). When the levels are unavailable, pass
``None`` for either level to get an ``unavailable`` record (Req 8.8).
"""

from __future__ import annotations

from typing import Optional

from .models import ObservedSeaLevelChange, ReferencePeriod, SourceType

# The Reference_Period is fixed by Requirement 8.1.
REFERENCE_START_YEAR = 2021
REFERENCE_END_YEAR = 2026
REFERENCE_SPAN_YEARS = REFERENCE_END_YEAR - REFERENCE_START_YEAR  # 5

# Which source types are considered "reduced accuracy" (proxy/fallback).
_REDUCED_ACCURACY_SOURCES = {"regional_proxy", "satellite_fallback"}


def observed_change(
    area_id: str,
    level_2021_mm: Optional[float],
    level_2026_mm: Optional[float],
    source_type: SourceType,
    observation_source: str,
) -> ObservedSeaLevelChange:
    """Build an :class:`ObservedSeaLevelChange` for one area.

    Parameters
    ----------
    area_id:
        The coastal area's stable id.
    level_2021_mm, level_2026_mm:
        Observed relative sea levels (mm) at the start/end of the reference
        period, in a common datum. If either is ``None`` the data is treated as
        unavailable and an ``unavailable`` record is returned (Req 8.8).
    source_type:
        ``"local"``, ``"regional_proxy"`` or ``"satellite_fallback"``.
    observation_source:
        The station name or altimetry product used.

    Returns
    -------
    ObservedSeaLevelChange
        With ``change_mm = level(2026) - level(2021)`` and
        ``rate_mm_per_yr = change_mm / 5`` when data is available, or a zeroed
        ``status == "unavailable"`` record otherwise.
    """
    reference_period = ReferencePeriod(REFERENCE_START_YEAR, REFERENCE_END_YEAR)
    # A proxy or satellite source is inherently reduced-accuracy.
    reduced_accuracy = source_type in _REDUCED_ACCURACY_SOURCES

    if level_2021_mm is None or level_2026_mm is None:
        # No observational data over the reference period -> cannot report.
        return ObservedSeaLevelChange(
            area_id=area_id,
            reference_period=reference_period,
            change_mm=0.0,
            rate_mm_per_yr=0.0,
            source_type=source_type,
            observation_source=observation_source,
            reduced_accuracy=reduced_accuracy,
            status="unavailable",
        )

    change_mm = level_2026_mm - level_2021_mm
    rate_mm_per_yr = change_mm / REFERENCE_SPAN_YEARS

    return ObservedSeaLevelChange(
        area_id=area_id,
        reference_period=reference_period,
        change_mm=change_mm,
        rate_mm_per_yr=rate_mm_per_yr,
        source_type=source_type,
        observation_source=observation_source,
        reduced_accuracy=reduced_accuracy,
        status="ok",
    )
