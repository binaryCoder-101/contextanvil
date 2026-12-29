"use client";

import { type ReactNode, useState } from "react";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { budgetAt, BUDGETS, clampBudget, MAX_BUDGET, MIN_BUDGET, positionOf } from "@/lib/budget";
import { formatTokens } from "@/lib/format";

const MARKS = [1_000, 2_000, 4_000, 8_000, 16_000, 32_000];

interface Props {
  budget: number;
  onChange: (budget: number) => void;
  /** What the budget leads to. It stands in the same line as the number. */
  children: ReactNode;
}

export function BudgetSlider({ budget, onChange, children }: Props) {
  // What is being typed. It only counts once it is a budget the slider allows.
  const [draft, setDraft] = useState<string | null>(null);

  function type(text: string) {
    setDraft(text);
    const value = Number(text);
    if (text !== "" && value === clampBudget(value)) onChange(value);
  }

  function finish() {
    if (draft !== null && draft !== "" && Number.isFinite(Number(draft))) {
      onChange(clampBudget(Number(draft)));
    }
    setDraft(null);
  }

  return (
    <div>
      <div className="flex min-h-9 items-center gap-3">
        <label htmlFor="budget" className="font-medium xl:text-base">
          Token budget
        </label>
        <Input
          id="budget"
          type="number"
          inputMode="numeric"
          min={MIN_BUDGET}
          max={MAX_BUDGET}
          step={50}
          value={draft ?? budget}
          onChange={(event) => type(event.target.value)}
          onBlur={finish}
          onKeyDown={(event) => event.key === "Enter" && finish()}
          className="w-20 text-right tabular-nums sm:w-24"
        />
        <div className="ml-auto min-w-0">{children}</div>
      </div>
      <Slider
        className="mt-3 h-6 xl:mt-4 xl:h-7 xl:**:data-[slot=slider-thumb]:size-7 xl:**:data-[slot=slider-thumb]:border-[3px] **:data-[slot=slider-thumb]:size-5 **:data-[slot=slider-track]:h-2 xl:**:data-[slot=slider-track]:h-2.5"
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
        className="mt-1 flex justify-between px-2.5 text-xs text-muted-foreground xl:px-3.5"
        aria-hidden="true"
      >
        {MARKS.map((mark) => (
          <span key={mark} className="flex w-0 justify-center">
            {mark / 1000}k
          </span>
        ))}
      </div>
    </div>
  );
}
