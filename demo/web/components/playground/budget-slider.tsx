"use client";

import { useState } from "react";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { budgetAt, BUDGETS, clampBudget, MAX_BUDGET, MIN_BUDGET, positionOf } from "@/lib/budget";
import { formatTokens } from "@/lib/format";

const MARKS = [1_000, 2_000, 4_000, 8_000, 16_000, 32_000];

interface Props {
  budget: number;
  onChange: (budget: number) => void;
}

export function BudgetSlider({ budget, onChange }: Props) {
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
      <div className="flex items-center justify-between gap-3">
        <label htmlFor="budget" className="font-medium">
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
          className="w-24 text-right tabular-nums"
        />
      </div>
      <Slider
        className="mt-4"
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
      <div className="mt-2 flex justify-between text-xs text-muted-foreground" aria-hidden="true">
        {MARKS.map((mark) => (
          <span key={mark} className="flex w-0 justify-center first:justify-start last:justify-end">
            {mark / 1000}k
          </span>
        ))}
      </div>
    </div>
  );
}
