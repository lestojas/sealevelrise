# Requirements Document

## Introduction

The Coastal Sea Level Map feature is a public-facing website that helps users visualize and understand the impact of sea level rise on coastal areas of the Philippines. The website embeds an interactive map from the Coastal Risk Screening Tool provided by Climate Central (coastal.climatecentral.org). Users select a Philippine coastal area and an analysis year, and for the selected Coastal_Area the System displays, for five analysis years — 2021, 2026, 2030, 2040, and 2050 — a Climate Central map and a computed inundated land area (measured in square kilometers). These five years span recent observed years (2021 and 2026) that transition into future projections (2030, 2040, and 2050). The System drives the Climate Central Water Level map layer uniformly across all five analysis years, presenting one year at a time via the Year_Selector to update the map, and additionally presents a land-area summary across all five years together as a table and/or chart. Alongside these years, the System also reports recent observed sea level change over the past five years (the Reference_Period) for the selected coastal area, so that the projections are grounded in measured historical trends derived from observational data.

This is a research-oriented project. Its central contribution is a transparent, defensible, and reproducible method for estimating inundated land area, rather than the mere reuse of an existing visualization. The method estimates inundation as hydrologically-connected flooding over a documented Digital Elevation Model (DEM), driven by credible relative sea-level projections that incorporate local vertical land motion and are referenced to an appropriate tidal datum. This positions the Climate Central tool as a supporting visualization layer, while the System's own Estimation_Method — with documented inputs and a reported uncertainty range — is the primary research output. Explicitly specifying how the inundated area is estimated is the research gap this document addresses.

The supported coastal areas are a fixed set of specific Philippine cities or provinces. The set prioritizes all coastal cities of the Davao Region and adds cities and provinces across the Philippines that have accessible sea level data. Each area is tied to its nearest associated tide-gauge station that supplies the recent observed sea level change for that area, with a documented regional-proxy or satellite-altimetry fallback where no local long-record gauge exists.

The System is delivered as a fully static website that serves precomputed Inundation_Estimate and Observed_Sea_Level_Change values (no live server or API is required at request time), consistent with the finite, fixed set of Coastal_Areas, Analysis_Years, and SLR_Scenarios, which supports reproducibility.

This document defines the functional and quality requirements for the feature. Because the repository is a fresh project with no established technology stack, requirements are stated in a technology-agnostic manner and focus on observable system behavior rather than implementation details.

## Glossary

