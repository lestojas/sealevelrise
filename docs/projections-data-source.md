# Projected sea level: IPCC AR6 regional relative sea-level projections

This note documents the **real** data source used for the projected sea-level
component of the `Year_Water_Level` model for the projection years
(2030, 2040, 2050), replacing the earlier provisional placeholders.

## What the number is

For each of the 20 coastal areas, each projection year, and each scenario
(low / intermediate / high), we record the **Relative Sea Level Rise (RSLR)** in
meters — the median (central) IPCC AR6 *regional relative* sea-level change.

"Relative" is key: the AR6 regional projection already blends **global sea-level
rise** with the **local vertical land motion (VLM) / background subsidence**. So
the value is exactly the RSLR component the water-level model needs and is used
**directly** — we do **not** add a separate VLM term on top. (This is why the
old `provisional_global_slr_m` + `provisional_vlm_m` placeholders are retired for
the projected component.)

## Source (open, no login required)

- **Dataset:** IPCC AR6 Sea Level Projections — Garner, G. G., et al. (2021),
  version `20210809`.
- **Archive / DOI:** <https://doi.org/10.5281/zenodo.5914709> (concept DOI),
  licensed **CC-BY-4.0**.
- **Access tool:** NASA Sea Level Change portal — *IPCC AR6 Sea Level Projection
  Tool* (<https://sealevel.nasa.gov/ipcc-ar6-sea-level-projection-tool>).
- **Point endpoint used:** `https://sealevel.nasa.gov/projection-passthru`
  with query parameters:

  ```
  ?lat={whole_degree_lat}&lon={whole_degree_lon}
   &process=total&scenario={ssp}&confidence=medium&decade={year}
  ```

  The response is `{"height_50": <value_in_meters>}`, where `height_50` is the
  **median (50th percentile / quantile 0.5)** — the design's median
  `Projection_Percentile`. A land-masked cell replies with an empty `{}`.

## Fixed parameters and mapping

| Item | Value |
|---|---|
| Process | `total` (AR6 total regional relative sea level) |
| Confidence | `medium` (headline medium-confidence projections; includes background/VLM) |
| Quantile | `0.5` (median) |
| Baseline | `1995–2014` |
| Units | meters |
| Grid | 1° (lat/lon floored to whole degrees) |
| low | `ssp126` (SSP1-2.6) |
| intermediate | `ssp245` (SSP2-4.5) |
| high | `ssp585` (SSP5-8.5) |

## Sampling method

The tool serves a 1° grid, so many areas (narrow gulfs, or inland of the nearest
open-ocean cell) do not sit exactly on a valid cell. For each area we search
outward from the area center for the **nearest whole-degree cell that has data**
and record that cell plus its great-circle **distance (km)** alongside every
value in `data/projections.json`. An area is always sampled from **one**
consistent cell across all scenarios and years.

## Output

`data/projections.json`:

```
{
  "_meta": { dataset, doi, endpoint, process, confidence, quantile, baseline,
             units, grid_resolution_deg, scenario_to_ssp, value_meaning,
             known_limitation, monotonicity_note, near_term_scenario_ties },
  "<area_id>": {
    "<scenario_id>": {
      "<year>": { rslr_m, quantile, baseline, source_location, distance_km }
    }
  }
}
```

Regenerate with:

```
python -m coastal_estimation.projections     # or: coastal-projections
```

Raw responses are cached under `estimation/cache/ar6/` (gitignored) so re-runs
are reproducible and offline-friendly.

## Ordering (design Property 2) on real data

The median RSLR is **strictly non-decreasing across years** (2030 ≤ 2040 ≤ 2050)
for every area and scenario. Across scenario severity it is ordered
**low ≤ intermediate ≤ high at 2040 and 2050**. A few areas (Manila, Cebu City,
Tacloban City, Surigao City) show a **sub-centimetre inversion at 2030 only**,
where low is ~2 mm above intermediate. This is a genuine feature of the AR6
medians — at 2030 the SSP pathways have barely diverged, so the central
estimates are within sampling noise of each other. These are **real values,
left unmodified** (not fabricated or "corrected"); they are listed under
`_meta.near_term_scenario_ties` in `projections.json`.

## KNOWN LIMITATION — local anthropogenic subsidence

AR6 regional projections capture broad-scale background land motion, but they
can **underestimate strong, highly-localized anthropogenic subsidence** — most
notably **groundwater-extraction subsidence in Metro Manila**, which local
studies measure at several cm/yr, far exceeding the AR6 background term. For such
areas the relative rise reported here may be **conservative (too low)**. We
record the real AR6 value unmodified and flag this limitation here, in
`NOTICES.md`, in `projections.json` (`_meta.known_limitation`), and in the module
docstring of `coastal_estimation.projections`.

## Scope note

This task refined **only** the projected RSLR component. The MHHW tidal-datum
baseline handling is unchanged (still provisional) and is a separate, later
decision; the observed-year sea level is handled by the observed pipeline.
