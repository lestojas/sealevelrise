# Tidal datum (MHHW): real values from the open EOT20 ocean-tide model

This note documents the **real** data source and method used for the
**MHHW (Mean Higher High Water)** tidal-datum baseline of the `Year_Water_Level`
model, replacing the earlier PROVISIONAL 0.0-m placeholder
(`coastal_estimation.dem.provisional_datum_reconciliation`).

## What MHHW is (plain language)

The sea rises and falls with the tide. On a typical day there are two high
tides; the **higher** of the two is that day's *higher high water*. Average that
daily higher-high over many years and you get **MHHW** — the average "top of the
normal high tide" line. MHHW is the baseline water surface our inundation model
floods upward from, so we need a real per-area number for it.

## Source (open, no sign-up)

- **Model:** **EOT20** — a global Empirical Ocean Tide model derived from
  multi-mission satellite altimetry at DGFI-TUM.
- **Version:** EOT20 (2021 release), 17 tidal constituents on a global
  1/8° (0.125°) grid.
- **DOI / archive:** <https://doi.org/10.17882/79489> (hosted openly on
  **SEANOE**, direct download, **no registration**).
- **Licence:** **CC-BY-4.0**.
- **Paper:** Hart-Davis, M. G., Piccioni, G., Dettmering, D., Schwatke, C.,
  Passaro, M., Seitz, F. (2021). *EOT20: a global ocean tide model from
  multi-mission satellite altimetry.* Earth System Science Data, 13, 3869–3884.
  doi:10.5194/essd-13-3869-2021.
- **Tide predictor:** **pyTMD** (open source). EOT20 provides the harmonic
  constituents; pyTMD turns them into an actual tide-height time series.

> We deliberately did **not** use FES2014/FES2022 (those require an AVISO
> sign-up). EOT20 is openly downloadable without any account.

## Method

For each of the 20 coastal areas:

1. **Pick a representative open-water point.** Many city centers sit on land,
   which the tide model masks out. We take the area center if it is ocean,
   otherwise we search outward for the **nearest valid EOT20 ocean grid node**
   (mirroring the nearest-valid-cell search already used for the AR6
   projections). The chosen node and its great-circle distance (km) from the
   center are recorded per area.
2. **Predict the tide hourly** at that node over a **full ~19-year lunar nodal
   cycle (2005–2023)**, so the datum averages over the complete tidal cycle and
   is representative of the long-term average high tide.
3. **Compute MHHW = the mean of the daily higher-high waters:** find every
   high-water peak, group peaks by day, take each day's highest peak (the higher
   high water), and average those over all days.

Because the EOT20 tidal-height zero **is mean sea level (MSL)**, the resulting
MHHW is expressed as **meters above MSL**.

## Vertical-datum wiring and the MSL ≈ geoid (MDT ≈ 0) assumption

The DEM (FABDEM) is referenced to the **EGM2008 geoid**; the water level is
referenced to **MHHW**. To compare them (Req 6.5) we need the height of MHHW
above the geoid:

```
MHHW_above_geoid = MHHW_above_MSL + MSL_above_geoid
                 = MHHW_above_MSL + MDT           (MDT = mean dynamic topography)
```

Computing MDT rigorously is **out of scope**, so we make a clearly-stated
**assumption: MSL == geoid, i.e. MDT == 0 m.** With that assumption:

```
geoid_to_mhhw_offset_m ≈ MHHW_above_MSL   (+ mdt_m, default 0)
```

> **Known limitation / caveat.** The true MDT around the Philippines is on the
> order of **a few tens of centimetres**, so the *absolute* geoid↔MHHW tie
> carries an error of that order. This is documented here, in `NOTICES.md`, and
> in `data/tidal_datums.json` (`_meta.mdt_assumption_note`). The relative
> tidal-range information (how high MHHW sits above local MSL) is unaffected by
> this assumption. An `mdt_m` term is left **injectable** (CLI `--mdt`, or the
> `mdt_m=` argument of the loader/reconciliation helpers) so a better MDT can be
> supplied later without any code change.

That single per-area number is:

- fed to `coastal_estimation.dem.reconcile_elevation` via
  `dem.real_datum_reconciliation(area_id, tidal_datums)` (replacing the
  provisional 0.0), and
- used as the `mhhw_baseline_m` for
  `coastal_estimation.water_level.compute_year_water_level`
  (`tidal_datum.mhhw_baseline_m(...)`).

The pure `compute_year_water_level` and `reconcile_elevation` functions stay
pure — the real values are read from `data/tidal_datums.json` and passed in.

