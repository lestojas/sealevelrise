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
  ``RSLR`` for the area/scenario/year. The **real** RSLR now comes from the IPCC
  AR6 *regional relative* sea-level projections (see
  :mod:`coastal_estimation.projections`). Because the AR6 regional value already
  incorporates vertical land motion (background subsidence/uplift), it is used
  **directly** as the RSLR component and is passed in as ``rslr_m`` — no separate
  VLM term is added on top.

All terms must be expressed in a **common vertical datum** before they are
summed (Req 6.5).

This function stays *pure and fully testable*: the numeric inputs are passed in
explicitly. The real projected values are supplied by the real-data provider
:func:`coastal_estimation.projections.real_projected_water_level`, which reads
``data/projections.json`` and calls this function with ``rslr_m`` set.

The ``provisional_global_slr_m`` / ``provisional_vlm_m`` helpers below are now
**DEPRECATED** for the projected component — they are retained only so the
existing property tests can still exercise the projected branch with monotone
stand-ins. They are NOT authoritative scientific figures. New code should use
the real AR6 provider instead. (``provisional_observed_sea_level_m`` is
unrelated to this task and stays until the observed pipeline is wired in.)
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
    rslr_m: Optional[float] = None,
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
    rslr_m:
        PREFERRED input for projection years (2030, 2040, 2050): the single
        Relative Sea Level Rise value (meters) for the area/scenario/year. This
        is the real IPCC AR6 *regional relative* sea-level rise, which already
        includes vertical land motion, so it is used directly as the sea-level
        component. When given, it takes precedence over ``global_slr_m``/
        ``vlm_m``.
    global_slr_m, vlm_m:
        DEPRECATED provisional path for projection years: the (placeholder)
        global sea level rise and local vertical land motion whose sum is the
        RSLR component. Used only when ``rslr_m`` is not supplied (e.g. legacy
        property tests). Prefer ``rslr_m`` with the real AR6 values.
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
        if rslr_m is not None:
            # PREFERRED: the real IPCC AR6 regional relative sea-level rise,
            # which already incorporates vertical land motion. Use it directly.
            component = rslr_m
        elif global_slr_m is not None and vlm_m is not None:
            # DEPRECATED provisional path: RSLR = global rise + local land motion.
            component = global_slr_m + vlm_m
        else:
            raise ValueError(
                f"rslr_m (preferred) or global_slr_m + vlm_m (deprecated) are "
                f"required for projection year {year}"
            )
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
# DEPRECATED provisional placeholder providers.
#
# The projected helpers (``provisional_global_slr_m`` and ``provisional_vlm_m``)
# are RETIRED: the real projected RSLR now comes from the IPCC AR6 regional
# relative sea-level projections via
# :func:`coastal_estimation.projections.real_projected_water_level`. They are
# kept ONLY so the legacy property tests can still exercise the projected branch
# with monotone stand-ins; they are NOT authoritative scientific figures and
# must not be used in the real build.
#
# ``provisional_observed_sea_level_m`` is unrelated to this change and remains a
# stand-in for the observed branch until the observed pipeline is wired in.
# ---------------------------------------------------------------------------

# AR6 central global-mean-SLR-by-2100 anchors (meters, vs 1995-2014). Used only
# to shape the provisional interpolation curve below; the authoritative display
# values live in scenarios.json.
_PROVISIONAL_SLR_2100_ANCHOR_M = {"low": 0.44, "intermediate": 0.56, "high": 0.77}
_PROVISIONAL_BASELINE_YEAR = 2020
_PROVISIONAL_TARGET_YEAR = 2100


def provisional_global_slr_m(year: int, scenario_id: str) -> float:
    """DEPRECATED provisional median global SLR (m) for a projection year.

    Retired in favour of the real IPCC AR6 regional RSLR
    (:func:`coastal_estimation.projections.real_projected_water_level`). Kept
    only for the legacy property tests. Linearly interpolates from 0 m at 2020
    to the AR6 central anchor at 2100; monotone non-decreasing in ``year`` and
    in scenario severity so it satisfies Property 2. Placeholder only — NOT an
    authoritative scientific figure.
    """
    if scenario_id not in _PROVISIONAL_SLR_2100_ANCHOR_M:
        raise ValueError(f"unknown scenario_id: {scenario_id!r}")
    anchor = _PROVISIONAL_SLR_2100_ANCHOR_M[scenario_id]
    span = _PROVISIONAL_TARGET_YEAR - _PROVISIONAL_BASELINE_YEAR
    frac = max(0.0, (year - _PROVISIONAL_BASELINE_YEAR) / span)
    return anchor * frac


def provisional_vlm_m(area_id: str, year: int, rate_m_per_yr: float = 0.005) -> float:
    """DEPRECATED provisional cumulative vertical land motion (m) since 2020.

    Retired for the projected component: the real IPCC AR6 regional relative
    sea-level rise already incorporates vertical land motion, so no separate VLM
    term is added (see :mod:`coastal_estimation.projections`). Kept only for the
    legacy property tests. Defaults to a gentle 5 mm/yr subsidence (positive =
    rising relative sea level); monotone in year. Placeholder only.
    """
    return rate_m_per_yr * max(0, year - _PROVISIONAL_BASELINE_YEAR)


def provisional_observed_sea_level_m(area_id: str, year: int) -> float:
    """PROVISIONAL observed tide-gauge sea level (m) for an observed year.

    A small monotone stand-in (2021 -> 2026) so the observed branch is testable.
    Placeholder only — real values come from the UHSLC pipeline (Task 10).
    """
    return 0.004 * max(0, year - _PROVISIONAL_BASELINE_YEAR)
