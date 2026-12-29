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
      className="surface px-4 pt-3.5 pb-4 xl:px-6 xl:pt-4.5"
    >
      <BudgetSlider budget={budget} onChange={onChange}>
        {report ? <Totals report={report} /> : <Skeleton className="h-10 w-36 sm:h-12 sm:w-72" />}
      </BudgetSlider>
      <BudgetBar report={report} part={part} onPart={setPart} />
      {/* On a small window the numbers would hide the cards; there they stand above them. */}
      <BudgetLegend
        report={report}
        part={part}
        onPart={setPart}
        className="mt-3.5 hidden xl:grid"
      />
    </section>
  );
}

function Totals({ report }: { report: Report }) {
  const { tokens_before: before, tokens_after: after, timings } = report;
  const ms = timings.reduce((sum, t) => sum + t.ms, 0);
  return (
    <div className="text-right">
      <p className="caps">
        <span className="max-sm:hidden">Finished </span>prompt
      </p>
      <p className="mt-1.5 flex items-baseline justify-end gap-x-3">
        {/* First the small print, so that the two large numbers stand at the two ends. */}
        <span className="font-mono text-xs text-muted-foreground tabular-nums max-sm:sr-only">
          {formatSaving(before, after)}, built in {formatMs(ms)}
        </span>
        <span className="readout" data-testid="totals">
          <span className="text-muted-foreground">
            {formatTokens(before)}
            <To />
          </span>
          {formatTokens(after)}
        </span>
      </p>
    </div>
  );
}
