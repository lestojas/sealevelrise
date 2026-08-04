# Shared data directory

This folder is the handoff point between the Python estimation build and the
frontend. The offline batch build (in `../estimation`) writes three JSON files
here, and the frontend (in `../frontend`) fetches them at runtime:

| File | Written by | Read by | Contents |
|------|-----------|---------|----------|
| `areas.json` | estimation build | frontend | The 20 coastal areas (names, groups, map extents, stations, DEM provenance). |
| `estimates.json` | estimation build | frontend | Inundation estimate per area × year × scenario. |
| `observations.json` | estimation build | frontend | Recent observed sea level change per area. |

These files do not exist yet — they are produced later in the plan by the
offline build (Task 11). The frontend build copies this directory into its
static bundle so the deployed site can fetch the JSON with no server.
