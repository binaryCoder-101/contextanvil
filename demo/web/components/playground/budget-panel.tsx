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
  return (
    <section aria-label="Budget and context window" className="surface p-4 xl:px-6 xl:py-5">
      <BudgetSlider budget={budget} onChange={onChange}>
        {report ? <Totals report={report} /> : <Skeleton className="h-7 w-36 sm:h-9 sm:w-72" />}
      </BudgetSlider>
      <BudgetBar report={report} />
      {/* On a small window the numbers would hide the cards; there they stand above them. */}
      <BudgetLegend report={report} className="mt-3.5 hidden xl:grid" />
    </section>
  );
}

function Totals({ report }: { report: Report }) {
  const { tokens_before: before, tokens_after: after, timings } = report;
  const ms = timings.reduce((sum, t) => sum + t.ms, 0);
  return (
    <p className="flex flex-wrap items-baseline justify-end gap-x-3 tabular-nums">
      <span className="display text-xl sm:text-3xl" data-testid="totals">
        <span className="font-normal text-muted-foreground">
          {formatTokens(before)}
          <To />
        </span>
        {formatTokens(after)}
      </span>
      <span className="text-muted-foreground max-sm:sr-only">
        tokens ({formatSaving(before, after)}), assembled in {formatMs(ms)}
      </span>
    </p>
  );
}
