/**
 * SLR_Selector (Task 13.4, Req 7.1).
 *
 * Offers the three IPCC AR6 scenarios (low / intermediate / high) and sets the
 * active scenario used both for the inundation estimate and for configuring the
 * embedded map. Rendered as a labelled radio group for accessibility; the
 * scenario labels come from scenarios.json.
 */
import type { ScenarioId, SlrScenario } from "../models";
import { useSelection } from "../store/useSelection";

export interface SlrSelectorProps {
  scenarios: SlrScenario[];
}

export function SlrSelector({ scenarios }: SlrSelectorProps) {
  const { state, store } = useSelection();

  return (
    <div className="selector" role="radiogroup" aria-labelledby="slr-selector-label">
      <label id="slr-selector-label">Sea level rise scenario</label>
      <div className="slr-buttons">
        {scenarios.map((scenario) => {
          const active = state.activeScenario === scenario.id;
          return (
            <button
              key={scenario.id}
              type="button"
              role="radio"
              aria-checked={active}
              className={`slr-button ${active ? "slr-button--active" : ""}`}
              onClick={() => store.setScenario(scenario.id as ScenarioId)}
            >
              {scenario.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
