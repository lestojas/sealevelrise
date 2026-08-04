"""Core data models (dataclasses) mirroring the design.

This module defines the plain-data records that flow through the estimation
core and are serialized to the static JSON the frontend consumes. Each model is
a small, immutable-ish ``@dataclass`` with two helpers:

* ``to_dict()``  -> a plain JSON-serializable ``dict`` (nested records become
  nested dicts), and
* ``from_dict(d)`` -> rebuild the dataclass from such a ``dict``.

Keeping (de)serialization symmetric means a value can be written to JSON and
read back to an equivalent object (a "round trip"), which the tests verify.

The shapes here mirror the "Data Models" section of the design document. They
are intentionally simple so a beginner can read them top-to-bottom: every field
is a primitive (str/int/float/bool), a small nested dataclass, or ``None``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

# ---------------------------------------------------------------------------
# Type aliases (documentation only; they read like the design's unions)
# ---------------------------------------------------------------------------
Group = Literal["Davao Region", "Nationwide"]
SourceType = Literal["local", "regional_proxy", "satellite_fallback"]
ScenarioId = Literal["low", "intermediate", "high"]
DemUsed = Literal["primary", "fallback"]
Comparability = Literal["comparable", "reduced"]
YearKind = Literal["observed", "projected"]
Connectivity = Literal["connected", "bathtub"]
# The estimate status discriminator (Req 5.8-5.10, 6.8).
EstimateStatus = Literal["ok", "no_data", "missing_input", "invalid"]
ObservedStatus = Literal["ok", "unavailable"]

# The five supported analysis years and which of them are observed.
OBSERVED_YEARS = (2021, 2026)
PROJECTION_YEARS = (2030, 2040, 2050)
ANALYSIS_YEARS = OBSERVED_YEARS + PROJECTION_YEARS


def year_kind(year: int) -> YearKind:
    """Return whether an analysis year is 'observed' or 'projected'.

    2021 and 2026 are recent observed years; 2030/2040/2050 are projections.
    """
    return "observed" if year in OBSERVED_YEARS else "projected"


# ---------------------------------------------------------------------------
# CoastalArea and its nested DEM provenance
# ---------------------------------------------------------------------------
@dataclass
class LatLon:
    """A simple geographic point (decimal degrees)."""

    lat: float
    lon: float

    def to_dict(self) -> dict[str, Any]:
        return {"lat": self.lat, "lon": self.lon}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "LatLon":
        return cls(lat=float(d["lat"]), lon=float(d["lon"]))


@dataclass
class Extent:
    """A geographic bounding box used to center/zoom the map."""

    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_lat": self.min_lat,
            "min_lon": self.min_lon,
            "max_lat": self.max_lat,
            "max_lon": self.max_lon,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Extent":
        return cls(
            min_lat=float(d["min_lat"]),
            min_lon=float(d["min_lon"]),
            max_lat=float(d["max_lat"]),
            max_lon=float(d["max_lon"]),
        )


@dataclass
class DemProvenance:
    """Which DEM was used for an area, and how comparable it is (Req 12).

    ``primary_dem_covers`` is the result of the build-time FABDEM coverage
    check. ``dem_used`` is "primary" (FABDEM) unless an approved fallback
    (Copernicus GLO-30) is recorded. ``fallback_approved_by`` is ``None`` on the
    primary path and a non-null approval record on the fallback path.
    """

    primary_dem_covers: bool
    dem_used: DemUsed
    dem_source: str
    dem_resolution_m: float
    dem_vertical_rmse_m: float
    comparability: Comparability
    fallback_approved_by: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "primary_dem_covers": self.primary_dem_covers,
            "dem_used": self.dem_used,
            "dem_source": self.dem_source,
            "dem_resolution_m": self.dem_resolution_m,
            "dem_vertical_rmse_m": self.dem_vertical_rmse_m,
            "comparability": self.comparability,
            "fallback_approved_by": self.fallback_approved_by,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DemProvenance":
        return cls(
            primary_dem_covers=bool(d["primary_dem_covers"]),
            dem_used=d["dem_used"],
            dem_source=d["dem_source"],
            dem_resolution_m=float(d["dem_resolution_m"]),
            dem_vertical_rmse_m=float(d["dem_vertical_rmse_m"]),
            comparability=d["comparability"],
            fallback_approved_by=d.get("fallback_approved_by"),
        )


@dataclass
class CoastalArea:
    """One of the 20 supported Philippine coastal areas (Req 4, 12)."""

    id: str
    name: str
    province: str
    group: Group
    associated_station: str
    source_type: SourceType
    center: LatLon
    extent: Extent
    dem_provenance: DemProvenance

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "province": self.province,
            "group": self.group,
            "associated_station": self.associated_station,
            "source_type": self.source_type,
            "center": self.center.to_dict(),
            "extent": self.extent.to_dict(),
            "dem_provenance": self.dem_provenance.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CoastalArea":
        return cls(
            id=d["id"],
            name=d["name"],
            province=d["province"],
            group=d["group"],
            associated_station=d["associated_station"],
            source_type=d["source_type"],
            center=LatLon.from_dict(d["center"]),
            extent=Extent.from_dict(d["extent"]),
            dem_provenance=DemProvenance.from_dict(d["dem_provenance"]),
        )


# ---------------------------------------------------------------------------
# SLR_Scenario and its nested IPCC AR6 scenario information
# ---------------------------------------------------------------------------
@dataclass
class Range:
    """A simple low/high likely range (units depend on the field using it)."""

    low: float
    high: float

    def to_dict(self) -> dict[str, Any]:
        return {"low": self.low, "high": self.high}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Range":
        return cls(low=float(d["low"]), high=float(d["high"]))


@dataclass
class Warming2100:
    """Global warming by 2100 vs 1850-1900 (degrees C) with likely range."""

    value_c: float
    likely_range_c: Range

    def to_dict(self) -> dict[str, Any]:
        return {"value_c": self.value_c, "likely_range_c": self.likely_range_c.to_dict()}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Warming2100":
        return cls(
            value_c=float(d["value_c"]),
            likely_range_c=Range.from_dict(d["likely_range_c"]),
        )


@dataclass
class Slr2100:
    """Global mean SLR by 2100 vs 1995-2014 (meters) with likely range."""

    value_m: float
    likely_range_m: Range

    def to_dict(self) -> dict[str, Any]:
        return {"value_m": self.value_m, "likely_range_m": self.likely_range_m.to_dict()}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Slr2100":
        return cls(
            value_m=float(d["value_m"]),
            likely_range_m=Range.from_dict(d["likely_range_m"]),
        )


@dataclass
class ScenarioInfo:
    """Factual IPCC AR6 facts shown by the ScenarioInfoPanel (Req 11)."""

    storyline: str
    warming_2100: Warming2100
    slr_2100_m: Slr2100
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "storyline": self.storyline,
            "warming_2100": self.warming_2100.to_dict(),
            "slr_2100_m": self.slr_2100_m.to_dict(),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ScenarioInfo":
        return cls(
            storyline=d["storyline"],
            warming_2100=Warming2100.from_dict(d["warming_2100"]),
            slr_2100_m=Slr2100.from_dict(d["slr_2100_m"]),
            source=d["source"],
        )


@dataclass
class SlrScenario:
    """One of the three IPCC AR6 emissions/SLR scenarios (Req 7, 11)."""

    id: ScenarioId
    label: str
    ipcc_basis: str
    cc_pollution_setting: str
    scenario_info: ScenarioInfo

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "ipcc_basis": self.ipcc_basis,
            "cc_pollution_setting": self.cc_pollution_setting,
            "scenario_info": self.scenario_info.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SlrScenario":
        return cls(
            id=d["id"],
            label=d["label"],
            ipcc_basis=d["ipcc_basis"],
            cc_pollution_setting=d["cc_pollution_setting"],
            scenario_info=ScenarioInfo.from_dict(d["scenario_info"]),
        )


# ---------------------------------------------------------------------------
# AnalysisYear
# ---------------------------------------------------------------------------
@dataclass
class AnalysisYear:
    """A supported analysis year plus whether it is observed or projected."""

    year: int
    kind: YearKind

    def to_dict(self) -> dict[str, Any]:
        return {"year": self.year, "kind": self.kind}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AnalysisYear":
        return cls(year=int(d["year"]), kind=d["kind"])

    @classmethod
    def for_year(cls, year: int) -> "AnalysisYear":
        """Build an AnalysisYear, deriving ``kind`` from the year itself."""
        return cls(year=year, kind=year_kind(year))


# ---------------------------------------------------------------------------
# YearWaterLevel
# ---------------------------------------------------------------------------
@dataclass
class YearWaterLevel:
    """The single water level (meters) that drives both map and estimate.

    ``water_level_m`` == ``mhhw_baseline_m`` + ``sea_level_component_m`` with all
    terms expressed in ``vertical_datum``.
    """

    area_id: str
    year: int
    scenario_id: Optional[str]
    mhhw_baseline_m: float
    sea_level_component_m: float
    water_level_m: float
    vertical_datum: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "area_id": self.area_id,
            "year": self.year,
            "scenario_id": self.scenario_id,
            "mhhw_baseline_m": self.mhhw_baseline_m,
            "sea_level_component_m": self.sea_level_component_m,
            "water_level_m": self.water_level_m,
            "vertical_datum": self.vertical_datum,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "YearWaterLevel":
        return cls(
            area_id=d["area_id"],
            year=int(d["year"]),
            scenario_id=d.get("scenario_id"),
            mhhw_baseline_m=float(d["mhhw_baseline_m"]),
            sea_level_component_m=float(d["sea_level_component_m"]),
            water_level_m=float(d["water_level_m"]),
            vertical_datum=d["vertical_datum"],
        )


# ---------------------------------------------------------------------------
# InundationEstimate and its nested reproducibility inputs
# ---------------------------------------------------------------------------
@dataclass
class Uncertainty:
    """Low/high inundated-area bounds (km^2) bracketing the point estimate."""

    low_km2: float
    high_km2: float

    def to_dict(self) -> dict[str, Any]:
        return {"low_km2": self.low_km2, "high_km2": self.high_km2}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Uncertainty":
        return cls(low_km2=float(d["low_km2"]), high_km2=float(d["high_km2"]))


@dataclass
class EstimateInputs:
    """The reproducibility record stored on every estimate (Req 6.7, 12.5)."""

    dem_used: DemUsed
    dem_source: str
    dem_resolution_m: float
    dem_vertical_rmse_m: float
    comparability: Comparability
    vertical_datum: str
    tidal_datum: str
    slr_scenario: Optional[str]
    connectivity_rule: Connectivity
    year_kind: YearKind
    water_level_m: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "dem_used": self.dem_used,
            "dem_source": self.dem_source,
            "dem_resolution_m": self.dem_resolution_m,
            "dem_vertical_rmse_m": self.dem_vertical_rmse_m,
            "comparability": self.comparability,
            "vertical_datum": self.vertical_datum,
            "tidal_datum": self.tidal_datum,
            "slr_scenario": self.slr_scenario,
            "connectivity_rule": self.connectivity_rule,
            "year_kind": self.year_kind,
            "water_level_m": self.water_level_m,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "EstimateInputs":
        return cls(
            dem_used=d["dem_used"],
            dem_source=d["dem_source"],
            dem_resolution_m=float(d["dem_resolution_m"]),
            dem_vertical_rmse_m=float(d["dem_vertical_rmse_m"]),
            comparability=d["comparability"],
            vertical_datum=d["vertical_datum"],
            tidal_datum=d["tidal_datum"],
            slr_scenario=d.get("slr_scenario"),
            connectivity_rule=d["connectivity_rule"],
            year_kind=d["year_kind"],
            water_level_m=float(d["water_level_m"]),
        )


@dataclass
class InundationEstimate:
    """One inundation estimate for an area/year/scenario (Req 5, 6).

    HEADLINE METRIC — ``newly_inundated_km2``
    ----------------------------------------
    The research question is "how much land does the rising sea newly cover?",
    so the value we headline is the **increase over the present-day baseline**,
    not the absolute (open-sea-inclusive) figure:

        newly_inundated_km2 = value_km2(year) - baseline_km2

    where ``baseline_km2`` is the present-day connected MHHW inundation for the
    area (the observed-year value, sea-level component = 0). By definition the
    observed years (2021, 2026) ARE the baseline, so their
    ``newly_inundated_km2`` is 0.0.

    The absolute ``value_km2`` and ``bathtub_km2`` are kept for transparency.
    All three new fields are optional/nullable so older records still parse:

    * ``newly_inundated_km2`` — the headline delta (km^2, one decimal).
    * ``newly_inundated_uncertainty`` — low/high bounds on that delta, driven by
      the PROJECTION confidence interval only (the DEM error is common-mode
      between the year and the baseline and largely cancels in the difference).
    * ``baseline_km2`` — the present-day connected inundation used as the
      baseline, so the frontend can show "today" for context.
    """

    area_id: str
    year: int
    scenario_id: Optional[str]
    status: EstimateStatus
    value_km2: float
    uncertainty: Uncertainty
    method: Connectivity
    inputs: EstimateInputs
    bathtub_km2: Optional[float] = None
    missing_input: Optional[str] = None
    # Headline "newly-inundated relative to present-day baseline" fields.
    # Optional/nullable so records written before this refinement still parse.
    newly_inundated_km2: Optional[float] = None
    newly_inundated_uncertainty: Optional[Uncertainty] = None
    baseline_km2: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "area_id": self.area_id,
            "year": self.year,
            "scenario_id": self.scenario_id,
            "status": self.status,
            "value_km2": self.value_km2,
            "uncertainty": self.uncertainty.to_dict(),
            "method": self.method,
            "bathtub_km2": self.bathtub_km2,
            "missing_input": self.missing_input,
            # Headline delta + its context (kept alongside the absolute value).
            "newly_inundated_km2": self.newly_inundated_km2,
            "newly_inundated_uncertainty": (
                None
                if self.newly_inundated_uncertainty is None
                else self.newly_inundated_uncertainty.to_dict()
            ),
            "baseline_km2": self.baseline_km2,
            "inputs": self.inputs.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "InundationEstimate":
        # newly_inundated_uncertainty is optional; only rebuild it when present.
        nu = d.get("newly_inundated_uncertainty")
        return cls(
            area_id=d["area_id"],
            year=int(d["year"]),
            scenario_id=d.get("scenario_id"),
            status=d["status"],
            value_km2=float(d["value_km2"]),
            uncertainty=Uncertainty.from_dict(d["uncertainty"]),
            method=d["method"],
            bathtub_km2=(None if d.get("bathtub_km2") is None else float(d["bathtub_km2"])),
            missing_input=d.get("missing_input"),
            newly_inundated_km2=(
                None if d.get("newly_inundated_km2") is None
                else float(d["newly_inundated_km2"])
            ),
            newly_inundated_uncertainty=(None if nu is None else Uncertainty.from_dict(nu)),
            baseline_km2=(None if d.get("baseline_km2") is None else float(d["baseline_km2"])),
            inputs=EstimateInputs.from_dict(d["inputs"]),
        )


# ---------------------------------------------------------------------------
# LandAreaSeries
# ---------------------------------------------------------------------------
@dataclass
class SeriesPoint:
    """One point in the five-year land-area series.

    Carries both the absolute ``value_km2`` (for transparency) and the headline
    ``newly_inundated_km2`` (the increase over the present-day baseline, which
    the frontend charts as the answer to the research question). The delta's
    uncertainty (``newly_inundated_uncertainty``) is driven by the projection CI
    only. Both new fields are optional/nullable so older series still parse.
    """

    year: int
    kind: YearKind
    value_km2: float
    uncertainty: Uncertainty
    newly_inundated_km2: Optional[float] = None
    newly_inundated_uncertainty: Optional[Uncertainty] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "year": self.year,
            "kind": self.kind,
            "value_km2": self.value_km2,
            "uncertainty": self.uncertainty.to_dict(),
            "newly_inundated_km2": self.newly_inundated_km2,
            "newly_inundated_uncertainty": (
                None
                if self.newly_inundated_uncertainty is None
                else self.newly_inundated_uncertainty.to_dict()
            ),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SeriesPoint":
        nu = d.get("newly_inundated_uncertainty")
        return cls(
            year=int(d["year"]),
            kind=d["kind"],
            value_km2=float(d["value_km2"]),
            uncertainty=Uncertainty.from_dict(d["uncertainty"]),
            newly_inundated_km2=(
                None if d.get("newly_inundated_km2") is None
                else float(d["newly_inundated_km2"])
            ),
            newly_inundated_uncertainty=(None if nu is None else Uncertainty.from_dict(nu)),
        )


@dataclass
class LandAreaSeries:
    """The five-year estimate series for one area/scenario (Req 5.3-5.5).

    ``baseline_km2`` is the present-day connected inundation (the observed-year
    value) that every point's ``newly_inundated_km2`` is measured against, so
    the frontend can display "today" for context. Optional/nullable so older
    series still parse.
    """

    area_id: str
    scenario_id: str
    points: list[SeriesPoint] = field(default_factory=list)
    baseline_km2: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "area_id": self.area_id,
            "scenario_id": self.scenario_id,
            "baseline_km2": self.baseline_km2,
            "points": [p.to_dict() for p in self.points],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "LandAreaSeries":
        return cls(
            area_id=d["area_id"],
            scenario_id=d["scenario_id"],
            points=[SeriesPoint.from_dict(p) for p in d["points"]],
            baseline_km2=(
                None if d.get("baseline_km2") is None else float(d["baseline_km2"])
            ),
        )


# ---------------------------------------------------------------------------
# ObservedSeaLevelChange
# ---------------------------------------------------------------------------
@dataclass
class ReferencePeriod:
    """The five-year observed window (2021 -> 2026)."""

    start_year: int
    end_year: int

    def to_dict(self) -> dict[str, Any]:
        return {"start_year": self.start_year, "end_year": self.end_year}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ReferencePeriod":
        return cls(start_year=int(d["start_year"]), end_year=int(d["end_year"]))


@dataclass
class ObservedSeaLevelChange:
    """Recent observed sea level change for an area (Req 8)."""

    area_id: str
    reference_period: ReferencePeriod
    change_mm: float
    rate_mm_per_yr: float
    source_type: SourceType
    observation_source: str
    reduced_accuracy: bool
    status: ObservedStatus

    def to_dict(self) -> dict[str, Any]:
        return {
            "area_id": self.area_id,
            "reference_period": self.reference_period.to_dict(),
            "change_mm": self.change_mm,
            "rate_mm_per_yr": self.rate_mm_per_yr,
            "source_type": self.source_type,
            "observation_source": self.observation_source,
            "reduced_accuracy": self.reduced_accuracy,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ObservedSeaLevelChange":
        return cls(
            area_id=d["area_id"],
            reference_period=ReferencePeriod.from_dict(d["reference_period"]),
            change_mm=float(d["change_mm"]),
            rate_mm_per_yr=float(d["rate_mm_per_yr"]),
            source_type=d["source_type"],
            observation_source=d["observation_source"],
            reduced_accuracy=bool(d["reduced_accuracy"]),
            status=d["status"],
        )


__all__ = [
    "LatLon",
    "Extent",
    "DemProvenance",
    "CoastalArea",
    "Range",
    "Warming2100",
    "Slr2100",
    "ScenarioInfo",
    "SlrScenario",
    "AnalysisYear",
    "YearWaterLevel",
    "Uncertainty",
    "EstimateInputs",
    "InundationEstimate",
    "SeriesPoint",
    "LandAreaSeries",
    "ReferencePeriod",
    "ObservedSeaLevelChange",
    "year_kind",
    "OBSERVED_YEARS",
    "PROJECTION_YEARS",
    "ANALYSIS_YEARS",
]