- **System**: The Coastal Sea Level Map website, including its user interface and supporting application logic.
- **Embedded_Map**: The interactive map component sourced from the Climate Central Coastal Risk Screening Tool (coastal.climatecentral.org) and displayed within the System.
- **CoastalDEM**: Climate Central's enhanced digital elevation dataset for areas outside the United States, used as the elevation basis for the Embedded_Map's inundation visualization; more accurate over the Philippines than freely-available 30 m DEMs such as SRTM.
- **Water_Level_Composition**: The combination of physical factors used to define the water surface shown by the Embedded_Map. For this study the Embedded_Map is driven by the Climate Central Water Level map layer set to the Year_Water_Level, composed of the sea level for the Analysis_Year (OBSERVED sea level for an Observed_Year, or PROJECTED Relative_Sea_Level_Rise for a Projection_Year) plus the average high tide level (Mean Higher High Water, MHHW) baseline, excluding episodic storm-surge events, representing permanent/tidal inundation rather than a storm event.
- **Projection_Percentile**: The likelihood level of the sea-level projection used by the Embedded_Map. For this study it is the median (central estimate).
- **Year_Selector**: The user interface control that allows a user to choose an Analysis_Year from {2021, 2026, 2030, 2040, 2050}.
- **Area_Selector**: The user interface control that allows a user to choose a Philippine coastal area.
- **SLR_Selector**: The user interface control that allows a user to choose an SLR_Scenario used when computing the Inundation_Estimate.
- **Coastal_Area**: A named geographic region along the coastline of the Philippines that the System supports for selection. Each supported Coastal_Area is named by its city or province and maps to its nearest associated tide-gauge station used to derive the Observed_Sea_Level_Change for that area; where no local long-record gauge exists, the area maps to the nearest regional tide gauge as a documented proxy or to satellite altimetry as a fallback. The supported set prioritizes all coastal cities of the Davao Region and additionally includes Philippine cities and provinces with accessible sea level data. The authoritative, exhaustive list of supported areas is defined in Requirement 4.
- **Analysis_Year**: A year for which the System displays a Climate Central map and computes an inundated land area. The supported set is exactly {2021, 2026, 2030, 2040, 2050}.
- **Observed_Year**: An Analysis_Year in the recent past/present (2021 and 2026) whose water level is derived from OBSERVED tide-gauge sea level for the selected Coastal_Area.
- **Projection_Year**: An Analysis_Year in the future (2030, 2040, 2050) whose water level is derived from a PROJECTED Relative_Sea_Level_Rise under the active SLR_Scenario. The supported projected subset is {2030, 2040, 2050}.
- **Year_Water_Level**: The water surface height used to render the Embedded_Map and compute the Inundation_Estimate for a given Analysis_Year and Coastal_Area, equal to the Tidal_Datum (MHHW) baseline plus that year's sea level — the OBSERVED sea level for an Observed_Year, or the PROJECTED Relative_Sea_Level_Rise for a Projection_Year (which incorporates Vertical_Land_Motion).
- **Inundation_Estimate**: The estimated land area, expressed in square kilometers, that is projected to be covered or inundated by the sea for a selected Coastal_Area and Analysis_Year.
- **Land_Area_Series**: The set of Inundation_Estimate values across all five Analysis_Years for the selected Coastal_Area and active SLR_Scenario, presented together as a table and/or chart.
- **Estimate_Provider**: The data source or service that supplies Inundation_Estimate values for a given Coastal_Area and Analysis_Year by applying the Estimation_Method, rather than by returning values from an unspecified or opaque source.
- **DEM (Digital Elevation Model)**: A raster dataset of ground-surface elevations used as the topographic basis for inundation estimation.
- **Primary_DEM**: The single Digital Elevation Model source used consistently across all Coastal_Areas to preserve cross-area comparability of the computed Inundation_Estimates. The Primary_DEM is FABDEM (Forest And Buildings removed Copernicus DEM), a free, bare-earth DEM at approximately 30 m resolution derived from the Copernicus GLO-30 surface model with building and vegetation heights removed; it is free for academic/non-commercial use and openly downloadable (no paid license). The Primary_DEM is distinct from CoastalDEM: CoastalDEM remains the elevation dataset of the Embedded_Map for VISUALIZATION only, while the FABDEM-based numeric Inundation_Estimate — not the map — is the authoritative, reproducible result. FABDEM's bare-earth correction (removal of building and tree heights) improves accuracy for inundation estimation relative to a surface model, and its free, downloadable availability supports reproducibility.
- **DEM_Fallback**: An alternative DEM source used for a specific Coastal_Area only when the Primary_DEM (FABDEM) does not adequately cover that area; the documented fallback is Copernicus GLO-30 (the surface model from which FABDEM is derived). Using a DEM_Fallback reduces cross-area comparability and requires explicit approval.
- **Vertical_Datum**: The reference surface against which elevations and water levels are measured (e.g., a geoid- or tidal-based datum), used to ensure DEM elevations and sea-level values are comparable.
- **Tidal_Datum**: A tidal reference level (e.g., Mean Higher High Water, MHHW) used as the baseline water surface to which projected sea level rise is added.
- **SLR_Scenario**: A named future emissions/climate scenario that determines the magnitude of projected sea level rise for a Projection_Year. The three supported scenarios are the IPCC AR6 SSP scenarios SSP1-2.6 (low), SSP2-4.5 (intermediate), and SSP5-8.5 (high). Each SLR_Scenario carries associated Scenario_Information.
- **Scenario_Information**: Factual, cited descriptive information shown for each SLR_Scenario, including its emissions storyline, its approximate global warming by 2100, and its approximate global mean sea level rise by 2100, based on the IPCC Sixth Assessment Report (AR6).
- **Relative_Sea_Level_Rise**: The projected local rise in sea level for a Coastal_Area and Projection_Year, incorporating global sea level rise plus local Vertical_Land_Motion.
- **Vertical_Land_Motion**: Local land subsidence or uplift that modifies the relative sea level experienced at a location.
- **Hydrologic_Connectivity**: The rule that a land cell is counted as inundated only if it lies below the projected water level AND has a continuous surface connection to the open sea.
- **Estimation_Method**: The defined procedure the System uses to compute an Inundation_Estimate from a DEM, an SLR_Scenario, a Tidal_Datum, and a Hydrologic_Connectivity rule.
- **Uncertainty_Range**: A quantified range (e.g., low/high bounds) around an Inundation_Estimate reflecting DEM vertical error and sea-level projection confidence.
- **Validation_Reference**: An independent dataset, published figure, or observed event used to check the plausibility/accuracy of Inundation_Estimate outputs.
- **Current_Year**: The present calendar year used as the reference point for recent observed sea level change (2026).
- **Reference_Period**: The most recent five-year window ending at the Current_Year (2021 through 2026), over which recent observed sea level change is reported.
- **Observed_Sea_Level_Change**: The measured change in relative sea level for a Coastal_Area over the Reference_Period, derived from observational data such as tide-gauge records and/or satellite altimetry, expressed in millimeters (or centimeters).
- **Observation_Source**: The observational dataset used to derive Observed_Sea_Level_Change. The primary source is University of Hawaii Sea Level Center (UHSLC) tide-gauge records (research-quality and fast-delivery), cross-referenced with the Permanent Service for Mean Sea Level (PSMSL) for longer-term consistency. Tide gauges measure local relative sea level (already including land subsidence), which is the accuracy-relevant quantity for coastal inundation; UHSLC is freely accessible via an open API with coverage through recent years, balancing accessibility and accuracy. Satellite altimetry (e.g., Copernicus/NASA products) is a documented fallback only where no nearby tide gauge exists, and is flagged as less accurate near the coast.
- **User**: A person interacting with the System through a web browser.

