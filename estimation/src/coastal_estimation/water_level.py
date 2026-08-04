"""Year_Water_Level model.

The ``Year_Water_Level`` (WL) is the single scalar (in meters) that drives BOTH
the Climate Central map layer and the internal DEM inundation computation, so
the visualization and the numeric estimate can never diverge (design: "one
water level, two consumers").

It is defined identically for every analysis year::

    WL = MHHW_baseline + sea_level_component

where the sea-level component depends on the kind of year:

* **Observed years (2021, 2026):** the observed tide-gauge sea level for that
  year (referenced to the same datum as MHHW).
* **Projection years (2030, 2040, 2050):** the projected Relative Sea Level Rise
  ``RSLR = global_SLR(year, scenario, median) + VLM(area)`` where VLM is local
  vertical land motion (subsidence/uplift).

All terms must be expressed in a **common vertical datum** before they are
summed (Req 6.5).

To keep this function *pure and fully testable now* — before the real tide-gauge
and projection datasets are wired in (Tasks 9-10) — the numeric inputs are
passed in explicitly. This module also provides clearly-labelled **provisional**
placeholder providers (``provisional_*``) that produce monotone stand-in values;
these are stand-ins to be replaced when the real data is loaded, NOT
authoritative scientific figures.
"""

from __future__ import annotations

from typing import Optional

from .models import YearWaterLevel, year_kind

# ---------------------------------------------------------------------------
# The pure water-level function
# ---------------------------------------------------------------------------


def compute_year_water_level(
    area_id: str,
    year: int,
    scenario_id: Optional[str],
    mhhw_baseline_m: float,
    *,
    observed_sea_level_m: Optional[float] = None,
    global_slr_m: Optional[float] = None,
    vlm_m: Optional[float] = None,
    vertical_datum: str = "MHHW",
) -> YearWaterLevel:
    """Compute the single Year_Water_Level for one area/year/scenario.

    Parameters
    ----------
    area_id, year, scenario_id:
        Identify the selection. ``scenario_id`` is ignored for observed years
        (and recorded as ``None`` on the result).
    mhhw_baseline_m:
        The Mean Higher High Water tidal-datum baseline (meters), the permanent
        average-high-tide water surface.
    observed_sea_level_m:
        REQUIRED for observed years (2021, 2026): the observed tide-gauge sea
        level for that year, in the same datum as ``mhhw_baseline_m``.
    global_slr_m, vlm_m:
        REQUIRED for projection years (2030, 2040, 2050): the median global sea
        level rise and the local vertical land motion. Their sum is the
        Relative Sea Level Rise (RSLR) component.
    vertical_datum:
        Name of the common vertical datum all terms are expressed in.

    Returns
    -------
    YearWaterLevel
        With ``water_level_m == mhhw_baseline_m + sea_level_component_m``.

    Raises
    ------
    ValueError
        If the inputs required for the year's kind are missing, so a caller can
        surface a "missing input" status (Req 6.8) rather than fabricate a value.
    """
    kind = year_kind(year)

    if kind == "observed":
        if observed_sea_level_m is None:
            raise ValueError(
                f"observed_sea_level_m is required for observed year {year}"
            )
        component = observed_sea_level_m
        effective_scenario: Optional[str] = None  # observed years are scenario-free
    else:  # projected
        if global_slr_m is None or vlm_m is None:
            raise ValueError(
                f"global_slr_m and vlm_m are required for projection year {year}"
            )
        # Relative sea level rise = global rise + local land motion.
        component = global_slr_m + vlm_m
        effective_scenario = scenario_id

    water_level_m = mhhw_baseline_m + component

    return YearWaterLevel(
        area_id=area_id,
        year=year,
        scenario_id=effective_scenario,
        mhhw_baseline_m=mhhw_baseline_m,
        sea_level_component_m=component,
        water_level_m=water_level_m,
        vertical_datum=vertical_datum,
    )


def map_water_level_offset_m(wl: YearWaterLevel) -> float:
    """Return the Climate Central 'water level above MHHW' slider value.

    The map's Water Level layer is configured relative to the MHHW baseline,
    while the internal estimation uses the absolute ``water_level_m``. Both are
    derived from the *same* :class:`YearWaterLevel`, so they cannot diverge; this
    helper simply exposes the map-facing view (WL - MHHW == sea_level_component).
    """
    return wl.water_level_m - wl.mhhw_baseline_m


# ---------------------------------------------------------------------------
# PROVISIONAL placeholder providers (stand-ins until real data is wired in)
#
# These are NOT authoritative scientific figures. They exist so the pure
# functions above and their properties are testable now. They are deliberately
# monotone so they satisfy the design's ordering property (Property 2), and they
# will be replaced by the real UHSLC/projection pipelines in Tasks 9-10.
# ---------------------------------------------------------------------------

# AR6 central global-mean-SLR-by-2100 anchors (meters, vs 1995-2014). Used only
# to shape the provisional interpolation curve below; the authoritative display
# values live in scenarios.json.
_PROVISIONAL_SLR_2100_ANCHOR_M = {"low": 0.44, "intermediate": 0.56, "high": 0.77}
_PROVISIONAL_BASELINE_YEAR = 2020
_PROVISIONAL_TARGET_YEAR = 2100


def provisional_global_slr_m(year: int, scenario_id: str) -> float:
    """PROVISIONAL median global SLR (m) for a projection year and scenario.

    Linearly interpolates from 0 m at 2020 to the AR6 central anchor at 2100.
    This is monotone non-decreasing in ``year`` (for year >= 2020) and monotone
    in scenario severity (low <= intermediate <= high), matching Property 2.
    Placeholder only.
    """
    if scenario_id not in _PROVISIONAL_SLR_2100_ANCHOR_M:
        raise ValueError(f"unknown scenario_id: {scenario_id!r}")
    anchor = _PROVISIONAL_SLR_2100_ANCHOR_M[scenario_id]
    span = _PROVISIONAL_TARGET_YEAR - _PROVISIONAL_BASELINE_YEAR
    frac = max(0.0, (year - _PROVISIONAL_BASELINE_YEAR) / span)
    return anchor * frac


def provisional_vlm_m(area_id: str, year: int, rate_m_per_yr: float = 0.005) -> float:
    """PROVISIONAL cumulative vertical land motion (m) as subsidence since 2020.

    Defaults to a gentle 5 mm/yr subsidence (positive = rising relative sea
    level). Constant per area and monotone in year, so it does not disturb the
    ordering property. Placeholder only — real per-area VLM comes later.
    """
    return rate_m_per_yr * max(0, year - _PROVISIONAL_BASELINE_YEAR)


def provisional_observed_sea_level_m(area_id: str, year: int) -> float:
    """PROVISIONAL observed tide-gauge sea level (m) for an observed year.

    A small monotone stand-in (2021 -> 2026) so the observed branch is testable.
    Placeholder only — real values come from the UHSLC pipeline (Task 10).
    """
    return 0.004 * max(0, year - _PROVISIONAL_BASELINE_YEAR)
