"""Coastal sea level inundation estimation core.

This package holds the pure estimation functions (the research deliverable) and
the offline batch build that precomputes the static JSON consumed by the
frontend.

The public surface implemented so far (Tasks 2-7):

* :mod:`~coastal_estimation.models` - the data records and their JSON
  (de)serialization.
* :func:`~coastal_estimation.water_level.compute_year_water_level` - the single
  shared water level.
* :func:`~coastal_estimation.inundation.estimate_inundation` /
  :func:`~coastal_estimation.inundation.bathtub_area` - the inundation core.
* :func:`~coastal_estimation.uncertainty.compute_uncertainty` - the low/high
  uncertainty range.
* :func:`~coastal_estimation.observed.observed_change` - recent observed sea
  level change.
* :mod:`~coastal_estimation.registry` - loaders for ``areas.json`` /
  ``scenarios.json``.

The DEM provenance/coverage gate (Task 9) and the offline build (Task 11) are
still stubs and are implemented by later tasks in the plan.
"""

from .build import BuildResult, build
from .dem import (
    DatumReconciliation,
    fallback_provenance,
    primary_provenance,
    provenance_is_valid,
    provisional_datum_reconciliation,
    reconcile_elevation,
    resolve_provenance,
)
from .inundation import bathtub_area, estimate_inundation, round1
from .observed import observed_change
from .observed_fetch import (
    ObservedFetchError,
    fetch_psmsl_catalog,
    fetch_station_levels,
    psmsl_crossref,
)
from .observed_pipeline import build_observations, write_observations
from .registry import load_areas, load_scenarios
from .uncertainty import compute_uncertainty
from .water_level import compute_year_water_level, map_water_level_offset_m

__version__ = "0.1.0"

__all__ = [
    "compute_year_water_level",
    "map_water_level_offset_m",
    "DatumReconciliation",
    "reconcile_elevation",
    "provisional_datum_reconciliation",
    "primary_provenance",
    "fallback_provenance",
    "resolve_provenance",
    "provenance_is_valid",
    "estimate_inundation",
    "bathtub_area",
    "round1",
    "compute_uncertainty",
    "observed_change",
    "ObservedFetchError",
    "fetch_station_levels",
    "fetch_psmsl_catalog",
    "psmsl_crossref",
    "build_observations",
    "write_observations",
    "build",
    "BuildResult",
    "load_areas",
    "load_scenarios",
    "__version__",
]