## Requirements

### Requirement 1: Display Embedded Coastal Risk Map

**User Story:** As a User, I want to view an interactive coastal risk map on the website, so that I can visually explore sea level rise impacts along the Philippine coastline.

#### Acceptance Criteria

1. WHEN the website finishes loading, THE System SHALL display the Embedded_Map sourced from coastal.climatecentral.org within 10 seconds, with the initial view centered on the Philippine coastline.
2. WHEN the Embedded_Map is displayed, THE System SHALL allow the User to pan across the full extent of the Embedded_Map and to zoom between the minimum and maximum zoom levels provided by coastal.climatecentral.org.
3. WHILE the User performs a pan or zoom interaction, THE System SHALL update the visible area of the Embedded_Map within 2 seconds of the interaction.
4. IF the Embedded_Map fails to load within 10 seconds of the website finishing loading, THEN THE System SHALL display a message indicating that the map is unavailable and SHALL display a retry control.
5. WHEN the User activates the retry control, THE System SHALL attempt to reload the Embedded_Map, for up to 3 attempts per User session, and SHALL display the unavailable message again if the attempt does not succeed within 10 seconds.
6. WHILE the Embedded_Map is displayed, THE System SHALL display attribution text identifying Climate Central as the source of the Embedded_Map, visible without requiring the User to pan or zoom.

### Requirement 2: Configure the Embedded Map for the Study

**User Story:** As a researcher, I want the embedded Climate Central map configured to a single, well-documented set of parameters, so that the visualization consistently reflects the study's chosen elevation dataset, water level, projection likelihood, and emissions scenario.

