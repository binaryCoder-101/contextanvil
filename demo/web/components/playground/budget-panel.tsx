import { useState } from "react";
import { To } from "@/components/to";
import { Skeleton } from "@/components/ui/skeleton";
import type { Report } from "@/lib/api";
import { formatMs, formatSaving, formatTokens } from "@/lib/format";
import { BudgetBar, BudgetLegend } from "./budget-bar";
import { BudgetSlider } from "./budget-slider";

interface Props {
  budget: number;
  onChange: (budget: number) => void;
  report: Report | undefined;
}

/**
 * The budget, and right below it the context window it leads to, both over the whole width. It
 * stays in view while the page is scrolled, so that you see the cards while the slider moves.
 */
export function BudgetPanel({ budget, onChange, report }: Props) {
  // The part under the mouse, in the bar or in the legend. The others step back.
  const [part, setPart] = useState<string | null>(null);
  return (
    <section
      aria-label="Budget and context window"
      className="surface px-4 pt-3.5 pb-4 xl:px-6 xl:pt-5 xl:pb-5"
    >
      <BudgetSlider budget={budget} onChange={onChange}>
        {report ? <Totals report={report} /> : <Skeleton className="h-15 w-44 sm:h-16.5 sm:w-80" />}
      </BudgetSlider>
      <BudgetBar report={report} part={part} onPart={setPart} />
      {/* On a small window the numbers would hide the cards; there they stand above them. */}
      <BudgetLegend report={report} part={part} onPart={setPart} className="mt-4 hidden xl:grid" />
    </section>
  );
}

/** Two sizes only: large for what counts, and small for what goes with it. */
function Totals({ report }: { report: Report }) {
  const { tokens_before: before, tokens_after: after, timings } = report;
  const ms = timings.reduce((sum, t) => sum + t.ms, 0);
  return (
    <>
      <div className="max-sm:text-right sm:text-center">
        <p className="caps">
          <span className="max-sm:hidden">Finished </span>prompt
        </p>
        <p className="mt-1.5 flex items-baseline py-2 gap-x-2 leading-none sm:gap-x-2.5">
          <span className="readout" data-testid="totals">
            <span className="readout-small">
              {formatTokens(before)}
              <To />
            </span>
            {formatTokens(after)}
          </span>
          <span className="readout-small max-sm:sr-only">tokens</span>
          <span className="readout text-brand sm:ml-1">{formatSaving(before, after)}</span>
        </p>
      </div>
      <div className="text-right max-sm:hidden">
        <p className="caps">Built in</p>
        {/* The line is as high as the large numbers, so that all of them stand on one line. */}
        <p className="mt-1.5 py-2 readout">
          <span className="readout-small">{formatMs(ms)}</span>
        </p>
      </div>
    </>
  );
}
