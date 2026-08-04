/**
 * LandAreaSeries (Task 15.2, Req 5.3-5.5).
 *
 * Shows the estimate across all five Analysis_Years for the active area and
 * scenario, as BOTH a table and a Recharts chart. The primary charted series is
 * the newly-inundated land vs. today (`newly_inundated_km2`) — the headline
 * metric — with the absolute inundated area available in the table (and as a
 * secondary axis on the chart). Observed years (2021, 2026) are visually
 * distinguished from projected years (2030, 2040, 2050) via point colour and a
 * column marker.
 *
 * Data comes from series.json (area -> scenario -> LandAreaSeries).
 */
import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { LandAreaSeries as LandAreaSeriesData } from "../models";
import { km2, round1 } from "../format";

export interface LandAreaSeriesProps {
  series: LandAreaSeriesData | null;
  activeYear: number | null;
}

const OBSERVED_COLOR = "#1b7837"; // green = observed/measured
const PROJECTED_COLOR = "#2166ac"; // blue = projected/scenario

export function LandAreaSeries({ series, activeYear }: LandAreaSeriesProps) {
  if (!series) {
    return (
      <section className="panel" aria-labelledby="series-heading">
        <h2 id="series-heading">Land area across years</h2>
        <p className="muted">Select a coastal area to see the five-year series.</p>
      </section>
    );
  }

  const rows = series.points.map((p) => ({
    year: p.year,
    kind: p.kind,
    newly: round1(p.newly_inundated_km2 ?? 0),
    absolute: round1(p.value_km2),
  }));

  return (
    <section className="panel" aria-labelledby="series-heading">
      <h2 id="series-heading">Land area across years</h2>
      <p className="muted">
        Primary series: newly-inundated land vs. today.{" "}
        <span className="legend-swatch legend-swatch--observed" /> observed{" "}
        <span className="legend-swatch legend-swatch--projected" /> projected
      </p>

      <div className="chart-wrap">
        <ResponsiveContainer width="100%" height={260}>
          <ComposedChart data={rows} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="year" />
            <YAxis
              yAxisId="left"
              label={{ value: "new km²", angle: -90, position: "insideLeft" }}
            />
            <YAxis yAxisId="right" orientation="right" />
            <Tooltip
              formatter={(value: number, name: string) => [
                `${Number(value).toFixed(1)} km²`,
                name,
              ]}
            />
            <Legend />
            <Line
              yAxisId="left"
              type="monotone"
              dataKey="newly"
              name="Newly-inundated vs. today"
              stroke={PROJECTED_COLOR}
              strokeWidth={2}
              dot={<KindDot />}
              activeDot={{ r: 6 }}
            />
            <Line
              yAxisId="right"
              type="monotone"
              dataKey="absolute"
              name="Total inundated (absolute)"
              stroke="#999"
              strokeDasharray="4 4"
              strokeWidth={1}
              dot={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <table className="series-table">
        <caption className="sr-only">
          Inundation estimate by year for the selected area and scenario
        </caption>
        <thead>
          <tr>
            <th scope="col">Year</th>
            <th scope="col">Type</th>
            <th scope="col">Newly-inundated vs. today</th>
            <th scope="col">Total inundated (absolute)</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.year}
              className={activeYear === r.year ? "series-row--active" : ""}
            >
              <th scope="row">{r.year}</th>
              <td>
                <span
                  className={`tag tag--${r.kind}`}
                >
                  {r.kind}
                </span>
              </td>
              <td>{km2(r.newly)}</td>
              <td>{km2(r.absolute)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** Custom dot coloured by observed vs projected year. */
function KindDot(props: any) {
  const { cx, cy, payload } = props;
  if (cx === undefined || cy === undefined) return null;
  const color = payload?.kind === "observed" ? OBSERVED_COLOR : PROJECTED_COLOR;
  return <circle cx={cx} cy={cy} r={4} fill={color} stroke="#fff" strokeWidth={1} />;
}