#### Acceptance Criteria

1. THE System SHALL configure the Embedded_Map to use CoastalDEM as its elevation dataset.
2. THE System SHALL configure the Embedded_Map to use the Climate Central Water Level map layer of the Coastal Risk Screening Tool for all Analysis_Years.
3. WHEN an Analysis_Year and a Coastal_Area are selected, THE System SHALL set the Embedded_Map's Water Level layer to the Year_Water_Level for the selected Analysis_Year and Coastal_Area, computed as the MHHW baseline plus the observed sea level for an Observed_Year or plus the projected Relative_Sea_Level_Rise under the active SLR_Scenario for a Projection_Year.
4. THE System SHALL configure the Embedded_Map's Water_Level_Composition to exclude episodic storm-surge events.
5. THE System SHALL configure the Embedded_Map to use the median (central estimate) Projection_Percentile.
6. THE System SHALL configure the Embedded_Map's pollution/emissions scenario to correspond to the active SLR_Scenario.
7. WHEN the active SLR_Scenario changes, THE System SHALL update the Embedded_Map's pollution/emissions scenario to correspond to the newly active SLR_Scenario within 3 seconds.
8. THE System SHALL apply a single, consistently-applied sea-level-rise projection model across all Coastal_Area and Projection_Year combinations shown by the Embedded_Map.

### Requirement 3: Select an Analysis Year

**User Story:** As a User, I want to select an analysis year, so that I can see the sea level map and inundated land area for a specific recent observed year or future projected year.

#### Acceptance Criteria

1. THE System SHALL present a Year_Selector that offers exactly five selectable Analysis_Year values — 2021, 2026, 2030, 2040, and 2050 — and SHALL NOT make any other year selectable.
2. THE Year_Selector SHALL visually distinguish the Observed_Years (2021 and 2026) from the Projection_Years (2030, 2040, and 2050).
3. WHEN the User selects an Analysis_Year from the Year_Selector, THE System SHALL record the selected Analysis_Year as the active year and visually indicate which Analysis_Year is currently active in the Year_Selector.
4. WHILE no Analysis_Year has been selected, THE System SHALL display a message indicating that an Analysis_Year selection is required before an Inundation_Estimate is shown, and SHALL NOT display an Inundation_Estimate.
5. WHEN an Analysis_Year is selected, THE System SHALL update the Embedded_Map's Water Level layer to that Analysis_Year's Year_Water_Level within 3 seconds of the selection.
6. IF the Embedded_Map fails to update after an Analysis_Year is selected, THEN THE System SHALL display an error message indicating that the map could not be updated and SHALL retain the previously displayed Embedded_Map state.

### Requirement 4: Select a Philippine Coastal Area

**User Story:** As a User, I want to select a coastal area in the Philippines, so that I can focus the analysis on a location that matters to me.

#### Acceptance Criteria

1. THE Area_Selector SHALL present exactly these twenty selectable Coastal_Area values, each labeled by its city or province name and grouped so that the Davao Region areas are identifiable as a distinct group, and SHALL NOT make any other Coastal_Area selectable:
   - Davao Region: Davao City (Davao del Sur), Digos City (Davao del Sur), Panabo City (Davao del Norte), Tagum City (Davao del Norte), Island Garden City of Samal (Davao del Norte), Mati City (Davao Oriental), and Malita (Davao Occidental).
   - Nationwide: Manila (Metro Manila), San Fernando City (La Union), Currimao (Ilocos Norte), Legazpi City (Albay), Puerto Princesa City (Palawan), Cebu City (Cebu), Tacloban City (Leyte), Iloilo City (Iloilo), Dumaguete City (Negros Oriental), Zamboanga City (Zamboanga del Sur), General Santos City (South Cotabato), Surigao City (Surigao del Norte), and Jolo (Sulu).
