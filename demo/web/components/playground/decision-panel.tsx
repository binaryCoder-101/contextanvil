"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import { Check, Layers, Minimize2, X } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { To } from "@/components/to";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { AssembleResponse, PromptInput, Section } from "@/lib/api";
import { type Column, COLUMNS, inColumn, type Item, toItems } from "@/lib/decisions";
import { formatMs, formatSaving, formatTokens } from "@/lib/format";
import { SECTION_INFO, SECTIONS } from "@/lib/sections";
import { BudgetBar } from "./budget-bar";
import { DiffSheet } from "./diff-sheet";
import { ItemCard } from "./item-card";
import { RequestError } from "./request-error";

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
  result: UseQueryResult<AssembleResponse>;
  input: PromptInput | undefined;
}

export function DecisionPanel({ result, input }: Props) {
  const [section, setSection] = useState<Section | null>(null);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const output = result.data;
  const items = useMemo(() => toItems(output?.report.decisions ?? []), [output]);

  if (result.isError) {
    return <RequestError error={result.error} onRetry={() => void result.refetch()} />;
  }
  if (!output) return <Loading />;

  const { report } = output;
  const sections = SECTIONS.filter((s) => items.some((i) => i.decision.section === s));
  // A new prompt may not have the section that was chosen for the last one.
  const shown = section !== null && sections.includes(section) ? section : null;
  const opened = items.find((i) => i.key === openKey);
  return (
    <div className="space-y-6">
      <div className="surface space-y-5 p-5 sm:p-6">
        <Totals output={output} items={items} />
        <BudgetBar report={report} />
      </div>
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
                variant={chosen ? "default" : "outline"}
                size="sm"
                className="m-0.75 gap-1.5 rounded-full pr-3 pl-2.5 align-top"
                aria-pressed={chosen}
                onClick={() => setSection(s)}
              >
                {/* On the filled button the section colors would be hard to see. */}
                <Icon style={{ color: chosen ? undefined : color }} aria-hidden="true" />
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
          onOpen={setOpenKey}
        />
      ))}
      <DiffSheet item={opened} input={input} output={output} onClose={() => setOpenKey(null)} />
    </div>
  );
}

interface CardListProps {
  column: Column;
  cards: Item[];
  onOpen: (key: string) => void;
}

/**
 * All items that were decided in the same way. The lists stand below each other and use the whole
 * width. Side by side, the short ones would leave a hole beside the long one: often a hundred items
 * are kept and none is dropped, or the other way round.
 */
function CardList({ column, cards, onOpen }: CardListProps) {
  const [showAll, setShowAll] = useState(false);
  const section = useRef<HTMLElement>(null);
  const { label, icon: Icon, empty } = COLUMN_INFO[column];
  const more = cards.length - FIRST_CARDS;

  const toggle = () => {
    setShowAll(!showAll);
    // The button moves up by the height of all cards that go. Without this, the page would then
    // show something far below the list.
    if (showAll && (section.current?.getBoundingClientRect().top ?? 0) < 0)
      section.current?.scrollIntoView({ block: "start", behavior: "instant" });
  };
  return (
    <section ref={section} aria-label={label} data-column={column} className="scroll-mt-24">
      <h3 className="mb-2 flex items-center gap-1.5 text-sm font-medium">
        <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
        {label}
        <span className="font-normal text-muted-foreground tabular-nums">{cards.length}</span>
      </h3>
      {cards.length === 0 ? (
        // As high as one row of cards, so that nothing jumps when the first card arrives.
        <p className="flex h-11.5 items-center rounded-lg border border-dashed px-3 text-xs text-muted-foreground">
          {empty}
        </p>
      ) : (
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] gap-1.5 sm:grid-cols-[repeat(auto-fill,minmax(12.5rem,1fr))]">
          {(showAll ? cards : cards.slice(0, FIRST_CARDS)).map((item) => (
            <ItemCard key={item.key} item={item} onOpen={onOpen} />
          ))}
        </ul>
      )}
      {more > 0 && (
        <Button
          variant="ghost"
          size="sm"
          className="mt-2 w-full aria-expanded:not-hover:bg-transparent"
          aria-expanded={showAll}
          onClick={toggle}
        >
          {showAll ? "Show fewer" : `Show ${more} more`}
        </Button>
      )}
    </section>
  );
}

function Totals({ output, items }: { output: AssembleResponse; items: Item[] }) {
  const { tokens_before: before, tokens_after: after, timings } = output.report;
  const ms = timings.reduce((sum, t) => sum + t.ms, 0);
  const count = (column: Column) => items.filter((i) => i.column === column).length;
  return (
    <div>
      <p className="flex flex-wrap items-baseline gap-x-3 tabular-nums">
        <span className="display text-4xl" data-testid="totals">
          <span className="font-normal text-muted-foreground">
            {formatTokens(before)}
            <To />
          </span>
          {formatTokens(after)}
        </span>
        <span className="text-muted-foreground">
          tokens ({formatSaving(before, after)}), assembled in {formatMs(ms)}
        </span>
      </p>
      <p role="status" className="sr-only">
        {formatTokens(after)} tokens. {count("kept")} items kept, {count("compressed")} compressed,{" "}
        {count("dropped")} dropped.
      </p>
    </div>
  );
}

function Loading() {
  return (
    <div className="space-y-6" aria-busy="true">
      <Skeleton className="h-9 w-72" />
      <Skeleton className="h-28" />
      <Skeleton className="h-60" />
      <Skeleton className="h-20" />
      <Skeleton className="h-60" />
    </div>
  );
}
