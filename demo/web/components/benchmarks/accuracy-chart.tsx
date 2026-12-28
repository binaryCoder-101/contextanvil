"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TooltipContentProps } from "recharts";
import { LINES, type SuiteChart } from "@/lib/benchmarks";
import { formatPercent, formatTokens } from "@/lib/format";

const tick = { fill: "var(--muted-foreground)", fontSize: 12 };

/** Accuracy at each budget, one line per strategy. The same numbers are in the table below it. */
export function AccuracyChart({ chart }: { chart: SuiteChart }) {
  const { points, full } = chart;
  const data = points.map((p) => ({
    budget: p.budget,
    ...Object.fromEntries(LINES.map((l) => [l.id, p[l.id].accuracy])),
  }));

  function Details({ active, label }: TooltipContentProps) {
    const point = points.find((p) => p.budget === label);
    if (!active || !point) return null;
    return (
      <div className="rounded-lg border bg-popover p-3 text-xs text-popover-foreground shadow-md">
        <p className="font-medium">Budget {formatTokens(point.budget)}</p>
        <table className="mt-1">
          <tbody>
            {LINES.map(({ id, label: name, color }) => (
              <tr key={id}>
                <td className="pr-3">
                  <LineKey color={color} /> {name}
                </td>
                <td className="pr-3 text-right font-medium tabular-nums">
                  {formatPercent(point[id].accuracy)}
                </td>
                <td className="text-right text-muted-foreground tabular-nums">
                  {formatTokens(point[id].mean_prompt_tokens)} tokens
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="h-64" aria-hidden="true">
      <ResponsiveContainer
        width="100%"
        height="100%"
        initialDimension={{ width: 480, height: 256 }}
      >
        <LineChart
          accessibilityLayer={false}
          data={data}
          margin={{ top: 12, right: 12, bottom: 4, left: 0 }}
        >
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis
            dataKey="budget"
            type="number"
            scale="log"
            domain={["dataMin", "dataMax"]}
            ticks={points.map((p) => p.budget)}
            tickFormatter={formatTokens}
            tick={tick}
            tickLine={false}
            axisLine={{ stroke: "var(--border)" }}
            padding={{ left: 16, right: 16 }}
          />
          <YAxis
            domain={[0, 1]}
            ticks={[0, 0.25, 0.5, 0.75, 1]}
            tickFormatter={formatPercent}
            tick={tick}
            tickLine={false}
            axisLine={false}
            width={44}
          />
          <Tooltip content={Details} cursor={{ stroke: "var(--muted-foreground)" }} />
          <ReferenceLine
            y={full.accuracy}
            stroke="var(--muted-foreground)"
            strokeWidth={1.5}
            strokeDasharray="6 4"
          />
          {[...LINES].reverse().map(({ id, color }) => (
            <Line
              key={id}
              dataKey={id}
              stroke={color}
              strokeWidth={2}
              dot={{ r: 4, fill: color, stroke: "var(--background)", strokeWidth: 2 }}
              activeDot={{ r: 6, fill: color, stroke: "var(--background)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function LineKey({ color, dashed = false }: { color: string; dashed?: boolean }) {
  return (
    <svg viewBox="0 0 16 8" className="inline-block h-2 w-4" aria-hidden="true">
      <line
        x1="0"
        x2="16"
        y1="4"
        y2="4"
        stroke={color}
        strokeWidth="2"
        strokeDasharray={dashed ? "5 3" : undefined}
      />
    </svg>
  );
}