2. THE Area_Selector SHALL visually group or indicate the Davao Region Coastal_Area values distinctly from the nationwide Coastal_Area values.
3. WHEN the User selects a Coastal_Area from the Area_Selector, THE System SHALL record the selected Coastal_Area as the single active area within 1 second of the selection event.
4. WHEN the User selects a Coastal_Area while a different Coastal_Area is already active, THE System SHALL replace the previously active area with the newly selected Coastal_Area as the single active area.
5. WHEN a Coastal_Area is selected, THE System SHALL center and zoom the Embedded_Map so that the full geographic extent of the selected Coastal_Area is visible within 3 seconds of the selection event.
6. IF the Embedded_Map cannot center or zoom to the selected Coastal_Area's geographic extent, THEN THE System SHALL retain the current active Coastal_Area selection and display a visible message indicating that the map could not be updated.
7. WHILE no Coastal_Area has been selected, THE System SHALL display a visible message indicating that a Coastal_Area selection is required before an Inundation_Estimate is shown.

### Requirement 5: Display Inundation Area Estimate

**User Story:** As a User, I want to see the estimated inundated land area for my selected area and year, plus a summary across all five analysis years, so that I can understand the scale of sea level rise impact and how it changes over time.

#### Acceptance Criteria

1. WHEN both a Coastal_Area and an Analysis_Year are selected, THE System SHALL request an Inundation_Estimate from the Estimate_Provider for the selected Coastal_Area and Analysis_Year.
2. WHEN the Estimate_Provider returns an Inundation_Estimate, THE System SHALL display the Inundation_Estimate value for the selected Analysis_Year, expressed in square kilometers as a non-negative number greater than or equal to 0.0, alongside the selected Coastal_Area and Analysis_Year.
3. WHEN a Coastal_Area is selected, THE System SHALL display a Land_Area_Series, as a table and/or chart, showing the Inundation_Estimate for all five Analysis_Years (2021, 2026, 2030, 2040, and 2050) for the selected Coastal_Area and the active SLR_Scenario.
4. WHEN the selected Coastal_Area or the active SLR_Scenario changes, THE System SHALL update the entire Land_Area_Series to correspond to the newly selected Coastal_Area and active SLR_Scenario.
5. WHEN an Observed_Year value and a Projection_Year value are both shown in the Land_Area_Series, THE System SHALL visually distinguish observed-year estimates from projected-year estimates.
6. WHEN the selected Coastal_Area or the selected Analysis_Year changes, THE System SHALL replace any previously displayed Inundation_Estimate with the Inundation_Estimate corresponding to the most recent selection, discarding any pending or returned estimate that does not match the current selection.
7. WHILE a requested Inundation_Estimate has not yet been returned or failed, THE System SHALL display a loading indicator in place of the Inundation_Estimate value.
8. IF the Estimate_Provider does not return an Inundation_Estimate within 10 seconds of the request, THEN THE System SHALL stop displaying the loading indicator and display a message indicating that the estimate is currently unavailable, while retaining the current Coastal_Area and Analysis_Year selections.
9. IF the Estimate_Provider returns no data for the selected Coastal_Area and Analysis_Year, THEN THE System SHALL stop displaying the loading indicator and display a message indicating that no estimate exists for the selected combination, while retaining the current Coastal_Area and Analysis_Year selections.
10. IF the Estimate_Provider returns an Inundation_Estimate that is negative or non-numeric, THEN THE System SHALL suppress display of the value and display a message indicating that the estimate is currently unavailable.
11. WHEN the System displays an Inundation_Estimate value, THE System SHALL round the value to exactly one decimal place.

### Requirement 6: Estimate Inundated Land Area Using a Defined Methodology

**User Story:** As a researcher, I want the inundated land area to be computed by a clearly defined, documented methodology, so that the estimate is defensible and reproducible rather than an opaque output.

#### Acceptance Criteria

