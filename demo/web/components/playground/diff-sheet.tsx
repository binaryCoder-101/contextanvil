"use client";

import { useMemo } from "react";
import { To } from "@/components/to";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import type { PromptInput, Toggles } from "@/lib/api";
import { type Item, textBefore } from "@/lib/decisions";
import { diff } from "@/lib/diff";
import { formatTokens, plural } from "@/lib/format";
import { SECTION_INFO } from "@/lib/sections";
import { RequestError } from "./request-error";
import { type Source, useTextAfter } from "./use-report";

interface Props {
  item: Item | undefined;
  input: PromptInput | undefined;
  source: Source;
  /** The budget and the options that led to the item's decision. */
  budget: number;
  toggles: Toggles;
  onClose: () => void;
}

/** One item up close: why it was decided so, and its text before and after. */
export function DiffSheet({ item, input, source, budget, toggles, onClose }: Props) {
  const isShort = item?.column === "compressed";
  const after = useTextAfter(item, input, source, budget, toggles);
  return (
    <Sheet open={item !== undefined} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-xl">
        {item && (
          <>
            <SheetHeader className="pr-12">
              <SheetDescription>{SECTION_INFO[item.decision.section].label}</SheetDescription>
              <SheetTitle className="line-clamp-2">{item.title}</SheetTitle>
            </SheetHeader>
            <div className="space-y-5 px-4 pb-6">
              <Facts item={item} />
              {isShort && after.error && (
                <RequestError error={after.error} onRetry={() => void after.refetch()} />
              )}
              {isShort && after.isPending && <Skeleton className="h-60" />}
              {input && (after.data !== undefined || !isShort) && (
                <Texts item={item} input={input} after={after.data ?? null} />
              )}
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

function Facts({ item: { decision, column } }: { item: Item }) {
  const { tokens_full: full, tokens_final: final } = decision;
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
      <dt className="text-muted-foreground">Decision</dt>
      <dd>{decision.decision}</dd>
      <dt className="text-muted-foreground">Reason</dt>
      <dd>{decision.reason}</dd>
      <dt className="text-muted-foreground">Score</dt>
      <dd className="tabular-nums">{decision.score.toFixed(2)}</dd>
      <dt className="text-muted-foreground">Tokens</dt>
      <dd className="tabular-nums">
        {formatTokens(full)}
        {column === "compressed" && (
          <>
            <To />
            {formatTokens(final)}
          </>
        )}
      </dd>
    </dl>
  );
}

const textBox = "rounded-lg border bg-muted/40 p-3 text-sm break-words whitespace-pre-wrap";

interface TextsProps {
  item: Item;
  input: PromptInput;
  /** The text in the finished prompt; null if there is none. */
  after: string | null;
}

function Texts({ item, input, after }: TextsProps) {
  const before = textBefore(item, input);
  const isTool = item.decision.section === "tools";
  const changes = useMemo(
    () =>
      before !== null && after !== null ? diff(before, after, isTool ? "lines" : "words") : [],
    [before, after, isTool],
  );
  const font = isTool ? "font-mono text-xs" : "";

  if (item.column !== "compressed") {
    const heading = item.column === "kept" ? "In the prompt, unchanged" : "Not in the prompt";
    return <Text heading={heading} text={before} className={font} />;
  }
  // A summary shares no wording with the messages it replaces, so there is nothing to compare.
  if (item.decision.decision === "summarized" || before === null || after === null) {
    return (
      <>
        {before !== null && <Text heading="Before" text={before} className={font} />}
        <Text heading="Now in the prompt instead" text={after} className={font} />
      </>
    );
  }
  const removed = changes.filter((c) => c.kind === "removed").length;
  return (
    <section>
      <h3 className="mb-2 font-medium">Before and after</h3>
      <div className={`${textBox} ${font}`}>
        {changes.map(({ kind, text }, i) => {
          if (kind === "removed") {
            return (
              <del key={i} className="bg-critical/15 decoration-critical">
                {text}
              </del>
            );
          }
          if (kind === "added") {
            return (
              <ins key={i} className="bg-good/20 decoration-good">
                {text}
              </ins>
            );
          }
          return <span key={i}>{text}</span>;
        })}
      </div>
      <p className="mt-2 text-xs text-muted-foreground">
        Crossed out: left out of the prompt ({plural(removed, "place")}). Underlined: added.
      </p>
    </section>
  );
}

function Text({
  heading,
  text,
  className,
}: {
  heading: string;
  text: string | null;
  className: string;
}) {
  if (text === null) return null;
  return (
    <section>
      <h3 className="mb-2 font-medium">{heading}</h3>
      <div className={`${textBox} ${className}`}>{text}</div>
    </section>
  );
}
