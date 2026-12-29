import type { ComponentProps, CSSProperties, PointerEvent } from "react";
import { To } from "@/components/to";
import { Skeleton } from "@/components/ui/skeleton";
import type { Report } from "@/lib/api";
import { formatTokens } from "@/lib/format";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";

const FORMAT_COLOR = "color-mix(in oklch, var(--muted-foreground) 60%, transparent)";

/** How much of the legend's width each section gets: enough for its name and two numbers. */
const SHARE = { system: 1.1, history: 1.7, docs: 1.55, tools: 1.45, query: 0.9 };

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
  if (!report) return <Skeleton className="mt-3 h-3 rounded-full xl:mt-4 xl:h-3.5" />;
  const { budget_available: budget, tokens_after: after, tokens_overhead: overhead } = report;
  const parts = [
    ...SECTIONS.map((section) => ({
      name: section as string,
      color: SECTION_INFO[section].color,
      tokens: statsOf(report, section).after,
    })),
    { name: "format", color: FORMAT_COLOR, tokens: overhead },
    { name: "unused", color: undefined, tokens: Math.max(budget - after, 0) },
  ];
  return (
    <div
      role="img"
      aria-label={`${formatTokens(after)} of ${formatTokens(budget)} tokens are used`}
      className="mt-3 flex h-3 gap-0.5 xl:mt-4 overflow-hidden rounded-full bg-foreground/5 xl:h-3.5"
    >
      {parts.map(({ name, color, tokens }) => (
        <div
          key={name}
          data-testid={`bar-${name}`}
          hidden={tokens === 0}
          // Short, so that the bar keeps up with the slider.
          className={`min-w-1 transition-[flex-grow,opacity] duration-200 ease-out ${color ? "" : "hatched"} ${fade(name, part)}`}
          // The gaps need room too, so the parts share what is left instead of having a width.
          style={{ flex: `${tokens} 1 0px`, background: color }}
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
  if (!report) return <Skeleton className={`h-9 xl:h-4 ${className}`} />;
  const { budget_available: budget, tokens_after: after, tokens_overhead: overhead } = report;
  const entry = (name: string, className = "") => ({
    className: `transition-opacity duration-150 ${className} ${fade(name, part)}`,
    ...pointing(name, onPart),
  });
  const shown = SECTIONS.filter((section) => statsOf(report, section).before > 0);
  // Shares of the width that fit the longest numbers, so nothing moves sideways while they change.
  const columns = [...shown.map((section) => SHARE[section]), 1.2, 0.95];
  return (
    <dl
      className={`grid grid-cols-2 gap-x-2 gap-y-2.5 sm:grid-cols-4 xl:grid-cols-(--columns) ${className}`}
      style={{ "--columns": columns.map((share) => `${share}fr`).join(" ") } as CSSProperties}
    >
      {shown.map((section) => {
        const { before, after, min, max } = statsOf(report, section);
        const { label, color } = SECTION_INFO[section];
        return (
          <Entry key={section} label={label} color={color} {...entry(section)}>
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
  /** Without one, the sign is hatched, like the part of the bar it stands for. */
  color?: string;
}

/** On a wide window, the name and the number stand in one line. */
function Entry({ label, color, className = "", children, ...props }: EntryProps) {
  return (
    <div
      className={`min-w-0 font-mono text-xs xl:flex xl:items-center xl:gap-2 ${className}`}
      {...props}
    >
      <dt className="flex items-center gap-1.5 whitespace-nowrap text-muted-foreground">
        <span
          className={`size-2 shrink-0 rounded-[2px] ${color ? "" : "hatched border border-foreground/20"}`}
          style={{ background: color }}
          aria-hidden="true"
        />
        {label}
      </dt>
      <dd className="font-medium whitespace-nowrap tabular-nums max-xl:mt-1">{children}</dd>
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