1. WHEN an Inundation_Estimate is computed for a selected Coastal_Area and Analysis_Year, THE System SHALL compute the Inundation_Estimate using the Estimation_Method, defined as the set of DEM cells within the selected Coastal_Area whose elevation is below the Year_Water_Level for the selected Coastal_Area and Analysis_Year.
2. WHEN the Year_Water_Level is computed for a selected Coastal_Area and Analysis_Year, THE System SHALL compute the Year_Water_Level as the Tidal_Datum (MHHW) baseline plus that year's sea level, where the sea level is the observed tide-gauge sea level for the selected Coastal_Area for an Observed_Year, or the projected Relative_Sea_Level_Rise for the selected Coastal_Area and active SLR_Scenario — incorporating Vertical_Land_Motion for the selected Coastal_Area — for a Projection_Year.
3. WHEN the Estimation_Method identifies DEM cells below the Year_Water_Level, THE System SHALL apply Hydrologic_Connectivity so that a DEM cell is counted as inundated only if the cell is below the Year_Water_Level AND has a continuous surface connection to the open sea, and SHALL exclude disconnected low-lying depressions that lack such a connection.
4. WHEN the set of inundated DEM cells has been determined, THE System SHALL compute the Inundation_Estimate as the sum of the ground areas of all counted inundated DEM cells, expressed in square kilometers.
5. BEFORE comparing DEM elevations to the Year_Water_Level, THE System SHALL ensure the DEM elevations and the Year_Water_Level share a common Vertical_Datum.
6. WHEN an Inundation_Estimate is produced, THE System SHALL report an Uncertainty_Range for that Inundation_Estimate derived from the DEM vertical accuracy (RMSE) and the sea-level projection confidence interval.
7. WHEN an Inundation_Estimate is displayed or recorded, THE System SHALL make available, by display or documentation, the inputs used to produce it: the DEM source, the DEM spatial resolution, the Vertical_Datum, the Tidal_Datum, the active SLR_Scenario, the Hydrologic_Connectivity rule applied, and whether the Analysis_Year is an Observed_Year or a Projection_Year, so that the Inundation_Estimate is reproducible.
8. IF a required input for the Estimation_Method (DEM, observed sea level or Relative_Sea_Level_Rise projection, or datum) is unavailable for the selected Coastal_Area and Analysis_Year, THEN THE System SHALL indicate that an Inundation_Estimate cannot be produced and SHALL state which required input is missing.

### Requirement 7: Support Scenario Selection and Methodological Comparison

**User Story:** As a researcher, I want to choose among sea-level rise scenarios and compare estimation methods, so that I can evaluate how scenario choice and connectivity assumptions affect projected inundation.

#### Acceptance Criteria

1. THE System SHALL present an SLR_Selector allowing selection of an SLR_Scenario from a defined set of at least 2 SLR_Scenario values (for example, low, intermediate, and high emissions scenarios), and SHALL use the active SLR_Scenario when computing the Inundation_Estimate.
2. WHEN the active SLR_Scenario changes, THE System SHALL recompute the Inundation_Estimate for the current Coastal_Area and Projection_Year and update the displayed Inundation_Estimate within 3 seconds of the change.
3. WHEN a Coastal_Area, a Projection_Year, and an SLR_Scenario are selected, THE System SHALL be able to report both the hydrologically-connected Inundation_Estimate and a naive bathtub baseline estimate for the same Coastal_Area, Projection_Year, and SLR_Scenario, so that the methodological difference between the two approaches can be compared.
4. THE System SHALL provide access, by display or documentation, to a Validation_Reference describing how the Estimation_Method outputs were checked for plausibility.

### Requirement 8: Report Recent Observed Sea Level Change

**User Story:** As a researcher, I want to see how sea level has already changed over the past five years for the selected coastal area, so that I can ground the future projections in measured historical trends rather than relying on projections alone.

#### Acceptance Criteria

