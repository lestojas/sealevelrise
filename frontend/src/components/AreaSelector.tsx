/**
 * Area_Selector (Task 13.2, Req 4.1-4.4).
 *
 * Renders exactly the 20 supported Coastal_Areas, split into the two required
 * groups ("Davao Region" and "Nationwide"), and records the single active area
 * on selection. Areas come from the loaded areas.json (never hard-coded here),
 * so the list stays in sync with the data pipeline.
 *
 * Uses a native <select> with <optgroup> for the grouping: it is accessible by
 * default (keyboard + screen reader), and the optgroup labels satisfy the
 * "visually group the Davao Region distinctly" requirement (Req 4.2).
 */
import type { CoastalArea } from "../models";
import { useSelection } from "../store/useSelection";

export interface AreaSelectorProps {
  areas: CoastalArea[];
}

const GROUP_ORDER = ["Davao Region", "Nationwide"] as const;

export function AreaSelector({ areas }: AreaSelectorProps) {
  const { state, store } = useSelection();

  // Group the areas by their `group` field, preserving the required order.
  const grouped = GROUP_ORDER.map((group) => ({
    group,
    items: areas.filter((a) => a.group === group),
  }));

  return (
    <div className="selector" role="group" aria-labelledby="area-selector-label">
      <label id="area-selector-label" htmlFor="area-select">
        Coastal area
      </label>
      <select
        id="area-select"
        className="selector__control"
        value={state.activeArea ?? ""}
        onChange={(e) => store.setArea(e.target.value || null)}
      >
        <option value="" disabled>
          Select a coastal area…
        </option>
        {grouped.map(({ group, items }) => (
          <optgroup key={group} label={group}>
            {items.map((area) => (
              <option key={area.id} value={area.id}>
                {area.name} ({area.province})
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </div>
  );
}
