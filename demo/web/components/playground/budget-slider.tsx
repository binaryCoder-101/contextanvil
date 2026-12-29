"use client";

import { type KeyboardEvent, type ReactNode, useState } from "react";
import { Slider } from "@/components/ui/slider";
import { HAS_SERVER } from "@/lib/api";
import { budgetAt, BUDGETS, clampBudget, MAX_BUDGET, MIN_BUDGET, positionOf } from "@/lib/budget";
import { formatTokens } from "@/lib/format";

const MARKS = [1_000, 2_000, 4_000, 8_000, 16_000, 32_000];
/** How far an arrow key changes the number in the field; without a server, one slider position. */
const KEY_STEP = 50;

/** Without a server there are reports for the slider's positions only, so a budget jumps there. */
const allowed = (value: number) =>
  HAS_SERVER ? clampBudget(value) : budgetAt(positionOf(clampBudget(value)));

/** "4,000" and "4 000" are numbers too. */
const parse = (text: string) => Number(text.replace(/[,\s]/g, "") || NaN);

interface Props {
  budget: number;
  onChange: (budget: number) => void;
  /** What the budget leads to: one block for the middle, and one for the right end. */
  children: ReactNode;
}

export function BudgetSlider({ budget, onChange, children }: Props) {
  // What is being typed. It only counts once it is a budget the slider allows.
  const [draft, setDraft] = useState<string | null>(null);

  function type(text: string) {
    setDraft(text);
    const value = parse(text);
    if (value === clampBudget(value)) onChange(allowed(value));
  }

  function finish() {
    const value = parse(draft ?? "");
    if (Number.isFinite(value)) onChange(allowed(value));
    setDraft(null);
  }

  function press(event: KeyboardEvent) {
    if (event.key === "Enter") finish();
    const direction = { ArrowUp: 1, ArrowDown: -1 }[event.key];
    if (direction === undefined) return;
    event.preventDefault();
    setDraft(null);
    onChange(
      HAS_SERVER
        ? clampBudget(budget + direction * KEY_STEP)
        : budgetAt(positionOf(budget) + direction),
    );
  }

  return (
    <div>
      <div className="flex items-start justify-between gap-3 sm:grid sm:gap-6 sm:grid-cols-[1fr_auto_1fr]">
        <div>
          <label htmlFor="budget" className="caps block">
            Token budget
          </label>
          {/* A text field, because a number field cannot show "2,000". */}
          <div className="relative mt-1.5 w-fit">
            <input
              id="budget"
              type="text"
              role="spinbutton"
              inputMode="numeric"
              autoComplete="off"
              aria-valuemin={MIN_BUDGET}
              aria-valuemax={MAX_BUDGET}
              aria-valuenow={budget}
              aria-valuetext={`${formatTokens(budget)} tokens`}
              value={draft ?? formatTokens(budget)}
              onChange={(event) => type(event.target.value)}
              onFocus={(event) => event.target.select()}
              onBlur={finish}
              onKeyDown={press}
              className="field block box-content w-[5.2ch] py-2 pr-3 pl-3 readout sm:pr-[4.75rem]"
            />
            <span
              className="pointer-events-none absolute top-2 right-3 readout max-sm:hidden"
              aria-hidden="true"
            >
              <span className="readout-small">tokens</span>
            </span>
          </div>
        </div>
        {children}
      </div>
      <Slider
        className="mt-2.5 h-5 sm:mt-3"
        min={0}
        max={BUDGETS.length - 1}
        value={[positionOf(budget)]}
        onValueChange={([position]) => {
          setDraft(null);
          if (position !== undefined) onChange(budgetAt(position));
        }}
        thumbLabel="Token budget"
        thumbValueText={`${formatTokens(budget)} tokens`}
      />
      {/* The thumb's middle never reaches the ends, so the marks begin half a thumb further in. */}
      <div
        className="flex justify-between px-2.5 font-mono text-[0.6875rem] leading-4"
        aria-hidden="true"
      >
        {MARKS.map((mark) => (
          <span
            key={mark}
            className={`flex w-0 justify-center transition-colors duration-200 ${mark <= budget ? "text-foreground" : "text-muted-foreground"}`}
          >
            {mark / 1000}k
          </span>
        ))}
      </div>
    </div>
  );
}