1. THE System SHALL define the Reference_Period as the five-year window whose endpoints are the Observed_Years 2021 and 2026.
2. WHEN a Coastal_Area is selected, THE System SHALL report the Observed_Sea_Level_Change for that Coastal_Area as the change between the observed sea level at 2021 and the observed sea level at 2026, derived from that Coastal_Area's associated tide-gauge Observation_Source, expressed in millimeters.
3. WHEN the System reports an Observed_Sea_Level_Change, THE System SHALL also display the Reference_Period (start and end years) to which the value applies.
4. THE System SHALL derive the Observed_Sea_Level_Change for the selected Coastal_Area primarily from UHSLC tide-gauge records for the nearest tide-gauge station associated with that Coastal_Area (cross-referenced with PSMSL), and SHALL make the specific Observation_Source (tide-gauge station name or satellite-altimetry product) and the Reference_Period available by display or documentation so that the value is reproducible.
5. WHERE the selected Coastal_Area has no local long-record tide-gauge station, THE System SHALL derive the Observed_Sea_Level_Change from the nearest regional tide-gauge station as a documented proxy, or from satellite altimetry as a fallback when no regional tide-gauge record is available.
6. WHEN a Coastal_Area is selected, THE System SHALL report the Observed_Sea_Level_Change and its average observed rate of change, expressed in millimeters per year, specific to the selected Coastal_Area, using that Coastal_Area's associated Observation_Source.
7. WHEN the Observed_Sea_Level_Change for the selected Coastal_Area is derived from a regional-proxy tide gauge or a satellite-altimetry fallback rather than the area's own local tide-gauge station, THE System SHALL indicate that the value is from a regional-proxy or fallback source and SHALL indicate the reduced accuracy of that value.
8. IF observational data for the selected Coastal_Area over the Reference_Period is unavailable, THEN THE System SHALL indicate that recent observed sea level change cannot be reported for the selected Coastal_Area and SHALL state that the observational data is missing.
9. THE System SHALL present the Observed_Sea_Level_Change distinctly from the projected Inundation_Estimate values so that measured historical change is not conflated with future projections.

### Requirement 9: Provide Feedback During Data Retrieval

**User Story:** As a User, I want visible feedback while the website retrieves data, so that I understand the System is processing my selections.

#### Acceptance Criteria

1. WHEN the System begins requesting an Inundation_Estimate from the Estimate_Provider, THE System SHALL display a loading indicator within 200 milliseconds of initiating the request.
2. WHILE the System is awaiting a response from the Estimate_Provider, THE System SHALL keep the loading indicator visible and disable submission of new Inundation_Estimate requests.
3. WHEN the Estimate_Provider returns a successful response, THE System SHALL remove the loading indicator within 200 milliseconds and display the retrieved Inundation_Estimate.
4. IF the Estimate_Provider does not return a response within 30 seconds, THEN THE System SHALL cancel the request, remove the loading indicator, and display an error message indicating a timeout occurred, while preserving the User's current selections.
5. IF a request to the Estimate_Provider fails or returns an error response, THEN THE System SHALL remove the loading indicator, display an error message indicating the retrieval failed, and provide a retry control that re-issues the same request when activated, while preserving the User's current selections.

### Requirement 10: Guide Users Toward Required Selections

**User Story:** As a User, I want the website to guide me toward completing the required selections, so that I know how to obtain an estimate.

#### Acceptance Criteria

1. WHILE neither the Coastal_Area nor the Analysis_Year is selected, THE System SHALL display instructional text that names both the Coastal_Area selection and the Analysis_Year selection as outstanding.
2. WHILE exactly one of the Coastal_Area or the Analysis_Year is selected, THE System SHALL display instructional text that names only the remaining unselected item (Coastal_Area or Analysis_Year) as outstanding.
3. WHEN the User completes a selection that leaves at least one of the Coastal_Area or the Analysis_Year unselected, THE System SHALL update the displayed instructional text to name the outstanding item(s) within 1 second.
4. WHEN both the Coastal_Area and the Analysis_Year are selected, THE System SHALL remove all instructional text describing outstanding selections within 1 second.
5. WHILE the User adjusts the Embedded_Map view (including pan and zoom actions), THE System SHALL retain the current Coastal_Area and Analysis_Year selections without modification.

