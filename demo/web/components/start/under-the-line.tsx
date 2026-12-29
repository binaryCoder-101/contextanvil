"use client";

import { type CSSProperties, type PointerEvent, useState } from "react";
import { formatTokens } from "@/lib/format";
import { RUNS } from "@/lib/press";

const VIEW = { width: 480, height: 208 };
const PLOT = { left: 46, right: 480, top: 10, bottom: 178 };
const TOP = 6500;
const TICKS = [0, 2000, 4000, 6000];
/** Every second run, so that there is air between the sticks. */
const SHOWN = RUNS.filter((_, i) => i % 2 === 0);
const PITCH = (PLOT.right - PLOT.left) / SHOWN.length;
const STICK = 8;

const x = (index: number) => PLOT.left + (index + 0.5) * PITCH;
const y = (tokens: number) => PLOT.bottom - (tokens / TOP) * (PLOT.bottom - PLOT.top);
const FIRST = SHOWN[0]?.budget ?? 0;
const LAST = SHOWN.at(-1)?.budget ?? 0;
const LARGEST = SHOWN.at(-1)?.after ?? 0;

const LEGEND = [
  { label: "Budget", className: "fill-foreground/12" },
  { label: "Finished prompt", className: "fill-(--section-history)" },
];

/** Real runs as sticks: the budget is the whole stick, and the prompt fills it, never more. */
export function UnderTheLine() {
  const [chosen, setChosen] = useState<number | null>(null);
  const run = chosen === null ? undefined : SHOWN[chosen];

  function point(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const at = ((event.clientX - box.left) / box.width) * VIEW.width;
    const index = Math.floor((at - PLOT.left) / PITCH);
    setChosen(Math.min(Math.max(index, 0), SHOWN.length - 1));
  }

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${VIEW.width} ${VIEW.height}`}
        className="w-full text-[11.5px] tabular-nums max-sm:text-[15px]"
        role="img"
        aria-label={`The prompt grows with the budget and stays under it. It needs no more than ${formatTokens(LARGEST)} tokens, also when the budget is larger.`}
        onPointerMove={point}
        onPointerLeave={() => setChosen(null)}
      >
        {TICKS.map((tick) => (
          <text key={tick} x={0} y={y(tick) + 3} className="fill-muted-foreground">
            {formatTokens(tick)}
          </text>
        ))}
        {SHOWN.map(({ budget, after }, i) => (
          <g key={budget} opacity={chosen === null || chosen === i ? 1 : 0.45}>
            {[budget, after].map((tokens, j) => (
              <rect
                key={j}
                x={x(i) - STICK / 2}
                y={y(tokens)}
                width={STICK}
                height={PLOT.bottom - y(tokens)}
                rx={STICK / 2}
                className={`pop ${LEGEND[j]?.className}`}
                style={{ "--i": i * 2 + j * 14 } as CSSProperties}
              />
            ))}
          </g>
        ))}
        {LEGEND.map(({ label, className }, i) => (
          <g key={label} transform={`translate(${PLOT.left + 4} ${PLOT.top + 6 + i * 21})`}>
            <rect y={-7} width={STICK} height={14} rx={STICK / 2} className={className} />
            <text x={16} y={4} className="fill-muted-foreground">
              {label}
            </text>
          </g>
        ))}
        <text x={PLOT.left + 2} y={VIEW.height - 6} className="fill-muted-foreground">
          {formatTokens(FIRST)}
        </text>
        <text
          x={PLOT.right - 2}
          y={VIEW.height - 6}
          textAnchor="end"
          className="fill-muted-foreground"
        >
          Budget of {formatTokens(LAST)}
        </text>
      </svg>
      {run && chosen !== null && (
        <p
          className="pointer-events-none absolute top-0 rounded-lg border bg-popover px-3 py-2 text-xs whitespace-nowrap tabular-nums"
          style={{
            left: `${(x(chosen) / VIEW.width) * 100}%`,
            transform: `translateX(${chosen > SHOWN.length / 2 ? "calc(-100% - 12px)" : "12px"})`,
          }}
        >
          <span className="block text-muted-foreground">Budget {formatTokens(run.budget)}</span>
          <span className="mt-0.5 block">Prompt {formatTokens(run.after)}</span>
        </p>
      )}
    </div>
  );
}
