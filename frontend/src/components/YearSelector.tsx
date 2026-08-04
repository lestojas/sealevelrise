/**
 * Year_Selector (Task 13.3, Req 3.1-3.4).
 *
 * Offers exactly the five Analysis_Years {2021, 2026, 2030, 2040, 2050} and no
 * others, and visually distinguishes the Observed_Years (2021, 2026) from the
 * Projection_Years (2030, 2040, 2050). Rendered as a row of toggle buttons so
 * the active year is clearly indicated (aria-pressed + a highlighted style).
 */
import { ANALYSIS_YEARS, OBSERVED_YEARS, type AnalysisYearValue } from "../models";
import { useSelection } from "../store/useSelection";

function isObserved(year: number): boolean {
  return (OBSERVED_YEARS as readonly number[]).includes(year);
}

export function YearSelector() {
  const { state, store } = useSelection();

  return (
    <div className="selector" role="group" aria-labelledby="year-selector-label">
      <label id="year-selector-label">Analysis year</label>
      <div className="year-buttons">
        {ANALYSIS_YEARS.map((year: AnalysisYearValue) => {
          const observed = isObserved(year);
          const active = state.activeYear === year;
          return (
            <button
              key={year}
              type="button"
              className={[
                "year-button",
                observed ? "year-button--observed" : "year-button--projected",
                active ? "year-button--active" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              aria-pressed={active}
              onClick={() => store.setYear(year)}
            >
              <span className="year-button__year">{year}</span>
              <span className="year-button__kind">
                {observed ? "observed" : "projected"}
              </span>
            </button>
          );
        })}
      </div>
      <p className="selector__hint">
        <span className="legend-swatch legend-swatch--observed" /> observed
        (measured) &nbsp;
        <span className="legend-swatch legend-swatch--projected" /> projected
        (scenario)
      </p>
    </div>
  );
}