### Requirement 11: Display Sea Level Rise Scenario Information

**User Story:** As a User, I want to see factual, cited information about each sea-level-rise scenario, so that I can understand what each scenario represents and how much warming and sea level rise it implies.

#### Acceptance Criteria

1. THE System SHALL display Scenario_Information for each SLR_Scenario, including the emissions storyline, the approximate global warming by 2100, and the approximate global mean sea level rise by 2100.
2. WHEN an SLR_Scenario is active, THE System SHALL display the Scenario_Information for that active SLR_Scenario.
3. THE System SHALL attribute the Scenario_Information to the IPCC Sixth Assessment Report (AR6).
4. THE System SHALL present the following factual Scenario_Information values for the three SLR_Scenarios, with global warming stated relative to 1850–1900 and global mean sea level rise stated relative to 1995–2014:
   - Low (SSP1-2.6): strong emissions cuts with CO2 reaching net zero around 2075 (kept likely below 2°C); approximately 1.8°C warming by 2100 (likely range 1.3–2.4°C); approximately 0.44 m global sea level rise by 2100 (likely range 0.32–0.62 m).
   - Intermediate (SSP2-4.5): CO2 emissions remain near current levels until mid-century then decline but do not reach net zero by 2100; approximately 2.7°C warming by 2100 (likely range 2.1–3.5°C); approximately 0.56 m global sea level rise by 2100 (likely range 0.44–0.76 m).
   - High (SSP5-8.5): fossil-fuel-intensive development with CO2 emissions roughly doubling by around 2050; approximately 4.4°C warming by 2100 (likely range 3.3–5.7°C); approximately 0.77 m global sea level rise by 2100 (likely range 0.63–1.01 m), with low-likelihood higher outcomes.

### Requirement 12: Ensure Consistent Elevation Data Across Areas

**User Story:** As a researcher, I want the same elevation data source used consistently across all coastal areas, so that Inundation_Estimates remain comparable between areas and any deviation is explicit and approved.

Note: The Embedded_Map (which uses CoastalDEM for VISUALIZATION) and the computational Primary_DEM (FABDEM, used for the numeric Inundation_Estimate) are intentionally different sources. The Embedded_Map is an approximate visualization, while the FABDEM-based computation is the authoritative, reproducible estimate. Minor differences between the visualized map extent and the numeric estimate are therefore expected and documented. Consistency between the map and the computation is maintained through the single Year_Water_Level that drives both (per Requirement 2.3 and Requirement 6.2), not through a shared DEM.

#### Acceptance Criteria

1. THE System SHALL use a single Primary_DEM (FABDEM) consistently across all Coastal_Areas when computing Inundation_Estimates, to preserve cross-area comparability.
2. THE System SHALL determine and record whether the Primary_DEM adequately covers each Coastal_Area.
3. IF the Primary_DEM does not adequately cover a Coastal_Area, THEN THE System SHALL flag that Coastal_Area and SHALL require explicit approval of a DEM_Fallback before computing an Inundation_Estimate for that Coastal_Area.
4. WHEN an Inundation_Estimate for a Coastal_Area is computed using a DEM_Fallback rather than the Primary_DEM, THE System SHALL indicate that the value uses a different elevation source and has reduced comparability with other Coastal_Areas.
5. THE System SHALL record, for each Coastal_Area, the DEM source actually used (Primary_DEM or a named DEM_Fallback) together with that source's spatial resolution and vertical accuracy, so that Inundation_Estimates remain reproducible.
6. WHERE a higher-resolution elevation dataset (for example, LiDAR or IfSAR) is available for a Coastal_Area, THE System MAY provide that dataset as a separate, clearly-labeled higher-accuracy comparison, without replacing the Primary_DEM used for the cross-area comparison.
