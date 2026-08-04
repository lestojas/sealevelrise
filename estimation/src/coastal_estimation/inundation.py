"""Inundation estimation core (connected flood-fill + bathtub baseline).

This is the primary research deliverable: turning a DEM (elevation grid) and a
single water level into an inundated-land-area figure in km^2.

Two methods are provided:

* **bathtub** (naive baseline): every cell whose elevation is below the water
  level counts, regardless of whether water could actually reach it. This
  over-counts by including inland pits with no path to the sea.
* **connected** (the primary method): a cell counts only if it is below the
  water level *and* is connected — through a chain of other below-water cells —
  to an open-sea "seed" cell. This is the hydrologically-connected refinement.

The connected result is always a subset of the bathtub result (Property 3), and
both are monotone in the water level (Property 1).

Implementation notes for a beginner reader:
* ``dem`` is a 2D NumPy array of elevations (meters), already in the same
  vertical datum as ``water_level``.
* ``region_mask`` is a boolean array: ``True`` for cells inside the selected
  coastal area.
* ``ocean_seed_mask`` is a boolean array: ``True`` for known open-sea cells.
* Connected components are found with ``scipy.ndimage.label`` using
  8-connectivity (cells touching on an edge OR a corner are neighbours), and the
  sea seeds are expanded by one cell with ``binary_dilation`` so a below-water
  land cell touching the sea is treated as connected.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import numpy as np
from scipy import ndimage

# 8-connectivity: a 3x3 block of True means all edge- and corner-neighbours are
# considered connected (matches the design's "8_connectivity").
_STRUCTURE_8 = np.ones((3, 3), dtype=bool)


def round1(value: float) -> float:
    """Round a non-negative area to exactly one decimal place (half-up).

    Uses ``Decimal`` with ROUND_HALF_UP so the boundary cases match the design's
    examples (12.34 -> 12.3, 12.35 -> 12.4) rather than Python's default
    banker's rounding. The maximum rounding error is 0.05 (Property 7).
    """
    return float(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _below_mask(dem: np.ndarray, region_mask: np.ndarray, water_level: float) -> np.ndarray:
    """Return the boolean 'candidate inundated' mask: dem < WL AND in region.

    NaN/nodata cells compare ``False`` under ``<`` and are therefore excluded
    automatically.
    """
    # `dem < water_level` yields False for NaN cells (NumPy semantics), so
    # nodata never counts as inundated.
    with np.errstate(invalid="ignore"):
        below = np.less(dem, water_level)
    return np.logical_and(below, region_mask.astype(bool))


def _connected_to_sea(below: np.ndarray, ocean_seed_mask: np.ndarray) -> np.ndarray:
    """Keep only below-water cells connected (8-conn) to an ocean seed cell."""
    if not below.any():
        return np.zeros_like(below, dtype=bool)

    # Label connected components of the below-water candidate cells.
    labels, n = ndimage.label(below, structure=_STRUCTURE_8)
    if n == 0:
        return np.zeros_like(below, dtype=bool)

    # Seeds: below-water cells that are open sea or immediately adjacent to it.
    # Dilating the ocean mask by one cell lets a coastal land cell that merely
    # touches the sea be treated as connected.
    sea = np.logical_and(
        below,
        ndimage.binary_dilation(ocean_seed_mask.astype(bool), structure=_STRUCTURE_8),
    )
    if not sea.any():
        return np.zeros_like(below, dtype=bool)

    # Which component labels does the sea touch? Keep exactly those components.
    seeded_labels = np.unique(labels[sea])
    seeded_labels = seeded_labels[seeded_labels > 0]
    if seeded_labels.size == 0:
        return np.zeros_like(below, dtype=bool)
    return np.isin(labels, seeded_labels)


def estimate_inundation(
    dem: np.ndarray,
    region_mask: np.ndarray,
    ocean_seed_mask: np.ndarray,
    water_level: float,
    cell_area_km2: float,
    connectivity: str = "connected",
) -> float:
    """Estimate inundated land area (km^2), rounded to one decimal.

    Parameters
    ----------
    dem:
        2D elevation array (meters), same vertical datum as ``water_level``.
    region_mask:
        Boolean array, ``True`` inside the selected coastal area.
    ocean_seed_mask:
        Boolean array, ``True`` for open-sea seed cells (used by "connected").
    water_level:
        The Year_Water_Level scalar (meters).
    cell_area_km2:
        Ground area of a single grid cell (km^2). Must be non-negative.
    connectivity:
        ``"connected"`` (default, hydrologically-connected) or ``"bathtub"``.

    Returns
    -------
    float
        The inundated area in km^2, rounded to one decimal place.
    """
    if cell_area_km2 < 0:
        raise ValueError("cell_area_km2 must be non-negative")
    if connectivity not in ("connected", "bathtub"):
        raise ValueError(f"unknown connectivity rule: {connectivity!r}")

    dem = np.asarray(dem, dtype=float)
    below = _below_mask(dem, region_mask, water_level)

    if connectivity == "bathtub":
        inundated = below
    else:
        inundated = _connected_to_sea(below, ocean_seed_mask)

    count = int(np.count_nonzero(inundated))
    area_km2 = count * cell_area_km2
    return round1(area_km2)


def bathtub_area(
    dem: np.ndarray,
    region_mask: np.ndarray,
    water_level: float,
    cell_area_km2: float,
) -> float:
    """Naive bathtub inundated area (km^2): all below-water cells in the region.

    This is the baseline the connected method is compared against (Req 7.3). It
    equals :func:`estimate_inundation` with ``connectivity="bathtub"``.
    """
    return estimate_inundation(
        dem,
        region_mask,
        # ocean seeds are unused for the bathtub rule; pass an empty mask.
        np.zeros_like(np.asarray(dem, dtype=float), dtype=bool),
        water_level,
        cell_area_km2,
        connectivity="bathtub",
    )
