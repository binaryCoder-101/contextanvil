"use client";

import { Check, ChevronDown, Layers, Minimize2, X } from "lucide-react";
import { memo, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { PromptInput, Report, Section, Toggles } from "@/lib/api";
import { type Column, COLUMNS, inColumn, type Item, toItems } from "@/lib/decisions";
import { formatTokens } from "@/lib/format";
import { useDebounced } from "@/lib/use-debounced";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { BudgetLegend } from "./budget-bar";
import { DiffSheet } from "./diff-sheet";
import { ItemCard } from "./item-card";
import { RequestError } from "./request-error";
import type { Source } from "./use-report";

const COLUMN_INFO = {
  kept: { label: "Kept", icon: Check, empty: "Nothing is kept whole." },
  compressed: { label: "Compressed", icon: Minimize2, empty: "Nothing had to be shortened." },
  dropped: { label: "Dropped", icon: X, empty: "Nothing had to go." },
} satisfies Record<Column, unknown>;

/** The first choice of the filter. The others look like the cards they show. */
const ALL = { label: "All", icon: Layers, color: undefined };

/**
 * So many cards of each list are shown at first. That fills whole rows of 2, 3 or 4, and the page
 * ends about where the panels beside it end. Moving hundreds at once would also make it slow.
 */
const FIRST_CARDS = 12;

interface Props {
  report: Report | undefined;
  /** Cards change their place at once instead of flying there. */
  calm: boolean;
  error: Error | null;
  onRetry: () => void;
  input: PromptInput | undefined;
  source: Source;
  toggles: Toggles;
}

export const DecisionPanel = memo(function DecisionPanel(props: Props) {
  const { report, calm, error, onRetry, input, source, toggles } = props;
  const [section, setSection] = useState<Section | null>(null);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const items = useMemo(() => toItems(report?.decisions ?? []), [report]);

  if (error) return <RequestError error={error} onRetry={onRetry} />;
  if (!report) return <Loading />;

  const sections = SECTIONS.filter((s) => items.some((i) => i.decision.section === s));
  // A new prompt may not have the section that was chosen for the last one.
  const shown = section !== null && sections.includes(section) ? section : null;
  const opened = items.find((i) => i.key === openKey);
  return (
    <div className="space-y-6">
      <Status report={report} items={items} />
      <BudgetLegend report={report} className="surface p-4 sm:p-5 xl:hidden" />
      {report.warnings.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-muted-foreground">
          {report.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      <div role="group" aria-label="Show only">
        {/* As inline content, because only that can be balanced: two rows of 3, not 5 and 1. */}
        <div className="-m-0.75 leading-none text-balance">
          {[null, ...sections].map((s) => {
            const { label, icon: Icon, color } = s === null ? ALL : SECTION_INFO[s];
            const chosen = shown === s;
            return (
              <Button
                key={s ?? "all"}
                variant="outline"
                size="sm"
                className="m-0.75 gap-1.5 rounded-full bg-transparent! pr-3 pl-2.5 align-top text-xs font-normal text-muted-foreground aria-pressed:border-foreground/45! aria-pressed:bg-secondary! aria-pressed:text-foreground"
                aria-pressed={chosen}
                onClick={() => setSection(s)}
              >
                <Icon style={{ color }} aria-hidden="true" />
                {label}
              </Button>
            );
          })}
        </div>
      </div>
      {COLUMNS.map((column) => (
        <CardList
          key={column}
          column={column}
          cards={inColumn(items, column, shown)}
          calm={calm}
          onOpen={setOpenKey}
        />
      ))}
      <DiffSheet
        item={opened}
        input={input}
        source={source}
        budget={report.budget_available}
        toggles={toggles}
        onClose={() => setOpenKey(null)}
      />
    </div>
  );
});

/** Tells a screen reader the result, but not at every step of a moving slider. */
function Status({ report, items }: { report: Report; items: Item[] }) {
  const count = (column: Column) => items.filter((i) => i.column === column).length;
  const text = useDebounced(
    `${formatTokens(report.tokens_after)} tokens. ${count("kept")} items kept, ` +
      `${count("compressed")} compressed, ${count("dropped")} dropped.`,
    500,
  );
  return (
    <p role="status" className="sr-only">
      {text}
    </p>
  );
}

interface CardListProps {
  column: Column;
  cards: Item[];
  calm: boolean;
  onOpen: (key: string) => void;
}

/**
 * All items that were decided in the same way. The lists stand below each other and use the whole
 * width. Side by side, the short ones would leave a hole beside the long one: often a hundred items
 * are kept and none is dropped, or the other way round.
 */
function CardList({ column, cards, calm, onOpen }: CardListProps) {
  const [showAll, setShowAll] = useState(false);
  const section = useRef<HTMLElement>(null);
  const { label, icon: Icon, empty } = COLUMN_INFO[column];
  const more = cards.length - FIRST_CARDS;

  const toggle = () => {
    setShowAll(!showAll);
    // The button moves up by the height of all cards that go. Without this, the page would then
    // show something far below the list.
    const list = section.current;
    if (!showAll || !list) return;
    const visibleFrom = parseFloat(getComputedStyle(list).scrollMarginTop) || 0;
    if (list.getBoundingClientRect().top < visibleFrom)
      list.scrollIntoView({ block: "start", behavior: "instant" });
  };
  return (
    <section ref={section} aria-label={label} data-column={column}>
      <h3 className="mb-2.5 flex items-center gap-2 font-medium ruled">
        <Icon className="size-3.5 text-muted-foreground" aria-hidden="true" />
        {label}
        <span className="mr-1 font-mono text-xs font-normal text-muted-foreground tabular-nums">
          {cards.length}
        </span>
      </h3>
      {cards.length === 0 ? (
        // As high as one row of cards, so that nothing jumps when the first card arrives.
        <p className="flex h-10 items-center rounded-[0.6rem] border border-dashed px-3 text-xs text-muted-foreground">
          {empty}
        </p>
      ) : (
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-1.5 sm:grid-cols-[repeat(auto-fill,minmax(12.5rem,1fr))]">
          {(showAll ? cards : cards.slice(0, FIRST_CARDS)).map((item) => (
            <ItemCard key={item.key} item={item} calm={calm} onOpen={onOpen} />
          ))}
        </ul>
      )}
      {more > 0 && (
        <Button
          variant="ghost"
          size="sm"
          className="mt-1.5 w-full text-xs font-normal text-muted-foreground aria-expanded:not-hover:bg-transparent aria-expanded:not-hover:text-muted-foreground"
          aria-expanded={showAll}
          onClick={toggle}
        >
          {showAll ? "Show fewer" : `Show ${more} more`}
          <ChevronDown className={showAll ? "rotate-180" : ""} aria-hidden="true" />
        </Button>
      )}
    </section>
  );
}

function Loading() {
  return (
    <div className="space-y-6" aria-busy="true">
      <Skeleton className="h-7 w-72" />
      <Skeleton className="h-60" />
      <Skeleton className="h-20" />
      <Skeleton className="h-60" />
    </div>
  );
}