## Output: `data/tidal_datums.json`

```
{
  "_meta": { model, model_version, doi, license, host, reference, predictor,
             grid_resolution_deg, model_zero_datum, period,
             prediction_step_hours, method, value_meaning,
             mdt_assumption_m, mdt_assumption_note },
  "<area_id>": {
    "mhhw_above_msl_m":       <MHHW in meters above MSL>,
    "geoid_to_mhhw_offset_m": <mhhw_above_msl_m + mdt_assumption_m>,
    "mdt_assumption_m":       <MDT used, default 0.0>,
    "model": "EOT20", "model_version": ..., "doi": ..., "period": ...,
    "sample_point": { "lat": .., "lon": .. },   // the sampled ocean node
    "distance_km":  <node distance from the area center>,
    "n_days":       <days contributing a higher-high>,
    "note":         <"" unless flagged>
  }
}
```

Regenerate with (requires the `tidal` extra and the EOT20 grids downloaded):

```
python -m coastal_estimation.tidal_datum        # or: coastal-tidal-datums
# optional: supply a mean-dynamic-topography term (meters)
python -m coastal_estimation.tidal_datum --mdt 0.3
```

### Downloading the EOT20 grids (one-time, gitignored)

```
pip install -e ".[tidal]"          # pyTMD + h5py + netCDF4 + dask
# Download the open EOT20 archive from the SEANOE DOI (no login):
#   https://doi.org/10.17882/79489   (~2.3 GB zip of NetCDF constituents)
# Extract the ocean-tide constituents so pyTMD sees them at:
#   estimation/tide_cache/EOT20/ocean_tides/*.nc
```

The ~2 GB of grids are **gitignored** (`estimation/tide_cache/`). Only the small
computed result, `data/tidal_datums.json`, is committed.

## Computed MHHW values (real, this build)

Model: **EOT20**, predictor **pyTMD**, period **2005–2023 (19-year nodal cycle,
hourly)**, MDT assumption **0.0 m**.

| Area | MHHW above MSL (cm) | Sample node (lat, lon) | Dist (km) |
|---|---|---|---|
| Davao City (`davao-city`) | 71.9 | 7.0, 125.625 | 8.0 |
| Digos City (`digos-city`) | 72.2 | 6.75, 125.5 | 16.6 |
| Panabo City (`panabo-city`) | 72.4 | 7.25, 125.75 | 10.2 |
| Tagum City (`tagum-city`) | 72.4 | 7.25, 125.75 | 23.2 |
| Island Garden City of Samal (`island-garden-city-of-samal`) | 71.9 | 7.0, 125.625 | 14.6 |
| Mati City (`mati-city`) | 68.7 | 6.875, 126.25 | 9.0 |
| Malita (`malita`) | 72.5 | 6.5, 125.625 | 10.1 |
| Manila (`manila`) | 52.5 | 14.625, 120.875 | 10.4 |
| San Fernando City, La Union (`san-fernando-city-la-union`) | 37.5 | 16.625, 120.25 | 7.5 |
| Currimao (`currimao`) | 32.8 | 18.125, 120.5 | 11.7 |
| Legazpi City (`legazpi-city`) | 64.8 | 13.375, 123.75 | 26.2 |
| Puerto Princesa City (`puerto-princesa-city`) | 66.8 | 9.625, 118.75 | 12.8 |
| Cebu City (`cebu-city`) | 76.0 | 10.25, 123.875 | 8.3 |
| Tacloban City (`tacloban-city`) | 48.9 | 11.25, 125.125 | 13.7 |
| Iloilo City (`iloilo-city`) | 78.3 | 10.75, 122.625 | 8.2 |
| Dumaguete City (`dumaguete-city`) | 68.1 | 9.25, 123.375 | 9.8 |
| Zamboanga City (`zamboanga-city`) | 71.7 | 6.875, 122.125 | 7.1 |
| General Santos City (`general-santos-city`) | 83.5 | 6.0, 125.25 | 15.1 |
| Surigao City (`surigao-city`) | 59.9 | 9.875, 125.5 | 9.5 |
| Jolo (`jolo`) | 46.7 | 6.125, 121.0 | 8.3 |

All 20 areas produced a real MHHW in the typical Philippine band (~0.3–0.85 m
above MSL); the sampled ocean nodes are all within ~26 km of the area centers.

## Scope note

This task refined **only** the MHHW tidal-datum baseline. The projected RSLR
component (IPCC AR6) is documented separately in
`docs/projections-data-source.md`; the observed-year sea level is handled by the
observed pipeline.
