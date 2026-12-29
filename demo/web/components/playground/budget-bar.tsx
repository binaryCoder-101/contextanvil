import { To } from "@/components/to";
import { Skeleton } from "@/components/ui/skeleton";
import type { Report } from "@/lib/api";
import { formatTokens } from "@/lib/format";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";

const FORMAT_COLOR = "color-mix(in oklch, var(--muted-foreground) 60%, transparent)";

const statsOf = (report: Report, section: (typeof SECTIONS)[number]) =>
  report.per_section[section] ?? { before: 0, after: 0, min: 0, max: null };

/** The context window: as wide as the budget, and filled with the parts of the finished prompt. */
export function BudgetBar({ report }: { report: Report | undefined }) {
  if (!report) return <Skeleton className="mt-3 h-6 rounded-lg xl:mt-4 xl:h-10" />;
  const { budget_available: budget, tokens_after: after, tokens_overhead: overhead } = report;
  const parts = [
    ...SECTIONS.map((section) => ({
      name: section as string,
      color: SECTION_INFO[section].color,
      tokens: statsOf(report, section).after,
    })),
    { name: "format", color: FORMAT_COLOR, tokens: overhead },
  ];
  return (
    <div
      role="img"
      aria-label={`${formatTokens(after)} of ${formatTokens(budget)} tokens are used`}
      className="mt-3 flex h-6 overflow-hidden rounded-lg bg-foreground/6 xl:mt-4 xl:h-10"
    >
      {parts.map(({ name, color, tokens }) => (
        <div
          key={name}
          data-testid={`bar-${name}`}
          // Short, so that the bar keeps up with the slider.
          className="border-card transition-[width] duration-150 ease-out not-first:border-l-2"
          style={{
            width: `${Math.min((tokens / budget) * 100, 100)}%`,
            background: color,
            minWidth: tokens ? 5 : 0,
            borderWidth: tokens ? undefined : 0,
          }}
        />
      ))}
    </div>
  );
}

interface LegendProps {
  report: Report | undefined;
  className: string;
}

/** What the colors of the bar mean, and how many tokens each part had before and has now. */
export function BudgetLegend({ report, className }: LegendProps) {
  if (!report) return <Skeleton className={`h-9 ${className}`} />;
  const { budget_available: budget, tokens_after: after, tokens_overhead: overhead } = report;
  return (
    // Columns of the same width, so that nothing moves sideways while the numbers change.
    <dl
      className={`grid grid-cols-2 gap-x-2 gap-y-2.5 sm:grid-cols-4 xl:auto-cols-fr xl:grid-flow-col xl:grid-cols-none ${className}`}
    >
      {SECTIONS.map((section) => {
        const { before, after, min, max } = statsOf(report, section);
        const { label, color } = SECTION_INFO[section];
        if (before === 0) return null;
        return (
          <Entry key={section} label={label} color={color}>
            {before !== after && (
              <span className="font-normal text-muted-foreground">
                {formatTokens(before)}
                <To />
              </span>
            )}
            {formatTokens(after)}
            <Limits min={min} max={max ?? null} />
          </Entry>
        );
      })}
      <Entry label="Message format" color={FORMAT_COLOR}>
        {formatTokens(overhead)}
      </Entry>
      <Entry
        label="Unused"
        color="color-mix(in oklch, var(--foreground) 12%, transparent)"
        className="max-sm:hidden"
      >
        {formatTokens(Math.max(budget - after, 0))}
      </Entry>
    </dl>
  );
}

interface EntryProps {
  label: string;
  color: string;
  className?: string;
  children: React.ReactNode;
}

function Entry({ label, color, className = "", children }: EntryProps) {
  return (
    <div className={`min-w-0 ${className}`}>
      <dt className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <span
          className="size-2.5 shrink-0 rounded-[3px]"
          style={{ background: color }}
          aria-hidden="true"
        />
        <span className="truncate">{label}</span>
      </dt>
      <dd className="mt-0.5 text-sm font-medium whitespace-nowrap tabular-nums">{children}</dd>
    </div>
  );
}

/** A section's own limits, if it has any. The demo's settings have none at the moment. */
function Limits({ min, max }: { min: number; max: number | null }) {
  if (min === 0 && max === null) return null;
  const parts = [
    min > 0 && `at least ${formatTokens(min)}`,
    max !== null && `at most ${formatTokens(max)}`,
  ];
  return <span className="ml-1 font-normal">({parts.filter(Boolean).join(", ")})</span>;
}
