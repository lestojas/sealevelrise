/**
 * SelectionGuidance (Task 15.5, Req 10.1-10.4).
 *
 * Names the outstanding selections needed before an estimate can be shown:
 *   - neither area nor year selected  -> names both;
 *   - exactly one selected            -> names only the remaining one;
 *   - both selected                   -> no instructional text (returns null).
 *
 * The scenario is not tracked here because it always has a default value and is
 * therefore never "outstanding" (Req 10 covers area + year only).
 */
import { useSelection } from "../store/useSelection";

export function SelectionGuidance() {
  const { state } = useSelection();
  const needArea = !state.activeArea;
  const needYear = state.activeYear === null;

  if (!needArea && !needYear) return null; // both selected: clear text (Req 10.4)

  const outstanding: string[] = [];
  if (needArea) outstanding.push("a coastal area");
  if (needYear) outstanding.push("an analysis year");

  return (
    <p className="guidance" role="status" aria-live="polite">
      Please select {outstanding.join(" and ")} to see an inundation estimate.
    </p>
  );
}
