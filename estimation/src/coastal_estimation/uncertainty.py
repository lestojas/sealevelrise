"""Uncertainty range.

The uncertainty range combines the two dominant vertical error sources into a
single tolerance and re-runs the (monotone) area function at the perturbed
water levels::

    delta = dem_rmse + projection_ci      # meters (projection_ci = 0 observed)
    low   = estimate_inundation(WL - delta)
    high  = estimate_inundation(WL + delta)

Because inundated area is monotone non-decreasing in the water level
(Property 1), lowering the water level can only shrink the area and raising it
can only grow it, so the returned ``(low, high)`` always brackets the point
estimate computed at ``WL`` (Property 8).

* ``dem_rmse`` comes from the DEM's published vertical accuracy (RMSE).
* ``projection_ci`` is the half-width of the sea-level projection confidence
  interval for the year/scenario, and is ``0`` for observed years (their water
  level is measured, not projected).
"""

from __future__ import annotations

import numpy as np

from .inundation import estimate_inundation


def compute_uncertainty(
    dem: np.ndarray,
    region_mask: np.ndarray,
    ocean_seed_mask: np.ndarray,
    water_level: float,
    cell_area_km2: float,
    dem_rmse: float,
    projection_ci: float,
    connectivity: str = "connected",
) -> tuple[float, float]:
    """Return ``(low_km2, high_km2)`` bracketing the point estimate.

    Parameters mirror :func:`estimate_inundation` with two extra vertical error
    terms. ``dem_rmse`` and ``projection_ci`` must both be non-negative.

    Raises
    ------
    ValueError
        If ``dem_rmse`` or ``projection_ci`` is negative.
    """
    if dem_rmse < 0:
        raise ValueError("dem_rmse must be non-negative")
    if projection_ci < 0:
        raise ValueError("projection_ci must be non-negative")

    # Combined vertical tolerance (meters).
    delta = dem_rmse + projection_ci

    # Re-run the monotone area function at the down/up perturbed water levels.
    low = estimate_inundation(
        dem, region_mask, ocean_seed_mask, water_level - delta, cell_area_km2, connectivity
    )
    high = estimate_inundation(
        dem, region_mask, ocean_seed_mask, water_level + delta, cell_area_km2, connectivity
    )
    return (low, high)
