import { To } from "@/components/to";
import type { Report } from "@/lib/api";
import { formatTokens } from "@/lib/format";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";

/** How the finished prompt fills the budget, as one bar, and what every section had before. */
export function BudgetBar({ report }: { report: Report }) {
  const { budget_available: budget, tokens_after: after, tokens_overhead: overhead } = report;
  const rows = SECTIONS.map((section) => ({
    section,
    ...SECTION_INFO[section],
    stats: report.per_section[section] ?? { before: 0, after: 0, min: 0, max: null },
  }));
  const share = (tokens: number) => `${Math.min((tokens / budget) * 100, 100)}%`;
  return (
    <div>
      <div
        role="img"
        aria-label={`${formatTokens(after)} of ${formatTokens(budget)} tokens are used`}
        className="flex h-8 overflow-hidden rounded-lg bg-foreground/6"
      >
        {rows.map(({ section, color, stats }) => (
          <div
            key={section}
            data-testid={`bar-${section}`}
            className="border-card transition-[width] duration-500 ease-out not-first:border-l-2"
            style={{
              width: share(stats.after),
              background: color,
              minWidth: stats.after ? 5 : 0,
              borderWidth: stats.after ? undefined : 0,
            }}
          />
        ))}
        <div
          className="border-l-2 border-card bg-muted-foreground/60 transition-[width] duration-500 ease-out"
          style={{ width: share(overhead), minWidth: overhead ? 5 : 0 }}
        />
      </div>
      <dl className="mt-3 grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2 2xl:grid-cols-3">
        {rows
          .filter(({ stats }) => stats.before > 0)
          .map(({ section, label, color, stats }) => (
            <div key={section} className="flex items-baseline gap-2">
              <dt className="flex items-baseline gap-2">
                <span
                  className="size-2.5 shrink-0 rounded-[3px]"
                  style={{ background: color }}
                  aria-hidden="true"
                />
                {label}
              </dt>
              <dd className="ml-auto text-muted-foreground tabular-nums">
                {stats.before === stats.after ? null : (
                  <>
                    {formatTokens(stats.before)}
                    <To />
                  </>
                )}
                <span className="font-medium text-foreground">{formatTokens(stats.after)}</span>
                <Limits min={stats.min} max={stats.max ?? null} />
              </dd>
            </div>
          ))}
        <div className="flex items-baseline gap-2">
          <dt className="flex items-baseline gap-2">
            <span
              className="size-2.5 shrink-0 rounded-[3px] bg-muted-foreground/60"
              aria-hidden="true"
            />
            Message format
          </dt>
          <dd className="ml-auto font-medium tabular-nums">{formatTokens(overhead)}</dd>
        </div>
      </dl>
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
  return <span className="ml-1">({parts.filter(Boolean).join(", ")})</span>;
}
