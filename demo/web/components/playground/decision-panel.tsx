"use client";

import type { UseQueryResult } from "@tanstack/react-query";
import { Check, Minimize2, X } from "lucide-react";
import { useMemo, useState } from "react";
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

/** So many cards are shown at first; moving hundreds at once would make the page slow. */
const FIRST_CARDS = 24;

interface Props {
  result: UseQueryResult<AssembleResponse>;
  input: PromptInput | undefined;
}

export function DecisionPanel({ result, input }: Props) {
  const [section, setSection] = useState<Section | null>(null);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [showAll, setShowAll] = useState<ReadonlySet<Column>>(new Set());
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
      <div role="group" aria-label="Show only" className="flex flex-wrap gap-1.5">
        {[null, ...sections].map((s) => (
          <Button
            key={s ?? "all"}
            variant={shown === s ? "default" : "outline"}
            size="sm"
            className="rounded-full px-3"
            aria-pressed={shown === s}
            onClick={() => setSection(s)}
          >
            {s === null ? "All" : SECTION_INFO[s].label}
          </Button>
        ))}
      </div>
      <div className="grid gap-x-4 gap-y-8 sm:grid-cols-3">
        {COLUMNS.map((column) => {
          const { label, icon: Icon, empty } = COLUMN_INFO[column];
          const cards = inColumn(items, column, shown);
          const visible = showAll.has(column) ? cards : cards.slice(0, FIRST_CARDS);
          return (
            <section key={column} aria-label={label} data-column={column} className="min-w-0">
              <h3 className="mb-2 flex items-center gap-1.5 text-sm font-medium">
                <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                {label}
                <span className="font-normal text-muted-foreground tabular-nums">
                  {cards.length}
                </span>
              </h3>
              <ul className="space-y-1.5">
                {visible.map((item) => (
                  <ItemCard key={item.key} item={item} onOpen={setOpenKey} />
                ))}
              </ul>
              {cards.length === 0 && <p className="text-xs text-muted-foreground">{empty}</p>}
              {cards.length > visible.length && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="mt-2 w-full"
                  onClick={() => setShowAll(new Set([...showAll, column]))}
                >
                  Show {cards.length - visible.length} more
                </Button>
              )}
            </section>
          );
        })}
      </div>
      <DiffSheet item={opened} input={input} output={output} onClose={() => setOpenKey(null)} />
    </div>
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
      <div className="grid gap-4 sm:grid-cols-3">
        {COLUMNS.map((column) => (
          <Skeleton key={column} className="h-72" />
        ))}
      </div>
    </div>
  );
}
