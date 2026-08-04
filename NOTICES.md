# Data Source Notices and Attribution

This project computes coastal inundation estimates over a Digital Elevation Model (DEM). The elevation data sources below require attribution; please retain this file in redistributions.

## Primary_DEM - FABDEM

- **Dataset:** FABDEM (Forest And Buildings removed Copernicus DEM)
- **Version:** v1.2
- **Resolution:** ~30 m (1 arc-second)
- **Vertical accuracy recorded:** ~1.5 m RMSE
- **Licence:** CC BY-NC-SA 4.0 (free for academic / non-commercial use; attribution required)
- **Source host:** University of Bristol data repository (https://data.bris.ac.uk/data/dataset/25wfy0f9ukoge2gs7a5mqpq2j7)

**Attribution:**

> FABDEM (Forest And Buildings removed Copernicus DEM) v1.2, Hawker, L., Uhe, P., Paulo, L., Sosa, J., Savage, J., Sampson, C., Neal, J. (2022). A 30 m global map of elevation with forests and buildings removed. Environmental Research Letters, 17, 024016. Distributed by the University of Bristol under the CC BY-NC-SA 4.0 licence (academic/non-commercial; attribution required).

## DEM_Fallback - Copernicus GLO-30

- **Dataset:** Copernicus DEM GLO-30 (global 30 m surface model)
- **Use:** documented fallback, used ONLY where FABDEM does not cover an area and an explicit approval is recorded (reduced comparability).
- **Access:** AWS Open Data registry bucket `copernicus-dem-30m` (no authentication).
- **Attribution:** Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2010-2014, provided under COPERNICUS by the European Union and ESA; all rights reserved.

## This build

- Areas using FABDEM (primary): **20**
- Areas using GLO-30 (approved fallback): **0**

Per-area DEM provenance is recorded in `data/areas.json` (`dem_provenance`) and a machine-readable acquisition report is written to `estimation/dem_cache/dem_acquisition_report.json`.

### Vertical datum note (provisional)

DEM elevations (EGM2008 geoid) and the Year_Water_Level (MHHW tidal datum) are reconciled to a common vertical datum before comparison (see `coastal_estimation.dem.reconcile_elevation`). The per-area geoid->MHHW offset is currently a clearly-labelled PROVISIONAL placeholder (default 0.0 m), to be replaced by a real tidal-datum model before publication.
