import type { ComponentProps, PointerEvent } from "react";
import { To } from "@/components/to";
import { Skeleton } from "@/components/ui/skeleton";
import type { Report } from "@/lib/api";
import { formatTokens } from "@/lib/format";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";

const FORMAT_COLOR = "color-mix(in oklch, var(--muted-foreground) 60%, transparent)";

const statsOf = (report: Report, section: (typeof SECTIONS)[number]) =>
  report.per_section[section] ?? { before: 0, after: 0, min: 0, max: null };

interface PartProps {
  /** The part that is pointed at. */
  part?: string | null;
  onPart?: (part: string | null) => void;
}

/** Only for a mouse: after a tap, a finger would leave the part marked. */
const pointing = (name: string, onPart: PartProps["onPart"]) => ({
  onPointerEnter: (event: PointerEvent) => event.pointerType === "mouse" && onPart?.(name),
  onPointerLeave: () => onPart?.(null),
});

const fade = (name: string, part: string | null | undefined) =>
  part && part !== name ? "opacity-30" : "";

interface BarProps extends PartProps {
  report: Report | undefined;
}

/** The context window: as wide as the budget, and filled with the parts of the finished prompt. */
export function BudgetBar({ report, part, onPart }: BarProps) {
  if (!report) return <Skeleton className="mt-3 h-2.5 rounded-full xl:h-3" />;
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
      className="mt-3 flex h-2.5 overflow-hidden rounded-full bg-foreground/8 xl:h-3"
    >
      {parts.map(({ name, color, tokens }) => (
        <div
          key={name}
          data-testid={`bar-${name}`}
          // Short, so that the bar keeps up with the slider.
          className={`border-card transition-[width,opacity] duration-150 ease-out not-first:border-l-2 ${fade(name, part)}`}
          style={{
            width: `${Math.min((tokens / budget) * 100, 100)}%`,
            background: color,
            minWidth: tokens ? 5 : 0,
            borderWidth: tokens ? undefined : 0,
          }}
          {...pointing(name, onPart)}
        />
      ))}
    </div>
  );
}

interface LegendProps extends PartProps {
  report: Report | undefined;
  className: string;
}

/** What the colors of the bar mean, and how many tokens each part had before and has now. */
export function BudgetLegend({ report, part, onPart, className }: LegendProps) {
  if (!report) return <Skeleton className={`h-9 ${className}`} />;
  const { budget_available: budget, tokens_after: after, tokens_overhead: overhead } = report;
  const entry = (name: string, className = "") => ({
    className: `transition-opacity duration-150 ${className} ${fade(name, part)}`,
    ...pointing(name, onPart),
  });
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
          <Entry key={section} label={label} color={color} {...entry(section)}>
            {before !== after && (
              <span className="text-muted-foreground">
                {formatTokens(before)}
                <To />
              </span>
            )}
            {formatTokens(after)}
            <Limits min={min} max={max ?? null} />
          </Entry>
        );
      })}
      <Entry label="Message format" color={FORMAT_COLOR} {...entry("format")}>
        {formatTokens(overhead)}
      </Entry>
      <Entry label="Unused" {...entry("unused", "max-sm:hidden")}>
        {formatTokens(Math.max(budget - after, 0))}
      </Entry>
    </dl>
  );
}

interface EntryProps extends ComponentProps<"div"> {
  label: string;
  /** Without one, the sign is empty, like the part of the bar it stands for. */
  color?: string;
}

function Entry({ label, color, className = "", children, ...props }: EntryProps) {
  return (
    <div className={`min-w-0 ${className}`} {...props}>
      <dt className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <span
          className={`size-2 shrink-0 rounded-[2.5px] ${color ? "" : "border border-foreground/30"}`}
          style={{ background: color }}
          aria-hidden="true"
        />
        <span className="truncate">{label}</span>
      </dt>
      <dd className="mt-1 font-mono text-xs whitespace-nowrap tabular-nums">{children}</dd>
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
